// Unit tests for the PlaybackRouter: every row of SPEC's routing table (PLAN 6.2).
#include <QtTest>
#include "icefin/render/PlaybackRouter.h"
#include "icefin/render/HdrCapabilityProbe.h"
#include "icefin/render/VulkanDevice.h"
#include "icefin/render/MpvTarget.h"
#include "icefin/display/DisplayCapsHdr.h"
#include "icefin/display/RefreshPause.h"
#include "icefin/suite/SuiteLibrary.h"
#include <QJsonDocument>
#include <QFileInfo>

using namespace Icefin::Render;

static System vk(DisplayState d, HdrPreference p = HdrPreference::Auto, bool transcode = false)
{
  System s; s.renderer = Renderer::Vulkan; s.vulkanAvailable = true; s.display = d; s.hdr = p; s.serverTranscode = transcode; return s;
}
static System gl(bool vulkanAvailable = false, bool transcode = false)
{
  System s; s.renderer = Renderer::OpenGlFallback; s.vulkanAvailable = vulkanAvailable; s.serverTranscode = transcode; return s;
}

class TestRouter : public QObject
{
  Q_OBJECT
private slots:
  // 2.0 step 5 (D66): the window's endpoint from a DisplayCaps snapshot, and when its HDR answer decides.
  // D66 against a recorded capture: DisplayCaps' own lab-plasma fixture (KDE Wayland on a virtual display, fetched at
  // its v1.1.1 commit by scripts/icefin/fetch-displaycaps-fixtures.sh, never committed here) replayed through the same
  // path as a live probe. The window's screen matches the endpoint by wl_output and the sink is measured (QEMU's EDID
  // is known), but DisplayCaps' HDR10 answer is unknown (no HDR data, no compositor HDR state), so
  // HdrCapabilityProbe's answer stands: a measured sink alone doesn't let DisplayCaps decide. The case where DisplayCaps decides yes or no
  // follows once DisplayCaps has a capture with a measured HDR sink (after refinement pass 1).
  void displayCapsReplaysLabCaptures()
  {
    using namespace Icefin::Display;
    const QString dir = qEnvironmentVariable("ICEFIN_DC_FIXTURES");
    if (dir.isEmpty() || !QFileInfo::exists(dir + "/lab-plasma/manifest.json")) QSKIP("no DisplayCaps fixtures (ICEFIN_DC_FIXTURES)");
    QString err;
    const QVariantMap probe{{"hdr", "no"}, {"source", "wayland"}};
    const QVariantMap out = displayFromCapture(probe, dir + "/lab-plasma", "Virtual-1", true, false, &err);
    if (out.isEmpty() && err.startsWith("DisplayCaps ")) QSKIP(qPrintable(err));  // the library isn't on the path
    QVERIFY2(!out.isEmpty(), qPrintable(err));
    const QVariantMap dc = out.value("displaycaps").toMap();
    QCOMPARE(dc.value("endpoint").toString(), QString("card0-Virtual-1"));
    QVERIFY(dc.value("sinkKnown").toBool());
    QCOMPARE(dc.value("canShowHdr10").toString(), QString("unknown"));
    QCOMPARE(dc.value("decides").toBool(), false);
    QCOMPARE(out.value("hdr").toString(), QString("no"));  // HdrCapabilityProbe's answer
    QVERIFY(out.value("source").toString() != "displaycaps");
    // The same capture under Gamescope or X11 never lets DisplayCaps decide either.
    QCOMPARE(displayFromCapture(probe, dir + "/lab-plasma", "Virtual-1", true, true).value("displaycaps").toMap().value("decides").toBool(), false);
    // A screen the capture doesn't have: no endpoint.
    QVERIFY(displayFromCapture(probe, dir + "/lab-plasma", "HDMI-A-1", true, false).value("displaycaps").toMap().value("endpoint").toString().isEmpty());
    QVERIFY(out.value("refreshHz").toList().contains(60.0));  // the capture's modes reach the capability model
  }

