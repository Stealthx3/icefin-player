// Icefin: refresh-rate matching on KDE Plasma (2.0 step 6, D55, D66). A DisplayManager backend for upstream's
// "Display Refresh Rate Sync" (refreshrate.auto_switch, off by default): it reads the outputs' modes through
// kde_output_device_v2 and asks KWin for a mode through kde_output_management_v2, both on Icefin's own Wayland event
// queue. KWin doesn't hide these from sandboxed clients, so the Flatpak needs no host access. The mode comes from
// DisplayCaps' best_mode when REFRESH_MISMATCH fires, else upstream's matcher. Never used inside Gamescope.
// Every switch is logged; the mode before the first switch is kept in the state settings until it's restored, so a
// run that didn't exit cleanly is undone at the next start.
#pragma once
#include "display/DisplayManager.h"
#include <QList>
#include <QString>
#include <functional>
#include <utility>

namespace Icefin::Display
{
struct KdeOutputs;

class DisplayManagerKde : public DisplayManager
{
public:
  explicit DisplayManagerKde(QObject* parent);
  ~DisplayManagerKde() override;

  bool initialize() override;
  bool setDisplayMode(int display, int mode) override;
  int getCurrentDisplayMode(int display) override;
  int getMainDisplay() override;
  int getDisplayFromPoint(int x, int y) override;

  // Connected to the compositor and it offers both globals.
  bool usable() const;

  // DisplayCaps' choice for `display` and a video at `fps`: the mode index to switch to, the current index when
  // DisplayCaps says the active refresh fits, or -2 when it has no answer (upstream's matcher decides).
  int displayCapsMode(int display, float fps);

private:
  void rebuild();
  bool apply(int display, int mode);
  void restoreAfterUncleanExit();
  KdeOutputs* m_out = nullptr;
  bool m_checkedRestore = false;
};

// The backend when it applies: a Wayland session outside Gamescope whose compositor offers KDE's output
// configuration. nullptr otherwise (the reason is logged).
DisplayManager* createKdeManager(QObject* parent);

// Where the restore record lives: read and write its JSON text. The state settings (icefin_refresh_restore) by
// default; tests give their own.
using RestoreStore = std::pair<std::function<QString()>, std::function<void(const QString&)>>;
void setRestoreStore(RestoreStore s);

// How refresh switching works in this session (the KDE backend, X11, or why none), and a mode waiting to be restored.
QString refreshSwitchStatus();

// The mode for upstream's DisplayComponent::switchToBestVideoMode: DisplayCaps' answer on the KDE backend, else
// DisplayManager::findBestMatch.
int bestModeFor(DisplayManager* dm, int display, float fps, DMMatchMediaInfo& info);
}
