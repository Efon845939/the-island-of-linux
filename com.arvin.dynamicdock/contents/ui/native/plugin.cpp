// SPDX-License-Identifier: GPL-3.0-or-later
#include <QDBusConnection>
#include <QDBusInterface>
#include <QDBusReply>
#include <QDir>
#include <QEnterEvent>
#include <QEvent>
#include <QFile>
#include <QGuiApplication>
#include <QHoverEvent>
#include <QJsonArray>
#include <QJsonDocument>
#include <QMouseEvent>
#include <QObject>
#include <QPainterPath>
#include <QPointer>
#include <QRegion>
#include <QStandardPaths>
#include <QTimer>
#include <QWindow>
#include <QQmlExtensionPlugin>
#include <qqml.h>
#include <KWindowEffects>
#include <algorithm>
#include <cmath>

/**
 * Applies rounded KWin BlurBehind and BackgroundContrast to the dock capsule
 * inside its host PanelView without clipping QWindow::setMask() hover headroom.
 */
class DockMaterial : public QObject {
    Q_OBJECT
    Q_PROPERTY(QWindow* targetWindow READ targetWindow WRITE setTargetWindow NOTIFY targetWindowChanged)
    Q_PROPERTY(QRectF surfaceRect READ surfaceRect WRITE setSurfaceRect NOTIFY surfaceRectChanged)
    Q_PROPERTY(qreal radius READ radius WRITE setRadius NOTIFY radiusChanged)
    Q_PROPERTY(bool glassEnabled READ glassEnabled WRITE setGlassEnabled NOTIFY glassEnabledChanged)
    Q_PROPERTY(bool blurAvailable READ blurAvailable NOTIFY blurAvailableChanged)
public:
    explicit DockMaterial(QObject* parent = nullptr) : QObject(parent) {}
    ~DockMaterial() override {
        if (m_window) {
            m_window->removeEventFilter(this);
            KWindowEffects::enableBlurBehind(m_window, false);
            KWindowEffects::enableBackgroundContrast(m_window, false);
        }
    }
    QWindow* targetWindow() const { return m_window; }
    QRectF surfaceRect() const { return m_rect; }
    qreal radius() const { return m_radius; }
    bool glassEnabled() const { return m_enabled; }
    bool blurAvailable() const { return m_available; }

    void setTargetWindow(QWindow* value) {
        if (m_window == value) return;
        if (m_window) {
            m_window->removeEventFilter(this);
            disconnect(m_window, nullptr, this, nullptr);
            KWindowEffects::enableBlurBehind(m_window, false);
            KWindowEffects::enableBackgroundContrast(m_window, false);
        }
        m_window = value;
        if (m_window) {
            m_window->installEventFilter(this);
            connect(m_window, &QWindow::visibleChanged, this, [this] { schedule(16); });
            connect(m_window, &QWindow::widthChanged, this, [this] { schedule(0); });
            connect(m_window, &QWindow::heightChanged, this, [this] { schedule(0); });
        }
        emit targetWindowChanged();
        schedule(0);
    }

    void setSurfaceRect(const QRectF& value) {
        if (m_rect == value) return;
        m_rect = value;
        emit surfaceRectChanged();
        schedule(0);
    }

    void setRadius(qreal value) {
        value = std::max(qreal(0), value);
        if (qFuzzyCompare(m_radius, value)) return;
        m_radius = value;
        emit radiusChanged();
        schedule(0);
    }

    void setGlassEnabled(bool value) {
        if (m_enabled == value) return;
        m_enabled = value;
        emit glassEnabledChanged();
        schedule(0);
    }

signals:
    void targetWindowChanged();
    void surfaceRectChanged();
    void radiusChanged();
    void glassEnabledChanged();
    void blurAvailableChanged();

protected:
    bool eventFilter(QObject* watched, QEvent* event) override {
        if (watched == m_window && (event->type() == QEvent::Show || event->type() == QEvent::Resize)) {
            schedule(16);
        }
        return QObject::eventFilter(watched, event);
    }

private:
    void schedule(int delayMs) {
        if (delayMs == 0 && m_window && m_window->isVisible()) {
            apply();
            return;
        }
        if (m_pending) return;
        m_pending = true;
        QTimer::singleShot(delayMs, this, [this] {
            m_pending = false;
            apply();
        });
    }