  // 2.0 step 6 (D66): DisplayCaps' REFRESH_MISMATCH and best_mode pick the mode; anything less leaves upstream's
  // matcher to decide.
  // D66: pause to the menu restores the mode and resuming in fullscreen switches again; turning the setting off
  // during a switch restores at once.
  void refreshPauseRule()
  {
    using namespace Icefin::Display;
    //                      setting switched suspended paused fullscreen minimised
    QCOMPARE(pauseAction(true, true, false, true, false, false), PauseAction::Restore);    // paused, left fullscreen
    QCOMPARE(pauseAction(true, true, false, true, true, true), PauseAction::Restore);      // paused, minimised
    QCOMPARE(pauseAction(true, true, false, true, true, false), PauseAction::None);        // paused in fullscreen
    QCOMPARE(pauseAction(true, true, false, false, false, false), PauseAction::None);      // playing in a window
    QCOMPARE(pauseAction(true, false, true, false, true, false), PauseAction::Reswitch);   // resumed in fullscreen
    QCOMPARE(pauseAction(true, false, true, true, true, false), PauseAction::None);        // back to fullscreen, still paused
    QCOMPARE(pauseAction(true, false, true, false, false, false), PauseAction::None);      // resumed in a window
    QCOMPARE(pauseAction(false, true, false, false, true, false), PauseAction::Restore);   // setting turned off mid-film
    QCOMPARE(pauseAction(false, false, true, false, true, false), PauseAction::None);      // off: no switch back
    QCOMPARE(pauseAction(true, false, false, false, true, false), PauseAction::None);      // nothing switched
  }

