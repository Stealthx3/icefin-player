// Icefin: when a switched refresh rate goes back early (2.0 step 6, D66). Upstream restores the display's mode after the
// file ends; on the KDE backend Icefin also restores it while playback is paused and the window has left fullscreen or
// is minimised (pause to the menu), switches again when playback resumes in fullscreen, and restores at once when the
// user turns Display Refresh Rate Sync off during a switch.
#pragma once
#include <QObject>
#include <QPointer>
#include <QWindow>

namespace Icefin::Display
{
enum class PauseAction { None, Restore, Reswitch };

// The rule. `switched`: a switched mode is on the display now; `suspended`: Icefin restored it for a pause to the menu.
PauseAction pauseAction(bool settingOn, bool switched, bool suspended, bool paused, bool fullscreen, bool minimised);

class RefreshPause : public QObject
{
public:
  // Created at the first switch; follows the player, the app's window and the settings from then on.
  static void ensure(QObject* owner);
  // The frame rate of the video the display was last matched to (for the switch on resume).
  static void noteFrameRate(float fps);

private:
  explicit RefreshPause(QObject* parent);
  void evaluate(const char* why);
  QPointer<QWindow> m_window;
  bool m_paused = false;
  bool m_suspended = false;
};
}