    void apply() {
        if (!m_window || !m_window->isVisible()) return;
        const bool supported = KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind);
        const bool active = supported && m_enabled
            && std::isfinite(m_rect.x()) && std::isfinite(m_rect.y())
            && std::isfinite(m_rect.width()) && std::isfinite(m_rect.height())
            && std::isfinite(m_radius) && m_rect.width() > 3 && m_rect.height() > 3;

        if (!active) {
            KWindowEffects::enableBlurBehind(m_window, false);
            KWindowEffects::enableBackgroundContrast(m_window, false);
            if (m_available) {
                m_available = false;
                emit blurAvailableChanged();
            }
            return;
        }

        const qreal corner = std::min({m_radius, m_rect.width() / 2, m_rect.height() / 2});
        const QRectF blurRect = m_rect.adjusted(1.5, 1.5, -1.5, -1.5);
        QRegion blurRegion;
        if (blurRect.width() > 0 && blurRect.height() > 0) {
            QPainterPath blurContour;
            const qreal blurCorner = std::max(qreal(0), std::min({corner - 1.5, blurRect.width() / 2, blurRect.height() / 2}));
            blurContour.addRoundedRect(blurRect, blurCorner, blurCorner);
            blurRegion = QRegion(blurContour.toFillPolygon().toPolygon());
        }
        KWindowEffects::enableBlurBehind(m_window, true, blurRegion);
        KWindowEffects::enableBackgroundContrast(m_window, true, 1.12, 1.0, 1.35, blurRegion);
        if (!m_available) {
            m_available = true;
            emit blurAvailableChanged();
        }
    }

    QPointer<QWindow> m_window;
    QRectF m_rect;
    qreal m_radius = 26;
    bool m_enabled = true;
    bool m_available = false;
    bool m_pending = false;
};

/**
 * Windows-11 Aero Peek bridge for KWin Wayland.
 * Hovering a taskbar thumbnail card temporarily reveals and raises the target window
 * while ghosting other normal windows without changing keyboard focus, then restores
 * exact pre-peek opacities, minimization, and stacking order on un-hover.
 */
class DockPeek : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString activePeekUuid READ activePeekUuid NOTIFY activePeekUuidChanged)
    Q_PROPERTY(bool peeking READ peeking NOTIFY peekingChanged)
