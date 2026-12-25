#include "AudioCapsEld.h"
#include <QJsonArray>
#include <QJsonDocument>
#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QMutex>
#include <QRegularExpression>
#include <QSocketNotifier>
#include <QThreadPool>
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
  // The watch (2.0 step 4), optional: without it the wake watch reads the ELD on a timer.
  void* (*watchNew)(void*, const char*, const char*, uint32_t, void (*)(void*, const void*, const char*), void*) = nullptr;
  int (*watchFd)(const void*) = nullptr;
  int (*watchDispatch)(void*) = nullptr;
  void (*watchFree)(void*) = nullptr;
  bool watch = false;
  // ac_can_play with the carrier (D64) only from a library known to be 1.1.3 or later: 1.1.0 to 1.1.2 share schema
  // 1.8 and refuse E-AC-3 or TrueHD that plays. See carrierMode().
  const char* (*version)() = nullptr;
  bool carrier = false;
  QString carrierWhy;
  void* ctx = nullptr;
  QString status;
  bool presence = false;  // schema 1.8 or later: endpoints carry sink_presence and ac_can_play takes the carrier (1.1)
};

// Whether to ask ac_can_play with the carrier. AudioCaps 1.1.3 has no version call (ac_version is expected in 1.2), so:
// the library's own ac_version when it has one; else the version the lab harness declares for the pinned release it
// put on the path (ICEFIN_AUDIOCAPS_VERSION); else a library loaded from IceFin's own bundle (the Flatpak's /app,
// which ships the pinned 1.1.3). Anything else, such as an older system library on a native build: codec-only.
static void carrierMode(Api& a)
{
  static const QVersionNumber need(1, 1, 3);
  QString known;
  if (a.version) known = QString("AudioCaps %1").arg(QString::fromUtf8(a.version()));
  else if (qEnvironmentVariableIsSet("ICEFIN_AUDIOCAPS_VERSION")) known = QString("AudioCaps %1 (declared)").arg(qEnvironmentVariable("ICEFIN_AUDIOCAPS_VERSION"));
  if (!known.isEmpty()) {
    const QVersionNumber v = QVersionNumber::fromString(a.version ? QString::fromUtf8(a.version()) : qEnvironmentVariable("ICEFIN_AUDIOCAPS_VERSION"));
    a.carrier = v >= need;
    a.carrierWhy = a.carrier ? known : known + ", the carrier needs 1.1.3";
    return;
  }
  Dl_info info{};
  const QString path = dladdr(reinterpret_cast<void*>(a.schemaVersion), &info) && info.dli_fname
      ? QFileInfo(QString::fromUtf8(info.dli_fname)).canonicalFilePath() : QString();
  a.carrier = path.startsWith("/app/");
  a.carrierWhy = a.carrier ? QString("IceFin's bundled AudioCaps (%1)").arg(path)
                           : QString("library version unknown (%1), the carrier needs 1.1.3").arg(path.isEmpty() ? QString("?") : path);
}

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
    sym(a.version, "ac_version");  // optional (1.2)
    a.watch = a.presence && sym(a.watchNew, "ac_watch_new") && sym(a.watchFd, "ac_watch_fd")
        && sym(a.watchDispatch, "ac_watch_dispatch") && sym(a.watchFree, "ac_watch_free");
    a.ctx = a.contextNew();
    carrierMode(a);
    qInfo().noquote() << "Icefin audio: AudioCaps can_play" << (a.carrier ? "with the carrier" : "codec-only") << "-" << a.carrierWhy;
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
// Asked with the IEC 61937 carrier (D64) when carrierMode() trusts the library: AudioCaps 1.1.3 checks it against the
// kernel's HDMI union for the path. Older releases refused E-AC-3 or TrueHD that 12 public sinks play (1.1.0 and 1.1.1
// checked the sink's LPCM block; 1.1.2 kept the first sink's range for the whole process), so they are asked
// codec-only. Icefin's own carrier check from the ELD stays after a yes (Passthrough.cpp).
class AcCheck final : public SinkCheck
{
public:
  AcCheck(void* snap, QString endpoint) : m_snap(snap), m_endpoint(std::move(endpoint)) {}
  ~AcCheck() override { api().snapshotFree(m_snap); }
  Answer canPlay(Codec c, int carrierChannels, int carrierRate, QString* why) const override
  {
    const bool carrier = api().carrier;
    const QByteArray format = (carrier ? QString(R"({"codec":"%1","carrier":{"channels":%2,"rate_hz":%3}})")
                                                 .arg(acCodec(c)).arg(carrierChannels).arg(carrierRate)
                                           : QString(R"({"codec":"%1"})").arg(acCodec(c))).toUtf8();
    char* reason = nullptr;
    Api& a = api();
    const int r = a.canPlay(m_snap, m_endpoint.toUtf8().constData(), "alsa_direct", format.constData(), &reason);
    const QString text = reason ? QString::fromUtf8(reason) : QString();
    if (reason) a.stringFree(reason);
    qInfo().noquote() << QString("Icefin audio: AudioCaps can_play %1%2 on %3: %4%5")
                             .arg(codecName(c))
                             .arg(carrier ? QString(" (carrier %1 ch, %2 kHz)").arg(carrierChannels).arg(carrierRate / 1000) : QString())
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

// The card's playback devices as a scope (a few ms against the whole system's, and no other card in the count), and
// each PCM's ALSA name, for a device whose transport AudioCaps doesn't know.
struct CardScope
{
  QStringList ids;
  QMap<int, QString> names;
  QByteArray json() const { return QString(R"({"endpoints":[%1]})").arg(ids.join(',')).toUtf8(); }
};
static CardScope cardScope(int card)
{
  CardScope c;
  static const QRegularExpression pcmDir(R"(^pcm(\d+)p$)");
  for (const QString& d : QDir(QString("/proc/asound/card%1").arg(card)).entryList(QDir::Dirs)) {
    const auto m = pcmDir.match(d);
    if (!m.hasMatch()) continue;
    c.ids << QString("\"alsa:card%1/%2\"").arg(card).arg(d);
    QFile info(QString("/proc/asound/card%1/%2/info").arg(card).arg(d));
    if (info.open(QIODevice::ReadOnly)) c.names[m.captured(1).toInt()] = QString::fromUtf8(info.readAll());
  }
  return c;
}

// HDMI playback devices of the card ("alsa:card1/pcm3p"), in PCM order: the n-th is Icefin's hdmiIndex. A device
// whose transport AudioCaps doesn't know counts when ALSA names it HDMI, so it doesn't shift the count.
static QList<QPair<int, QJsonObject>> hdmiEndpoints(const QJsonObject& root, int card, const QMap<int, QString>& names)
{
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
  return hdmi;
}

// hdmiIndex < 0: the first output with a valid sink; else, with sink_presence, the first with a sink attached, then
// the first output (as Icefin's reader takes the first valid ELD, then the first ELD file). -1: none.
static int chooseOutput(const QList<EndpointSink>& sinks, int hdmiIndex)
{
  if (hdmiIndex >= 0) return hdmiIndex < sinks.size() ? hdmiIndex : -1;
  for (int i = 0; i < sinks.size(); ++i) if (sinks[i].eld && sinks[i].eld->valid) return i;
  for (int i = 0; i < sinks.size(); ++i) if (sinks[i].presence && sinks[i].eld->present) return i;
  return !sinks.isEmpty() && sinks[0].presence ? 0 : -1;
}

AudioCapsSink readEldAudioCaps(int card, int hdmiIndex)
{
  AudioCapsSink r;
  Api& a = api();
  if (!a.ctx || card < 0) return r;
  const CardScope scope = cardScope(card);
  if (scope.ids.isEmpty()) return r;
  QJsonObject root;
  void* held = nullptr;  // the snapshot: kept for ac_can_play when the output has a valid sink, else freed below
  {
    QMutexLocker lock(&probeLock());
    QElapsedTimer t;
    t.start();
    void* snap = a.probe(a.ctx, scope.json().constData(), nullptr);
    if (!snap) { qWarning().noquote() << "Icefin audio: AudioCaps probe failed:" << QString::fromUtf8(a.lastError()); return r; }
    char* json = a.snapshotJson(snap);
    root = QJsonDocument::fromJson(QByteArray(json ? json : "")).object();
    a.stringFree(json);
    held = snap;
    r.ms = t.elapsed();
  }
  r.answered = true;
  const auto hdmi = hdmiEndpoints(root, card, scope.names);
  QList<EndpointSink> sinks;
  for (const auto& h : hdmi) sinks.append(sinkFromEndpoint(h.second, a.presence));
  const int chosen = chooseOutput(sinks, hdmiIndex);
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

// 2.0 step 4. Dispatch mode: AudioCaps writes to a pipe and its callback runs only inside ac_watch_dispatch, which
// only the notifier calls, on this object's thread. So once the notifier is gone no callback can run, and the watch
// is freed on a worker thread (ac_watch_free waits for an in-flight re-probe, up to the probe deadline).
std::unique_ptr<SinkWatch> SinkWatch::start(int card, int hdmiIndex, Update onUpdate)
{
  if (card < 0) return nullptr;
  const CardScope scope = cardScope(card);
  if (scope.ids.isEmpty()) return nullptr;
  auto w = startScope(scope.json(), std::move(onUpdate));
  if (w) { w->m_card = card; w->m_index = hdmiIndex; w->m_names = scope.names; }
  return w;
}

std::unique_ptr<SinkWatch> SinkWatch::startScope(const QByteArray& scopeJson, Update onUpdate)
{
  Api& a = api();
  if (!a.ctx || !a.watch) return nullptr;
  std::unique_ptr<SinkWatch> w(new SinkWatch);
  w->m_update = std::move(onUpdate);
  w->m_watch = a.watchNew(a.ctx, scopeJson.constData(), R"({"deadline_ms":150})", 0 /* AC_WATCH_DISPATCH */,
                          &SinkWatch::callback, w.get());
  if (!w->m_watch) { qWarning().noquote() << "Icefin audio: AudioCaps watch failed:" << QString::fromUtf8(a.lastError()); return nullptr; }
  const int fd = a.watchFd(w->m_watch);
  if (fd < 0) { void* h = w->m_watch; w->m_watch = nullptr; QThreadPool::globalInstance()->start([h] { api().watchFree(h); }); return nullptr; }
  w->m_notifier = std::make_unique<QSocketNotifier>(fd, QSocketNotifier::Read);
  SinkWatch* self = w.get();
  QObject::connect(w->m_notifier.get(), &QSocketNotifier::activated, w->m_notifier.get(), [self] {
    if (self->m_watch) api().watchDispatch(self->m_watch);
  });
  return w;
}

SinkWatch::~SinkWatch()
{
  if (m_notifier) m_notifier->setEnabled(false);
  m_notifier.reset();  // no more dispatch, so no more callbacks
  if (void* h = m_watch) {
    m_watch = nullptr;
    QThreadPool::globalInstance()->start([h] { api().watchFree(h); });
  }
}

void SinkWatch::callback(void* user, const void* snap, const char* diff)
{
  auto* self = static_cast<SinkWatch*>(user);
  if (!self->m_watch || !self->m_update) return;
  bool ready = false;
  QString name;
  if (self->m_card >= 0) {
    Api& a = api();
    char* json = a.snapshotJson(snap);
    const QJsonObject root = QJsonDocument::fromJson(QByteArray(json ? json : "")).object();
    a.stringFree(json);
    QList<EndpointSink> sinks;
    for (const auto& h : hdmiEndpoints(root, self->m_card, self->m_names)) sinks.append(sinkFromEndpoint(h.second, true));
    const int i = chooseOutput(sinks, self->m_index);
    if (i >= 0 && sinks[i].eld) { ready = sinks[i].eld->valid; name = sinks[i].eld->monitorName; }
  }
  self->m_update(ready, name, QString::fromUtf8(diff ? diff : ""));
}

QString audioCapsStatus() { return api().status; }
}
