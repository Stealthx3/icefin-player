#include "InputCapsPads.h"
#include "GamepadNames.h"
#include "icefin/suite/SuiteLibrary.h"
#include <QDebug>
#include <QHash>
#include <QJsonArray>
#include <QJsonDocument>
#include <dlfcn.h>
#include <type_traits>

namespace Icefin::Input
{
// A Value in InputCaps' JSON: {"state": "known", "value": ...}; anything else is unknown.
static QJsonValue known(const QJsonValue& v)
{
  const QJsonObject o = v.toObject();
  return o.value("state").toString() == "known" ? o.value("value") : QJsonValue();
}

static int knownInt(const QJsonValue& v)
{
  const QJsonValue k = known(v);
  return k.isDouble() ? k.toInt(-1) : -1;
}

QList<CapsPad> padsFromSnapshot(const QJsonObject& root)
{
  QList<CapsPad> pads;
  QHash<QString, QPair<int, int>> ids;  // every device's ids, to resolve a shadow to its physical pad
  QHash<QString, QStringList> findings;
  for (const QJsonValue& f : root.value("findings").toArray()) {
    const QJsonObject o = f.toObject();
    const QString dev = o.value("device").toString();
    if (!dev.isEmpty()) findings[dev] << o.value("code").toString();
  }
  const QJsonArray devices = root.value("devices").toArray();
  for (const QJsonValue& d : devices) {
    const QJsonObject o = d.toObject();
    const QJsonObject idn = o.value("identity").toObject();
    ids.insert(o.value("id").toString(), {knownInt(idn.value("vendor")), knownInt(idn.value("product"))});
  }
  for (const QJsonValue& d : devices) {
    const QJsonObject o = d.toObject();
    const QString cls = known(o.value("class")).toString();
    if (cls != "gamepad" && cls != "joystick") continue;
    CapsPad p;
    p.id = o.value("id").toString();
    const QJsonObject idn = o.value("identity").toObject();
    p.vendor = knownInt(idn.value("vendor"));
    p.product = knownInt(idn.value("product"));
    p.sdlGuid = idn.value("sdl_guid").toString();
    p.isVirtual = o.value("origin").isObject();  // "physical", or {"virtual": {...}}
    const QJsonObject shadow = o.value("shadow_of").toObject();
    p.shadowOf = shadow.value("device").toString();
    if (!p.shadowOf.isEmpty()) {
      p.shadowConfidence = shadow.value("confidence").toString();
      const auto it = ids.constFind(p.shadowOf);
      if (it != ids.constEnd()) { p.shadowVendor = it->first; p.shadowProduct = it->second; }
    }
    p.mapping = known(o.value("mapping")).toObject().value("state").toString();
    p.findings = findings.value(p.id);
    pads << p;
  }
  return pads;
}

const CapsPad* matchPad(const QList<CapsPad>& pads, int vendor, int product, const QString& sdlGuid, const QStringList& taken)
{
  if (!sdlGuid.isEmpty())
    for (const CapsPad& p : pads)
      if (!taken.contains(p.id) && p.sdlGuid.compare(sdlGuid, Qt::CaseInsensitive) == 0) return &p;
  for (const CapsPad& p : pads)
    if (!taken.contains(p.id) && p.vendor == vendor && p.product == product) return &p;
  return nullptr;
}

QString familyFromShadow(const CapsPad& virtualPad)
{
  if (virtualPad.shadowOf.isEmpty() || virtualPad.shadowVendor < 0 || virtualPad.shadowProduct < 0) return QString();
  if (isSteamVirtualGamepad(quint16(virtualPad.shadowVendor), quint16(virtualPad.shadowProduct))) return QString();
  return familyForIds(quint16(virtualPad.shadowVendor), quint16(virtualPad.shadowProduct));
}

QString steamVirtualFamily(const QString& ignoreDevices, const CapsPad* caps, QString* source)
{
  auto answer = [source](const char* who, const QString& family) { if (source) *source = who; return family; };
  if (padsInSteamList(ignoreDevices) > 0) return answer("steam list", familyBehindSteam(ignoreDevices));
  const QString f = caps ? familyFromShadow(*caps) : QString();
  if (!f.isEmpty()) return answer("inputcaps", f);
  return answer("default", familyBehindSteam(ignoreDevices));  // "xbox", the layout Steam's virtual pad has
}

QVariantMap padFields(const CapsPad& pad)
{
  return {{"origin", pad.isVirtual ? "virtual" : "physical"}, {"shadowOf", pad.shadowOf},
          {"mapping", pad.mapping}, {"findings", pad.findings}};
}

struct InputCaps::Api
{
  void* lib = nullptr;
  unsigned (*abiVersion)() = nullptr;
  const char* (*schemaVersion)() = nullptr;
  const char* (*version)() = nullptr;  // inc_version: 1.1 and later, looked up on its own
  const char* (*lastError)() = nullptr;
  void (*stringFree)(char*) = nullptr;
  void* (*contextNew)() = nullptr;
  void* (*probe)(void*, const char*, const char*) = nullptr;
  void (*snapshotFree)(void*) = nullptr;
  char* (*snapshotJson)(const void*) = nullptr;
  void* ctx = nullptr;
  QString status;
};

InputCaps& InputCaps::instance()
{
  static InputCaps s;
  return s;
}

InputCaps::InputCaps() : m(new Api)
{
  Api& a = *m;
  QString err;
  a.lib = Suite::open(Suite::Library::InputCaps, &err);  // the suite seam (D67): IceCaps' combined library in 2.0
  if (!a.lib) { a.status = QString("not loaded: %1").arg(err); return; }
  auto sym = [&](auto& f, const char* name) { f = reinterpret_cast<std::remove_reference_t<decltype(f)>>(dlsym(a.lib, name)); return f != nullptr; };
  const bool ok = sym(a.abiVersion, "inc_abi_version") && sym(a.schemaVersion, "inc_schema_version") && sym(a.lastError, "inc_last_error")
      && sym(a.stringFree, "inc_string_free") && sym(a.contextNew, "inc_context_new") && sym(a.probe, "inc_probe")
      && sym(a.snapshotFree, "inc_snapshot_free") && sym(a.snapshotJson, "inc_snapshot_json");
  sym(a.version, "inc_version");
  if (!ok || a.abiVersion() != 1) {
    a.status = ok ? QString("ABI %1, Icefin needs 1").arg(a.abiVersion()) : QString("missing functions");
    Suite::close(a.lib); a.lib = nullptr; return;
  }
  a.ctx = a.contextNew();
  const QString ver = a.version ? QString::fromUtf8(a.version()) : QString("1.0");
  a.status = a.ctx ? QString("inputcaps %1 (ABI 1, schema %2)").arg(ver, QString::fromUtf8(a.schemaVersion()))
                   : QString("no context: %1").arg(QString::fromUtf8(a.lastError()));
}

bool InputCaps::available() const { return m->ctx != nullptr; }
QString InputCaps::status() const { return m->status; }

QList<CapsPad> InputCaps::probePads()
{
  if (!m->ctx) return {};
  // Only what the controller layer uses: pads and joysticks, their identity, mapping, shadow links and findings.
  static const char* scope = R"({"device_classes":["gamepad","joystick"],"fields":["identity","mapping","shadows","findings"]})";
  void* snap = m->probe(m->ctx, scope, nullptr);
  if (!snap) {
    qWarning().noquote() << "Icefin input: InputCaps probe failed:" << QString::fromUtf8(m->lastError());
    return {};
  }
  char* json = m->snapshotJson(snap);
  const QJsonObject root = json ? QJsonDocument::fromJson(QByteArray(json)).object() : QJsonObject();
  if (json) m->stringFree(json);
  m->snapshotFree(snap);
  return padsFromSnapshot(root);
}
}
