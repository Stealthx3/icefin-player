// Icefin: the receiver's capabilities from AudioCaps (2.0, D57: libraries first). AudioCaps (v1.1.2, LGPL-2.1-or-later) is
// loaded at run time (libaudiocaps.so.1); without it, or when it can't read the output, Icefin's own ELD reader answers.
#pragma once
#include "Eld.h"
#include <QJsonObject>
#include <QString>
#include <optional>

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

// "audiocaps (ABI 1, schema 1.8.0)", or why it isn't loaded.
QString audioCapsStatus();
}
