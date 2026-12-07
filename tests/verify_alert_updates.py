"""Actual alert handlers, using a local fake Plasma model and no message delivery."""
import os
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QPA_PLATFORMTHEME="generic")

from PySide6.QtCore import QEnum, QObject, QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlRegisterSingletonType
import enum

UI = Path(__file__).resolve().parents[1] / "com.arvin.dynamicisland/contents/ui"
source = (UI / "main.qml").read_text()
properties = source[source.index("    readonly property double appSessionStartMs:"):source.index("    function clearAlertMetadata()")]
reply = source[source.index("    function isCurrentAlertRow("):source.index("    readonly property string activeAppFocusKey:")]
reader = source[source.index("    function cleanNotificationText("):source.index("    // Ollama Çalıştırıcı")]
picture = next(line for line in source.splitlines() if "readonly property string alertPicture:" in line)
harness = r"""
import QtQuick
import org.kde.notificationmanager as NotificationManager
QtObject {
    id: root
    property var expandedReadIds: ({})
    property int presentations: 0
    property string replyRecipient: ""
    property string replyBody: ""
    readonly property double started: Date.now()
    function setting(key, fallback) { return fallback; }
    function showIndicator(icon, text, value, maximum) {}
    function markAlertIdRead(i) { markAlertIdsRead([i]); }
    function dismissAlert() { hasAlert = false; }
    function triggerAlert(title, message, icon, privateMessage, fromModel) {
        presentations++;
        alertTitle = title;
        alertMessage = message;
        alertIcon = icon;
        alertIsPrivate = privateMessage;
        hasAlert = true;
    }
    property var windowStub: QtObject {
        id: islandWindow
        property bool visible: true
        property bool alertOnly: true
        property bool alertExpanded: false
        property bool alertReplying: false
    }
    property var archiveFixture: QtObject {
        id: archive
        property var entries: [
            { id: "42", created: "2020-01-01T00:00:00Z", picture: "old" },
            { id: "42", created: new Date(root.started).toISOString(), picture: "current-avatar" }
        ]
    }
    property var modelStub: QtObject {
        id: notifModel
        property var rows: [{ id: 42, summary: "WhatsApp", body: "Yeni mesaj", created: root.started }]
        readonly property int count: rows.length
        property int timeouts: 0
        signal rowsInserted(var parent, int first, int last)
        signal rowsAboutToBeRemoved(var parent, int first, int last)
        signal dataChanged(var topLeft, var bottomRight, var roles)
        function index(row, column) { return row; }
        function startTimeout(index) { timeouts++; }
        function reply(index, text, flags) {
            root.replyRecipient = rows[index].summary;
            root.replyBody = text;
        }
        function data(index, role) {
            const row = rows[index];
            if (role === NotificationManager.Notifications.IdRole) return row.id;
            if (role === NotificationManager.Notifications.ApplicationNameRole) return "Google Chrome";
            if (role === NotificationManager.Notifications.ApplicationIconNameRole) return "google-chrome";
            if (role === NotificationManager.Notifications.OriginNameRole) return "web.whatsapp.com";
            if (role === NotificationManager.Notifications.DesktopEntryRole) return "google-chrome";
            if (role === NotificationManager.Notifications.SummaryRole) return row.summary;
            if (role === NotificationManager.Notifications.BodyRole) return row.body;
            if (role === NotificationManager.Notifications.CreatedRole) return new Date(row.created);
            if (role === NotificationManager.Notifications.HasReplyActionRole) return true;
            return null;
        }
    }
    function initial() { notifModel.rowsInserted(null, 0, 0); }
    function updated() {
        notifModel.rows[0].summary = "Test Gönderen";
        notifModel.rows[0].body = "<b>Güncel</b><br/>içerik";
        notifModel.dataChanged({row:0}, {row:0}, []);
    }
    function startReply() { islandWindow.alertReplying = true; }
    function receiveAnother() {
        notifModel.rows = notifModel.rows.concat([{id:43, summary:"Başka Kişi", body:"Test", created:started + 10}]);
        notifModel.rowsInserted(null, 1, 1);
    }
    function reuseIdWithoutSignal() {
        notifModel.rows[0] = {id:42, summary:"Üçüncü Kişi", body:"Test", created:started + 20};
    }
    function refreshReusedId() { notifModel.dataChanged({row:0}, {row:0}, []); }
    function timeouts() { return notifModel.timeouts; }
"""
qml = harness + properties + reply + picture + "\n" + reader.replace("    Connections {", "    property var hooks: Connections {", 1) + "}\n"

messages = []
qInstallMessageHandler(lambda kind, context, message: messages.append(message))
app = QGuiApplication([])
engine = QQmlEngine()
# Register lightweight NotificationManager.Notifications enum stub so CI works without KDE Plasma system packages
class _NotifStub(QObject):
    @QEnum
    class Roles(enum.IntEnum):
        IdRole = 257
        SummaryRole = 258
        BodyRole = 259
        ApplicationNameRole = 260
        ApplicationIconNameRole = 261
        OriginNameRole = 262
        DesktopEntryRole = 263
        CreatedRole = 264
        ExpiredRole = 265
        HasReplyActionRole = 266
        ReplyPlaceholderTextRole = 267
        ActionNamesRole = 268
        ActionLabelsRole = 269
        HintsRole = 270
        UrlsRole = 271
        Close = 1
        GroupDisabled = 0
qmlRegisterSingletonType(_NotifStub, "org.kde.notificationmanager", 1, 0, "Notifications")
component = QQmlComponent(engine)
component.setData(qml.encode(), QUrl.fromLocalFile(str(UI / "TestAlertUpdate.qml")))
obj = component.create()
assert obj, [error.toString() for error in component.errors()]

def evaluate(code):
    expr = QQmlExpression(engine.rootContext(), obj, code)
    value, _ = expr.evaluate()
    assert not expr.hasError(), expr.error().toString()
    return value

evaluate("initial()")
evaluate("updated()")
assert obj.property("alertTitle") == "Test Gönderen"
assert obj.property("alertMessage") == "Güncel içerik" and obj.property("alertIsPrivate")
assert obj.property("alertId") == "42"
assert obj.property("alertPicture") == "current-avatar", "Old avatar picked for a reused id"
assert obj.property("presentations") == 1

evaluate("startReply()")
evaluate("receiveAnother()")
assert obj.property("alertId") == "42", "Incoming notification redirected the reply"
assert obj.property("presentations") == 1
assert evaluate("timeouts()") == 2
assert evaluate('sendAlertReply("  Deneme  ")')
assert obj.property("replyRecipient") == "Test Gönderen"
assert obj.property("replyBody") == "Deneme"

evaluate("initial()")
evaluate("reuseIdWithoutSignal()")
assert not evaluate('sendAlertReply("Yanlış kişiye gitmemeli")')
evaluate("refreshReusedId()")
assert obj.property("alertTitle") == "Test Gönderen"
assert obj.property("replyBody") == "Deneme"
bad = [message for message in messages if any(word in message for word in ("ReferenceError", "TypeError", "Cannot assign"))]
assert not bad, bad
print("PASS metadata refresh, current avatar, new arrival during draft, and stale reply identity")