  void displayCapsRefreshAdvice()
  {
    using namespace Icefin::Display;
    const QByteArray json = R"({
      "endpoints": [
        {"id": "card1-HDMI-A-1", "correlation": [{"id": {"kind": "wl_output", "name": "HDMI-A-1"}, "confidence": "measured"}],
         "layers": [{"layer": "sink_chain", "availability": {"state": "read"}, "caps": {}}],
         "sink": {"edid": {"state": "known", "value": {"version": "1.3"}}}, "effective": []},
        {"id": "card1-DP-1", "correlation": [{"id": {"kind": "wl_output", "name": "DP-1"}, "confidence": "measured"}],
         "layers": [], "sink": null, "effective": []}],
      "findings": [{"code": "REFRESH_MISMATCH", "severity": "warning", "endpoint": "card1-HDMI-A-1"}]})";
    const QJsonObject root = QJsonDocument::fromJson(json).object();
    const QJsonObject best = QJsonDocument::fromJson(R"({"mode": {"width": 3840, "height": 2160, "refresh_millihz": 23976}})").object();

    const RefreshAdvice tv = refreshAdviceFrom(root, "HDMI-A-1", best);
    QCOMPARE(tv.kind, RefreshAdvice::Kind::Switch);
    QCOMPARE(tv.endpoint, QString("card1-HDMI-A-1"));
    QCOMPARE(tv.mode.refreshMilliHz, 23976);
    QVERIFY(tv.why.contains("REFRESH_MISMATCH"));

    QCOMPARE(refreshAdviceFrom(root, "DP-1", best).kind, RefreshAdvice::Kind::Keep);  // no mismatch on this endpoint
    QCOMPARE(refreshAdviceFrom(root, "DP-1", {}).kind, RefreshAdvice::Kind::NoAnswer);  // nothing recommended
    QCOMPARE(refreshAdviceFrom(root, "HDMI-A-1", {}).kind, RefreshAdvice::Kind::NoAnswer);  // a mismatch, no mode
    QCOMPARE(refreshAdviceFrom(root, "HDMI-A-2", best).kind, RefreshAdvice::Kind::NoAnswer);  // no endpoint

    // KWin's modes (as kde_output_device_v2 lists them) against the advice: same size, the closest refresh within 10 mHz.
    const QList<OutputMode> kwin{{3840, 2160, 60000}, {3840, 2160, 23976}, {1920, 1080, 23976}, {3840, 2160, 24000}};
    QCOMPARE(modeIndexFor(kwin, {3840, 2160, 23976}), 1);
    QCOMPARE(modeIndexFor(kwin, {3840, 2160, 23978}), 1);  // rounding
    QCOMPARE(modeIndexFor(kwin, {3840, 2160, 23950}), -1);
    QCOMPARE(modeIndexFor(kwin, {3840, 2160, 24000}), 3);
    QCOMPARE(modeIndexFor(kwin, {2560, 1440, 23976}), -1);
    QCOMPARE(modeIndexFor(kwin, {3840, 2160, 50000}), -1);
  }

  // D67: every IceSuite library loads through one seam; a build with ICEFIN_ICECAPS_SONAME maps them all to IceCaps.
  void suiteLibrariesLoadThroughOneSeam()
  {
    using namespace Icefin::Suite;
#ifdef ICEFIN_ICECAPS_SONAME
    QCOMPARE(QString(soname(Library::AudioCaps)), QString(ICEFIN_ICECAPS_SONAME));
    QCOMPARE(QString(soname(Library::AudioCaps)), QString(soname(Library::DisplayCaps)));
    QCOMPARE(QString(soname(Library::AudioCaps)), QString(soname(Library::InputCaps)));
#else
    QCOMPARE(QString(soname(Library::AudioCaps)), QString("libaudiocaps.so.1"));
    QCOMPARE(QString(soname(Library::DisplayCaps)), QString("libdisplaycaps.so.1"));
    QCOMPARE(QString(soname(Library::InputCaps)), QString("libinputcaps.so.1"));
#endif
    QString err;
    void* h = open(Library::DisplayCaps, &err);
    QVERIFY(h || !err.isEmpty());  // loaded, or the loader's reason
    close(h);
  }

  void displayCapsDecidesForMeasuredSinks()
  {
    using namespace Icefin::Display;
    const QByteArray json = R"({
      "endpoints": [
        {"id": "card1-DP-1", "correlation": [{"id": {"kind": "wl_output", "name": "DP-1"}, "confidence": "measured"}],
         "layers": [{"layer": "sink_chain", "availability": {"state": "unknown", "reason": "no_sink"}, "caps": {}}],
         "sink": null, "effective": []},
        {"id": "card1-HDMI-A-1",
         "correlation": [{"id": {"kind": "drm_connector", "name": "card1-HDMI-A-1"}, "confidence": "measured"},
                         {"id": {"kind": "wl_output", "name": "HDMI-A-1"}, "confidence": "measured"}],
         "layers": [{"layer": "sink_chain", "availability": {"state": "read"}, "caps": {}}],
         "sink": {"edid": {"state": "known", "value": {"version": "1.3"}}},
         "effective": [
           {"presentation_path": "wayland", "caps": {}},
           {"presentation_path": "wayland_color_managed", "caps": {
             "modes": {"state": "known", "value": [{"width": 3840, "height": 2160, "refresh_millihz": 60000},
                                                   {"width": 3840, "height": 2160, "refresh_millihz": 23976},
                                                   {"width": 1920, "height": 1080, "refresh_millihz": 60000}]},
             "vrr": {"state": "known", "value": {"min_millihz": 48000, "max_millihz": 120000, "kind": "edid"}}}}]}],
      "findings": [{"code": "HDR_AVAILABLE_NOT_ENABLED", "severity": "info", "endpoint": "card1-HDMI-A-1"}]})";
    const QJsonObject root = QJsonDocument::fromJson(json).object();
    const DisplayCapsView tv = viewFromSnapshot(root, "HDMI-A-1");
    QCOMPARE(tv.endpoint, QString("card1-HDMI-A-1"));
    QVERIFY(tv.sinkKnown);
    QCOMPARE(tv.refreshHz, (QList<double>{60.0, 23.98}));
    QCOMPARE(tv.vrrMaxHz, 120.0);
    QCOMPARE(tv.hdrFinding, QString("HDR_AVAILABLE_NOT_ENABLED"));
    const DisplayCapsView monitor = viewFromSnapshot(root, "DP-1");
    QVERIFY(!monitor.endpoint.isEmpty() && !monitor.sinkKnown);  // no measured sink
    QVERIFY(viewFromSnapshot(root, "HDMI-A-2").endpoint.isEmpty());

    const QVariantMap probeYes{{"hdr", "yes"}, {"source", "wayland"}};
    const QJsonObject no{{"answer", "no"}, {"hop", "compositor"}, {"reason", "HDR is off in the compositor"}};
    const QJsonObject yes{{"answer", "yes"}};
    const QJsonObject unknown{{"answer", "unknown"}};
    // A measured sink on Wayland: DisplayCaps' no decides, with its reason and finding.
    QVariantMap d = combineDisplay(probeYes, tv, no, 0, true, false);
    QCOMPARE(d.value("hdr").toString(), QString("no"));
    QCOMPARE(d.value("source").toString(), QString("displaycaps"));
    QCOMPARE(d.value("reason").toString(), QString("HDR is off in the compositor"));
    QCOMPARE(d.value("finding").toString(), QString("HDR_AVAILABLE_NOT_ENABLED"));
    QCOMPARE(d.value("probeHdr").toString(), QString("yes"));
    // Its yes decides too, with the peak from best_mode.
    d = combineDisplay(QVariantMap{{"hdr", "unknown"}}, tv, yes, 1000, true, false);
    QCOMPARE(d.value("hdr").toString(), QString("yes"));
    QCOMPARE(d.value("peakNits").toDouble(), 1000.0);
    // Anything less, and Icefin's probe answers as in 1.0: unknown, no measured sink, Gamescope, X11, no endpoint.
    QCOMPARE(combineDisplay(probeYes, tv, unknown, 0, true, false).value("hdr").toString(), QString("yes"));
    QCOMPARE(combineDisplay(probeYes, monitor, no, 0, true, false).value("hdr").toString(), QString("yes"));
    QCOMPARE(combineDisplay(probeYes, tv, no, 0, true, true).value("hdr").toString(), QString("yes"));
    QCOMPARE(combineDisplay(probeYes, tv, no, 0, false, false).value("hdr").toString(), QString("yes"));
    QCOMPARE(combineDisplay(probeYes, DisplayCapsView{}, no, 0, true, false).value("source").toString(), QString("wayland"));
    // The refresh rates and VRR range are reported either way; what DisplayCaps said is kept for the log.
    d = combineDisplay(probeYes, tv, unknown, 0, true, true);
    QCOMPARE(d.value("refreshHz").toList().size(), 2);
    QCOMPARE(d.value("vrr").toMap().value("minHz").toDouble(), 48.0);
    QCOMPARE(d.value("displaycaps").toMap().value("decides").toBool(), false);
  }

  void ranges()
  {
    QCOMPARE(rangeFromJellyfin("SDR"), Range::Sdr);
    QCOMPARE(rangeFromJellyfin(""), Range::Sdr);
    QCOMPARE(rangeFromJellyfin("Unknown"), Range::Sdr);
    for (auto t : {"HDR10", "HDR10Plus", "HLG"}) QCOMPARE(rangeFromJellyfin(t), Range::Hdr);
    for (auto t : {"DOVI", "DOVIWithHDR10", "DOVIWithHDR10Plus", "DOVIWithHLG", "DOVIWithSDR"}) QCOMPARE(rangeFromJellyfin(t), Range::DolbyVision58);
    for (auto t : {"DOVIWithEL", "DOVIWithELHDR10Plus"}) QCOMPARE(rangeFromJellyfin(t), Range::DolbyVision7);
    QCOMPARE(rangeFromJellyfin("DOVIInvalid"), Range::DolbyVisionUnknown);
  }
  // Vulkan | HDR on | HDR10, HLG, DV 5 or 8 | HDR output
  void vulkanHdrDisplay()
  {
    for (Range r : {Range::Hdr, Range::DolbyVision58}) QCOMPARE(route(r, vk(DisplayState::Hdr)).output, Output::Hdr);
  }
  // Vulkan | SDR, or HDR off | Any HDR | tone-mapped
  void vulkanSdrOrHdrOff()
  {
    for (Range r : {Range::Hdr, Range::DolbyVision58}) {
      QCOMPARE(route(r, vk(DisplayState::Sdr)).output, Output::ToneMappedSdr);
      QCOMPARE(route(r, vk(DisplayState::Hdr, HdrPreference::Off)).output, Output::ToneMappedSdr);
      QCOMPARE(route(r, vk(DisplayState::Unknown)).output, Output::ToneMappedSdr);  // no probe answer yet: safe choice
    }
  }
  // Vulkan | Any | SDR | SDR
  void vulkanSdr()
  {
    for (DisplayState d : {DisplayState::Hdr, DisplayState::Sdr}) QCOMPARE(route(Range::Sdr, vk(d)).output, Output::Sdr);
    QVERIFY(route(Range::Sdr, vk(DisplayState::Hdr)).reason.contains("reference white"));
  }
  // Vulkan | Any | DV 7 | base layer as HDR10; prompt offers the transcode
  void vulkanDolbyVision7()
  {
    Route noTranscode = route(Range::DolbyVision7, vk(DisplayState::Hdr));
    QCOMPARE(noTranscode.output, Output::Hdr);
    QVERIFY(noTranscode.baseLayerOnly);
    QCOMPARE(route(Range::DolbyVision7, vk(DisplayState::Sdr)).output, Output::ToneMappedSdr);
    Route withTranscode = route(Range::DolbyVision7, vk(DisplayState::Hdr, HdrPreference::Auto, true));
    QCOMPARE(withTranscode.output, Output::Prompt);
    QCOMPARE(withTranscode.options, (QList<Option>{Option::PlayBaseLayer, Option::TranscodeHdr10, Option::TranscodeSdr, Option::Cancel}));
  }
  // D66: DisplayCaps' "no" (its reason and finding) is in the route's reason: the log, the overlay and the prompt.
  void displayCapsReasonInRoutes()
  {
    System sdr = vk(DisplayState::Sdr);
    sdr.displayWhy = "DisplayCaps: HDR is off in the compositor (HDR_AVAILABLE_NOT_ENABLED)";
    const Route hdr10 = route(Range::Hdr, sdr);
    QCOMPARE(hdr10.output, Output::ToneMappedSdr);
    QCOMPARE(hdr10.reason, QString("HDR10/HLG, display not in HDR (DisplayCaps: HDR is off in the compositor (HDR_AVAILABLE_NOT_ENABLED)): tone-mapped"));
    System sdrTranscode = sdr;
    sdrTranscode.serverTranscode = true;
    const Route dv7 = route(Range::DolbyVision7, sdrTranscode);
    QCOMPARE(dv7.output, Output::Prompt);
    QVERIFY(dv7.reason.endsWith(", display not in HDR (DisplayCaps: HDR is off in the compositor (HDR_AVAILABLE_NOT_ENABLED))"));
    QVERIFY(route(Range::DolbyVision7, sdr).reason.endsWith("tone-mapped (DisplayCaps: HDR is off in the compositor (HDR_AVAILABLE_NOT_ENABLED))"));
    // Without DisplayCaps' answer every reason stays as in 1.0 (decision parity).
    QCOMPARE(route(Range::Hdr, vk(DisplayState::Sdr)).reason, QString("HDR10/HLG, display not in HDR: tone-mapped"));
    System dv7Plain = vk(DisplayState::Sdr);
    dv7Plain.serverTranscode = true;
    QCOMPARE(route(Range::DolbyVision7, dv7Plain).reason, QString("Dolby Vision 7: only the HDR10 base layer plays locally"));
    // An HDR display, or a display state the probe gave, ignores a stale reason.
    System hdrDisp = vk(DisplayState::Hdr);
    hdrDisp.displayWhy = sdr.displayWhy;
    QVERIFY(!route(Range::Hdr, hdrDisp).reason.contains("DisplayCaps"));
  }
  // OpenGL fallback | Any | SDR, HDR10, HLG | tone-mapped by upstream's renderer
  void openGlBasic()
  {
    QCOMPARE(route(Range::Sdr, gl()).output, Output::Sdr);
    QCOMPARE(route(Range::Hdr, gl()).output, Output::ToneMappedSdr);
  }
  // OpenGL fallback | Any | DV 5 or 8 | capability prompt, with only the options this system has
  void openGlDolbyVision()
  {
    Route bare = route(Range::DolbyVision58, gl());
    QCOMPARE(bare.output, Output::Prompt);
    QCOMPARE(bare.options, (QList<Option>{Option::PlayAnyway, Option::Cancel}));
    Route full = route(Range::DolbyVision58, gl(true, true));
    QCOMPARE(full.options, (QList<Option>{Option::PlayAnyway, Option::TranscodeHdr10, Option::TranscodeSdr, Option::SwitchToVulkan, Option::Cancel}));
    QCOMPARE(route(Range::DolbyVision7, gl()).output, Output::Prompt);
    QCOMPARE(route(Range::DolbyVisionUnknown, gl()).output, Output::Prompt);
  }
  void displayClassification()
  {
    QCOMPARE(hdrForTransfer("st2084_pq"), DisplayInfo::Hdr::Yes);
    QCOMPARE(hdrForTransfer("hlg"), DisplayInfo::Hdr::Yes);
    QCOMPARE(hdrForTransfer("srgb"), DisplayInfo::Hdr::No);
    QCOMPARE(hdrForTransfer("gamma22"), DisplayInfo::Hdr::No);
    QCOMPARE(hdrForTransfer(""), DisplayInfo::Hdr::Unknown);
    // KWin: HDR on is gamma22 with headroom (max 800, reference 200); HDR off is max = reference.
    QCOMPARE(hdrForTransfer("gamma22", 800, 200), DisplayInfo::Hdr::Yes);
    QCOMPARE(hdrForTransfer("gamma22", 300, 200), DisplayInfo::Hdr::Yes);
    QCOMPARE(hdrForTransfer("gamma22", 200, 200), DisplayInfo::Hdr::No);
    QCOMPARE(hdrForTransfer("gamma22", 250, 200), DisplayInfo::Hdr::No);
    QCOMPARE(hdrForTransfer("srgb", -1, -1), DisplayInfo::Hdr::No);
    QCOMPARE(hdrForTransfer("", 800, 200), DisplayInfo::Hdr::Unknown);
  }
  void rangeFromItem()
  {
    QVariantMap video{{"Type", "Video"}, {"VideoRangeType", "HDR10"}};
    QVariantMap audio{{"Type", "Audio"}};
    QCOMPARE(videoRangeType({{"MediaStreams", QVariantList{audio, video}}}), QString("HDR10"));
    QVariantMap source{{"MediaStreams", QVariantList{QVariantMap{{"Type", "Video"}, {"VideoRangeType", "DOVIWithHDR10"}}}}};
    QCOMPARE(videoRangeType({{"MediaSources", QVariantList{source}}}), QString("DOVIWithHDR10"));
    QVERIFY(videoRangeType({}).isEmpty());
    // PlayerComponent's load metadata (mpvVideoPlayer.js streamdata)
    QVariantMap streamdata{{"metadata", QVariantMap{{"Name", "x"}}}, {"icefinMediaSource", source}};
    QCOMPARE(videoRangeType(streamdata), QString("DOVIWithHDR10"));
    QVariantMap itemOnly{{"metadata", QVariantMap{{"MediaStreams", QVariantList{video}}}}, {"icefinMediaSource", QVariant()}};
    QCOMPARE(videoRangeType(itemOnly), QString("HDR10"));
  }
  void rendererChoice()
  {
    QCOMPARE(rendererChoiceFrom("vulkan"), RendererChoice::Vulkan);
    QCOMPARE(rendererChoiceFrom("opengl"), RendererChoice::OpenGl);
    QCOMPARE(rendererChoiceFrom("auto"), RendererChoice::Auto);
    QCOMPARE(rendererChoiceFrom(""), RendererChoice::Auto);
    // Auto takes Vulkan only once video plays there (5.3); an explicit Vulkan needs a usable GPU.
    QVERIFY(!useVulkan(RendererChoice::Auto, true, false));
    QVERIFY(useVulkan(RendererChoice::Auto, true, true));
    QVERIFY(!useVulkan(RendererChoice::Auto, false, true));
    QVERIFY(useVulkan(RendererChoice::Vulkan, true, false));
    QVERIFY(!useVulkan(RendererChoice::Vulkan, false, false));
    QVERIFY(!useVulkan(RendererChoice::OpenGl, true, true));
    QVERIFY(!autoPicksVulkan());   // until the 5.8 parity checks
    QVERIFY(!vulkanHdrOutput());   // until 5.4/5.5
  }
  void deviceExtensions()
  {
    const QList<QByteArray> all{"VK_KHR_swapchain", "VK_KHR_external_memory_fd", "VK_KHR_external_semaphore_fd",
                                "VK_EXT_external_memory_dma_buf", "VK_EXT_image_drm_format_modifier", "VK_EXT_hdr_metadata",
                                "VK_KHR_video_queue", "VK_KHR_video_decode_queue", "VK_KHR_video_decode_h265", "VK_EXT_something_else"};
    const auto on13 = pickDeviceExtensions(all, VK_API_VERSION_1_3);
    QVERIFY(on13.contains("VK_KHR_swapchain"));
    QVERIFY(on13.contains("VK_EXT_image_drm_format_modifier"));
    QVERIFY(on13.contains("VK_KHR_video_decode_h265"));
    QVERIFY(!on13.contains("VK_EXT_something_else"));       // only what Icefin asks for
    QVERIFY(!on13.contains("VK_KHR_video_decode_av1"));      // only what the device has
    const auto on12 = pickDeviceExtensions(all, VK_API_VERSION_1_2);
    QVERIFY(on12.contains("VK_EXT_image_drm_format_modifier"));
    QVERIFY(!on12.contains("VK_KHR_video_queue"));           // Vulkan Video needs 1.3 here
    QVERIFY(!pickDeviceExtensions(all, VK_API_VERSION_1_1).contains("VK_EXT_image_drm_format_modifier"));
    QVERIFY(pickDeviceExtensions({"VK_KHR_video_decode_h264"}, VK_API_VERSION_1_3).isEmpty());  // no swapchain: nothing
    const auto noQueue = pickDeviceExtensions({"VK_KHR_swapchain", "VK_KHR_video_decode_queue"}, VK_API_VERSION_1_3);
    QCOMPARE(noQueue, QList<QByteArray>{"VK_KHR_swapchain"});  // decode needs video_queue
  }
  void mpvTarget()
  {
    auto value = [](const MpvOptions& o, const char* k) { for (const auto& p : o) if (p.first == k) return p.second; return QByteArray(); };
    DisplayInfo kwinHdr;  // KWin 6.6 with HDR on (the user's ultrawide)
    kwinHdr.transfer = "gamma22"; kwinHdr.primaries = "bt2020"; kwinHdr.maxLuminance = 800; kwinHdr.referenceLuminance = 200;
    kwinHdr.minLuminance = 0.005;
    // Untagged SDR output (until 5.4/5.5): the compositor's SDR interpretation, not its HDR description.
    const MpvOptions sdr = mpvTargetOptions(kwinHdr, false);
    QCOMPARE(value(sdr, "target-prim"), QByteArray("bt.709"));
    QCOMPARE(value(sdr, "target-trc"), QByteArray("gamma2.2"));
    QCOMPARE(value(sdr, "target-peak"), QByteArray("auto"));
    // HDR output: the compositor's description.
    const MpvOptions hdr = mpvTargetOptions(kwinHdr, true);
    QCOMPARE(value(hdr, "target-prim"), QByteArray("bt.2020"));
    QCOMPARE(value(hdr, "target-trc"), QByteArray("gamma2.2"));
    QCOMPARE(value(hdr, "target-peak"), QByteArray("800"));
    QCOMPARE(value(hdr, "hdr-reference-white"), QByteArray("200"));
    QCOMPARE(value(hdr, "target-contrast"), QByteArray("160000"));
    DisplayInfo pq;  // a PQ output description, no minimum given
    pq.transfer = "st2084_pq"; pq.primaries = "bt2020"; pq.maxLuminance = 1000; pq.referenceLuminance = 203;
    QCOMPARE(value(mpvTargetOptions(pq, true), "target-trc"), QByteArray("pq"));
    QCOMPARE(value(mpvTargetOptions(pq, true), "target-contrast"), QByteArray("auto"));
    DisplayInfo unknown;  // X11/Gamescope until 5.6
    QCOMPARE(value(mpvTargetOptions(unknown, true), "target-prim"), QByteArray("auto"));
    QCOMPARE(value(mpvTargetOptions(unknown, false), "target-trc"), QByteArray("srgb"));
    QCOMPARE(mpvPrimaries("display_p3"), QByteArray("display-p3"));
    QCOMPARE(mpvTransfer("hlg"), QByteArray("hlg"));
    QVERIFY(mpvTransfer("log_100").isEmpty());
  }
};

QTEST_GUILESS_MAIN(TestRouter)
#include "test_router.moc"
