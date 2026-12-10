// SPDX-License-Identifier: GPL-3.0-or-later
// Efon Linux adaptation: native behind-window material for the ported Vorssaint contour.
#include <QObject>
#include <QPointer>
#include <QWindow>
#include <QPainterPath>
#include <QRegion>
#include <QTimer>
#include <QEvent>
#include <QQmlExtensionPlugin>
#include <qqml.h>
#include <KWindowEffects>
#include <QJsonObject>
#include "archive.h"
#include "power.h"
#include <algorithm>
#include "indicators.h"
#include "launcher.h"
#include "terminal.h"
#include "tools.h"
#include "webpreview.h"
#include <algorithm>
#include <cmath>

class WindowMaterial : public QObject {
    Q_OBJECT
    Q_PROPERTY(QWindow* targetWindow READ targetWindow WRITE setTargetWindow NOTIFY targetWindowChanged)
    Q_PROPERTY(QRectF surfaceRect READ surfaceRect WRITE setSurfaceRect NOTIFY surfaceRectChanged)
    Q_PROPERTY(qreal radius READ radius WRITE setRadius NOTIFY radiusChanged)
    Q_PROPERTY(qreal topRadius READ topRadius WRITE setTopRadius NOTIFY topRadiusChanged)
    Q_PROPERTY(QRectF secondaryRect READ secondaryRect WRITE setSecondaryRect NOTIFY secondaryRectChanged)
    Q_PROPERTY(qreal secondaryRadius READ secondaryRadius WRITE setSecondaryRadius NOTIFY secondaryRadiusChanged)
    Q_PROPERTY(bool glassEnabled READ glassEnabled WRITE setGlassEnabled NOTIFY glassEnabledChanged)
    Q_PROPERTY(bool blurAvailable READ blurAvailable NOTIFY blurAvailableChanged)
public:
    explicit WindowMaterial(QObject* parent = nullptr) : QObject(parent) {}
    ~WindowMaterial() override {
        if (m_window) {
            KWindowEffects::enableBlurBehind(m_window, false);
            KWindowEffects::enableBackgroundContrast(m_window, false);
            m_window->setMask(QRegion());
        }
    }
    QWindow* targetWindow() const { return m_window; }
    QRectF surfaceRect() const { return m_rect; }
    qreal radius() const { return m_radius; }
    qreal topRadius() const { return m_topRadius; }
    QRectF secondaryRect() const { return m_secondaryRect; }
    qreal secondaryRadius() const { return m_secondaryRadius; }
    bool glassEnabled() const { return m_enabled; }
    bool blurAvailable() const { return m_available; }
    void setTargetWindow(QWindow* value) {
        if (m_window == value) return;
        if (m_window) {
            m_window->removeEventFilter(this);
            disconnect(m_window, nullptr, this, nullptr);
        }
        m_window = value;
        m_lastRegion = QRegion();
        m_forceReapply = true;
        if (m_window) {
            m_window->installEventFilter(this);
            connect(m_window, &QWindow::visibleChanged, this, [this](bool vis) {
                if (vis) {
                    m_forceReapply = true;
                    scheduleSettleReapply();
                } else {
                    m_lastRegion = QRegion();
                }
                schedule();
            });
            connect(m_window, &QWindow::widthChanged, this, [this] { m_forceReapply = true; schedule(); });
            connect(m_window, &QWindow::heightChanged, this, [this] { m_forceReapply = true; schedule(); });
        }
        emit targetWindowChanged(); schedule();
    }
    bool eventFilter(QObject* watched, QEvent* event) override {
        if (watched == m_window && event) {
            switch (event->type()) {
            case QEvent::Expose:
            case QEvent::Show:
            case QEvent::Resize:
            case QEvent::PlatformSurface:
                m_forceReapply = true;
                scheduleSettleReapply();
                schedule();
                break;
            default:
                break;
            }
        }
        return QObject::eventFilter(watched, event);
    }
    void setSurfaceRect(const QRectF& value) {
        if (m_rect == value) return;
        m_rect = value; emit surfaceRectChanged(); schedule();
    }
    void setRadius(qreal value) {
        value = std::max(qreal(0), value);
        if (qFuzzyCompare(m_radius, value)) return;
        m_radius = value; emit radiusChanged(); schedule();
    }
    void setTopRadius(qreal value) {
        value = value < 0 ? qreal(-1) : value;
        if (qFuzzyCompare(m_topRadius + 2.0, value + 2.0)) return;
        m_topRadius = value; emit topRadiusChanged(); schedule();
    }
    void setSecondaryRect(const QRectF& value) {
        if (m_secondaryRect == value) return;
        m_secondaryRect = value; emit secondaryRectChanged(); schedule();
    }
    void setSecondaryRadius(qreal value) {
        value = std::max(qreal(0), value);
        if (qFuzzyCompare(m_secondaryRadius, value)) return;
        m_secondaryRadius = value; emit secondaryRadiusChanged(); schedule();
    }
    void setGlassEnabled(bool value) {
        if (m_enabled == value) return;
        m_enabled = value; emit glassEnabledChanged(); schedule();
    }
signals:
    void targetWindowChanged();
    void surfaceRectChanged();
    void radiusChanged();
    void topRadiusChanged();
    void secondaryRectChanged();
    void secondaryRadiusChanged();
    void glassEnabledChanged();
    void blurAvailableChanged();
private:
    void scheduleSettleReapply() {
        if (m_settlePending) return;
        m_settlePending = true;
        QTimer::singleShot(35, this, [this] {
            m_settlePending = false;
            m_forceReapply = true;
            apply();
        });
    }
    void schedule() {
        if (m_window && m_window->isVisible() && m_window->isExposed()) {
            apply();
        }
        if (m_pending) return;
        m_pending = true;
        QTimer::singleShot(0, this, [this] { m_pending = false; apply(); });
    }
    void apply() {
        if (!m_window || !m_window->isVisible()) return;
        if (!std::isfinite(m_rect.x()) || !std::isfinite(m_rect.y())
            || !std::isfinite(m_rect.width()) || !std::isfinite(m_rect.height()) || !std::isfinite(m_radius)) return;
        if (m_rect.isEmpty() || m_rect.width() <= 0 || m_rect.height() <= 0) {
            // An empty QRegion() clears input mask (capturing full window!); an off-surface 1x1 rect keeps it click-through.
            const QRegion emptyMask(QRect(-1, -1, 1, 1));
            if (m_forceReapply || m_lastRegion != emptyMask) {
                if (m_forceReapply && m_window->mask() == emptyMask) {
                    m_window->setMask(QRegion(QRect(-2, -2, 1, 1)));
                }
                m_window->setMask(emptyMask);
                m_window->requestUpdate();
                m_lastRegion = emptyMask;
                m_forceReapply = false;
            }
            KWindowEffects::enableBlurBehind(m_window, false);
            KWindowEffects::enableBackgroundContrast(m_window, false);
            if (m_available) { m_available = false; emit blurAvailableChanged(); }
            return;
        }
        auto addContour = [](QPainterPath &path, const QRectF &r, qreal topR, qreal botR) {
            const qreal maxR = std::min(r.width() / 2, r.height() / 2);
            topR = std::clamp(topR, qreal(0), maxR);
            botR = std::clamp(botR, qreal(0), maxR);
            if (std::abs(topR - botR) < 0.01) {
                path.addRoundedRect(r, botR, botR);
                return;
            }
            if (topR + botR > r.height()) {
                botR = std::max(qreal(0), r.height() - topR);
            }
            path.moveTo(r.left() + topR, r.top());
            path.lineTo(r.right() - topR, r.top());
            if (topR > 0.01) path.arcTo(r.right() - 2 * topR, r.top(), 2 * topR, 2 * topR, 90, -90);
            path.lineTo(r.right(), r.bottom() - botR);
            if (botR > 0.01) path.arcTo(r.right() - 2 * botR, r.bottom() - 2 * botR, 2 * botR, 2 * botR, 0, -90);
            path.lineTo(r.left() + botR, r.bottom());
            if (botR > 0.01) path.arcTo(r.left(), r.bottom() - 2 * botR, 2 * botR, 2 * botR, -90, -90);
            path.lineTo(r.left(), r.top() + topR);
            if (topR > 0.01) path.arcTo(r.left(), r.top(), 2 * topR, 2 * topR, 180, -90);
            path.closeSubpath();
        };
        QPainterPath contour;
        const qreal corner = std::min({m_radius, m_rect.width() / 2, m_rect.height() / 2});
        const qreal topCorner = m_topRadius >= 0 ? std::min({m_topRadius, m_rect.width() / 2, m_rect.height() / 2}) : corner;
        addContour(contour, m_rect, topCorner, corner);
        QRegion region(contour.toFillPolygon().toPolygon());
        const bool hasSecondary = std::isfinite(m_secondaryRect.x()) && std::isfinite(m_secondaryRect.y())
            && std::isfinite(m_secondaryRect.width()) && std::isfinite(m_secondaryRect.height())
            && std::isfinite(m_secondaryRadius)
            && m_secondaryRect.width() > 2 && m_secondaryRect.height() > 2;
        qreal secCorner = 0;
        if (hasSecondary) {
            secCorner = std::min({m_secondaryRadius, m_secondaryRect.width() / 2, m_secondaryRect.height() / 2});
            QPainterPath secContour;
            addContour(secContour, m_secondaryRect, secCorner, secCorner);
            region = region.united(QRegion(secContour.toFillPolygon().toPolygon()));
        }
        // Match input and blur to the animated contour, including during reserved-window frames and Wayland surface exposes.
        if (m_forceReapply || m_lastRegion != region) {
            if (m_forceReapply && m_window->mask() == region) {
                // QWindow::setMask early-returns if mask == region; break equality so QWaylandWindow pushes wl_surface.set_input_region.
                m_window->setMask(QRegion(QRect(-1, -1, 1, 1)));
            }
            m_window->setMask(region);
            m_window->requestUpdate();
            m_lastRegion = region;
            m_forceReapply = false;
        }
        const bool supported = KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind);
        const bool active = supported && m_enabled;