public:
    explicit DockPeek(QObject* parent = nullptr)
        : QObject(parent)
        , m_objectPath(QStringLiteral("/EfonDockPeek_%1").arg(quintptr(this))) {}

    ~DockPeek() override {
        if (m_peeking || m_hasSnapshot) {
            cancelPeek();
        }
        if (m_registered) {
            QDBusConnection::sessionBus().unregisterObject(m_objectPath);
            m_registered = false;
        }
        if (!m_scriptPath.isEmpty()) {
            QFile::remove(m_scriptPath);
        }
    }

    QString activePeekUuid() const { return m_targetUuid; }
    bool peeking() const { return m_peeking; }

    Q_INVOKABLE void peekWindow(const QString& uuid) {
        const QString clean = uuid.trimmed();
        if (clean.isEmpty()) return;
        if (m_peeking && m_targetUuid == clean) return;

        m_peeking = true;
        m_targetUuid = clean;
        emit peekingChanged();
        emit activePeekUuidChanged();

        if (!ensureKWinScripting()) return;

        if (!m_hasSnapshot) {
            ensureRegistered();
            const QString service = QDBusConnection::sessionBus().baseService();
            const QString js = QStringLiteral(
                "(function(){\n"
                "  var tId = %1;\n"
                "  var list = workspace.stackingOrder ? workspace.stackingOrder : workspace.windowList();\n"
                "  var order = [];\n"
                "  var target = null;\n"
                "  for (var i = 0; i < list.length; i++) {\n"
                "    var w = list[i];\n"
                "    if (!w) continue;\n"
                "    var rc = String(w.resourceClass || '');\n"
                "    var cap = String(w.caption || '');\n"
                "    if (w.desktopWindow || w.dock || w.specialWindow || w.popupWindow || rc === 'plasmashell' || cap.indexOf('Efon Dynamic') >= 0) continue;\n"
                "    if (!w.normalWindow) continue;\n"
                "    var wid = String(w.internalId);\n"
                "    order.push({ id: wid, op: Number(w.opacity), min: !!w.minimized });\n"
                "    if (wid === tId) target = w;\n"
                "  }\n"
                "  if (!target) return;\n"
                "  var act = workspace.activeWindow ? String(workspace.activeWindow.internalId) : '';\n"
                "  callDBus(%2, %3, '', 'saveSnapshot', tId, JSON.stringify({ active: act, order: order }));\n"
                "  for (var j = 0; j < list.length; j++) {\n"
                "    var ow = list[j];\n"
                "    if (!ow || !ow.normalWindow) continue;\n"
                "    var orc = String(ow.resourceClass || '');\n"
                "    var ocap = String(ow.caption || '');\n"
                "    if (ow.desktopWindow || ow.dock || ow.specialWindow || ow.popupWindow || orc === 'plasmashell' || ocap.indexOf('Efon Dynamic') >= 0) continue;\n"
                "    if (String(ow.internalId) !== tId && ow.opacity > 0) ow.opacity = 0.08;\n"
                "  }\n"
                "  if (target.minimized) target.minimized = false;\n"
                "  target.opacity = 1.0;\n"
                "  workspace.raiseWindow(target);\n"
                "})();\n")
                .arg(jsString(clean), jsString(service), jsString(m_objectPath));
            runKWinScript(js);
        } else {
            applyPeekWithSnapshot(clean);
        }
    }

    Q_INVOKABLE void cancelPeek() {
        const bool wasActive = m_peeking || !m_targetUuid.isEmpty();
        m_peeking = false;
        if (!m_targetUuid.isEmpty()) {
            m_targetUuid.clear();
            emit activePeekUuidChanged();
        }
        if (wasActive) emit peekingChanged();

        if (!m_hasSnapshot) return;
        const QString snap = m_snapshotJson;
        m_snapshotJson.clear();
        m_hasSnapshot = false;
        restoreFromSnapshot(snap, QString());
    }

    Q_INVOKABLE void commitPeek(const QString& uuid) {
        const bool wasActive = m_peeking || !m_targetUuid.isEmpty();
        m_peeking = false;
        if (!m_targetUuid.isEmpty()) {
            m_targetUuid.clear();
            emit activePeekUuidChanged();
        }
        if (wasActive) emit peekingChanged();

        if (!m_hasSnapshot) return;
        const QString snap = m_snapshotJson;
        m_snapshotJson.clear();
        m_hasSnapshot = false;
        restoreFromSnapshot(snap, uuid.trimmed());
    }

public slots:
    void saveSnapshot(const QString& dispatchedUuid, const QString& snapJson) {
        m_snapshotJson = snapJson;
        m_hasSnapshot = !snapJson.isEmpty();
        if (!m_hasSnapshot) return;
        if (!m_peeking) {
            const QString snap = m_snapshotJson;
            m_snapshotJson.clear();
            m_hasSnapshot = false;
            restoreFromSnapshot(snap, QString());
        } else if (!m_targetUuid.isEmpty() && m_targetUuid != dispatchedUuid) {
            applyPeekWithSnapshot(m_targetUuid);
        }
    }

signals:
    void activePeekUuidChanged();
    void peekingChanged();

