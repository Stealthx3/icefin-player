#include "DisplayCapsHdr.h"
#include <QDateTime>
#include <QHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <QMutex>
#include <QVersionNumber>
#include <QtDebug>
#include <algorithm>
#include <cmath>
#include <dlfcn.h>
#include "icefin/suite/SuiteLibrary.h"

namespace Icefin::Display
{
namespace
{
// The functions of DisplayCaps' C ABI (include/displaycaps.h of v1.0.0) Icefin uses; ABI 1.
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
  char* (*canShow)(const void*, const char*, const char*, const char*) = nullptr;
  char* (*bestMode)(const void*, const char*, const char*, const char*) = nullptr;
  void* ctx = nullptr;
  QString status;
};

Api& api()
{
  static Api a = [] {
    Api a;
    QString err;
    a.lib = Suite::open(Suite::Library::DisplayCaps, &err);  // the suite seam (D67): IceCaps' combined library in 2.0
    if (!a.lib) { a.status = QString("not loaded: %1").arg(err); return a; }
    auto sym = [&](auto& f, const char* name) { f = reinterpret_cast<std::remove_reference_t<decltype(f)>>(dlsym(a.lib, name)); return f != nullptr; };
    const bool ok = sym(a.abiVersion, "dc_abi_version") && sym(a.schemaVersion, "dc_schema_version") && sym(a.lastError, "dc_last_error")
        && sym(a.stringFree, "dc_string_free") && sym(a.contextNew, "dc_context_new") && sym(a.probe, "dc_probe")
        && sym(a.snapshotFree, "dc_snapshot_free") && sym(a.snapshotJson, "dc_snapshot_json")
        && sym(a.canShow, "dc_snapshot_can_show") && sym(a.bestMode, "dc_snapshot_best_mode");
    if (!ok || a.abiVersion() != 1) {
      a.status = ok ? QString("ABI %1, Icefin needs 1").arg(a.abiVersion()) : QString("missing functions");
      Suite::close(a.lib); a.lib = nullptr; return a;
    }
    a.ctx = a.contextNew();
    a.status = a.ctx ? QString("displaycaps (ABI 1, schema %1)").arg(QString::fromUtf8(a.schemaVersion()))
                     : QString("no context: %1").arg(QString::fromUtf8(a.lastError()));
    return a;
  }();
  return a;
}

// A Value in DisplayCaps' JSON: {"state": "known", "value": ...}.
QJsonValue known(const QJsonValue& v)
{
  const QJsonObject o = v.toObject();
  return o.value("state").toString() == "known" ? o.value("value") : QJsonValue();
}

QString takeString(char* s)
{
  const QString r = s ? QString::fromUtf8(s) : QString();
  if (s) api().stringFree(s);
  return r;
}

const char* kHdr10 = R"({"hdr":"hdr10"})";

// One probe at a time on the shared context.
QMutex& probeLock()
{
  static QMutex m;
  return m;
}
}

DisplayCapsView viewFromSnapshot(const QJsonObject& root, const QString& screenName)
{
  DisplayCapsView v;
  if (screenName.isEmpty()) return v;
  QJsonObject ep;
  for (const QJsonValue& e : root.value("endpoints").toArray()) {
    for (const QJsonValue& c : e.toObject().value("correlation").toArray()) {
      const QJsonObject id = c.toObject().value("id").toObject();
      const QString kind = id.value("kind").toString();
      if ((kind == "wl_output" || kind == "randr_output") && id.value("name").toString() == screenName) { ep = e.toObject(); break; }
    }
    if (!ep.isEmpty()) break;
  }
  if (ep.isEmpty()) return v;
  v.endpoint = ep.value("id").toString();
  bool sinkRead = false;
  for (const QJsonValue& l : ep.value("layers").toArray()) {
    const QJsonObject lo = l.toObject();
    if (lo.value("layer").toString() == "sink_chain") sinkRead = lo.value("availability").toObject().value("state").toString() == "read";
  }
  v.sinkKnown = sinkRead && known(ep.value("sink").toObject().value("edid")).isObject();
  // The effective set of the colour-managed path (else the first): its modes and VRR range.
  QJsonObject caps;
  for (const QJsonValue& s : ep.value("effective").toArray()) {
    const QJsonObject so = s.toObject();
    if (caps.isEmpty() || so.value("presentation_path").toString() == "wayland_color_managed") caps = so.value("caps").toObject();
  }
  for (const QJsonValue& m : known(caps.value("modes")).toArray()) {
    const double hz = std::round(m.toObject().value("refresh_millihz").toDouble() / 10.0) / 100.0;
    if (hz > 0 && !v.refreshHz.contains(hz)) v.refreshHz.append(hz);
  }
  std::sort(v.refreshHz.begin(), v.refreshHz.end(), std::greater<double>());
  const QJsonObject vrr = known(caps.value("vrr")).toObject();
  v.vrrMinHz = vrr.value("min_millihz").toDouble() / 1000.0;
  v.vrrMaxHz = vrr.value("max_millihz").toDouble() / 1000.0;
  for (const QJsonValue& f : root.value("findings").toArray()) {
    const QJsonObject fo = f.toObject();
    if (fo.value("endpoint").toString() == v.endpoint && fo.value("code").toString().startsWith("HDR_")) { v.hdrFinding = fo.value("code").toString(); break; }
  }
  return v;
}

