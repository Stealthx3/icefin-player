#include "RefreshPause.h"
#include "display/DisplayComponent.h"
#include "player/PlayerComponent.h"
#include "settings/SettingsComponent.h"
#include <QGuiApplication>
#include <QtDebug>

namespace Icefin::Display
{
namespace
{
float g_fps = 0;
RefreshPause* g_watch = nullptr;

bool switchedNow()
{
  // The restore record exists from the first switch until the mode is back (DisplayManagerKde).
  return !SettingsComponent::Get().value(SETTINGS_SECTION_STATE, "icefin_refresh_restore").toString().isEmpty();
}
}

PauseAction pauseAction(bool settingOn, bool switched, bool suspended, bool paused, bool fullscreen, bool minimised)
{
  if (switched && !settingOn) return PauseAction::Restore;
  if (switched && paused && (!fullscreen || minimised)) return PauseAction::Restore;
  if (!switched && suspended && settingOn && !paused && fullscreen && !minimised) return PauseAction::Reswitch;
  return PauseAction::None;
}

void RefreshPause::noteFrameRate(float fps) { g_fps = fps; }

void RefreshPause::ensure(QObject* owner)
{
  if (!g_watch) g_watch = new RefreshPause(owner);
}

RefreshPause::RefreshPause(QObject* parent) : QObject(parent)
{
  PlayerComponent* p = &PlayerComponent::Get();
  connect(p, &PlayerComponent::paused, this, [this] { m_paused = true; evaluate("paused"); });
  connect(p, &PlayerComponent::playing, this, [this] { m_paused = false; evaluate("playing"); });
  connect(p, &PlayerComponent::stopped, this, [this] { m_paused = false; m_suspended = false; });  // upstream restores
  connect(&SettingsComponent::Get(), &SettingsComponent::sectionValueUpdate, this, [this](const QString& section, const QVariantMap& values) {
    if (section == SETTINGS_SECTION_VIDEO && values.contains("refreshrate.auto_switch")) evaluate("setting changed");
  });
  for (QWindow* w : QGuiApplication::topLevelWindows())
    if (w->isVisible()) { m_window = w; break; }
  if (m_window) connect(m_window, &QWindow::windowStateChanged, this, [this] { evaluate("window state"); });
  connect(this, &QObject::destroyed, [] { g_watch = nullptr; });
}

void RefreshPause::evaluate(const char* why)
{
  const bool settingOn = SettingsComponent::Get().value(SETTINGS_SECTION_VIDEO, "refreshrate.auto_switch").toBool();
  const Qt::WindowStates st = m_window ? m_window->windowStates() : Qt::WindowStates();
  const bool fullscreen = st.testFlag(Qt::WindowFullScreen), minimised = st.testFlag(Qt::WindowMinimized) || (m_window && !m_window->isVisible());
  switch (pauseAction(settingOn, switchedNow(), m_suspended, m_paused, fullscreen, minimised)) {
  case PauseAction::Restore:
    m_suspended = settingOn;  // a pause to the menu comes back on resume; the setting turned off doesn't
    qInfo().noquote() << QString("Icefin display: restoring the display's mode (%1: %2)").arg(why,
        settingOn ? "paused outside fullscreen" : "Display Refresh Rate Sync turned off");
    DisplayComponent::Get().restorePreviousVideoMode();
    break;
  case PauseAction::Reswitch:
    m_suspended = false;
    if (g_fps >= 1) {
      qInfo().noquote() << QString("Icefin display: playing in fullscreen again; matching %1 fps (%2)").arg(g_fps).arg(why);
      DisplayComponent::Get().switchToBestVideoMode(g_fps);
    }
    break;
  case PauseAction::None:
    break;
  }
}
}
