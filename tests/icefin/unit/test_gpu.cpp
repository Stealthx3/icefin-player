// Unit tests for Icefin's GPU layer: hardware decoding choices (PLAN 4.2) and the settings override they rely on.
#include <QtTest>
#include <clocale>
#include <QJsonArray>
#include <QJsonObject>
#include "icefin/gpu/Hwdec.h"
#include <mpv/client.h>
#include <mpv/render.h>
#ifdef ICEFIN_MPV_VULKAN
#include <mpv/render_vk.h>
#endif
#include "icefin/gpu/DecoderSelfTest.h"
#include "icefin/gpu/WebGpuStatus.h"
#include <QTemporaryDir>
#include <QFile>
#include "icefin/settings/SettingsMerge.h"
#include "icefin/gpu/HardwareComponent.h"

using namespace Icefin::Gpu;

class TestGpu : public QObject
{
  Q_OBJECT
private slots:
  void hwdecChoices()
  {
    QCOMPARE(hwdecFor("auto"), QString("auto-safe"));
    QCOMPARE(hwdecFor("vaapi"), QString("vaapi"));
    QCOMPARE(hwdecFor("nvdec"), QString("nvdec"));
    QCOMPARE(hwdecFor("vulkan"), QString("vulkan"));
    QCOMPARE(hwdecFor("copy"), QString("auto-copy-safe"));
    // An explicit VA-API choice loads its interop without probing; everything else loads all, probing (5.3).
    QCOMPARE(interopFor("vaapi"), QString("vaapi"));
    QCOMPARE(interopFor("auto"), QString("auto"));
    QCOMPARE(interopFor("nvdec"), QString("auto"));
    QCOMPARE(hwdecFor("off"), QString("no"));
    QCOMPARE(hwdecFor("enabled"), QString("auto-safe"));
    QCOMPARE(hwdecFor("disabled"), QString("no"));
    QCOMPARE(hwdecFor("nonsense"), QString("auto-safe"));
  }
  void hwdecNvidiaOnOpenGl()
  {
    QCOMPARE(hwdecFor("auto", false), QString("auto-safe"));
    QCOMPARE(hwdecFor("auto", true), QString("auto-copy-safe"));
    QCOMPARE(hwdecFor("enabled", true), QString("auto-copy-safe"));
    QCOMPARE(hwdecFor("nonsense", true), QString("auto-copy-safe"));
    // An explicit VA-API or NVDEC choice keeps its decoder but copies, as Auto does: the choice used to skip the rule
    // and keep zero-copy where it's blank (found 2026-12-28 while looking into a black picture with sound on a Deck in
    // game mode; the cause on that device isn't confirmed yet).
    QCOMPARE(hwdecFor("nvdec", true), QString("nvdec-copy"));
    QCOMPARE(hwdecFor("vaapi", true), QString("vaapi-copy"));
    QCOMPARE(hwdecFor("vulkan", true), QString("vulkan"));  // not through mpv's OpenGL interop
    QCOMPARE(hwdecFor("copy", true), QString("auto-copy-safe"));
    QCOMPARE(hwdecFor("off", true), QString("no"));
    // where zero-copy works, every choice is kept
    QCOMPARE(hwdecFor("vaapi", false), QString("vaapi"));
    QCOMPARE(hwdecFor("nvdec", false), QString("nvdec"));
  }
  void hwdecExplicitVaapiOnGlx()
  {
    // Qt's OpenGL on GLX (Gamescope's Xwayland with EGL unavailable, or the user's QT_XCB_GL_INTEGRATION=xcb_glx):
    // hwdecFor(setting) passes autoNeedsCopy for GLX as for NVIDIA on OpenGL, so VA-API takes the same copy path.
    // Here the rule itself, as hwdecFor(setting) applies it with glx == true on an AMD or Intel GPU:
    const bool nvidia = false, openGl = true, glx = true;
    QCOMPARE(hwdecFor("vaapi", (nvidia && openGl) || glx), QString("vaapi-copy"));
    QCOMPARE(hwdecFor("auto", (nvidia && openGl) || glx), QString("auto-copy-safe"));
    // on EGL (the default since #257), AMD or Intel: nothing calls for the copy path, so VA-API stays zero-copy
    QCOMPARE(hwdecFor("vaapi", false), QString("vaapi"));
  }
  void hwdecChangeMidPlayback()
  {
    QVERIFY(deferHwdecChange(true, "auto-safe", "auto-copy-safe"));    // playing, a different value: wait
    QVERIFY(!deferHwdecChange(true, "auto-safe", "auto-safe"));        // no change
    QVERIFY(!deferHwdecChange(false, "auto-safe", "auto-copy-safe"));  // idle: apply now
    {
      HwdecLoadScope load;
      QVERIFY(!deferHwdecChange(true, "auto-safe", "auto-copy-safe"));  // a load always applies
    }
    QVERIFY(deferHwdecChange(true, "auto-safe", "no"));
  }
  void mpvVulkanRenderApi()
  {
#ifndef ICEFIN_MPV_VULKAN
#ifdef ICEFIN_FLATPAK
    QFAIL("the Flatpak must bundle the patched libmpv (external/mpv)");
#endif
    QSKIP("libmpv without the Vulkan render API (build external/mpv)");
#else
    // The bundled header's numbering (external/mpv/README.md rebase note).
    QCOMPARE(int(MPV_RENDER_PARAM_BACKEND), 23);
    QCOMPARE(int(MPV_RENDER_PARAM_VULKAN_INIT_PARAMS), 24);
    QCOMPARE(int(MPV_RENDER_PARAM_VULKAN_FBO), 25);
    QCOMPARE(QByteArray(MPV_RENDER_API_TYPE_VULKAN), QByteArray("vulkan"));
    // And the library itself: a stock libmpv answers an unknown API type with "not implemented"; the patched one
    // knows "vulkan" on gpu-next and asks for its init parameters (none are given here).
    std::setlocale(LC_NUMERIC, "C");
    mpv_handle* mpv = mpv_create();
    QVERIFY(mpv);
    mpv_set_option_string(mpv, "vo", "libmpv");
    QCOMPARE(mpv_initialize(mpv), 0);
    mpv_render_context* ctx = nullptr;
    // The Vulkan API belongs to the patches' gpu-next backend, chosen with MPV_RENDER_PARAM_BACKEND.
    mpv_render_param params[] = {{MPV_RENDER_PARAM_API_TYPE, const_cast<char*>(MPV_RENDER_API_TYPE_VULKAN)},
                                 {MPV_RENDER_PARAM_BACKEND, const_cast<char*>("gpu-next")},
                                 {MPV_RENDER_PARAM_INVALID, nullptr}};
    const int r = mpv_render_context_create(&ctx, mpv, params);
    if (ctx) mpv_render_context_free(ctx);
    mpv_terminate_destroy(mpv);
    QVERIFY2(r != MPV_ERROR_NOT_IMPLEMENTED, "libmpv doesn't implement the Vulkan render API");
    QCOMPARE(r, int(MPV_ERROR_INVALID_PARAMETER));
#endif
  }
  void nvidiaDetection()
  {
    QTemporaryDir root;
    auto card = [&](const char* name, const char* vendor) {
      QDir().mkpath(root.path() + "/class/drm/" + name + "/device");
      QFile f(root.path() + "/class/drm/" + name + "/device/vendor");
      QVERIFY(f.open(QIODevice::WriteOnly));
      f.write(vendor);
    };
    QVERIFY(!hasNvidiaGpu(root.path()));
    card("card0", "0x1002\n");
    QVERIFY(!hasNvidiaGpu(root.path()));
    card("card1", "0x10de\n");
    QVERIFY(hasNvidiaGpu(root.path()));
  }
  // EGL on xcb (PLAN 4.5, #27): lost once to a stale-branch merge (#18), which showed as a black picture with sound on
  // AMD in Gamescope. hwdec_setting.py checks the running app; this checks the default and that the user's value wins.
  void glEnvDefaultsToEgl()
  {
    qunsetenv("QT_XCB_GL_INTEGRATION");
    applyGlEnv();
    QCOMPARE(qgetenv("QT_XCB_GL_INTEGRATION"), QByteArray("xcb_egl"));
    qputenv("QT_XCB_GL_INTEGRATION", "xcb_glx");  // the user's choice wins
    applyGlEnv();
    QCOMPARE(qgetenv("QT_XCB_GL_INTEGRATION"), QByteArray("xcb_glx"));
    qunsetenv("QT_XCB_GL_INTEGRATION");
  }
  void migration()
  {
    QCOMPARE(migratedSetting("enabled"), QString("auto"));
    QCOMPARE(migratedSetting("osx_compat"), QString("auto"));
    QCOMPARE(migratedSetting("disabled"), QString("off"));
    QVERIFY(migratedSetting("copy").isEmpty());
    QVERIFY(migratedSetting("auto").isEmpty());
  }
  void icefinValueReplacesUpstream()
  {
    auto up = QJsonDocument::fromJson("[{\"section\":\"video\",\"values\":[{\"value\":\"a\",\"default\":1},"
                                      "{\"value\":\"hardwareDecoding\",\"default\":\"copy\"},{\"value\":\"b\",\"default\":2}]}]");
    auto ice = QJsonDocument::fromJson("[{\"section\":\"video\",\"values\":[{\"value\":\"hardwareDecoding\",\"default\":\"auto\"}]}]");
    QJsonArray v = Icefin::Settings::mergeDescription(up, ice).array()[0].toObject()["values"].toArray();
    QCOMPARE(v.size(), 3);  // replaced in place, not appended
    QCOMPARE(v[1].toObject()["value"].toString(), QString("hardwareDecoding"));
    QCOMPARE(v[1].toObject()["default"].toString(), QString("auto"));
  }
  void doviDirectPlaysByDefault()
  {
    // Upstream's Force Transcode Dolby Vision defaults to on, which kept profile 5 from ever reaching the Vulkan
    // renderer or the capability prompt's Play anyway (6.6). Icefin's description turns the default off.
    auto read = [](const QString& path) {
      QFile f(path);
      return f.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(f.readAll()) : QJsonDocument();
    };
    const QString res = QStringLiteral(ICEFIN_TESTMEDIA "/..");
    const QJsonDocument up = read(res + "/../../../resources/settings/settings_description.json");
    QVERIFY(up.isArray());
    const QJsonArray merged = Icefin::Settings::mergeDescription(up, res + "/settings_description.json").array();
    int found = 0;
    for (const QJsonValue& s : merged)
      for (const QJsonValue& v : s.toObject()["values"].toArray())
        if (v.toObject()["value"].toString() == "force_transcode_dovi") {
          ++found;
          QCOMPARE(s.toObject()["section"].toString(), QString("video"));
          QCOMPARE(v.toObject()["default"].toBool(true), false);
        }
    QCOMPARE(found, 1);
  }
  void frameSummary()
  {
    // 11.5 P: what the performance budget reads. 20 frames at 10 ms cost, one at 40 ms; one 80 ms gap in 20.
    QList<double> costs(20, 10.0), intervals(19, 16.7);
    costs << 40.0;
    intervals << 80.0;
    const QVariantMap m = Icefin::Gpu::HardwareComponent::summarizeFrames(costs, intervals, 0.5);
    QCOMPARE(m["frames"].toInt(), 21);
    QCOMPARE(m["fps"].toDouble(), 42.0);
    QCOMPARE(m["cost_p50_ms"].toDouble(), 10.0);
    QCOMPARE(m["cost_max_ms"].toDouble(), 40.0);
    QCOMPARE(m["interval_p95_ms"].toDouble(), 16.7);  // one gap in 20 is the 100th percentile, not the 95th
    QCOMPARE(m["jank_pct"].toDouble(), 5.0);
    const QVariantMap none = Icefin::Gpu::HardwareComponent::summarizeFrames({}, {}, 0);
    QCOMPARE(none["frames"].toInt(), 0);
    QCOMPARE(none["fps"].toDouble(), 0.0);
  }
  void selfTestDecodesSample()
  {
    // The harness either decodes to the end and times it, or says why not. The Flatpak build sandbox has a codec-limited
    // ffmpeg (full codecs arrive at runtime), so a decode failure with a reason is a valid result here.
    SampleResult r = testSample("h264", QString(ICEFIN_TESTMEDIA) + "/h264.mp4");
    if (r.ok) QVERIFY(r.speed > 0);
    else QVERIFY2(!r.error.isEmpty(), "a failed decode must say why");
    qInfo().noquote() << "h264 sample:" << (r.ok ? QString("decoded, %1x real time, %2").arg(r.speed).arg(r.hwdec.isEmpty() ? "software" : r.hwdec) : "not decoded: " + r.error);
    SampleResult bad = testSample("h264", "/nonexistent.mp4");
    QVERIFY(!bad.ok);
    QVERIFY(!bad.error.isEmpty());
  }
  void transcodeRule()
  {
    SampleResult hw; hw.codec = "hevc"; hw.ok = true; hw.hwdec = "vaapi-copy"; hw.speed = 0.5;
    SampleResult sw; sw.codec = "h264"; sw.ok = true; sw.speed = 8;
    SampleResult slow; slow.codec = "av1"; slow.ok = true; slow.speed = 0.7;
    SampleResult broken; broken.codec = "vp9"; broken.error = "x";
    QCOMPARE(transcodeCodecs({hw, sw, slow, broken}), (QStringList{"av1", "vp9"}));
  }
  void fingerprintReadsGpus()
  {
    QTemporaryDir d;
    for (auto [card, vendor, device] : {std::tuple{"card0", "0x1002", "0x7550"}, std::tuple{"card1", "0x8086", "0x56a0"}}) {
      QDir().mkpath(d.path() + "/class/drm/" + card + "/device");
      QFile v(d.path() + "/class/drm/" + card + "/device/vendor"); v.open(QIODevice::WriteOnly); v.write(vendor);
      QFile w(d.path() + "/class/drm/" + card + "/device/device"); w.open(QIODevice::WriteOnly); w.write(device);
    }
    const QString f = fingerprint(d.path());
    QVERIFY2(f.startsWith("0x1002:0x7550, 0x8086:0x56a0, kernel "), qPrintable(f));
    QVERIFY(f.contains("mpv-api"));
  }
  void webFeatureStatus()
  {
    const auto f = parseFeatureStatus({"*   Canvas: Hardware accelerated", "*   Compositing: Hardware accelerated",
                                       "*   Rasterization: Hardware accelerated on all pages", "*   WebGL: Unavailable", "noise"});
    QCOMPARE(f.value("Canvas"), QString("Hardware accelerated"));
    QCOMPARE(f.size(), 4);
    QVERIFY(webAccelerated(f));
    auto sw = f;
    sw["Compositing"] = "Software only. Hardware acceleration disabled";
    QVERIFY(!webAccelerated(sw));
  }
};

QTEST_GUILESS_MAIN(TestGpu)
#include "test_gpu.moc"
