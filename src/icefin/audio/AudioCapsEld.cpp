#include "AudioCapsEld.h"
#include <QJsonArray>
#include <QJsonDocument>
#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QMutex>
#include <QRegularExpression>
#include <QVersionNumber>
#include <QtDebug>
#include <algorithm>
#include <dlfcn.h>

namespace Icefin::Audio
{
namespace
{
// The functions of AudioCaps' C ABI (include/audiocaps.h of v1.1.3) Icefin uses; ABI 1.
struct Api
{
  void* lib = nullptr;
  uint32_t (*abiVersion)() = nullptr;
  const char* (*schemaVersion)() = nullptr;
  const char* (*lastError)() = nullptr;
  void (*stringFree)(char*) = nullptr;
  void* (*contextNew)() = nullptr;
  void* (*probe)(void*, const char*, const char*) = nullptr;
  void (*snapshotFree)(void*) = nullptr;
  char* (*snapshotJson)(const void*) = nullptr;
  int (*canPlay)(const void*, const char*, const char*, const char*, char**) = nullptr;
  void* ctx = nullptr;
  QString status;
  bool presence = false;  // schema 1.8 or later: endpoints carry sink_presence and ac_can_play takes the carrier (1.1)
};

Api& api()
{
  static Api a = [] {
    Api a;
    a.lib = dlopen("libaudiocaps.so.1", RTLD_NOW | RTLD_LOCAL);
    if (!a.lib) { a.status = QString("not loaded: %1").arg(QString::fromUtf8(dlerror())); return a; }
    auto sym = [&](auto& f, const char* name) { f = reinterpret_cast<std::remove_reference_t<decltype(f)>>(dlsym(a.lib, name)); return f != nullptr; };
    const bool ok = sym(a.abiVersion, "ac_abi_version") && sym(a.schemaVersion, "ac_schema_version") && sym(a.lastError, "ac_last_error")
        && sym(a.stringFree, "ac_string_free") && sym(a.contextNew, "ac_context_new") && sym(a.probe, "ac_probe")
        && sym(a.snapshotFree, "ac_snapshot_free") && sym(a.snapshotJson, "ac_snapshot_json")
        && sym(a.canPlay, "ac_can_play");
    if (!ok || a.abiVersion() != 1) {
      a.status = ok ? QString("ABI %1, Icefin needs 1").arg(a.abiVersion()) : QString("missing functions");
      dlclose(a.lib); a.lib = nullptr; return a;
    }
    a.presence = QVersionNumber::fromString(QString::fromUtf8(a.schemaVersion())) >= QVersionNumber(1, 8);
    a.ctx = a.contextNew();
    a.status = a.ctx ? QString("audiocaps (ABI 1, schema %1)").arg(QString::fromUtf8(a.schemaVersion()))
                     : QString("no context: %1").arg(QString::fromUtf8(a.lastError()));
    return a;
  }();
  return a;
}

QMutex& probeLock() { static QMutex m; return m; }

// A Value in AudioCaps' JSON: {"state": "known", "value": ...}.
QJsonValue known(const QJsonValue& v)
{
  const QJsonObject o = v.toObject();
  return o.value("state").toString() == "known" ? o.value("value") : QJsonValue();
}

std::optional<Codec> codecOf(const QString& name)
{
  if (name == "ac3") return Codec::AC3;
  if (name == "dts") return Codec::DTS;
  if (name == "eac3") return Codec::EAC3;
  if (name == "dts_hd") return Codec::DTSHD;
  if (name == "true_hd") return Codec::TrueHD;
  return std::nullopt;
}

QString acCodec(Codec c)
{
  switch (c) {
    case Codec::AC3: return "ac3";
    case Codec::DTS: return "dts";
    case Codec::EAC3: return "eac3";
    case Codec::DTSHD: return "dts_hd";
    case Codec::TrueHD: return "true_hd";
  }
  return {};
}

// 2.0 step 3: AudioCaps' ac_can_play for one output, over the snapshot its sink was read from (held until the last
// Eld with it goes). The alsa_direct path: Icefin sets the sound server's IEC958 formats itself after deciding.
// Asked with the IEC 61937 carrier (D64, done with the 1.1.3 pin): AudioCaps checks it against the kernel's HDMI
// union for the path. Older releases refused E-AC-3 or TrueHD that 12 public sinks play (1.1.0 and 1.1.1 checked
// the sink's LPCM block; 1.1.2 kept the first sink's range for the whole process), so they were asked codec-only. Icefin's own carrier check from the ELD stays after a yes
// (Passthrough.cpp); the parity run judges both together.
class AcCheck final : public SinkCheck
{
public:
  static constexpr bool kAskCarrier = true;
  AcCheck(void* snap, QString endpoint) : m_snap(snap), m_endpoint(std::move(endpoint)) {}
  ~AcCheck() override { api().snapshotFree(m_snap); }
  Answer canPlay(Codec c, int carrierChannels, int carrierRate, QString* why) const override
  {
    const QByteArray format = (kAskCarrier ? QString(R"({"codec":"%1","carrier":{"channels":%2,"rate_hz":%3}})")
                                                 .arg(acCodec(c)).arg(carrierChannels).arg(carrierRate)
                                           : QString(R"({"codec":"%1"})").arg(acCodec(c))).toUtf8();
    char* reason = nullptr;
    Api& a = api();
    const int r = a.canPlay(m_snap, m_endpoint.toUtf8().constData(), "alsa_direct", format.constData(), &reason);
    const QString text = reason ? QString::fromUtf8(reason) : QString();
    if (reason) a.stringFree(reason);
    qInfo().noquote() << QString("Icefin audio: AudioCaps can_play %1%2 on %3: %4%5")
                             .arg(codecName(c))
                             .arg(kAskCarrier ? QString(" (carrier %1 ch, %2 kHz)").arg(carrierChannels).arg(carrierRate / 1000) : QString())
                             .arg(m_endpoint)
                             .arg(r == 1 ? "yes" : r == 0 ? "no" : r == -1 ? "unknown" : "error")
                             .arg(text.isEmpty() ? QString() : " (" + text + ")");
    if (r == 1) return Yes;
    if (r == 0) { if (why) *why = text.isEmpty() ? QString("%1 not carried").arg(codecName(c)) : text; return No; }
    return Unknown;  // AC_UNKNOWN or AC_ERROR: Icefin's own checks
  }

private:
  void* m_snap;
  QString m_endpoint;
};
}

// A SinkRecord (an endpoint's sink, or sink_presence's last_sink) as an Eld; nullopt without audio descriptors.
static std::optional<Eld> eldFromSink(const QJsonObject& sink)
{
  const QJsonValue sads = known(sink.value("audio_descriptors"));
  if (!sads.isArray() || sads.toArray().isEmpty()) return std::nullopt;
  Eld e;
  e.readAtMs = sink.value("audio_descriptors").toObject().value("provenance").toObject().value("read_at_ms").toInteger();
  e.present = e.valid = true;  // AudioCaps reports a sink only from a valid ELD (or the EDID) of a present monitor
  e.monitorName = known(sink.value("identity").toObject().value("model_name")).toString();
  for (const QJsonValue& v : sads.toArray()) {
    const QJsonObject d = v.toObject();
    const int ch = d.value("max_channels").toInt();
    // The kernel's PCM takes every rate any descriptor lists (and the basic three), and the largest channel count
    // (snd_hdmi_eld_update_pcm_info), as Icefin's own reader does; AudioCaps' sink rates and channels are LPCM's only.
    for (const QJsonValue& r : d.value("rates_hz").toArray()) e.maxRate = qMax(e.maxRate, qMax(48000, r.toInt()));
    e.maxChannels = qMax(e.maxChannels, qMax(2, ch));
    const QString c = d.value("codec").toString();
    if (c == "lpcm") { e.lpcmChannels = qMax(e.lpcmChannels, ch); continue; }
    if (const auto codec = codecOf(c)) e.codecs[*codec] = qMax(e.codecs.value(*codec), ch);
  }
  return e;
}

std::optional<Eld> eldFromEndpoint(const QJsonObject& endpoint) { return eldFromSink(endpoint.value("sink").toObject()); }

EndpointSink sinkFromEndpoint(const QJsonObject& endpoint, bool usePresence)
{
  EndpointSink r;
  r.eld = eldFromEndpoint(endpoint);
  const QJsonObject sp = endpoint.value("sink_presence").toObject();
  const QJsonValue present = known(sp.value("present"));
  if (!usePresence || !present.isBool()) return r;  // no sink_presence (AudioCaps 1.0), or the jack isn't known
  r.presence = true;
  if (r.eld) return r;
  const QJsonValue valid = known(sp.value("eld_valid"));
  Eld e;
  e.present = present.toBool();
  e.valid = e.present && valid.isBool() && valid.toBool();  // valid without descriptors: a sink that lists none
  r.eld = e;
  if (e.present && !e.valid) r.last = eldFromSink(sp.value("last_sink").toObject());
  return r;
}

AudioCapsSink readEldAudioCaps(int card, int hdmiIndex)
{
  AudioCapsSink r;
  Api& a = api();
  if (!a.ctx || card < 0) return r;
  // Only this card's playback devices (a few ms against the whole system's, and no other card in the count).
  QStringList ids;
  QMap<int, QString> names;  // pcm -> its name, for a device whose transport AudioCaps doesn't know
  static const QRegularExpression pcmDir(R"(^pcm(\d+)p$)");
  for (const QString& d : QDir(QString("/proc/asound/card%1").arg(card)).entryList(QDir::Dirs)) {
    const auto m = pcmDir.match(d);
    if (!m.hasMatch()) continue;
    ids << QString("\"alsa:card%1/%2\"").arg(card).arg(d);
    QFile info(QString("/proc/asound/card%1/%2/info").arg(card).arg(d));
    if (info.open(QIODevice::ReadOnly)) names[m.captured(1).toInt()] = QString::fromUtf8(info.readAll());
  }
  if (ids.isEmpty()) return r;
  QJsonObject root;
  void* held = nullptr;  // the snapshot: kept for ac_can_play when the output has a valid sink, else freed below
  {
    QMutexLocker lock(&probeLock());
    QElapsedTimer t;
    t.start();
    void* snap = a.probe(a.ctx, QString(R"({"endpoints":[%1]})").arg(ids.join(',')).toUtf8().constData(), nullptr);
    if (!snap) { qWarning().noquote() << "Icefin audio: AudioCaps probe failed:" << QString::fromUtf8(a.lastError()); return r; }
    char* json = a.snapshotJson(snap);
    root = QJsonDocument::fromJson(QByteArray(json ? json : "")).object();
    a.stringFree(json);
    held = snap;
    r.ms = t.elapsed();
  }
  r.answered = true;
  // HDMI playback devices of the card ("alsa:card1/pcm3p"), in PCM order: the n-th is Icefin's hdmiIndex. A device
  // whose transport AudioCaps doesn't know counts when ALSA names it HDMI, so it doesn't shift the count.
  static const QRegularExpression id(R"(^alsa:card(\d+)/pcm(\d+)p$)");
  QList<QPair<int, QJsonObject>> hdmi;
  for (const QJsonValue& v : root.value("endpoints").toArray()) {
    const QJsonObject ep = v.toObject();
    const auto m = id.match(ep.value("id").toString());
    if (!m.hasMatch() || m.captured(1).toInt() != card) continue;
    const QString transport = known(ep.value("transport")).toString();
    const int pcm = m.captured(2).toInt();
    if (transport == "hdmi_dp" || (transport.isEmpty() && names.value(pcm).contains("HDMI"))) hdmi.append({pcm, ep});
  }
  std::sort(hdmi.begin(), hdmi.end(), [](const auto& x, const auto& y) { return x.first < y.first; });
  QList<EndpointSink> sinks;
  for (const auto& h : hdmi) sinks.append(sinkFromEndpoint(h.second, a.presence));
  // hdmiIndex < 0: the first output with a valid sink; else, with sink_presence, the first with a sink attached, then
  // the first output (as Icefin's reader takes the first valid ELD, then the first ELD file).
  int chosen = hdmiIndex >= 0 ? (hdmiIndex < sinks.size() ? hdmiIndex : -1) : -1;
  if (hdmiIndex < 0) {
    for (int i = 0; i < sinks.size() && chosen < 0; ++i) if (sinks[i].eld && sinks[i].eld->valid) chosen = i;
    for (int i = 0; i < sinks.size() && chosen < 0; ++i) if (sinks[i].presence && sinks[i].eld->present) chosen = i;
    if (chosen < 0 && !sinks.isEmpty() && sinks[0].presence) chosen = 0;
  }
  if (chosen >= 0) {
    r.eld = sinks[chosen].eld;
    r.presence = sinks[chosen].presence;
    r.last = sinks[chosen].last;
    // Only with 1.1 (schema 1.8): the same release as sink_presence, so a remembered sink and AudioCaps' answers agree.
    if (a.presence && r.eld && r.eld->valid) {
      r.eld->check = std::make_shared<AcCheck>(held, hdmi[chosen].second.value("id").toString());
      held = nullptr;
    }
  }
  if (held) a.snapshotFree(held);
  for (int i = 0; i < sinks.size(); ++i)
    if (i != chosen && sinks[i].eld && sinks[i].eld->valid) r.others.append(*sinks[i].eld);
  return r;
}

std::optional<Eld> combineEld(const AudioCapsSink& ac, const std::optional<Eld>& own, QString* note)
{
  if (ac.eld) {
    if (note && own && own->valid && ac.eld->valid && own->monitorName != ac.eld->monitorName)
      *note = QString("the readers name different receivers for this output: AudioCaps \"%1\", Icefin's reader \"%2\"")
                  .arg(ac.eld->monitorName, own->monitorName);
    return ac.eld;
  }
  if (ac.answered && own && own->valid) {
    const bool elsewhere = std::any_of(ac.others.cbegin(), ac.others.cend(), [&](const Eld& o) {
      return o.monitorName == own->monitorName && o.codecs.keys() == own->codecs.keys();
    });
    if (elsewhere) {
      if (note) *note = QString("AudioCaps sees no receiver on this output; Icefin's reader's \"%1\" is another output's: not valid")
                            .arg(own->monitorName);
      Eld e = *own;
      e.valid = false;
      e.codecs.clear();
      e.lpcmChannels = e.maxRate = e.maxChannels = 0;
      return e;
    }
    if (note) *note = QString("AudioCaps sees no receiver on this output; Icefin's reader's \"%1\" is used").arg(own->monitorName);
  }
  return own;
}

std::optional<Eld> readSinkEld(int card, int hdmiIndex, std::optional<Eld>* last)
{
  AudioCapsSink ac;
  if (qEnvironmentVariable("ICEFIN_ELD_SOURCE") != "icefin") ac = readEldAudioCaps(card, hdmiIndex);
  // Icefin's reader only where AudioCaps has no answer for this output (not loaded, older than 1.1 and no valid sink,
  // or the output unknown to it).
  const auto own = ac.eld ? std::nullopt : readEld(card, hdmiIndex);
  QString note;
  const auto e = combineEld(ac, own, &note);
  if (!note.isEmpty()) qWarning().noquote() << "Icefin audio:" << note;
  if (ac.eld) {
    QString lastNote;
    if (ac.last)
      lastNote = QString("; its last sink, read %1: %2")
                     .arg(ac.last->readAtMs > 0 ? QDateTime::fromMSecsSinceEpoch(ac.last->readAtMs).toString(Qt::ISODateWithMs) : QString("at an unknown time"),
                          ac.last->summary());
    qInfo().noquote() << QString("Icefin audio: sink from AudioCaps (%1 ms):").arg(ac.ms) << e->summary() + lastNote;
  } else {
    qInfo().noquote() << "Icefin audio: sink from Icefin's ELD reader (" + audioCapsStatus() + (ac.answered ? QString(", %1 ms").arg(ac.ms) : QString()) + "):"
                      << (e ? e->summary() : QString("none"));
  }
  if (last) *last = ac.eld ? ac.last : std::nullopt;
  return e;
}

QString audioCapsStatus() { return api().status; }
}