private:
    static QString jsString(const QString& val) {
        const QString arr = QString::fromUtf8(QJsonDocument(QJsonArray{val}).toJson(QJsonDocument::Compact));
        return arr.mid(1, arr.size() - 2);
    }

    bool ensureKWinScripting() const {
        if (!QDBusConnection::sessionBus().isConnected()) return false;
        QDBusInterface iface(QStringLiteral("org.kde.KWin"), QStringLiteral("/Scripting"),
                             QStringLiteral("org.kde.kwin.Scripting"), QDBusConnection::sessionBus());
        return iface.isValid();
    }

    void ensureRegistered() {
        if (m_registered) return;
        auto bus = QDBusConnection::sessionBus();
        if (!bus.isConnected()) return;
        m_registered = bus.registerObject(m_objectPath, this, QDBusConnection::ExportAllSlots);
    }

    bool runKWinScript(const QString& js) {
        QString rt = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation);
        if (rt.isEmpty()) rt = QDir::tempPath();
        m_scriptPath = QDir(rt).filePath(QStringLiteral("efon-dock-peek-%1.js").arg(quintptr(this)));
        QFile f(m_scriptPath);
        if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) return false;
        f.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner);
        f.write(js.toUtf8());
        f.close();

        QDBusInterface scripting(QStringLiteral("org.kde.KWin"), QStringLiteral("/Scripting"),
                                 QStringLiteral("org.kde.kwin.Scripting"), QDBusConnection::sessionBus());
        if (!scripting.isValid()) return false;
        scripting.call(QStringLiteral("unloadScript"), QStringLiteral("efon_dock_peek"));
        QDBusReply<int> loadReply = scripting.call(QStringLiteral("loadScript"), m_scriptPath, QStringLiteral("efon_dock_peek"));
        if (!loadReply.isValid() || loadReply.value() < 0) return false;
        QDBusInterface script(QStringLiteral("org.kde.KWin"), QStringLiteral("/Scripting/Script%1").arg(loadReply.value()),
                              QStringLiteral("org.kde.kwin.Script"), QDBusConnection::sessionBus());
        if (script.isValid()) script.call(QStringLiteral("run"));
        scripting.call(QStringLiteral("unloadScript"), QStringLiteral("efon_dock_peek"));
        return true;
    }

    void applyPeekWithSnapshot(const QString& targetUuid) {
        if (!ensureKWinScripting() || m_snapshotJson.isEmpty()) return;
        const QString js = QStringLiteral(
            "(function(){\n"
            "  var snap = JSON.parse(%1);\n"
            "  var tId = %2;\n"
            "  var map = {};\n"
            "  var ord = snap.order || [];\n"
            "  for (var i = 0; i < ord.length; i++) map[ord[i].id] = ord[i];\n"
            "  var list = workspace.windowList();\n"
            "  var target = null;\n"
            "  for (var k = 0; k < list.length; k++) {\n"
            "    if (list[k] && String(list[k].internalId) === tId) { target = list[k]; break; }\n"
            "  }\n"
            "  if (!target) return;\n"
            "  for (var j = 0; j < list.length; j++) {\n"
            "    var w = list[j];\n"
            "    if (!w) continue;\n"
            "    var wid = String(w.internalId);\n"
            "    var st = map[wid];\n"
            "    if (!st) continue;\n"
            "    if (wid !== tId) {\n"
            "      if (st.min && !w.minimized) w.minimized = true;\n"
            "      w.opacity = (st.op > 0) ? 0.08 : st.op;\n"
            "    }\n"
            "  }\n"
            "  if (target.minimized) target.minimized = false;\n"
            "  target.opacity = 1.0;\n"
            "  workspace.raiseWindow(target);\n"
            "})();\n")
            .arg(jsString(m_snapshotJson), jsString(targetUuid));
        runKWinScript(js);
    }

    void restoreFromSnapshot(const QString& snapJson, const QString& commitUuid) {
        if (!ensureKWinScripting() || snapJson.isEmpty()) return;
        const QString js = QStringLiteral(
            "(function(){\n"
            "  var snap = JSON.parse(%1);\n"
            "  var keepId = %2;\n"
            "  var ord = snap.order || [];\n"
            "  var byId = {};\n"
            "  var list = workspace.windowList();\n"
            "  for (var i = 0; i < list.length; i++) {\n"
            "    if (list[i]) byId[String(list[i].internalId)] = list[i];\n"
            "  }\n"
            "  for (var j = 0; j < ord.length; j++) {\n"
            "    var st = ord[j];\n"
            "    var w = byId[st.id];\n"
            "    if (!w) continue;\n"
            "    if (keepId !== '' && st.id === keepId) {\n"
            "      w.opacity = 1.0;\n"
            "    } else {\n"
            "      if (!!w.minimized !== !!st.min) w.minimized = !!st.min;\n"
            "      w.opacity = Number(st.op);\n"
            "      if (!st.min) workspace.raiseWindow(w);\n"
            "    }\n"
            "  }\n"
            "})();\n")
            .arg(jsString(snapJson), jsString(commitUuid));
        runKWinScript(js);
    }

    QString m_objectPath;
    QString m_scriptPath;
    QString m_targetUuid;
    QString m_snapshotJson;
    bool m_registered = false;
    bool m_peeking = false;
    bool m_hasSnapshot = false;
};

