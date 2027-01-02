// Icefin: the renderer choice and the shared Vulkan device (PLAN 5.1, SPEC "Rendering, playback routing and HDR" §1).
//
// Qt Quick runs on Vulkan or on the OpenGL fallback. On Vulkan, Icefin creates the one VkDevice that Qt Quick and,
// from 5.2, libplacebo share: every supported core feature enabled explicitly (libplacebo assumes some without
// checking) and the extensions both need, then hands it to the window with QQuickGraphicsDevice::fromDeviceObjects.
// The device is created from the window's own Vulkan instance (Qt's default instance), so nothing else changes in how
// the window is set up.
//
// Until the Vulkan video item exists (5.3), video plays only on the OpenGL path: Auto keeps OpenGL, the Vulkan choice
// is for development and hardware checks (the UI runs on Vulkan, video doesn't show), and the router keeps treating
// the system as the OpenGL fallback (vulkanVideoPath()).
#pragma once
#include <QString>
#include <QVariantMap>
#include <QList>
#include <QByteArray>
#include <vulkan/vulkan.h>

class QQuickWindow;
class QVulkanInstance;

namespace Icefin::Render
{
enum class RendererChoice { Auto, Vulkan, OpenGl };
// main.icefin_renderer: "auto" (default), "vulkan", "opengl"; anything else is Auto.
RendererChoice rendererChoiceFrom(const QString& setting);
// The decision itself: Auto takes Vulkan only once the Vulkan video path exists; an explicit Vulkan choice needs a
// usable Vulkan GPU; anything else is OpenGL.
bool useVulkan(RendererChoice choice, bool vulkanUsable, bool videoPath);
// True when video plays on the Vulkan path: this build has the patched libmpv (5.2) and the Vulkan video item (5.3).
bool vulkanVideoPath();
// Whether Auto may pick Vulkan. Off until the parity checks against stock mpv gpu-next pass on the HTPC (5.8, D23);
// until then the Vulkan path is the explicit "Vulkan (experimental)" choice.
bool autoPicksVulkan();
// Whether the Vulkan path can output HDR yet (the HDR encode pass and surface tagging, 5.4/5.5). Until then the
// router treats the display as SDR there and libplacebo tone-maps.
bool vulkanHdrOutput();
// Reads the setting, probes Vulkan when it matters, and calls QQuickWindow::setGraphicsApi. Call after the
// QGuiApplication exists and before the main window is created.
void chooseGraphicsApi();

// The OpenGL fallback (PLAN 5.7). Vulkan can pass the startup probe and still fail while the window comes up: the
// shared device can't be made, Qt's scene graph reports an error or runs on a device of its own, or mpv's Vulkan
// render context fails. Any of these calls fallBackToOpenGl(): it records why (vulkan-fallback.json next to the
// settings), and restarts the app, which then starts on OpenGL (upstream's MpvQt path). Later starts stay on OpenGL
// until the Renderer setting is changed or the app version changes, so a broken driver can't cause a restart loop.
// ICEFIN_VULKAN_FAIL=device|mpv simulates a failure (tests).
void fallBackToOpenGl(const QString& reason);
// Non-empty when this start uses OpenGL because Vulkan failed before: the recorded reason.
QString vulkanFallbackReason();
// A usable Vulkan GPU exists (probed once, then cached): on OpenGL, the capability prompt can offer to switch (6.7).
bool vulkanUsable();
// Quits and starts the app again with the same command line, after this process has gone (5.7; also the
// capability prompt's "switch to Vulkan", 6.7). Inside the Flatpak the new instance gets a sandbox of its own.
void restartApp(const QString& why);
// On Vulkan, for the end of main(): once main() has returned and its QApplication is gone, the process ends without the
// libraries' static destructors. Qt WebEngine 6.11 (the Flatpak's) keeps a QOffscreenSurface in a static there, whose
// destructor uses the thread data Qt Core has freed by then, and crashed at each quit. Nothing of IceFin's needs them.
void skipStaticDestructors();

class VulkanDevice
{
public:
  static VulkanDevice& instance();
  // On the Vulkan backend: creates the shared device from the window's Vulkan instance and hands it to the window.
  // Call before the window's scene graph starts (QQmlApplicationEngine::objectCreated). False if the window isn't on
  // Vulkan or the device couldn't be made; Qt then creates its own device and the UI still runs.
  bool attach(QQuickWindow* window);
  bool ready() const { return m_device != VK_NULL_HANDLE; }
  // For logs, the Hardware page and tests: {device, driver, api, extensions[], features{...}}.
  QVariantMap info() const { return m_info; }

  // For libplacebo (5.2): the device, its queue, and exactly what was enabled.
  VkInstance vkInstance() const { return m_instance; }
  VkPhysicalDevice physicalDevice() const { return m_physical; }
  VkDevice device() const { return m_device; }
  uint32_t queueFamily() const { return m_family; }
  const VkPhysicalDeviceFeatures2* features() const { return &m_features; }
  const QList<QByteArray>& extensions() const { return m_extensions; }

private:
  VulkanDevice() = default;
  bool create(QVulkanInstance* inst);
  QVulkanInstance* m_ownInstance = nullptr;  // when the window had none yet (it lives as long as the app)
  VkInstance m_instance = VK_NULL_HANDLE;
  VkPhysicalDevice m_physical = VK_NULL_HANDLE;
  VkDevice m_device = VK_NULL_HANDLE;
  uint32_t m_family = 0;
  VkPhysicalDeviceFeatures2 m_features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
  VkPhysicalDeviceVulkan11Features m_f11{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES};
  VkPhysicalDeviceVulkan12Features m_f12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
  VkPhysicalDeviceVulkan13Features m_f13{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
  QList<QByteArray> m_extensions;
  QList<const char*> m_extensionPtrs;
  QVariantMap m_info;
};

// Device extensions the shared device enables when present, in order: Qt needs the swapchain; libplacebo and the
// video path use the rest (DMA-BUF import of hardware-decoded frames, external semaphores, HDR metadata, push
// descriptors, Vulkan Video). minApi: the device API version an extension's dependencies need here.
struct WantedExtension { const char* name; uint32_t minApi; bool required; };
QList<WantedExtension> wantedDeviceExtensions();
// The extensions to enable from what the device offers, honouring minApi; empty if a required one is missing.
QList<QByteArray> pickDeviceExtensions(const QList<QByteArray>& available, uint32_t deviceApi);
}