QVariantMap combineDisplay(const QVariantMap& probe, const DisplayCapsView& view, const QJsonObject& canShow,
                           double peakNits, bool wayland, bool gamescope)
{
  QVariantMap d = probe;
  const QString answer = canShow.value("answer").toString();
  QVariantMap dc{{"endpoint", view.endpoint}, {"sinkKnown", view.sinkKnown}, {"canShowHdr10", answer.isEmpty() ? QString("none") : answer}};
  if (answer == "no") dc["reason"] = canShow.value("reason").toString();
  if (answer == "unknown") dc["missing"] = canShow.value("missing").toVariant();
  if (!view.hdrFinding.isEmpty()) dc["finding"] = view.hdrFinding;
  QVariantList hz;
  for (double r : view.refreshHz) hz << r;
  if (!hz.isEmpty()) d["refreshHz"] = hz;
  if (view.vrrMaxHz > 0) d["vrr"] = QVariantMap{{"minHz", view.vrrMinHz}, {"maxHz", view.vrrMaxHz}};
  // D66: DisplayCaps decides only for a measured sink, on the Wayland colour-managed path, outside Gamescope.
  const bool decides = wayland && !gamescope && !view.endpoint.isEmpty() && view.sinkKnown && (answer == "yes" || answer == "no");
  dc["decides"] = decides;
  if (decides) {
    d["probeHdr"] = probe.value("hdr");
    d["hdr"] = answer;
    d["source"] = "displaycaps";
    if (answer == "no") {
      d["reason"] = canShow.value("reason").toString();
      if (!view.hdrFinding.isEmpty()) d["finding"] = view.hdrFinding;
    } else if (peakNits > 0) {
      d["peakNits"] = peakNits;
    }
  }
  d["displaycaps"] = dc;
  return d;
}

namespace
{
// What DisplayCaps says about `screenName` from one probe of `ctx` (the live system, or a recorded capture).
struct Answer { DisplayCapsView view; QJsonObject canShow; double peak = 0; };
Answer answerFrom(Api& a, void* ctx, const QString& screenName, bool* ok)
{
  Answer r;
  void* snap = a.probe(ctx, R"({"fields":["identity","modes","vrr","hdr","sink","effective","findings"]})", nullptr);
  *ok = snap != nullptr;
  if (!snap) { qWarning().noquote() << "Icefin display: DisplayCaps probe failed:" << QString::fromUtf8(a.lastError()); return r; }
  const QJsonObject root = QJsonDocument::fromJson(takeString(a.snapshotJson(snap)).toUtf8()).object();
  r.view = viewFromSnapshot(root, screenName);
  if (!r.view.endpoint.isEmpty()) {
    const QByteArray id = r.view.endpoint.toUtf8();
    r.canShow = QJsonDocument::fromJson(takeString(a.canShow(snap, id.constData(), "wayland_color_managed", kHdr10)).toUtf8()).object();
    if (r.canShow.value("answer").toString() == "yes") {
      const QJsonObject rec = QJsonDocument::fromJson(takeString(a.bestMode(snap, id.constData(), "wayland_color_managed", kHdr10)).toUtf8()).object();
      r.peak = rec.value("target_peak_nits").toDouble();
    }
  }
  a.snapshotFree(snap);
  return r;
}
}

QVariantMap displayFor(const QVariantMap& probe, const QString& screenName, bool wayland, bool gamescope)
{
  Api& a = api();
  if (!a.ctx || screenName.isEmpty()) return probe;
  struct Cached { qint64 at = 0; DisplayCapsView view; QJsonObject canShow; double peak = 0; };
  static QHash<QString, Cached> cache;
  QMutexLocker locker(&probeLock());
  Cached& c = cache[screenName];
  const qint64 now = QDateTime::currentMSecsSinceEpoch();
  if (now - c.at > 5000) {
    bool ok = false;
    const Answer ans = answerFrom(a, a.ctx, screenName, &ok);
    if (!ok) return probe;
    c = Cached{now, ans.view, ans.canShow, ans.peak};
    const QVariantMap out = combineDisplay(probe, c.view, c.canShow, c.peak, wayland, gamescope);
    const QVariantMap dc = out.value("displaycaps").toMap();
    qInfo().noquote() << QString("Icefin display: DisplayCaps for screen %1: %2").arg(screenName,
        c.view.endpoint.isEmpty() ? QString("no endpoint matched; Icefin's probe answers")
        : QString("%1, sink %2, HDR10 on wayland_color_managed: %3%4 -> %5").arg(c.view.endpoint,
              c.view.sinkKnown ? "measured" : "not measured", dc.value("canShowHdr10").toString(),
              dc.contains("reason") ? " (" + dc.value("reason").toString() + ")" : QString(),
              dc.value("decides").toBool() ? QString("decides: HDR %1").arg(out.value("hdr").toString())
                                           : QString("Icefin's probe answers (HDR %1)").arg(probe.value("hdr").toString())));
    return out;
  }
  return combineDisplay(probe, c.view, c.canShow, c.peak, wayland, gamescope);
}

