// Icefin: the display chain from DisplayCaps (2.0 step 5, D66). DisplayCaps (v1.0.0, LGPL-2.1-or-later) is loaded at
// run time (libdisplaycaps.so.1); without it, or when it can't vouch for the output, HdrCapabilityProbe answers as in 1.0.
#pragma once
#include <QJsonObject>
#include <QList>
#include <QString>
#include <QVariantMap>

namespace Icefin::Display
{
// One endpoint as DisplayCaps sees it, for the output the window is on.
struct DisplayCapsView
{
  QString endpoint;          // the DRM connector id, e.g. "card1-HDMI-A-1"; empty when no endpoint matched
  bool sinkKnown = false;    // its sink layer was read and the EDID is known (a measured sink): only then it decides
  QList<double> refreshHz;   // the refresh rates of its effective modes, highest first, without repeats
  double vrrMinHz = 0, vrrMaxHz = 0;  // the variable refresh range, 0 when none is known
  QString hdrFinding;        // the first HDR_* finding for this endpoint (e.g. HDR_AVAILABLE_NOT_ENABLED), or empty
};

// The endpoint of `root` (a snapshot's JSON) whose wl_output (or randr_output) correlation key is `screenName`, as
// Qt's QScreen::name() gives it on Wayland (X11). Empty endpoint when none matches.
DisplayCapsView viewFromSnapshot(const QJsonObject& root, const QString& screenName);

// The display map the router reads (HdrCapabilityProbe's DisplayInfo::toMap()) with DisplayCaps' answer folded in
// (D66). `canShow` is dc_snapshot_can_show's JSON for HDR10 on wayland_color_managed. DisplayCaps' yes or no
// replaces the probe's "hdr" only on Wayland outside Gamescope and when the endpoint's sink is known; then "source"
// is "displaycaps" and a no carries "reason" (and "finding"). Otherwise the probe's answer stays. Either way the map
// gets "displaycaps" (what DisplayCaps said, for the log and the report), and the refresh rates and VRR range.
QVariantMap combineDisplay(const QVariantMap& probe, const DisplayCapsView& view, const QJsonObject& canShow,
                           double peakNits, bool wayland, bool gamescope);

// The display map for the window's screen: HdrCapabilityProbe's, combined with DisplayCaps' when it's loaded.
// Probes DisplayCaps at most every few seconds per screen.
QVariantMap displayFor(const QVariantMap& probe, const QString& screenName, bool wayland, bool gamescope);

// displayFor's answer from a recorded capture (dc_context_new_fixture on a fixture directory DisplayCaps' own tests use)
// instead of the live system, for the replay test. Empty map, and *error, when the library or the capture can't answer.
QVariantMap displayFromCapture(const QVariantMap& probe, const QString& captureDir, const QString& screenName, bool wayland,
                               bool gamescope, QString* error = nullptr);

// Refresh matching (2.0 step 6, D66). A display mode as DisplayCaps and KDE's output configuration both describe it.
struct OutputMode
{
  int width = 0, height = 0, refreshMilliHz = 0;
  QString text() const { return QString("%1x%2@%3").arg(width).arg(height).arg(refreshMilliHz / 1000.0, 0, 'f', 3); }
};

// What DisplayCaps advises for a video on the window's endpoint. Switch: REFRESH_MISMATCH fired and
// dc_snapshot_best_mode names the mode. Keep: DisplayCaps knows the modes and the active refresh fits. NoAnswer: no
// library, no endpoint, or nothing to go on; the caller's own matcher decides.
struct RefreshAdvice
{
  enum class Kind { NoAnswer, Keep, Switch };
  Kind kind = Kind::NoAnswer;
  QString endpoint;
  OutputMode mode;
  QString why;
};

// From a snapshot probed with the content in its options (`root`) and dc_snapshot_best_mode's JSON for the window's
// endpoint (`best`, empty when it gave none).
RefreshAdvice refreshAdviceFrom(const QJsonObject& root, const QString& screenName, const QJsonObject& best);

// The index in `modes` of `want` (the same size, the closest refresh within 10 mHz), or -1.
int modeIndexFor(const QList<OutputMode>& modes, const OutputMode& want);

// Probes DisplayCaps with the video's frame rate and the current mode's size, then asks best_mode.
RefreshAdvice refreshAdvice(const QString& screenName, double fps, const OutputMode& current);

// "displaycaps (ABI 1, schema 1.x)", or why it isn't loaded.
QString displayCapsStatus();
}
