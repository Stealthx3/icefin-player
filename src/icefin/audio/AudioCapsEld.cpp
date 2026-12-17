#include "AudioCapsEld.h"
#include <QJsonArray>
#include <QJsonDocument>
#include <QMutex>
#include <QRegularExpression>
#include <QtDebug>
#include <algorithm>
#include <dlfcn.h>

namespace Icefin::Audio
{
namespace
{
// The functions of AudioCaps' C ABI (include/audiocaps.h of v1.0.0) Icefin uses; ABI 1.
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
  void* ctx = nullptr;
  QString status;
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
        && sym(a.snapshotFree, "ac_snapshot_free") && sym(a.snapshotJson, "ac_snapshot_json");
    if (!ok || a.abiVersion() != 1) {
      a.status = ok ? QString("ABI %1, Icefin needs 1").arg(a.abiVersion()) : QString("missing functions");
      dlclose(a.lib); a.lib = nullptr; return a;
    }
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
}

std::optional<Eld> eldFromEndpoint(const QJsonObject& endpoint)
{
  const QJsonObject sink = endpoint.value("sink").toObject();
  const QJsonValue sads = known(sink.value("audio_descriptors"));
  if (!sads.isArray() || sads.toArray().isEmpty()) return std::nullopt;
  Eld e;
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

std::optional<Eld> readEldAudioCaps(int card, int hdmiIndex)
{
  Api& a = api();
  if (!a.ctx || card < 0) return std::nullopt;
  QJsonObject root;
  {
    QMutexLocker lock(&probeLock());
    void* snap = a.probe(a.ctx, R"({"endpoint_classes":["hardware"],"directions":["playback"]})", nullptr);
    if (!snap) { qWarning().noquote() << "Icefin audio: AudioCaps probe failed:" << QString::fromUtf8(a.lastError()); return std::nullopt; }
    char* json = a.snapshotJson(snap);
    root = QJsonDocument::fromJson(QByteArray(json ? json : "")).object();
    a.stringFree(json);
    a.snapshotFree(snap);
  }
  // HDMI playback devices of the card ("alsa:card1/pcm3p"), in PCM order: the n-th is Icefin's hdmiIndex.
  static const QRegularExpression id(R"(^alsa:card(\d+)/pcm(\d+)p$)");
  QList<QPair<int, QJsonObject>> hdmi;
  for (const QJsonValue& v : root.value("endpoints").toArray()) {
    const QJsonObject ep = v.toObject();
    const auto m = id.match(ep.value("id").toString());
    if (!m.hasMatch() || m.captured(1).toInt() != card || known(ep.value("transport")).toString() != "hdmi_dp") continue;
    hdmi.append({m.captured(2).toInt(), ep});
  }
  std::sort(hdmi.begin(), hdmi.end(), [](const auto& x, const auto& y) { return x.first < y.first; });
  if (hdmiIndex >= 0) return hdmiIndex < hdmi.size() ? eldFromEndpoint(hdmi[hdmiIndex].second) : std::nullopt;
  for (const auto& h : hdmi)
    if (auto e = eldFromEndpoint(h.second)) return e;
  return std::nullopt;
}

std::optional<Eld> readSinkEld(int card, int hdmiIndex)
{
  if (qEnvironmentVariable("ICEFIN_ELD_SOURCE") != "icefin")
    if (auto e = readEldAudioCaps(card, hdmiIndex)) {
      qInfo().noquote() << "Icefin audio: sink from AudioCaps:" << e->summary();
      return e;
    }
  auto e = readEld(card, hdmiIndex);
  qInfo().noquote() << "Icefin audio: sink from Icefin's ELD reader (" + audioCapsStatus() + "):" << (e ? e->summary() : QString("none"));
  return e;
}

QString audioCapsStatus() { return api().status; }
}
