#include "DisplayManagerKde.h"
#include "DisplayCapsHdr.h"
#include "RefreshPause.h"
#include "settings/SettingsComponent.h"
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QScreen>
#include <QWindow>
#include <QtDebug>
#include <cstdlib>

#ifdef ICEFIN_KDE_OUTPUT
#include <QElapsedTimer>
#include <QtGui/qguiapplication_platform.h>
#include <wayland-client.h>
#include "kde-output-device-v2-client-protocol.h"
#include "kde-output-management-v2-client-protocol.h"
#endif

namespace Icefin::Display
{
namespace
{
const char* kStore = "icefin_refresh_restore";  // {"output","width","height","refreshMilliHz"} until restored
QString g_status;  // how refresh switching works in this session, for the diagnostics report

RestoreStore& store()
{
  static RestoreStore s{[] { return SettingsComponent::Get().value(SETTINGS_SECTION_STATE, kStore).toString(); },
                        [](const QString& v) { SettingsComponent::Get().setValue(SETTINGS_SECTION_STATE, kStore, v); }};
  return s;
}

QJsonObject loadRestore() { return QJsonDocument::fromJson(store().first().toUtf8()).object(); }

void saveRestore(const QJsonObject& o)
{
  store().second(o.isEmpty() ? QString() : QString::fromUtf8(QJsonDocument(o).toJson(QJsonDocument::Compact)));
}

bool inGamescope()
{
  // The same test as CapabilityModel::gather().
  return qEnvironmentVariableIsSet("GAMESCOPE_WAYLAND_DISPLAY") || qEnvironmentVariable("SteamGamepadUI") == "1"
         || qEnvironmentVariable("SteamDeck") == "1";
}

// The screen the app's window is on (Wayland gives windows no global position, so upstream's point lookup can't).
QScreen* windowScreen()
{
  for (QWindow* w : QGuiApplication::topLevelWindows())
    if (w->isVisible() && w->screen()) return w->screen();
  return QGuiApplication::primaryScreen();
}
}

#ifdef ICEFIN_KDE_OUTPUT
struct KdeMode
{
  kde_output_device_mode_v2* proxy = nullptr;
  OutputMode mode;
  bool removed = false;
};

struct KdeDevice
{
  uint32_t global = 0;
  kde_output_device_v2* proxy = nullptr;
  QString name;
  QList<KdeMode*> modes;
  kde_output_device_mode_v2* current = nullptr;
  bool enabled = true;
  bool gone = false;
};

struct KdeOutputs
{
  wl_display* display = nullptr;
  wl_display* wrapper = nullptr;
  wl_event_queue* queue = nullptr;
  wl_registry* registry = nullptr;
  kde_output_management_v2* management = nullptr;
  QList<KdeDevice*> devices;
  int result = 0;  // configuration: 1 applied, -1 failed