/**
 * Window-level C++ pointer tracker so stale QQuickHoverHandler/MouseArea state on
 * Wayland (e.g. button release outside window or dropped HoverLeave) cannot keep the dock open.
 */
class DockPointerTracker : public QObject {
    Q_OBJECT
    Q_PROPERTY(QWindow* targetWindow READ targetWindow WRITE setTargetWindow NOTIFY targetWindowChanged)
    Q_PROPERTY(QRectF hitRect READ hitRect WRITE setHitRect NOTIFY hitRectChanged)
    Q_PROPERTY(bool active READ active WRITE setActive NOTIFY activeChanged)
    Q_PROPERTY(bool inside READ inside NOTIFY insideChanged)
public:
    explicit DockPointerTracker(QObject* parent = nullptr) : QObject(parent) {}
    ~DockPointerTracker() override {
        if (m_window) {
            m_window->removeEventFilter(this);
        }
    }

    QWindow* targetWindow() const { return m_window; }
    QRectF hitRect() const { return m_hitRect; }
    bool active() const { return m_active; }
    bool inside() const { return m_inside; }

    void setTargetWindow(QWindow* value) {
        if (m_window == value) return;
        if (m_window) {
            m_window->removeEventFilter(this);
            disconnect(m_window, nullptr, this, nullptr);
        }
        m_window = value;
        m_hasLastPos = false;
        setInside(false);
        if (m_window) {
            m_window->installEventFilter(this);
            connect(m_window, &QWindow::visibleChanged, this, [this](bool visible) {
                if (!visible) {
                    m_hasLastPos = false;
                    setInside(false);
                }
            });
        }
        emit targetWindowChanged();
    }

    void setHitRect(const QRectF& value) {
        if (m_hitRect == value) return;
        m_hitRect = value;
        emit hitRectChanged();
        if (m_active && m_hasLastPos && !containsLocalPos(m_lastPos)) {
            setInside(false);
        }
    }