        // Inset blur and background contrast region by 1.5px so the discretized integer polygon
        // never pokes outside the antialiased rounded rectangle rendered by Qt Quick.
        QRegion blurRegion;
        const QRectF blurRect = m_rect.adjusted(1.5, 1.5, -1.5, -1.5);
        if (blurRect.width() > 0 && blurRect.height() > 0) {
            QPainterPath blurContour;
            const qreal blurCorner = std::max(qreal(0), std::min({corner - 1.5, blurRect.width() / 2, blurRect.height() / 2}));
            const qreal blurTopCorner = m_topRadius >= 0 ? std::max(qreal(0), std::min({topCorner - 1.5, blurRect.width() / 2, blurRect.height() / 2})) : blurCorner;
            addContour(blurContour, blurRect, blurTopCorner, blurCorner);
            blurRegion = QRegion(blurContour.toFillPolygon().toPolygon());
        }
        if (hasSecondary) {
            const QRectF secBlurRect = m_secondaryRect.adjusted(1.5, 1.5, -1.5, -1.5);
            if (secBlurRect.width() > 0 && secBlurRect.height() > 0) {
                QPainterPath secBlurContour;
                const qreal secBlurCorner = std::max(qreal(0), std::min({secCorner - 1.5, secBlurRect.width() / 2, secBlurRect.height() / 2}));
                addContour(secBlurContour, secBlurRect, secBlurCorner, secBlurCorner);
                blurRegion = blurRegion.united(QRegion(secBlurContour.toFillPolygon().toPolygon()));
            }
        }

