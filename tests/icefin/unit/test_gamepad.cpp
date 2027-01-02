// Unit tests for the controller layer's naming rules (PLAN 7.1-7.3).
#include <QtTest>
#include "icefin/input/GamepadNames.h"
#include "icefin/input/DuplicateGuard.h"
#include "icefin/input/Lirc.h"
#include "icefin/input/InputCapsPads.h"
#include <QJsonDocument>

using namespace Icefin::Input;

class TestGamepad : public QObject
{
  Q_OBJECT
private slots:
  void families()
  {
    QCOMPARE(familyFor("xbox360", "Xbox 360 Controller"), QString("xbox"));
    QCOMPARE(familyFor("xboxone", "Xbox Series X Controller"), QString("xbox"));
    QCOMPARE(familyFor("ps4", "PS4 Controller"), QString("playstation"));
    QCOMPARE(familyFor("ps5", "DualSense Wireless Controller"), QString("playstation"));
    QCOMPARE(familyFor("switchpro", "Nintendo Switch Pro Controller"), QString("nintendo"));  // SDL3's own strings
    QCOMPARE(familyFor("joyconleft", "Nintendo Switch Joy-Con (L)"), QString("nintendo"));
    QCOMPARE(familyFor("joyconright", "Nintendo Switch Joy-Con (R)"), QString("nintendo"));
    QCOMPARE(familyFor("joyconpair", "Nintendo Switch Joy-Con (L/R)"), QString("nintendo"));
    QCOMPARE(familyFor("standard", "Steam Deck"), QString("steamdeck"));
    QCOMPARE(familyFor("standard", "8BitDo Pro 2"), QString("generic"));
    QCOMPARE(familyFor("unknown", ""), QString("generic"));
  }
  void buttons()
  {
    QCOMPARE(keycodeForButton("a"), QString("PAD_SOUTH"));
    QCOMPARE(keycodeForButton("b"), QString("PAD_EAST"));
    QCOMPARE(keycodeForButton("dpup"), QString("PAD_DPAD_UP"));
    QCOMPARE(keycodeForButton("leftshoulder"), QString("PAD_LEFTSHOULDER"));
    QCOMPARE(keycodeForButton("start"), QString("PAD_START"));
    QCOMPARE(keycodeForButton("newbutton"), QString("PAD_NEWBUTTON"));
  }
  void nintendoLayout()
  {
    QCOMPARE(applyNintendoLayout("PAD_SOUTH", "nintendo", true), QString("PAD_EAST"));
    QCOMPARE(applyNintendoLayout("PAD_EAST", "nintendo", true), QString("PAD_SOUTH"));
    QCOMPARE(applyNintendoLayout("PAD_SOUTH", "nintendo", false), QString("PAD_SOUTH"));
    QCOMPARE(applyNintendoLayout("PAD_SOUTH", "xbox", true), QString("PAD_SOUTH"));
    QCOMPARE(applyNintendoLayout("PAD_NORTH", "nintendo", true), QString("PAD_NORTH"));
  }
  void steamVirtualFamily()
  {
    QVERIFY(isSteamVirtualGamepad(0x28de, 0x11ff));
    QVERIFY(!isSteamVirtualGamepad(0x28de, 0x1205));  // the Deck's own controls
    QCOMPARE(familyBehindSteam("0x054c/0x0ce6"), QString("playstation"));
    QCOMPARE(familyBehindSteam("0x057e/0x2009,0x057e/0x2009"), QString("nintendo"));
    QCOMPARE(familyBehindSteam("0x28de/0x1205"), QString("steamdeck"));
    QCOMPARE(familyBehindSteam("0x045e/0x0b13"), QString("xbox"));
    QCOMPARE(familyBehindSteam("0x2dc8/0x3106"), QString("xbox"));               // 8BitDo in X-input mode
    QCOMPARE(familyBehindSteam("0x054c/0x0ce6,0x057e/0x2009"), QString("xbox"));  // mixed
    QCOMPARE(familyBehindSteam(""), QString("xbox"));
    QCOMPARE(familyBehindSteam("0x28de/0x11ff, junk ,0x054c/0x09cc"), QString("playstation"));
    QCOMPARE(padsInSteamList(""), 0);
    QCOMPARE(padsInSteamList("0x28de/0x11ff, junk"), 0);
    QCOMPARE(padsInSteamList("0x28de/0x11ff,0x054c/0x0ce6,0x045e/0x0b13"), 2);
  }
  // 2.0 field test (D68): InputCaps' snapshot (schema v1) read for the controller layer.
  void inputCapsSnapshot()
  {
    const QByteArray json = R"({
      "devices": [
        {"id": "input:usb-1/054c:0ce6", "class": {"state": "known", "value": "gamepad"}, "origin": "physical",
         "identity": {"vendor": {"state": "known", "value": 1356}, "product": {"state": "known", "value": 3302},
                      "sdl_guid": "030000004c050000e60c000000016800"},
         "mapping": {"state": "known", "value": {"state": "mapped"}}, "shadow_of": null},
        {"id": "input:virtual/28de:11ff", "class": {"state": "known", "value": "gamepad"},
         "origin": {"virtual": {"via": "uinput"}},
         "identity": {"vendor": {"state": "known", "value": 10462}, "product": {"state": "known", "value": 4607}, "sdl_guid": null},
         "mapping": {"state": "known", "value": {"state": "kernel_default"}},
         "shadow_of": {"device": "input:usb-1/054c:0ce6", "confidence": "measured", "evidence": "steam virtual pad"}},
        {"id": "input:usb-2/046d:c52b", "class": {"state": "known", "value": "keyboard"}, "origin": "physical",
         "identity": {"vendor": {"state": "known", "value": 1133}, "product": {"state": "known", "value": 50475}}},
        {"id": "input:usb-3/2dc8:3106", "class": {"state": "known", "value": "gamepad"}, "origin": "physical",
         "identity": {"vendor": {"state": "unknown", "reason": "not_granted"}, "product": {"state": "unknown", "reason": "not_granted"}},
         "mapping": {"state": "unknown", "reason": "not_granted"}}],
      "findings": [{"code": "DUPLICATE_INPUT", "severity": "warning", "device": "input:usb-1/054c:0ce6",
                    "related": ["input:virtual/28de:11ff"]},
                   {"code": "SANDBOX_PERMISSION_MISSING", "severity": "error", "device": null}]})";
    const QList<CapsPad> pads = padsFromSnapshot(QJsonDocument::fromJson(json).object());
    QCOMPARE(pads.size(), 3);  // the keyboard isn't a pad
    const CapsPad& ds = pads[0];
    QCOMPARE(ds.vendor, 0x054c);
    QVERIFY(!ds.isVirtual && ds.shadowOf.isEmpty());
    QCOMPARE(ds.mapping, QString("mapped"));
    QCOMPARE(ds.findings, QStringList{"DUPLICATE_INPUT"});
    const CapsPad& sv = pads[1];
    QVERIFY(sv.isVirtual);
    QCOMPARE(sv.shadowOf, QString("input:usb-1/054c:0ce6"));
    QCOMPARE(sv.shadowConfidence, QString("measured"));
    QCOMPARE(sv.shadowVendor, 0x054c);
    QCOMPARE(sv.shadowProduct, 0x0ce6);
    QCOMPARE(sv.mapping, QString("kernel_default"));
    QCOMPARE(pads[2].vendor, -1);
    QCOMPARE(pads[2].mapping, QString());
    QCOMPARE(padFields(sv).value("origin").toString(), QString("virtual"));
    QCOMPARE(padFields(ds).value("findings").toStringList(), QStringList{"DUPLICATE_INPUT"});

    // matching: SDL GUID first (any case), then ids; a pad already taken isn't matched twice
    QCOMPARE(matchPad(pads, 0, 0, "030000004C050000E60C000000016800")->id, ds.id);
    QCOMPARE(matchPad(pads, 0x28de, 0x11ff, "")->id, sv.id);
    QVERIFY(!matchPad(pads, 0x28de, 0x11ff, "", {sv.id}));
    QVERIFY(!matchPad(pads, 0x045e, 0x0b13, ""));
    QVERIFY(padsFromSnapshot(QJsonObject()).isEmpty());

    // the family behind Steam's virtual pad: Steam's list decides as in 1.0, InputCaps only when it names no pad
    QString src;
    QCOMPARE(familyFromShadow(sv), QString("playstation"));
    QCOMPARE(familyFromShadow(ds), QString());
    QCOMPARE(Icefin::Input::steamVirtualFamily("0x045e/0x0b13", &sv, &src), QString("xbox"));
    QCOMPARE(src, QString("steam list"));
    QCOMPARE(Icefin::Input::steamVirtualFamily("", &sv, &src), QString("playstation"));
    QCOMPARE(src, QString("inputcaps"));
    QCOMPARE(Icefin::Input::steamVirtualFamily("0x28de/0x11ff", &sv, &src), QString("playstation"));  // only the virtual pad listed
    QCOMPARE(Icefin::Input::steamVirtualFamily("", nullptr, &src), QString("xbox"));
    QCOMPARE(src, QString("default"));
    CapsPad unresolved = sv;
    unresolved.shadowVendor = unresolved.shadowProduct = -1;  // the mirrored pad isn't in the snapshot
    QCOMPARE(Icefin::Input::steamVirtualFamily("", &unresolved, &src), QString("xbox"));
    QCOMPARE(src, QString("default"));
  }
  void duplicateGuard()
  {
    DuplicateGuard g;
    // Keyboard alone: nothing is filtered, with or without a pad connected.
    QVERIFY(!g.key(Qt::Key_Down, true, false, 0));
    QVERIFY(!g.key(Qt::Key_Down, false, false, 10));
    g.setPadsConnected(1);
    QVERIFY(!g.key(Qt::Key_Down, true, false, 1000));
    QVERIFY(!g.key(Qt::Key_Down, false, false, 1080));
    // Pad first, Steam's key 20 ms later: the key, its repeat and its release are dropped.
    QVERIFY(!g.pad("PAD_DPAD_DOWN", true, 2000));
    QVERIFY(g.key(Qt::Key_Down, true, false, 2020));
    QVERIFY(g.key(Qt::Key_Down, true, true, 2300));
    QVERIFY(g.key(Qt::Key_Down, false, false, 2400));
    QVERIFY(!g.pad("PAD_DPAD_DOWN", false, 2400));
    QCOMPARE(g.dropped(), 1);
    // Key first, the pad 30 ms later: the pad press and its release are dropped.
    QVERIFY(!g.key(Qt::Key_Return, true, false, 3000));
    QVERIFY(g.pad("PAD_SOUTH", true, 3030));
    QVERIFY(g.pad("PAD_SOUTH", false, 3100));
    QVERIFY(!g.key(Qt::Key_Return, false, false, 3100));
    // Outside the window, or a different action: both act.
    QVERIFY(!g.pad("PAD_EAST", true, 4000));
    QVERIFY(!g.key(Qt::Key_Escape, true, false, 4051));
    QVERIFY(!g.pad("PAD_DPAD_LEFT", true, 5000));
    QVERIFY(!g.key(Qt::Key_Right, true, false, 5010));
    // One key cancels one pad press: a second key right after acts.
    QVERIFY(!g.pad("PAD_LEFTSTICK_UP", true, 6000));
    QVERIFY(g.key(Qt::Key_Up, true, false, 6010));
    QVERIFY(g.key(Qt::Key_Up, false, false, 6015));
    QVERIFY(!g.key(Qt::Key_Up, true, false, 6020));
    // Keys the desktop layout doesn't use are never touched.
    QVERIFY(!g.pad("PAD_NORTH", true, 7000));
    QVERIFY(!g.key(Qt::Key_I, true, false, 7001));
    QCOMPARE(g.dropped(), 3);
  }
  void lircKeys()
  {
    // lircd without releases: one-shot presses, so InputComponent's auto-repeat never starts (it ran forever).
    LircKeys k;
    QCOMPARE(k.stateFor("KEY_RIGHT"), InputBase::KeyPressed);
    QCOMPARE(k.stateFor("KEY_OK"), InputBase::KeyPressed);
    QVERIFY(!k.releasesSeen());
    // Once it sends a release, presses follow the button.
    QCOMPARE(k.stateFor("KEY_OK_LIRCUP"), InputBase::KeyUp);
    QVERIFY(k.releasesSeen());
    QCOMPARE(k.stateFor("KEY_LEFT"), InputBase::KeyDown);
    QCOMPARE(k.stateFor("KEY_LEFT_LIRCUP"), InputBase::KeyUp);
  }
  void sticks()
  {
    QCOMPARE(stickDirection("leftx", 30000), QString("PAD_LEFTSTICK_RIGHT"));
    QCOMPARE(stickDirection("leftx", -30000), QString("PAD_LEFTSTICK_LEFT"));
    QCOMPARE(stickDirection("lefty", -30000), QString("PAD_LEFTSTICK_UP"));
    QCOMPARE(stickDirection("righty", 30000), QString("PAD_RIGHTSTICK_DOWN"));
    QVERIFY(stickDirection("leftx", 5000).isEmpty());
    QCOMPARE(stickDirection("righttrigger", 30000), QString("PAD_RIGHTTRIGGER"));
    QVERIFY(stickDirection("lefttrigger", 0).isEmpty());
  }
};

QTEST_GUILESS_MAIN(TestGamepad)
#include "test_gamepad.moc"
