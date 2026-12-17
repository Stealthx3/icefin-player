// Icefin: the receiver's capabilities from AudioCaps (2.0, D57: libraries first). AudioCaps v1.0.0 (LGPL-2.1-or-later) is
// loaded at run time (libaudiocaps.so.1); without it, or when it can't read the sink, Icefin's own ELD reader answers.
#pragma once
#include "Eld.h"
#include <QJsonObject>
#include <QString>
#include <optional>

namespace Icefin::Audio
{
// The sink on the hdmiIndex-th HDMI playback device of ALSA card `card` (hdmiIndex < 0: the first with a known sink),
// as an Eld: the bitstream formats and LPCM channels from its audio descriptors, and the kernel's union of their
// rates and channels (Eld::maxRate, maxChannels). nullopt when AudioCaps isn't loaded or doesn't know the sink.
std::optional<Eld> readEldAudioCaps(int card, int hdmiIndex = -1);

// The ELD a decision uses: AudioCaps first, Icefin's own reader (readEld) when AudioCaps has no answer (a receiver in
// standby: AudioCaps has no "present but not valid" sink, Icefin's reader keeps that state). ICEFIN_ELD_SOURCE=icefin
// skips AudioCaps (for comparing the two).
std::optional<Eld> readSinkEld(int card, int hdmiIndex = -1);

// One endpoint's JSON as an Eld (exposed for the unit test). nullopt when it has no known sink.
std::optional<Eld> eldFromEndpoint(const QJsonObject& endpoint);

// "audiocaps 1.0.0 (ABI 1, schema 1.7.0)", or why it isn't loaded.
QString audioCapsStatus();
}