        KWindowEffects::enableBlurBehind(m_window, active, blurRegion);
        KWindowEffects::enableBackgroundContrast(m_window, active, 1.10, 1.0, 1.35, blurRegion);
        if (m_available != active) { m_available = active; emit blurAvailableChanged(); }
    }
    QPointer<QWindow> m_window;
    QRectF m_rect;
    qreal m_radius = 28;
    qreal m_topRadius = -1;
    QRectF m_secondaryRect;
    qreal m_secondaryRadius = 24;
    bool m_enabled = true;
    bool m_available = false;
    bool m_pending = false;
    bool m_settlePending = false;
    bool m_forceReapply = true;
    QRegion m_lastRegion;
};

class IslandGlassPlugin final : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char* uri) override { qmlRegisterType<WindowMaterial>(uri, 1, 0, "WindowMaterial"); qmlRegisterType<IslandData>(uri, 1, 0, "IslandData"); qmlRegisterType<ScreenPower>(uri, 1, 0, "ScreenPower"); qmlRegisterType<SystemIndicators>(uri, 1, 0, "SystemIndicators"); qmlRegisterType<LauncherBridge>(uri, 1, 0, "LauncherBridge"); qmlRegisterType<IslandTerminal>(uri, 1, 0, "IslandTerminal"); qmlRegisterType<LinuxTools>(uri, 1, 0, "LinuxTools"); qmlRegisterType<WebPreviewBridge>(uri, 1, 0, "WebPreviewBridge"); }
};
#include "plugin.moc"
#include "archive.moc"

#include "power.moc"
#include "indicators.moc"
#include "launcher.moc"
#include "terminal.moc"

#include "tools.moc"
#include "webpreview.moc"