    void setActive(bool value) {
        if (m_active == value) return;
        m_active = value;
        emit activeChanged();
        if (!m_active) {
            m_hasLastPos = false;
            setInside(false);
        }
    }

signals:
    void targetWindowChanged();
    void hitRectChanged();
    void activeChanged();
    void insideChanged();
    void pointerLeft();

protected:
    bool eventFilter(QObject* watched, QEvent* event) override {
        if (watched != m_window) return QObject::eventFilter(watched, event);
        switch (event->type()) {
        case QEvent::Leave:
        case QEvent::HoverLeave:
        case QEvent::Hide:
        case QEvent::Close:
            m_hasLastPos = false;
            setInside(false);
            break;
        case QEvent::Enter:
            updatePos(static_cast<QEnterEvent*>(event)->position());
            break;
        case QEvent::HoverEnter:
        case QEvent::HoverMove:
            updatePos(static_cast<QHoverEvent*>(event)->position());
            break;
        case QEvent::MouseMove:
            updatePos(static_cast<QMouseEvent*>(event)->position());
            break;
        case QEvent::MouseButtonRelease: {
            const auto* me = static_cast<QMouseEvent*>(event);
            m_lastPos = me->position();
            m_hasLastPos = true;
            if (m_active && me->buttons() == Qt::NoButton) {
                setInside(containsLocalPos(m_lastPos));
            }
            break;
        }
        case QEvent::UngrabMouse:
            if (m_active && m_hasLastPos && !containsLocalPos(m_lastPos)) {
                setInside(false);
            }
            break;
        default:
            break;
        }
        return QObject::eventFilter(watched, event);
    }

private:
    bool containsLocalPos(const QPointF& pos) const {
        if (!m_window) return false;
        const QRectF bounds = (m_hitRect.width() > 0 && m_hitRect.height() > 0)
            ? m_hitRect
            : QRectF(0, 0, m_window->width(), m_window->height());
        return bounds.contains(pos);
    }

    void updatePos(const QPointF& pos) {
        m_lastPos = pos;
        m_hasLastPos = true;
        if (m_active) {
            setInside(containsLocalPos(pos));
        }
    }

    void setInside(bool value) {
        if (m_inside == value) return;
        m_inside = value;
        emit insideChanged();
        if (!m_inside) {
            emit pointerLeft();
        }
    }

    QPointer<QWindow> m_window;
    QRectF m_hitRect;
    QPointF m_lastPos;
    bool m_hasLastPos = false;
    bool m_active = true;
    bool m_inside = false;
};

/**
 * Exposes a session D-Bus endpoint (org.efon.DynamicDockEdge /Edge) so KWin's
 * compositor-level ElectricBottom pushback barrier can summon the dock directly.
 */
class DockEdgeBridge : public QObject {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.efon.DynamicDockEdge")
    Q_PROPERTY(bool bridgeReady READ bridgeReady CONSTANT)
public:
    explicit DockEdgeBridge(QObject* parent = nullptr) : QObject(parent) {
        if (QGuiApplication::platformName() == QLatin1String("offscreen")) {
            return;
        }
        auto bus = QDBusConnection::sessionBus();
        if (bus.isConnected()) {
            const bool serviceOk = bus.registerService(QStringLiteral("org.efon.DynamicDockEdge"));
            const bool objOk = bus.registerObject(
                QStringLiteral("/Edge"),
                this,
                QDBusConnection::ExportScriptableSlots
            );
            m_ready = serviceOk && objOk;
        }
    }

    ~DockEdgeBridge() override {
        auto bus = QDBusConnection::sessionBus();
        if (bus.isConnected()) {
            bus.unregisterObject(QStringLiteral("/Edge"));
            bus.unregisterService(QStringLiteral("org.efon.DynamicDockEdge"));
        }
    }

    bool bridgeReady() const { return m_ready; }

public slots:
    Q_SCRIPTABLE void summon() {
        emit summonRequested();
    }

signals:
    void summonRequested();

private:
    bool m_ready = false;
};

class DockGlassPlugin final : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char* uri) override {
        qmlRegisterType<DockMaterial>(uri, 1, 0, "DockMaterial");
        qmlRegisterType<DockPeek>(uri, 1, 0, "DockPeek");
        qmlRegisterType<DockPointerTracker>(uri, 1, 0, "DockPointerTracker");
        qmlRegisterType<DockEdgeBridge>(uri, 1, 0, "DockEdgeBridge");
    }
};
#include "plugin.moc"
