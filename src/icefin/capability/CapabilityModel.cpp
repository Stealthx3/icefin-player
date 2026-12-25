#include "CapabilityModel.h"
#include "icefin/display/DisplayCapsHdr.h"
#include <QCoreApplication>
#include <QDebug>
#include <QGuiApplication>
#include <QScreen>
#include <QWindow>
#include <cmath>
#include <QQuickWindow>
#include <QSGRendererInterface>
#include "icefin/gpu/HardwareComponent.h"
#include "icefin/gpu/Hwdec.h"
#include "icefin/render/Compositing.h"
#include "icefin/render/HdrCapabilityProbe.h"
#include "icefin/render/RouterComponent.h"
#include "icefin/render/VulkanDevice.h"
#include <MpvController>
#include "settings/SettingsComponent.h"

namespace Icefin::Capability
{
using namespace Icefin::Render;

static const QList<Range> kRanges{Range::Sdr, Range::Hdr, Range::DolbyVision58, Range::DolbyVision7, Range::DolbyVisionUnknown};

System routerSystem(const Inputs& in)
{
  System s;
  s.renderer = in.vulkanRenderer && in.vulkanVideoPath ? Renderer::Vulkan : Renderer::OpenGlFallback;
  // "Switch to Vulkan" is an option only when this start is on OpenGL by choice, not because Vulkan failed (5.7).
  s.vulkanAvailable = s.renderer == Renderer::OpenGlFallback && in.vulkanVideoPath && in.vulkanUsable && in.vulkanFallback.isEmpty();
  const QString hdr = in.display.value("hdr").toString();
  // On the Vulkan path the display counts as HDR only when that path outputs HDR (5.5/5.6); otherwise libplacebo
  // tone-maps there.
  if (hdr == "yes") s.display = s.renderer != Renderer::Vulkan || in.hdrOutput ? DisplayState::Hdr : DisplayState::Sdr;
  else if (hdr == "no") s.display = DisplayState::Sdr;
  else s.display = DisplayState::Unknown;
  // D66: DisplayCaps' "no" for a measured sink carries its reason and finding to the router (combineDisplay sets them).
  if (hdr == "no" && in.display.value("source").toString() == "displaycaps") {
    const QString reason = in.display.value("reason").toString(), finding = in.display.value("finding").toString();
    s.displayWhy = "DisplayCaps: " + (reason.isEmpty() ? QString("no HDR on this path") : reason) + (finding.isEmpty() ? QString() : " (" + finding + ")");
  }
  s.hdr = in.hdrSetting == "off" ? HdrPreference::Off : HdrPreference::Auto;
  s.serverTranscode = true;  // the page drops the transcode options when the user's policy forbids them
  return s;
}

QVariantMap snapshot(const Inputs& in)
{
  const System sys = routerSystem(in);
  QVariantMap video;
  for (Range r : kRanges) {
    const Route rt = route(r, sys);
    QStringList opts;
    for (Option o : rt.options) opts << optionId(o);
    video[rangeName(r)] = QVariantMap{{"output", outputName(rt.output)}, {"reason", rt.reason},
                                      {"baseLayerOnly", rt.baseLayerOnly}, {"options", opts}};
  }
  return {
    {"renderer", QVariantMap{{"api", in.vulkanRenderer ? "vulkan" : "opengl"},
                             {"videoPath", sys.renderer == Renderer::Vulkan},
                             {"vulkanAvailable", sys.vulkanAvailable},
                             {"vulkanFallback", in.vulkanFallback},
                             {"gl", in.gl},
                             {"compositor", in.compositor},
                             {"hdrOutput", in.hdrOutput}}},
    {"display", in.display},
    {"hdrSetting", in.hdrSetting},
    {"video", video},
    {"decoders", QVariantMap{{"samples", in.selfTest.value("samples")}, {"transcode", in.selfTest.value("transcode")},
                             {"selfTestTime", in.selfTest.value("time")}, {"hwdec", in.hwdecSetting},
                             {"interop", in.hwdecInterop}, {"current", in.hwdecCurrent}}},
    {"audio", in.sink},
    {"versions", in.versions},
    {"screen", in.screen},
  };
}

QVariantMap couchDisplay(const QVariantMap& screen)
{
  if (screen.value("gamescope").toBool()) return {{"couch", true}, {"reason", "gamescope"}};
  const double inches = screen.value("diagonalInches").toDouble();
  if (inches >= 40.0) return {{"couch", true}, {"reason", QString("display %1 in").arg(std::lround(inches))}};
  return {{"couch", false}, {"reason", inches > 0 ? QString("display %1 in").arg(std::lround(inches)) : QString("display size unknown")}};
}

QVariantMap themeView(const QVariantMap& s)
{
  const QVariantMap renderer = s.value("renderer").toMap();
  const QVariantMap video = s.value("video").toMap();
  const QVariantMap audio = s.value("audio").toMap();
  auto out = [&](Range r) { return video.value(rangeName(r)).toMap().value("output").toString(); };
  return {
    {"renderer", renderer.value("api")},
    {"hdr", QVariantMap{{"display", s.value("display").toMap().value("hdr", "unknown")}, {"output", renderer.value("hdrOutput", false)}}},
    // How each kind of source plays here: "SDR", "tone-mapped SDR", "HDR output" or "capability prompt".
    {"video", QVariantMap{{"sdr", out(Range::Sdr)}, {"hdr10", out(Range::Hdr)}, {"hlg", out(Range::Hdr)},
                          {"dolbyVision58", out(Range::DolbyVision58)}, {"dolbyVision7", out(Range::DolbyVision7)}}},
    {"audio", QVariantMap{{"receiver", audio.value("valid").toBool()}, {"passthrough", audio.value("codecs").toStringList()},
                          {"channels", audio.value("lpcmChannels").toInt()}}},
    {"decoders", QVariantMap{{"serverConverts", s.value("decoders").toMap().value("transcode").toStringList()}}},
    // Couch Mode's detection: is this a TV across the room (and why). The setting itself is the page's to read.
    {"couch", couchDisplay(s.value("screen").toMap())},
  };
}

QString rendererSummary(const QVariantMap& s)
{
  const QVariantMap r = s.value("renderer").toMap();
  if (r.value("api") != "vulkan") {
    const QString why = r.value("vulkanFallback").toString();
    const QString glx = r.value("gl") == "glx" ? QString(", GLX: hardware frames copied") : QString();
    return why.isEmpty() ? "OpenGL (fallback" + glx + ")" : "OpenGL (fallback: Vulkan failed: " + why + glx + ")";
  }
  const QVariantMap c = r.value("compositor").toMap();
  QStringList parts;
  if (!r.value("videoPath").toBool()) parts << "no Vulkan video path";
  else if (c.value("active").toBool()) {
    parts << "compositor";
    parts << (r.value("hdrOutput").toBool() ? c.value("output").toString().toUpper() + " output" : QString("SDR output"));
  } else {
    parts << "direct (" + c.value("reason").toString() + ")";
  }
  return "Vulkan (" + parts.join(", ") + ")";
}

CapabilityModel& CapabilityModel::instance()
{
  static CapabilityModel* m = new CapabilityModel;  // lives as long as the app; components refer to it
  return *m;
}

void CapabilityModel::setMpv(MpvController* mpv)
{
  if (!mpv || m_mpv == mpv) return;
  m_mpv = mpv;
  QMetaObject::invokeMethod(this, &CapabilityModel::refresh, Qt::QueuedConnection);
}

void CapabilityModel::setSink(const QVariantMap& sink)
{
  if (sink == m_sink) return;
  m_sink = sink;
  refresh();
}

void CapabilityModel::attach()
{
  connect(&HdrCapabilityProbe::instance(), &HdrCapabilityProbe::changed, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  connect(&RouterComponent::Get(), &RouterComponent::compositorChanged, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  connect(&Gpu::HardwareComponent::Get(), &Gpu::HardwareComponent::finished, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  connect(&SettingsComponent::Get(), &SettingsComponent::sectionValueUpdate, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  // Couch Mode's detection follows the window to another display.
  connect(qApp, &QGuiApplication::screenAdded, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  connect(qApp, &QGuiApplication::screenRemoved, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  connect(qApp, &QGuiApplication::primaryScreenChanged, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  for (QWindow* w : QGuiApplication::topLevelWindows())
    connect(w, &QWindow::screenChanged, this, &CapabilityModel::refresh, Qt::QueuedConnection);
  QMetaObject::invokeMethod(this, &CapabilityModel::refresh, Qt::QueuedConnection);
}

Inputs CapabilityModel::gather() const
{
  Inputs in;
  in.vulkanRenderer = QQuickWindow::graphicsApi() == QSGRendererInterface::Vulkan;
  in.vulkanVideoPath = vulkanVideoPath();
  in.vulkanFallback = vulkanFallbackReason();
  in.gl = Gpu::glIntegration();
  in.vulkanUsable = in.vulkanRenderer || (in.vulkanVideoPath && vulkanUsable());
  in.compositor = compositorState().toMap();
  in.hdrOutput = vulkanHdrOutput();
  const QVariantMap probeDisplay = HdrCapabilityProbe::instance().current().toMap();
  const QString env = qEnvironmentVariable("ICEFIN_HDR_OUTPUT");
  const QVariant hs = SettingsComponent::Get().value(SETTINGS_SECTION_MAIN, "icefin_hdr_output");
  in.hdrSetting = !env.isEmpty() ? env : hs.isValid() && !hs.toString().isEmpty() ? hs.toString() : QString("auto");
  in.selfTest = Gpu::HardwareComponent::Get().results();
  in.hwdecSetting = SettingsComponent::Get().value(SETTINGS_SECTION_VIDEO, "hardwareDecoding").toString();
  in.sink = m_sink;
  in.versions = {{"icefin", QCoreApplication::applicationVersion()}, {"qt", QString::fromLatin1(qVersion())}};
  // The window's display (the first visible top-level window's), else the primary one.
  QScreen* scr = nullptr;
  for (QWindow* w : QGuiApplication::topLevelWindows())
    if (w->isVisible() && w->screen()) { scr = w->screen(); break; }
  if (!scr) scr = QGuiApplication::primaryScreen();
  const bool gamescope = qEnvironmentVariableIsSet("GAMESCOPE_WAYLAND_DISPLAY") || qEnvironmentVariable("SteamGamepadUI") == "1"
                         || qEnvironmentVariable("SteamDeck") == "1";
  if (scr) {
    const QSizeF mm = scr->physicalSize();
    // Some outputs report nothing, or a placeholder (a few mm, or a size from an aspect ratio): only trust a real size.
    const double inches = mm.width() > 100 && mm.height() > 50 ? std::hypot(mm.width(), mm.height()) / 25.4 : 0.0;
    in.screen = {{"name", scr->name()}, {"diagonalInches", std::round(inches * 10) / 10}, {"gamescope", gamescope},
                 {"width", scr->size().width()}, {"height", scr->size().height()}, {"dpr", scr->devicePixelRatio()}};
  } else {
    in.screen = {{"gamescope", gamescope}};
  }
  // 2.0 step 5 (D66): DisplayCaps decides HDR for a measured sink on the Wayland colour-managed path; else the probe.
  in.display = Display::displayFor(probeDisplay, scr ? scr->name() : QString(),
                                   QGuiApplication::platformName().startsWith("wayland"), gamescope);
  if (m_mpv) {
    in.hwdecInterop = m_mpv->getProperty("hwdec-interop").toString();
    in.hwdecCurrent = m_mpv->getProperty("hwdec-current").toString();
    for (const char* p : {"mpv-version", "ffmpeg-version", "libplacebo-version", "libass-version"})
      in.versions[QString::fromLatin1(p).remove("-version")] = m_mpv->getProperty(p).toString();
  }
  return in;
}

System CapabilityModel::system() { return routerSystem(gather()); }

QVariantMap CapabilityModel::current()
{
  refresh();
  return m_last;
}

void CapabilityModel::refresh()
{
  QVariantMap s = snapshot(gather());
  s["theme"] = themeView(s);
  if (s == m_last) return;
  const bool first = m_last.isEmpty();
  m_last = s;
  if (first) qInfo().noquote() << "Icefin capabilities:" << rendererSummary(s);
  Q_EMIT changed(s);
}
}
