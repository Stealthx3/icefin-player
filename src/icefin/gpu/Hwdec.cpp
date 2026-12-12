#include "Hwdec.h"
#include "icefin/capability/CapabilityModel.h"
#include "icefin/render/VulkanDevice.h"
#include <QDebug>
#include <QDir>
#include <QFile>
#include <QGuiApplication>
#include <QOpenGLContext>
#include <QMap>
#include <QQuickWindow>
#include <QSGRendererInterface>

namespace Icefin::Gpu
{
static int s_loading = 0;
HwdecLoadScope::HwdecLoadScope() { ++s_loading; }
HwdecLoadScope::~HwdecLoadScope() { --s_loading; }

bool deferHwdecChange(bool playing, const QString& current, const QString& next)
{
  static QString logged;  // settings changes arrive more than once: log each pending change once
  if (s_loading > 0 || !playing || current == next) { logged.clear(); return false; }
  if (logged != current + ">" + next)
    qInfo().noquote() << "Icefin hwdec: decoder change" << current << "->" << next << "applies to the next video (not switched mid-playback)";
  logged = current + ">" + next;
  return true;
}

bool hasNvidiaGpu(const QString& sysRoot)
{
  for (const QString& card : QDir(sysRoot + "/class/drm").entryList({"card[0-9]", "card[0-9][0-9]"}, QDir::Dirs | QDir::System)) {
    QFile f(sysRoot + "/class/drm/" + card + "/device/vendor");
    if (f.open(QIODevice::ReadOnly) && f.readAll().trimmed() == "0x10de") return true;
  }
  return false;
}

QString hwdecFor(const QString& setting)
{
  static const bool nvidia = hasNvidiaGpu();
  const bool openGl = QQuickWindow::graphicsApi() != QSGRendererInterface::Vulkan;
  const bool glx = openGl && glIntegration() == "glx";
  const QString v = hwdecFor(setting, (nvidia && openGl) || glx);
  static bool logged = false;  // hwdecFor runs on every settings refresh: say why once
  if (v == "auto-copy-safe" && setting != "copy" && !logged) {
    logged = true;
    if (nvidia && openGl)
      qInfo() << "Icefin hwdec: Auto uses copy mode on NVIDIA with the OpenGL renderer (zero-copy shows a blank picture there)";
    if (glx)
      qInfo() << "Icefin hwdec: Auto uses copy mode: Qt's OpenGL runs on GLX, where mpv's VA-API interop is missing"
                 " (zero-copy shows a black picture there; QT_XCB_GL_INTEGRATION=xcb_egl avoids it)";
  }
  return v;
}

void applyGlEnv()
{
  if (!qEnvironmentVariableIsSet("QT_XCB_GL_INTEGRATION")) qputenv("QT_XCB_GL_INTEGRATION", "xcb_egl");
}

QString glIntegration()
{
  if (QQuickWindow::graphicsApi() == QSGRendererInterface::Vulkan) return QString();
  QOpenGLContext* c = QOpenGLContext::globalShareContext();
  if (!c) return QString();
#if QT_CONFIG(egl)
  if (c->nativeInterface<QNativeInterface::QEGLContext>()) return "egl";
#endif
#if QT_CONFIG(xcb_glx_plugin)
  if (c->nativeInterface<QNativeInterface::QGLXContext>()) return "glx";
#endif
  // Fall back to the platform's own report where the native interfaces aren't built in.
  if (QGuiApplication::platformName() == "xcb") {
    const QByteArray v = qgetenv("QT_XCB_GL_INTEGRATION");
    return v == "xcb_glx" ? QString("glx") : QString();
  }
  return QString();
}

QString hwdecFor(const QString& setting, bool autoNeedsCopy)
{
  static const QMap<QString, QString> map{
    {"auto", "auto-safe"}, {"vaapi", "vaapi"}, {"nvdec", "nvdec"}, {"vulkan", "vulkan"},
    {"copy", "auto-copy-safe"}, {"off", "no"},
    // upstream's values, from settings saved before Icefin 0.2
    {"enabled", "auto-safe"}, {"osx_compat", "auto-safe"}, {"disabled", "no"},
  };
  const QString v = map.value(setting, "auto-safe");
  return (autoNeedsCopy && v == "auto-safe") ? QString("auto-copy-safe") : v;
}

QString interopFor(const QString& setting)
{
  return setting == "vaapi" ? QString("vaapi") : QString("auto");
}

QString migratedSetting(const QString& setting)
{
  if (setting == "enabled" || setting == "osx_compat") return "auto";
  if (setting == "disabled") return "off";
  return QString();
}

QString rendererName()
{
  // The capability model (6.7): Vulkan with the compositor and its output, or OpenGL and why.
  if (QQuickWindow::graphicsApi() == QSGRendererInterface::Vulkan || QQuickWindow::graphicsApi() == QSGRendererInterface::OpenGL)
    return Capability::rendererSummary(Capability::CapabilityModel::instance().last().isEmpty()
                                           ? Capability::CapabilityModel::instance().current()
                                           : Capability::CapabilityModel::instance().last());
  return QQuickWindow::graphicsApi() == QSGRendererInterface::Software ? QString("Software") : QString("other");
}
}
