// Icefin controller layer: what InputCaps says about the pads (2.0 field test, D68). InputCaps (libinputcaps.so.1,
// loaded at run time through the suite seam, optional) reports each input device's origin (physical, or a remapper's
// virtual pad and the physical pad it mirrors), its mapping state and the findings that concern it. SDL3 stays the
// input path; InputCaps only answers what SDL can't see from inside the sandbox. With no library, every answer here is
// empty and the controller layer behaves as in 1.0.
#pragma once
#include <QJsonObject>
#include <QList>
#include <QString>
#include <QStringList>
#include <QVariantMap>

namespace Icefin::Input
{
// One gamepad or joystick from an InputCaps snapshot. Ids are -1 when InputCaps doesn't know them.
struct CapsPad
{
  QString id;               // InputCaps' stable device id
  int vendor = -1, product = -1;
  QString sdlGuid;          // as SDL computes it, when InputCaps knows it
  bool isVirtual = false;   // uinput or uhid
  QString shadowOf;         // the physical device this virtual pad mirrors ("" when it is no shadow)
  QString shadowConfidence; // "measured" or "inferred"
  int shadowVendor = -1, shadowProduct = -1;
  QString mapping;          // "mapped", "unmapped", "kernel_default", or "" when unknown
  QStringList findings;     // finding codes that name this device
};

// The gamepads and joysticks in an InputCaps snapshot (schema v1), shadows resolved to their physical pad's ids.
QList<CapsPad> padsFromSnapshot(const QJsonObject& root);

// The snapshot's pad for an SDL pad: by SDL GUID when both know it, else by vendor and product (the first such pad
// that isn't already taken by `taken`). nullptr when none matches.
const CapsPad* matchPad(const QList<CapsPad>& pads, int vendor, int product, const QString& sdlGuid,
                        const QStringList& taken = {});

// The glyph family behind a Steam Virtual Gamepad, from InputCaps' shadow link: the physical pad's family, or "" when
// InputCaps doesn't know which pad it mirrors.
QString familyFromShadow(const CapsPad& virtualPad);

// The family for a Steam Virtual Gamepad. Steam's own list (SDL_GAMECONTROLLER_IGNORE_DEVICES) decides when it names a
// pad, as in 1.0; only when it names none does InputCaps' shadow link decide; else "xbox", as in 1.0. *source says
// which answered: "steam list", "inputcaps" or "default".
QString steamVirtualFamily(const QString& ignoreDevices, const CapsPad* caps, QString* source = nullptr);

// The fields the Controllers page and the diagnostics report get for a pad: {origin, shadowOf, mapping, findings}.
QVariantMap padFields(const CapsPad& pad);

// The loaded library. Probes run on the caller's thread (the gamepad worker), with InputCaps' default deadline.
class InputCaps
{
public:
  static InputCaps& instance();
  bool available() const;
  QString status() const;          // "inputcaps 1.1.2 (ABI 1, schema 1.1.0)", or why it isn't loaded
  QList<CapsPad> probePads();      // empty when the library isn't loaded or the probe failed
private:
  InputCaps();
  struct Api;
  Api* m;
};
}
