// Icefin: the receiver's capabilities from AudioCaps (2.0, D57: libraries first). AudioCaps (v1.1.3, LGPL-2.1-or-later) is
// loaded at run time (libaudiocaps.so.1); without it, or when it can't read the output, Icefin's own ELD reader answers.
#pragma once
#include "Eld.h"
#include <QJsonObject>
#include <QMap>
#include <functional>
#include <memory>
#include <QString>
#include <optional>

class QSocketNotifier;

namespace Icefin::Audio
{
// What AudioCaps said about one HDMI output: answered is false when it isn't loaded or its probe failed; eld is the
// sink when it knows one; others are the sinks it knows on the card's other HDMI outputs; ms is the probe's time.
// presence (schema 1.8 or later, the output's sink_presence): AudioCaps knows whether a sink is attached, so eld is
// also its answer for a receiver in standby (present, not valid) or an unplugged cable (not present), and last is the
// sink it read before the standby (last_sink, with its read time).
struct AudioCapsSink
{
  bool answered = false;
  std::optional<Eld> eld;
  qint64 ms = 0;
  QList<Eld> others;
  bool presence = false;
  std::optional<Eld> last;
};

// One endpoint as AudioCaps sees it: eld as in eldFromEndpoint, or, with its sink_presence (when `usePresence`), the
// standby or unplugged state; last is last_sink. presence is false when the endpoint has no usable sink_presence.
struct EndpointSink
{
  std::optional<Eld> eld;
  bool presence = false;
  std::optional<Eld> last;
};
EndpointSink sinkFromEndpoint(const QJsonObject& endpoint, bool usePresence);

// The sink on the hdmiIndex-th HDMI playback device of ALSA card `card` (hdmiIndex < 0: the first with a known sink),
// as an Eld: the bitstream formats and LPCM channels from its audio descriptors, and the kernel's union of their
// rates and channels (Eld::maxRate, maxChannels). HDMI devices are counted in PCM order, as ALSA's hdmi:DEV=n is.
AudioCapsSink readEldAudioCaps(int card, int hdmiIndex = -1);

// The two readers for one output into the ELD a decision uses. AudioCaps' answer wins: its sink, or with its
// sink_presence (1.1) the standby or unplugged state. Without one, Icefin's reader answers as in 1.0 (a library older
// than 1.1 has no "present but not valid" sink; or an ELD AudioCaps didn't read), except when its valid ELD is the sink AudioCaps reports on another HDMI
// output of the card (same monitor name and formats: Icefin's reader counts ELD files in pin order, AudioCaps binds
// ELDs to PCMs): then it counts as not valid, so the two readers never mix outputs. `note` gets a line when the
// readers disagree.
std::optional<Eld> combineEld(const AudioCapsSink& ac, const std::optional<Eld>& own, QString* note = nullptr);

// The ELD a decision uses (combineEld of both readers; Icefin's reader is asked only when AudioCaps has no answer for
// the output). `last` gets AudioCaps' last_sink for a receiver in standby, for EldMonitor. ICEFIN_ELD_SOURCE=icefin
// skips AudioCaps (for comparing).
std::optional<Eld> readSinkEld(int card, int hdmiIndex = -1, std::optional<Eld>* last = nullptr);

// One endpoint's JSON as an Eld (exposed for the unit test). nullopt when it has no known sink.
std::optional<Eld> eldFromEndpoint(const QJsonObject& endpoint);

// 2.0 step 4: AudioCaps' watch on the hdmiIndex-th HDMI output of `card` (hdmiIndex < 0 as readEldAudioCaps), in
// dispatch mode on the creating thread's event loop. onUpdate gets whether a sink is ready (attached with a valid
// ELD), its name, and AudioCaps' diff; the first update is the state at start. After the SinkWatch is destroyed no
// callback runs (its notifier goes first); the watch itself is freed on a worker thread. start returns nullptr without
// a 1.1 library that has the watch functions: callers fall back to reading the ELD on a timer.
class SinkWatch
{
public:
  using Update = std::function<void(bool ready, const QString& name, const QString& diff)>;
  static std::unique_ptr<SinkWatch> start(int card, int hdmiIndex, Update onUpdate);
  // Any scope (the unit test's arm-and-disarm run); updates then always say not ready.
  static std::unique_ptr<SinkWatch> startScope(const QByteArray& scopeJson, Update onUpdate);
  ~SinkWatch();
  SinkWatch(const SinkWatch&) = delete;
  SinkWatch& operator=(const SinkWatch&) = delete;

private:
  SinkWatch() = default;
  static void callback(void* user, const void* snap, const char* diff);
  void* m_watch = nullptr;
  std::unique_ptr<QSocketNotifier> m_notifier;
  Update m_update;
  int m_card = -1;
  int m_index = -1;
  QMap<int, QString> m_names;
};

// Whether to ask ac_can_play with the IEC 61937 carrier (D64), which only AudioCaps 1.1.3 or later answers right
// (1.1.0 to 1.1.2 share schema 1.8 and refuse E-AC-3 or TrueHD that plays). `version` is the library's ac_version
// (AudioCaps 1.2), or nullptr without one: then `pinned`, the build-time ICEFIN_AUDIOCAPS_PINNED ("this build runs
// against the pinned release": the Flatpak and the lab), decides. `why` gets the line IceFin logs once at load.
bool carrierFor(const char* version, bool pinned, QString* why = nullptr);

// "audiocaps (ABI 1, schema 1.8.0)", or why it isn't loaded.
QString audioCapsStatus();

// How ac_can_play is asked (D64): "with the carrier - why" or "codec-only - why"; empty without the library.
QString audioCapsCarrierMode();
}