QVariantMap displayFromCapture(const QVariantMap& probe, const QString& captureDir, const QString& screenName, bool wayland, bool gamescope,
                               QString* error)
{
  Api& a = api();
  auto fail = [&](const QString& why) { if (error) *error = why; return QVariantMap(); };
  if (!a.lib) return fail("DisplayCaps " + a.status);
  using NewFixture = void* (*)(const char*);
  using Free = void (*)(void*);
  auto newFixture = reinterpret_cast<NewFixture>(dlsym(a.lib, "dc_context_new_fixture"));
  auto freeCtx = reinterpret_cast<Free>(dlsym(a.lib, "dc_context_free"));
  if (!newFixture || !freeCtx) return fail("no dc_context_new_fixture in this DisplayCaps");
  void* ctx = newFixture(captureDir.toUtf8().constData());
  if (!ctx) return fail("dc_context_new_fixture: " + QString::fromUtf8(a.lastError()));
  bool ok = false;
  const Answer ans = answerFrom(a, ctx, screenName, &ok);
  freeCtx(ctx);
  if (!ok) return fail("probe failed");
  return combineDisplay(probe, ans.view, ans.canShow, ans.peak, wayland, gamescope);
}

RefreshAdvice refreshAdviceFrom(const QJsonObject& root, const QString& screenName, const QJsonObject& best)
{
  RefreshAdvice r;
  r.endpoint = viewFromSnapshot(root, screenName).endpoint;
  if (r.endpoint.isEmpty()) { r.why = QString("DisplayCaps has no endpoint for screen %1").arg(screenName); return r; }
  bool mismatch = false;
  for (const QJsonValue& f : root.value("findings").toArray()) {
    const QJsonObject o = f.toObject();
    if (o.value("code").toString() == "REFRESH_MISMATCH" && o.value("endpoint").toString() == r.endpoint) mismatch = true;
  }
  const QJsonObject m = best.value("mode").toObject();
  const OutputMode want{m.value("width").toInt(), m.value("height").toInt(), m.value("refresh_millihz").toInt()};
  if (want.width <= 0 || want.height <= 0 || want.refreshMilliHz <= 0) {
    r.why = mismatch ? QString("DisplayCaps: REFRESH_MISMATCH on %1 but no recommended mode").arg(r.endpoint)
                     : QString("DisplayCaps gave no recommendation for %1").arg(r.endpoint);
    return r;
  }
  r.mode = want;
  r.kind = mismatch ? RefreshAdvice::Kind::Switch : RefreshAdvice::Kind::Keep;
  r.why = mismatch ? QString("DisplayCaps: REFRESH_MISMATCH on %1, best mode %2").arg(r.endpoint, want.text())
                   : QString("DisplayCaps: the active refresh on %1 fits the video").arg(r.endpoint);
  return r;
}

int modeIndexFor(const QList<OutputMode>& modes, const OutputMode& want)
{
  // The closest refresh within 10 mHz: KWin and DisplayCaps round a timing's rate apart by a millihertz or two, while
  // 23.976 and 24 Hz are 24 mHz apart.
  int best = -1, gap = 11;
  for (int i = 0; i < modes.size(); ++i) {
    const int d = std::abs(modes[i].refreshMilliHz - want.refreshMilliHz);
    if (modes[i].width == want.width && modes[i].height == want.height && d < gap) { best = i; gap = d; }
  }
  return best;
}

RefreshAdvice refreshAdvice(const QString& screenName, double fps, const OutputMode& current)
{
  Api& a = api();
  RefreshAdvice r;
  if (!a.ctx) { r.why = "DisplayCaps " + a.status; return r; }
  QJsonObject content{{"frame_rate_millihz", qRound(fps * 1000)}};
  if (current.width > 0) { content["width"] = current.width; content["height"] = current.height; }
  const QByteArray contentJson = QJsonDocument(content).toJson(QJsonDocument::Compact);
  const QByteArray options = QJsonDocument(QJsonObject{{"content", content}}).toJson(QJsonDocument::Compact);
  QMutexLocker locker(&probeLock());
  void* snap = a.probe(a.ctx, R"({"fields":["identity","modes","sink","effective","findings"]})", options.constData());
  if (!snap) { r.why = "DisplayCaps probe failed: " + QString::fromUtf8(a.lastError()); return r; }
  const QJsonObject root = QJsonDocument::fromJson(takeString(a.snapshotJson(snap)).toUtf8()).object();
  QJsonObject best;
  const QString ep = viewFromSnapshot(root, screenName).endpoint;
  if (!ep.isEmpty()) {
    const QByteArray id = ep.toUtf8();
    best = QJsonDocument::fromJson(takeString(a.bestMode(snap, id.constData(), nullptr, contentJson.constData())).toUtf8()).object();
  }
  a.snapshotFree(snap);
  return refreshAdviceFrom(root, screenName, best);
}

QString displayCapsStatus() { return api().status; }
}