  void roundtrip() { wl_display_roundtrip_queue(display, queue); }
  QList<KdeDevice*> live() const
  {
    QList<KdeDevice*> l;
    for (KdeDevice* d : devices)
      if (!d->gone && d->enabled && !d->name.isEmpty()) l << d;
    return l;
  }
};

namespace
{
void modeSize(void* data, kde_output_device_mode_v2*, int32_t w, int32_t h)
{
  auto* m = static_cast<KdeMode*>(data);
  m->mode.width = w;
  m->mode.height = h;
}
void modeRefresh(void* data, kde_output_device_mode_v2*, int32_t mhz) { static_cast<KdeMode*>(data)->mode.refreshMilliHz = mhz; }
void modePreferred(void*, kde_output_device_mode_v2*) {}
void modeRemoved(void* data, kde_output_device_mode_v2*) { static_cast<KdeMode*>(data)->removed = true; }
const kde_output_device_mode_v2_listener kMode = {modeSize, modeRefresh, modePreferred, modeRemoved};

// The events of kde_output_device_v2 up to version 2 (the version Icefin binds), in the protocol's order.
void devGeometry(void*, kde_output_device_v2*, int32_t, int32_t, int32_t, int32_t, int32_t, const char*, const char*, int32_t) {}
void devCurrentMode(void* data, kde_output_device_v2*, kde_output_device_mode_v2* m) { static_cast<KdeDevice*>(data)->current = m; }
void devMode(void* data, kde_output_device_v2*, kde_output_device_mode_v2* m)
{
  auto* d = static_cast<KdeDevice*>(data);
  auto* km = new KdeMode;
  km->proxy = m;
  kde_output_device_mode_v2_add_listener(m, &kMode, km);
  d->modes << km;
}
void devDone(void*, kde_output_device_v2*) {}
void devScale(void*, kde_output_device_v2*, wl_fixed_t) {}
void devEdid(void*, kde_output_device_v2*, const char*) {}
void devEnabled(void* data, kde_output_device_v2*, int32_t on) { static_cast<KdeDevice*>(data)->enabled = on != 0; }
void devString(void*, kde_output_device_v2*, const char*) {}
void devUint(void*, kde_output_device_v2*, uint32_t) {}
void devName(void* data, kde_output_device_v2*, const char* name) { static_cast<KdeDevice*>(data)->name = QString::fromUtf8(name); }
const kde_output_device_v2_listener kDevice = {
    devGeometry, devCurrentMode, devMode, devDone, devScale, devEdid, devEnabled, devString /* uuid */,
    devString /* serial_number */, devString /* eisa_id */, devUint /* capabilities */, devUint /* overscan */,
    devUint /* vrr_policy */, devUint /* rgb_range */, devName};

void cfgApplied(void* data, kde_output_configuration_v2*) { static_cast<KdeOutputs*>(data)->result = 1; }
void cfgFailed(void* data, kde_output_configuration_v2*) { static_cast<KdeOutputs*>(data)->result = -1; }
const kde_output_configuration_v2_listener kConfig = {cfgApplied, cfgFailed};

void regGlobal(void* data, wl_registry* r, uint32_t name, const char* iface, uint32_t version)
{
  auto* o = static_cast<KdeOutputs*>(data);
  if (qstrcmp(iface, kde_output_management_v2_interface.name) == 0 && !o->management) {
    o->management = static_cast<kde_output_management_v2*>(wl_registry_bind(r, name, &kde_output_management_v2_interface, 1));
  } else if (qstrcmp(iface, kde_output_device_v2_interface.name) == 0 && version >= 2) {
    auto* d = new KdeDevice;
    d->global = name;
    d->proxy = static_cast<kde_output_device_v2*>(wl_registry_bind(r, name, &kde_output_device_v2_interface, 2));
    kde_output_device_v2_add_listener(d->proxy, &kDevice, d);
    o->devices << d;
  }
}
void regRemove(void* data, wl_registry*, uint32_t name)
{
  for (KdeDevice* d : static_cast<KdeOutputs*>(data)->devices)
    if (d->global == name) d->gone = true;
}
const wl_registry_listener kRegistry = {regGlobal, regRemove};

QList<OutputMode> modesOf(const KdeDevice* d)
{
  QList<OutputMode> l;
  for (const KdeMode* m : d->modes)
    if (!m->removed) l << m->mode;
  return l;
}

QList<KdeMode*> liveModes(const KdeDevice* d)
{
  QList<KdeMode*> l;
  for (KdeMode* m : d->modes)
    if (!m->removed) l << m;
  return l;
}
}
#else
struct KdeOutputs
{
};
#endif

DisplayManagerKde::DisplayManagerKde(QObject* parent) : DisplayManager(parent)
{
#ifdef ICEFIN_KDE_OUTPUT
  auto* app = qGuiApp ? qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>() : nullptr;
  if (!app || !app->display()) return;
  m_out = new KdeOutputs;
  m_out->display = app->display();
  m_out->queue = wl_display_create_queue(m_out->display);
  m_out->wrapper = static_cast<wl_display*>(wl_proxy_create_wrapper(m_out->display));
  wl_proxy_set_queue(reinterpret_cast<wl_proxy*>(m_out->wrapper), m_out->queue);
  m_out->registry = wl_display_get_registry(m_out->wrapper);
  wl_registry_add_listener(m_out->registry, &kRegistry, m_out);
  m_out->roundtrip();  // the globals
  m_out->roundtrip();  // each device's modes, current mode and name
#endif
}

DisplayManagerKde::~DisplayManagerKde()
{
#ifdef ICEFIN_KDE_OUTPUT
  if (!m_out) return;
  // DisplayComponent is a static object, so at exit this runs after the application is gone. Its Wayland connection
  // and every object on it went with it: freeing them again crashed at each quit.
  const bool connected = QCoreApplication::instance() != nullptr;
  for (KdeDevice* d : m_out->devices) {
    for (KdeMode* m : d->modes) {
      if (connected) kde_output_device_mode_v2_destroy(m->proxy);
      delete m;
    }
    if (connected && d->proxy) kde_output_device_v2_destroy(d->proxy);
    delete d;
  }
  if (connected) {
    if (m_out->management) kde_output_management_v2_destroy(m_out->management);
    if (m_out->registry) wl_registry_destroy(m_out->registry);
    if (m_out->wrapper) wl_proxy_wrapper_destroy(m_out->wrapper);
    if (m_out->queue) wl_event_queue_destroy(m_out->queue);
  }
  delete m_out;
#endif
}

bool DisplayManagerKde::usable() const
{
#ifdef ICEFIN_KDE_OUTPUT
  return m_out && m_out->management && !m_out->live().isEmpty();
#else
  return false;
#endif
}

void DisplayManagerKde::rebuild()
{
  m_displays.clear();
#ifdef ICEFIN_KDE_OUTPUT
  const QList<KdeDevice*> devs = m_out->live();
  for (int i = 0; i < devs.size(); ++i) {
    DMDisplayPtr disp(new DMDisplay);
    disp->m_id = i;
    disp->m_name = devs[i]->name;
    disp->m_privId = i;
    const QList<OutputMode> modes = modesOf(devs[i]);
    for (int j = 0; j < modes.size(); ++j) {
      DMVideoModePtr m(new DMVideoMode);
      m->m_id = j;
      m->m_width = modes[j].width;
      m->m_height = modes[j].height;
      m->m_bitsPerPixel = 32;
      m->m_refreshRate = modes[j].refreshMilliHz / 1000.0f;
      m->m_interlaced = false;
      m->m_privId = j;
      disp->m_videoModes[j] = m;
    }
    m_displays[i] = disp;
  }
#endif
}

bool DisplayManagerKde::initialize()
{
#ifdef ICEFIN_KDE_OUTPUT
  if (!m_out) return false;
  m_out->roundtrip();  // modes and current modes may have changed in the display settings
  rebuild();
  if (!m_checkedRestore) {
    m_checkedRestore = true;
    restoreAfterUncleanExit();
  }
  return usable();
#else
  return false;
#endif
}

bool DisplayManagerKde::apply(int display, int mode)
{
#ifdef ICEFIN_KDE_OUTPUT
  const QList<KdeDevice*> devs = m_out->live();
  if (display < 0 || display >= devs.size()) return false;
  const QList<KdeMode*> modes = liveModes(devs[display]);
  if (mode < 0 || mode >= modes.size()) return false;
  auto* cfg = kde_output_management_v2_create_configuration(m_out->management);
  m_out->result = 0;
  kde_output_configuration_v2_add_listener(cfg, &kConfig, m_out);
  kde_output_configuration_v2_mode(cfg, devs[display]->proxy, modes[mode]->proxy);
  kde_output_configuration_v2_apply(cfg);
  QElapsedTimer t;
  t.start();
  while (m_out->result == 0 && t.elapsed() < 3000) m_out->roundtrip();
  kde_output_configuration_v2_destroy(cfg);
  m_out->roundtrip();  // the new current mode
  rebuild();
  return m_out->result == 1;
#else
  Q_UNUSED(display) Q_UNUSED(mode) return false;
#endif
}

bool DisplayManagerKde::setDisplayMode(int display, int mode)
{
  if (!isValidDisplayMode(display, mode)) return false;
  const int cur = getCurrentDisplayMode(display);
  const QString name = m_displays[display]->m_name;
  auto text = [&](int m) {
    if (!isValidDisplayMode(display, m)) return QString("(unknown)");
    const DMVideoModePtr v = m_displays[display]->m_videoModes[m];
    return QString("%1x%2@%3").arg(v->m_width).arg(v->m_height).arg(v->m_refreshRate, 0, 'f', 3);
  };
  const QString from = text(cur), to = text(mode);
  QJsonObject saved = loadRestore();
  bool created = false;
  if (saved.isEmpty() && isValidDisplayMode(display, cur)) {
    created = true;
    const DMVideoModePtr v = m_displays[display]->m_videoModes[cur];
    saved = {{"output", name}, {"width", v->m_width}, {"height", v->m_height}, {"refreshMilliHz", qRound(v->m_refreshRate * 1000)}};
    saveRestore(saved);
  }
  const DMVideoModePtr w = m_displays[display]->m_videoModes[mode];
  const bool restoring = saved.value("output").toString() == name && saved.value("width").toInt() == w->m_width
                         && saved.value("height").toInt() == w->m_height
                         && std::abs(saved.value("refreshMilliHz").toInt() - qRound(w->m_refreshRate * 1000)) <= 10;
  const bool ok = apply(display, mode);
  if (ok) {
    qInfo().noquote() << QString("Icefin display: %1 %2 from %3 to %4 (KDE output configuration)").arg(restoring ? "restored" : "switched", name, from, to);
    if (restoring) saveRestore({});
    else RefreshPause::ensure(this);  // from the first switch on: pause to the menu, the setting turned off
  } else {
    qWarning().noquote() << QString("Icefin display: KWin refused %1 on %2 (from %3); the mode stays").arg(to, name, from);
    if (created) saveRestore({});  // nothing changed, nothing to restore
  }
  return ok;
}

void DisplayManagerKde::restoreAfterUncleanExit()
{
  const QJsonObject saved = loadRestore();
  if (saved.isEmpty()) return;
  const OutputMode want{saved.value("width").toInt(), saved.value("height").toInt(), saved.value("refreshMilliHz").toInt()};
  const QString name = saved.value("output").toString();
  for (auto it = m_displays.cbegin(); it != m_displays.cend(); ++it) {
    if ((*it)->m_name != name) continue;
    QList<OutputMode> modes;
    for (const DMVideoModePtr& v : (*it)->m_videoModes) modes << OutputMode{v->m_width, v->m_height, qRound(v->m_refreshRate * 1000)};
    const int idx = modeIndexFor(modes, want);
    if (idx < 0) {
      qInfo().noquote() << QString("Icefin display: can't restore %1 on %2 after an unclean exit (the output no longer has that mode); forgetting it").arg(want.text(), name);
      saveRestore({});
      return;
    }
    if (getCurrentDisplayMode(it.key()) == idx) { saveRestore({}); return; }
    qInfo().noquote() << QString("Icefin display: %1 was left at a switched mode by a run that didn't exit cleanly; restoring %2").arg(name, want.text());
    setDisplayMode(it.key(), idx);  // clears the record when it restores
    return;
  }
  qInfo().noquote() << QString("Icefin display: %1 was left at a switched mode by a run that didn't exit cleanly, but it isn't connected; "
                               "keeping the record for the next start").arg(name);
}

int DisplayManagerKde::getCurrentDisplayMode(int display)
{
#ifdef ICEFIN_KDE_OUTPUT
  const QList<KdeDevice*> devs = m_out ? m_out->live() : QList<KdeDevice*>();
  if (display < 0 || display >= devs.size()) return -1;
  const QList<KdeMode*> modes = liveModes(devs[display]);
  for (int i = 0; i < modes.size(); ++i)
    if (modes[i]->proxy == devs[display]->current) return i;
#else
  Q_UNUSED(display)
#endif
  return -1;
}

int DisplayManagerKde::getMainDisplay()
{
  const QScreen* p = QGuiApplication::primaryScreen();
  for (auto it = m_displays.cbegin(); it != m_displays.cend(); ++it)
    if (p && (*it)->m_name == p->name()) return it.key();
  return m_displays.isEmpty() ? -1 : m_displays.firstKey();
}

int DisplayManagerKde::getDisplayFromPoint(int, int)
{
  const QScreen* s = windowScreen();
  for (auto it = m_displays.cbegin(); it != m_displays.cend(); ++it)
    if (s && (*it)->m_name == s->name()) return it.key();
  return -1;
}

int DisplayManagerKde::displayCapsMode(int display, float fps)
{
  if (!isValidDisplay(display)) return -2;
  QList<OutputMode> modes;
  for (const DMVideoModePtr& v : m_displays[display]->m_videoModes) modes << OutputMode{v->m_width, v->m_height, qRound(v->m_refreshRate * 1000)};
  const int cur = getCurrentDisplayMode(display);
  const RefreshAdvice a = refreshAdvice(m_displays[display]->m_name, fps, cur >= 0 ? modes.value(cur) : OutputMode{});
  switch (a.kind) {
  case RefreshAdvice::Kind::Keep:
    qInfo().noquote() << "Icefin display:" << a.why << QString("(%1 fps); no switch").arg(fps);
    return cur;
  case RefreshAdvice::Kind::Switch: {
    const int idx = modeIndexFor(modes, a.mode);
    if (idx >= 0) {
      qInfo().noquote() << "Icefin display:" << a.why << QString("(%1 fps)").arg(fps);
      return idx;
    }
    qInfo().noquote() << "Icefin display:" << a.why << QString("(%1 fps), but KWin doesn't offer that mode; Icefin's own matcher decides").arg(fps);
    return -2;
  }
  case RefreshAdvice::Kind::NoAnswer:
    break;
  }
  qInfo().noquote() << "Icefin display:" << a.why << "- Icefin's own matcher decides";
  return -2;
}

void setRestoreStore(RestoreStore s) { store() = std::move(s); }

QString refreshSwitchStatus()
{
  QString s = g_status;
  if (s.isEmpty()) {
    const QString platform = QGuiApplication::platformName();
#ifdef ICEFIN_KDE_OUTPUT
    s = platform.startsWith("wayland") ? QString("none") : platform == "xcb" ? QString("upstream's X11 (xrandr)") : QString("none on ") + platform;
#else
    s = platform == "xcb" ? QString("upstream's X11 (xrandr)") : QString("none (built without KDE's output configuration)");
#endif
  }
  const QJsonObject r = loadRestore();
  if (!r.isEmpty())
    s += QString("; %1 waits to be restored to %2x%3@%4").arg(r.value("output").toString()).arg(r.value("width").toInt()).arg(r.value("height").toInt())
             .arg(r.value("refreshMilliHz").toInt() / 1000.0, 0, 'f', 3);
  return s;
}

DisplayManager* createKdeManager(QObject* parent)
{
#ifdef ICEFIN_KDE_OUTPUT
  if (!QGuiApplication::platformName().startsWith("wayland")) return nullptr;
  if (inGamescope()) {
    g_status = "off: inside Gamescope, which owns the output";
    qInfo() << "Icefin display: inside Gamescope, no refresh switching (Gamescope owns the output)";
    return nullptr;
  }
  auto* m = new DisplayManagerKde(parent);
  if (!m->usable()) {
    g_status = "none: the compositor doesn't offer KDE's output configuration";
    qInfo() << "Icefin display: the compositor doesn't offer KDE's output configuration; no refresh switching on Wayland";
    delete m;
    return nullptr;
  }
  g_status = "KDE's output configuration (kde_output_management_v2)";
  qInfo() << "Icefin display: refresh switching through KDE's output configuration (kde_output_management_v2)";
  return m;
#else
  Q_UNUSED(parent)
  return nullptr;
#endif
}

int bestModeFor(DisplayManager* dm, int display, float fps, DMMatchMediaInfo& info)
{
  if (auto* kde = dynamic_cast<DisplayManagerKde*>(dm)) {
    RefreshPause::noteFrameRate(fps);
    const int m = kde->displayCapsMode(display, fps);
    if (m != -2) return m;
  }
  return dm->findBestMatch(display, info);
}
}
