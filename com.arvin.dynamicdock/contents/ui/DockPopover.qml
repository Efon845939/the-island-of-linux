// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import QtQuick.Window
import QtQml.Models
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami
import "native" as Native
import "DockStyle.js" as Style

/**
 * Dynamic Island-styled floating popover dialog for grouped window switching and
 * right-click context actions. Uses internal card opacity/scale (not Dialog.opacity)
 * so transitions remain smooth on Wayland without QWindow::setOpacity warnings.
 */
PlasmaCore.Dialog {
    id: popover
    property var rootItem: null
    property var tasksModel: null
    property bool reduceMotion: false
    property string mode: "menu" // "group" | "menu"
    property int targetRow: -1
    property var itemData: ({})
    property var desktopActions: []
    property bool hasNewWindowDesktopAction: false
    readonly property string actionsScriptPath: Qt.resolvedUrl("../code/dock_actions.py").toString().replace(/^file:\/\//, "")
    property real anchorX: 0
    property real anchorY: 0
    property rect screenRect: Qt.rect(0, 0, 1920, 1080)
    property bool open: false
    property real presence: open ? 1 : 0
    property bool settling: false
    property bool deactivatedWhileSettling: false
    property bool hadFocus: false
    property bool enteredPopover: false
    property bool sawDockHover: false
    readonly property bool hovered: popover.visible && popover.open && popoverHover.hovered && popoverPointerTracker.inside

    function b64Utf8(str) {
        return Qt.btoa(unescape(encodeURIComponent(String(str || ""))));
    }

    function loadDesktopActions() {
        popover.desktopActions = [];
        popover.hasNewWindowDesktopAction = false;
        const lu = String((popover.itemData && popover.itemData.launcherUrl) || "");
        if (!lu) return;
        actionsSource.connectSource("python3 \"" + popover.actionsScriptPath + "\" --b64 list " + popover.b64Utf8(lu));
    }

    function runDesktopAction(actionId) {
        const lu = String((popover.itemData && popover.itemData.launcherUrl) || "");
        if (!lu || !actionId) return;
        if (popover.rootItem && popover.rootItem.notifyLaunchIntent) {
            popover.rootItem.notifyLaunchIntent();
        }
        actionsSource.connectSource("python3 \"" + popover.actionsScriptPath + "\" --b64 run " + popover.b64Utf8(lu) + " " + popover.b64Utf8(actionId));
        popover.closePopover();
    }

    Behavior on presence {
        enabled: !popover.reduceMotion
        NumberAnimation {
            duration: popover.open ? 170 : 115
            easing.type: Easing.OutCubic
        }
    }

    function hidePopoverNow() {
        hideSafetyTimer.stop();
        visible = false;
        deactivatedWhileSettling = false;
        hadFocus = false;
        enteredPopover = false;
        sawDockHover = false;
    }

    onPresenceChanged: {
        if (!open && presence <= 0.01 && visible) {
            hidePopoverNow();
        }
    }

    title: "Efon Dynamic Dock Popover"
    visible: false
    opacity: 1
    backgroundHints: PlasmaCore.Dialog.NoBackground
    location: PlasmaCore.Types.Floating
    type: PlasmaCore.Dialog.AppletPopup
    flags: Qt.Tool | Qt.FramelessWindowHint
    hideOnWindowDeactivate: false

    x: {
        const minX = screenRect.x + 8;
        const maxX = Math.max(minX, screenRect.x + screenRect.width - shell.width - 8);
        return Math.round(Math.max(minX, Math.min(maxX, anchorX - shell.width / 2)));
    }
    y: Math.round(anchorY - shell.height - 10)

    onActiveChanged: {
        if (active) {
            hadFocus = true;
            deactivatedWhileSettling = false;
        } else if (hadFocus) {
            if (!settling) closePopover();
            else deactivatedWhileSettling = true;
        }
    }
    onWindowDeactivated: {
        if (hadFocus) {
            if (!settling) closePopover();
            else deactivatedWhileSettling = true;
        }
    }

    function showFor(nextMode, row, data, gx, gy, scr) {
        if (visible && open && mode === nextMode && targetRow === row) {
            closePopover();
            return;
        }
        hideSafetyTimer.stop();
        leaveCloseTimer.stop();
        awayCloseTimer.stop();
        mode = nextMode;
        targetRow = row;
        itemData = data || {};
        if (nextMode === "menu") loadDesktopActions();
        else { desktopActions = []; hasNewWindowDesktopAction = false; }
        anchorX = gx;
        anchorY = gy;
        if (scr && scr.width > 0) screenRect = scr;
        deactivatedWhileSettling = false;
        settling = true;
        shell.restartSettle();
        hadFocus = popover.active;
        enteredPopover = popoverHover.hovered;
        sawDockHover = !!(rootItem && rootItem.dockHovered === true);
        visible = true;
        open = true;
        if (!enteredPopover && !sawDockHover) {
            awayCloseTimer.restart();
        }
        Qt.callLater(function() {
            if (popover.visible) {
                popover.requestActivate();
                if (popover.active) popover.hadFocus = true;
                shell.forceActiveFocus();
            }
        });
    }

    function closePopover() {
        leaveCloseTimer.stop();
        awayCloseTimer.stop();
        open = false;
        if (reduceMotion || presence <= 0.01) {
            hidePopoverNow();
        } else {
            hideSafetyTimer.restart();
        }
    }

    function targetIndex(childRow) {
        if (!tasksModel || targetRow < 0) return undefined;
        return childRow === undefined || childRow < 0
            ? tasksModel.makeModelIndex(targetRow, -1)
            : tasksModel.makeModelIndex(targetRow, childRow);
    }

    mainItem: FocusScope {
        id: shell
        width: popover.mode === "group" ? 268 : 222
        height: Math.max(54, contentCol.implicitHeight + 20)
        focus: true

        Plasma5Support.DataSource {
            id: actionsSource
            engine: "executable"
            connectedSources: []
            onNewData: (sourceName, data) => {
                if (sourceName.indexOf(" list ") !== -1) {
                    try {
                        const parsed = JSON.parse(String(data.stdout || "[]"));
                        if (Array.isArray(parsed)) {
                            popover.desktopActions = parsed;
                            popover.hasNewWindowDesktopAction = parsed.some(a => a && (a.id === "new-window" || String(a.label || "").toLowerCase() === "yeni pencere"));
                        }
                    } catch (e) {
                        popover.desktopActions = [];
                        popover.hasNewWindowDesktopAction = false;
                    }
                }
                disconnectSource(sourceName);
            }
        }

        Native.DockPointerTracker {
            id: popoverPointerTracker
            objectName: "dockPopoverPointerTracker"
            targetWindow: popover
            active: popover.visible && popover.open
            hitRect: Qt.rect(0, 0, shell.width, shell.height)
            onPointerLeft: {
                if (popover.open && popover.enteredPopover) {
                    leaveCloseTimer.restart();
                } else if (popover.open && !(popover.rootItem && popover.rootItem.dockHovered)) {
                    awayCloseTimer.restart();
                }
            }
        }

        Timer {
            id: hideSafetyTimer
            interval: 220
            repeat: false
            onTriggered: {
                if (!popover.open && popover.visible) popover.hidePopoverNow();
            }
        }

        HoverHandler {
            id: popoverHover
            enabled: popover.visible && popover.open
            onHoveredChanged: {
                if (!popover.visible || !popover.open) return;
                if (hovered) {
                    popover.enteredPopover = true;
                    leaveCloseTimer.stop();
                    awayCloseTimer.stop();
                } else if (popover.enteredPopover) {
                    leaveCloseTimer.restart();
                }
            }
        }

        Timer {
            id: leaveCloseTimer
            interval: 110
            repeat: false
            onTriggered: {
                if (popover.open && popover.enteredPopover && !popover.hovered) {
                    popover.closePopover();
                }
            }
        }

        Timer {
            id: awayCloseTimer
            interval: 340
            repeat: false
            onTriggered: {
                const dockStillHovered = !!(popover.rootItem && popover.rootItem.dockHovered === true);
                if (popover.open && !popover.enteredPopover && !popover.hovered && !dockStillHovered) {
                    popover.closePopover();
                }
            }
        }

        Connections {
            target: popover.rootItem
            ignoreUnknownSignals: true
            function onDockHoveredChanged() {
                if (!popover.visible || !popover.open || popover.enteredPopover) return;
                if (popover.rootItem && popover.rootItem.dockHovered === true) {
                    popover.sawDockHover = true;
                    awayCloseTimer.stop();
                } else if (!popover.hovered) {
                    awayCloseTimer.restart();
                }
            }
        }

        Keys.onEscapePressed: popover.closePopover()

        function restartSettle() {
            settleTimer.restart();
        }

        Timer {
            id: settleTimer
            interval: 150
            repeat: false
            onTriggered: {
                popover.settling = false;
                if (popover.open && (popover.deactivatedWhileSettling || (popover.hadFocus && !popover.active))) {
                    popover.closePopover();
                } else if (popover.open && !popover.hovered && !(popover.rootItem && popover.rootItem.dockHovered) && !awayCloseTimer.running) {
                    awayCloseTimer.restart();
                }
            }
        }

        Binding {
            target: groupDelegateModel
            property: "rootIndex"
            value: (popover.tasksModel && popover.tasksModel.makeModelIndex)
                ? popover.tasksModel.makeModelIndex(Math.max(-1, popover.targetRow), -1)
                : groupDelegateModel.rootIndex
            when: !!popover.tasksModel && popover.mode === "group" && popover.visible && popover.targetRow >= 0
            restoreMode: Binding.RestoreNone
        }

        DelegateModel {
            id: groupDelegateModel
            model: (popover.mode === "group" && popover.visible && popover.targetRow >= 0) ? popover.tasksModel : null
            delegate: Item {
                width: groupCol.width
                height: 36

                readonly property bool rowActive: !!model.IsActive
                readonly property bool rowMinimized: !!model.IsMinimized
                readonly property string rowTitle: String(model.display || popover.itemData.title || "Pencere")

                Rectangle {
                    anchors.fill: parent
                    radius: Style.radiusField
                    color: winMouse.containsMouse ? Style.fillHover : (rowActive ? Style.tileActiveGlow : "transparent")
                    border.width: rowActive ? 0.5 : 0
                    border.color: Style.edge

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 8
                        spacing: 8

                        Rectangle {
                            Layout.alignment: Qt.AlignVCenter
                            width: rowActive ? 6 : 4
                            height: rowActive ? 6 : 4
                            radius: width / 2
                            color: rowActive ? Style.indicatorActive : (rowMinimized ? Style.indicatorMinimized : Style.indicatorRunning)
                        }

                        Text {
                            Layout.fillWidth: true
                            text: rowTitle
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            color: rowActive ? Style.textPrimary : Style.textBody
                            font.family: Style.fontText
                            font.pixelSize: 12
                            font.weight: rowActive ? Font.DemiBold : Font.Normal
                        }

                        Rectangle {
                            id: closeWinBtn
                            Layout.alignment: Qt.AlignVCenter
                            visible: winMouse.containsMouse || closeMouse.containsMouse
                            width: 22
                            height: 22
                            radius: 11
                            color: closeMouse.containsMouse ? Style.fillPress : Style.fill

                            Text {
                                anchors.centerIn: parent
                                text: "✕"
                                color: Style.textPrimary
                                font.family: Style.fontText
                                font.pixelSize: 10
                                font.weight: Font.DemiBold
                            }

                            MouseArea {
                                id: closeMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                onClicked: mouse => {
                                    mouse.accepted = true;
                                    const idx = popover.targetIndex(index);
                                    if (idx) popover.tasksModel.requestClose(idx);
                                    if (groupDelegateModel.count <= 1) popover.closePopover();
                                }
                            }
                        }
                    }

                    MouseArea {
                        id: winMouse
                        anchors.fill: parent
                        anchors.rightMargin: closeWinBtn.visible ? 26 : 0
                        hoverEnabled: true
                        onClicked: {
                            const idx = popover.targetIndex(index);
                            if (idx) popover.tasksModel.requestActivate(idx);
                            popover.closePopover();
                        }
                    }
                }
            }
        }

        Rectangle {
            id: card
            objectName: "dockPopoverSurface"
            anchors.fill: parent
            radius: Style.radiusCard
            color: Style.popoverSolid
            border.width: 0.75
            border.color: Style.edgeHover
            antialiasing: true
            opacity: popover.presence
            scale: 0.93 + 0.07 * popover.presence
            y: 8 * (1 - popover.presence)

            Rectangle {
                x: parent.radius
                y: 0.75
                width: Math.max(0, parent.width - parent.radius * 2)
                height: 0.5
                color: Style.rimSheen
            }

            Column {
                id: contentCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 10
                spacing: 4

                // Header pill: app icon + title
                RowLayout {
                    width: parent.width
                    spacing: 8

                    Kirigami.Icon {
                        Layout.alignment: Qt.AlignVCenter
                        width: 18
                        height: 18
                        source: popover.itemData.icon || ""
                    }

                    Text {
                        Layout.fillWidth: true
                        text: String(popover.itemData.title || "")
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        color: Style.textPrimary
                        font.family: Style.fontText
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }

                    Rectangle {
                        visible: (popover.itemData.childCount || 0) > 1
                        Layout.alignment: Qt.AlignVCenter
                        width: Math.max(18, grpBadgeText.implicitWidth + 8)
                        height: 16
                        radius: 8
                        color: Style.fill

                        Text {
                            id: grpBadgeText
                            anchors.centerIn: parent
                            text: String(popover.itemData.childCount || 0)
                            color: Style.textSecondary
                            font.family: Style.fontNumbers
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            font.features: ({ "tnum": 1 })
                        }
                    }
                }

                Rectangle {
                    width: parent.width
                    height: 1
                    color: Style.divider
                }

                // Group mode window list
                Column {
                    id: groupCol
                    visible: popover.mode === "group"
                    width: parent.width
                    spacing: 2

                    Repeater {
                        model: groupDelegateModel
                    }
                }

                // Menu mode actions
                Column {
                    visible: popover.mode === "menu"
                    width: parent.width
                    spacing: 2

                    DockMenuButton {
                        width: parent.width
                        visible: !!popover.itemData.isWindow && !popover.itemData.isGroupParent
                        label: "Her Zaman Üstte"
                        checkedDot: !!popover.itemData.isKeepAbove
                        onTriggered: {
                            const idx = popover.targetIndex(-1);
                            if (idx) popover.tasksModel.requestToggleKeepAbove(idx);
                            popover.closePopover();
                        }
                    }

                    DockMenuButton {
                        objectName: "dockAppMuteButton"
                        readonly property var audioInfo: (popover.rootItem && popover.rootItem.appAudioInfo)
                            ? (function() { const _rev = popover.rootItem.audioRevision; return popover.rootItem.appAudioInfo(popover.itemData); })()
                            : ({ hasAudio: false, muted: false, count: 0 })
                        width: parent.width
                        visible: !!popover.itemData.isWindow && !!audioInfo.hasAudio
                        label: audioInfo.muted ? "Sesi Aç" : "Sessize Al"
                        checkedDot: !!audioInfo.muted
                        onTriggered: {
                            if (popover.rootItem && popover.rootItem.toggleAppMute) {
                                popover.rootItem.toggleAppMute(popover.itemData);
                            }
                            popover.closePopover();
                        }
                    }

                    DockMenuButton {
                        width: parent.width
                        visible: !popover.hasNewWindowDesktopAction && !!popover.itemData.launcherUrl && String(popover.itemData.launcherUrl).length > 0
                        label: "Yeni Pencere Aç"
                        onTriggered: {
                            const idx = popover.targetIndex(-1);
                            if (popover.rootItem && popover.rootItem.notifyLaunchIntent) popover.rootItem.notifyLaunchIntent();
                            if (idx) popover.tasksModel.requestNewInstance(idx);
                            popover.closePopover();
                        }
                    }

                    Repeater {
                        model: popover.desktopActions
                        delegate: DockMenuButton {
                            required property var modelData
                            width: parent ? parent.width : 200
                            label: String((modelData && modelData.label) || "")
                            onTriggered: popover.runDesktopAction(String((modelData && modelData.id) || ""))
                        }
                    }

                    Rectangle {
                        width: parent.width
                        height: 1
                        color: Style.divider
                    }

                    DockMenuButton {
                        width: parent.width
                        visible: !!popover.itemData.launcherUrl && String(popover.itemData.launcherUrl).length > 0
                        label: popover.itemData.hasLauncher ? "Dock'tan Kaldır" : "Dock'a Sabitle"
                        onTriggered: {
                            const u = popover.itemData.launcherUrl;
                            if (popover.tasksModel && u) {
                                if (popover.itemData.hasLauncher) {
                                    popover.tasksModel.requestRemoveLauncher(u);
                                } else {
                                    popover.tasksModel.requestAddLauncher(u);
                                }
                            }
                            popover.closePopover();
                        }
                    }

                    DockMenuButton {
                        width: parent.width
                        label: "Dock Ayarları"
                        onTriggered: {
                            popover.closePopover();
                            if (popover.rootItem && popover.rootItem.openConfigure) {
                                popover.rootItem.openConfigure();
                            }
                        }
                    }

                    Rectangle {
                        visible: !!popover.itemData.isWindow && !!popover.itemData.isClosable
                        width: parent.width
                        height: 1
                        color: Style.divider
                    }

                    DockMenuButton {
                        width: parent.width
                        visible: !!popover.itemData.isWindow && !!popover.itemData.isClosable
                        label: (popover.itemData.childCount || 0) > 1 ? "Tüm Pencereleri Kapat" : "Kapat"
                        destructive: true
                        onTriggered: {
                            const idx = popover.targetIndex(-1);
                            if (idx) popover.tasksModel.requestClose(idx);
                            popover.closePopover();
                        }
                    }
                }
            }
        }
    }

    component DockMenuButton: Rectangle {
        id: menuBtn
        property string label: ""
        property bool checkedDot: false
        property bool destructive: false
        signal triggered()

        height: 32
        radius: Style.radiusField
        color: btnMouse.pressed ? Style.fillPress : (btnMouse.containsMouse ? Style.fillHover : "transparent")

        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            spacing: 8

            Text {
                Layout.fillWidth: true
                text: menuBtn.label
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: menuBtn.destructive && btnMouse.containsMouse ? Style.danger : (menuBtn.destructive ? "#eb857f" : Style.textPrimary)
                font.family: Style.fontText
                font.pixelSize: 12
                font.weight: Font.Medium
            }

            Rectangle {
                visible: menuBtn.checkedDot
                Layout.alignment: Qt.AlignVCenter
                width: 6
                height: 6
                radius: 3
                color: Style.gold
            }
        }

        MouseArea {
            id: btnMouse
            anchors.fill: parent
            hoverEnabled: true
            onClicked: menuBtn.triggered()
        }
    }
}
