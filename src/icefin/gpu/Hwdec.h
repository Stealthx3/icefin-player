// Icefin: hardware decoding choices and renderer name (PLAN 4.2, SPEC "GPU acceleration and display").
//
// Icefin's settings description replaces upstream's video.hardwareDecoding choices (SettingsMerge: a value with the
// same key replaces upstream's) with: Auto (mpv auto-safe, default), VA-API, NVDEC, Vulkan, Copy, Off.
// Upstream's saved values still work: enabled -> Auto, copy -> Copy, disabled -> Off, osx_compat -> Auto.
#pragma once
#include <QString>

namespace Icefin::Gpu
{
// mpv "hwdec" value for a hardwareDecoding setting value (unknown values -> auto-safe). Auto takes the copy path
// (auto-copy-safe) wherever zero-copy frames are known to show a blank picture with sound, and logs why:
//  - an NVIDIA GPU while Qt Quick runs on OpenGL: NVDEC's zero-copy CUDA frames reach mpv's OpenGL renderer as a
//    blank picture there (NVIDIA workstation, Plasma Wayland, Flatpak, 2026-11-09);
//  - Qt's OpenGL on GLX (xcb, so X11 and Gamescope's XWayland): mpv's VA-API interop needs EGL; without it AMD showed a
//    black picture with sound in Gamescope. applyGlEnv() asks for EGL; this covers EGL failing or the user's xcb_glx.
// An explicit VA-API or NVDEC choice keeps its decoder but takes the same copy path there (vaapi-copy, nvdec-copy):
// the choice alone used to skip both rules, keeping zero-copy where it shows a blank picture. Found 2026-12-28 while
// looking into a black picture with sound on a Deck in game mode (the cause on that device isn't confirmed yet).
// Vulkan is kept as chosen (it doesn't go through mpv's OpenGL interop).
QString hwdecFor(const QString& setting);
QString hwdecFor(const QString& setting, bool autoNeedsCopy);
// Before QApplication (ICEFIN-HOOK in main.cpp): EGL instead of GLX for Qt's xcb OpenGL contexts, unless the user set
// QT_XCB_GL_INTEGRATION. mpv's VA-API interop through the render API needs EGL. Measured on the HTPC under Gamescope's
// XWayland (PLAN 4.5, #27): zero-copy vaapi with EGL. Lost once to a stale-branch merge (#18), which showed as a
// black picture with sound on AMD in Gamescope; hwdec_setting.py now checks the app runs EGL on xcb. Qt tries GLX
// next if EGL can't start. No effect on Wayland or on the Vulkan path.
void applyGlEnv();
// The OpenGL window system Qt Quick's contexts use: "egl", "glx", or empty (Vulkan, no context yet, or another
// platform). Read from Qt's global share context, which Qt WebEngine creates before the window.
QString glIntegration();
// mpv "gpu-hwdec-interop" value for the render context (set before it's created). An explicit VA-API choice loads
// the VA-API interop up front without probing, as mpv's --gpu-hwdec-interop=vaapi does: the probing load-all (Auto)
// skips a driver mpv thinks emulated, such as nvidia-vaapi-driver, so a user who picks VA-API on NVIDIA got
// software decoding (NVIDIA workstation, Flatpak, 2026-11-11). Everything else stays "auto" (load all, probing).
QString interopFor(const QString& setting);
// A hardwareDecoding change made while a video plays waits for the next load: switching mpv's decoder under the
// running render path left the picture white (NVIDIA workstation, OpenGL, 2026-11-09). PlayerComponent::queueMedia opens a
// HwdecLoadScope around its settings refresh, so a load always applies the setting.
struct HwdecLoadScope
{
  HwdecLoadScope();
  ~HwdecLoadScope();
};
// True if the hwdec property should not change now: not during a load, a video is playing, and the value differs.
bool deferHwdecChange(bool playing, const QString& current, const QString& next);

// True if a DRM card under sysRoot has PCI vendor 0x10de (NVIDIA).
bool hasNvidiaGpu(const QString& sysRoot = "/sys");
// Icefin value for an upstream value saved before Icefin's choices (enabled -> auto, disabled -> off, osx_compat -> auto);
// empty if the value is already one of Icefin's.
QString migratedSetting(const QString& setting);
// What the debug overlay prints for the UI renderer: "Vulkan" or "OpenGL (fallback)", from Qt Quick's graphics API.
QString rendererName();
}
