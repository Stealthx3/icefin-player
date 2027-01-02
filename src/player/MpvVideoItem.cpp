#include "MpvVideoItem.h"
#include "PlayerComponent.h"
#include <MpvController>
#include <QDebug>
#include "icefin/render/VulkanVideo.h"  // ICEFIN-HOOK: video on the Vulkan path (PLAN 5.3)

MpvVideoItem::MpvVideoItem(QQuickItem *parent)
    : MpvAbstractItem(parent)
{
    qDebug() << "MpvVideoItem constructed";
    // Critical: Set vo=libmpv for Qt integration
    Q_EMIT setProperty("vo", "libmpv");
    m_vulkan = Icefin::Render::VulkanVideo::createFor(this, mpvController());  // ICEFIN-HOOK: null on OpenGL (PLAN 5.3)
}

// ICEFIN-HOOK: as a child object it would go after MpvAbstractItem's destructor, and mpv aborts when it is destroyed before its render context
MpvVideoItem::~MpvVideoItem() { delete m_vulkan; }  // ICEFIN-HOOK

// ICEFIN-HOOK: on Vulkan the item draws mpv's frames itself; on OpenGL, MpvQt's framebuffer path as upstream (PLAN 5.3)
QSGNode* MpvVideoItem::updatePaintNode(QSGNode* old, UpdatePaintNodeData* data)  // ICEFIN-HOOK
{  // ICEFIN-HOOK
    return m_vulkan ? m_vulkan->updatePaintNode(old) : MpvAbstractItem::updatePaintNode(old, data);  // ICEFIN-HOOK
}  // ICEFIN-HOOK

void MpvVideoItem::setPlayerComponent(PlayerComponent* player)
{
    qDebug() << "MpvVideoItem::setPlayerComponent called, mpvController():" << mpvController();
    m_player = player;

    // When mpv is ready, give controller to PlayerComponent
    connect(this, &MpvAbstractItem::ready, this, [this]() {
        qDebug() << "MpvVideoItem ready() signal fired!";
        if (m_player && mpvController()) {
            qDebug() << "Setting mpv controller and initializing";
            m_player->setMpvController(mpvController());
            m_player->initializeMpv();
        } else {
            qWarning() << "ready() fired but m_player:" << m_player << "mpvController():" << mpvController();
        }
    });

    // Check if already ready
    if (mpvController()) {
        qDebug() << "MpvVideoItem already ready, initializing now";
        m_player->setMpvController(mpvController());
        m_player->initializeMpv();
    } else {
        qDebug() << "MpvVideoItem not ready yet, waiting for ready() signal";
    }
}
