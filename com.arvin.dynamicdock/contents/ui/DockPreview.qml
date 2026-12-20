// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import QtQuick.Window
import QtQml.Models
import org.kde.plasma.core as PlasmaCore
import org.kde.kirigami as Kirigami
import org.kde.taskmanager as TaskManager
import org.kde.pipewire as PipeWire
import "native" as Native
import "DockStyle.js" as Style

/**
 * Windows-11-style hover window preview strip above a running app in Dynamic Dock.
 * Streams live Wayland thumbnails via KDE TaskManager.ScreencastingRequest + KPipeWire
 * and supports Windows Aero Peek when hovering over a thumbnail card without stealing focus.
 */
PlasmaCore.Dialog {
    id: preview
    property var rootItem: null
    property var tasksModel: null
    property bool reduceMotion: false
    property int targetRow: -1
    property var itemData: ({})
    property string targetLauncherUrl: ""
    property string trackedWinUuid: ""
    property real anchorX: 0
    property real anchorY: 0
    property rect screenRect: Qt.rect(0, 0, 1920, 1080)
    property bool open: false
    property real presence: open ? 1 : 0
    property bool enteredPreview: false
    property string hoveredPeekUuid: ""
    readonly property bool hovered: preview.visible && preview.open && previewHover.hovered && previewPointerTracker.inside

    readonly property bool isGroupParent: !!(itemData && itemData.isGroupParent)
    readonly property bool isGroup: isGroupParent && Number(itemData.childCount || 0) > 1
    readonly property var singleWinIds: (itemData && itemData.winIds && typeof itemData.winIds.length === "number") ? itemData.winIds : []
    readonly property string singleUuid: singleWinIds.length > 0 ? String(singleWinIds[0] || "") : ""
    readonly property int cardWidth: isGroup ? 196 : 224
    readonly property int cardHeight: isGroup ? 140 : 154
    property var _cardPool: ({})
    property int activeCardCount: 0

    function requestCardPeek(winUuid) {
        if (!winUuid) return;
        peekGraceTimer.stop();
        if (hoveredPeekUuid === winUuid && dockPeek.peeking && dockPeek.activePeekUuid === winUuid) return;
        hoveredPeekUuid = winUuid;
        if (dockPeek.peeking) {
            dockPeek.peekWindow(winUuid);
        } else {
            peekDwellTimer.restart();
        }
    }

    function releaseCardPeek(winUuid) {
        if (hoveredPeekUuid === winUuid) {
            hoveredPeekUuid = "";
            peekDwellTimer.stop();
            peekGraceTimer.restart();
        }
    }

    Behavior on presence {
        enabled: !preview.reduceMotion
        NumberAnimation {
            duration: preview.open ? 165 : 115
            easing.type: Easing.OutCubic
        }
    }

    function clearCardPool() {
        const pool = _cardPool || {};
        const keys = Object.keys(pool);
        for (let i = 0; i < keys.length; i++) {
            const card = pool[keys[i]];
            if (card) {
                card.visible = false;
                card.parent = null;
                card.destroy();
            }
        }
        _cardPool = ({});
        activeCardCount = 0;
    }

    function hidePreviewNow() {
        hideSafetyTimer.stop();
        visible = false;
        enteredPreview = false;
        hoveredPeekUuid = "";
        peekDwellTimer.stop();
        peekGraceTimer.stop();
        dockPeek.cancelPeek();
        clearCardPool();
    }

    onPresenceChanged: {
        if (!open && presence <= 0.01 && visible) {
            hidePreviewNow();
        }
    }

    title: "Efon Dynamic Dock Preview"
    visible: false
    opacity: 1
    backgroundHints: PlasmaCore.Dialog.NoBackground
    location: PlasmaCore.Types.Floating
    type: PlasmaCore.Dialog.CriticalNotification
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
    hideOnWindowDeactivate: false

    x: {
        const minX = screenRect.x + 8;
        const maxX = Math.max(minX, screenRect.x + screenRect.width - shell.width - 8);
        return Math.round(Math.max(minX, Math.min(maxX, anchorX - shell.width / 2)));
    }
    y: Math.round(anchorY - shell.height - 10)

    function showFor(row, data, gx, gy, scr) {
        hideSafetyTimer.stop();
        closeGraceTimer.stop();
        leaveCloseTimer.stop();
        const nextIds = (data && data.winIds && typeof data.winIds.length === "number") ? data.winIds : [];
        const nextUuid = nextIds.length > 0 ? String(nextIds[0] || "") : "";
        const nextGroup = !!(data && data.isGroupParent && Number(data.childCount || 0) > 1);
        const sameTarget = (targetRow === row && nextUuid === singleUuid && !!isGroup === nextGroup);
        if (dockPeek.peeking && !sameTarget) {
            hoveredPeekUuid = "";
            peekDwellTimer.stop();
            peekGraceTimer.stop();
            dockPeek.cancelPeek();
        }
        targetRow = row;
        itemData = data || {};
        targetLauncherUrl = String((itemData && itemData.launcherUrl) || "");
        if (nextUuid) trackedWinUuid = nextUuid;
        else if (!sameTarget) trackedWinUuid = "";
        anchorX = gx;
        anchorY = gy;
        if (scr && scr.width > 0) screenRect = scr;
        visible = true;
        open = true;
        preview.syncCardsModel();
        Qt.callLater(preview.syncCardsModel);
    }

    function syncFromTasksModel() {
        if (!visible || !open) return;
        let syncedByHost = false;
        if (preview.rootItem && typeof preview.rootItem.liveSnapshotForPreview === "function") {
            const snap = preview.rootItem.liveSnapshotForPreview(preview.targetRow, preview.targetLauncherUrl, preview.trackedWinUuid);
            if (!snap) {
                preview.closeNow();
                return;
            }
            preview.targetRow = snap.row;
            preview.itemData = snap.data || {};
            const wids = (preview.itemData && preview.itemData.winIds) || [];
            if (wids.length > 0 && wids[0]) preview.trackedWinUuid = String(wids[0]);
            if (snap.anchor) {
                preview.anchorX = snap.anchor.x;
                preview.anchorY = snap.anchor.y;
            }
            syncedByHost = true;
        }
        if (syncedByHost && preview.targetLauncherUrl === "" && preview.itemData && preview.itemData.launcherUrl) {
            preview.targetLauncherUrl = String(preview.itemData.launcherUrl);
        }
        preview.syncCardsModel();
    }

    function iconForChildRow(childRow) {
        if (childRow >= 0 && childRow < groupChildInst.count) {
            const obj = groupChildInst.objectAt(childRow);
            if (obj && obj.winIcon !== undefined && obj.winIcon !== null && obj.winIcon !== "") return obj.winIcon;
        }
        return (preview.itemData && preview.itemData.icon !== undefined) ? preview.itemData.icon : "";
    }

    function activateCard(card) {
        if (!card) return;
        peekDwellTimer.stop();
        peekGraceTimer.stop();
        preview.hoveredPeekUuid = "";
        dockPeek.commitPeek(card.winUuid);
        const idx = preview.targetIndex(card.cardChildRow >= 0 ? card.cardChildRow : -1);
        if (idx && preview.tasksModel) preview.tasksModel.requestActivate(idx);
        preview.closeNow();
    }

    function closeCard(card) {
        if (!card) return;
        const closingUid = String(card.winUuid || "");
        const closingKey = String(card.cardKey || "");
        peekDwellTimer.stop();
        peekGraceTimer.stop();
        if (preview.hoveredPeekUuid === closingUid || preview.activeCardCount <= 1) {
            preview.hoveredPeekUuid = "";
            dockPeek.cancelPeek();
        }
        const pool = preview._cardPool || {};
        const keys = Object.keys(pool);
        for (let k = 0; k < keys.length; k++) {
            const sib = pool[keys[k]];
            if (sib && keys[k] !== closingKey && String(sib.winUuid || "") !== "" && String(sib.winUuid || "") !== closingUid) {
                preview.trackedWinUuid = String(sib.winUuid);
                break;
            }
        }
        const idx = preview.targetIndex(card.cardChildRow >= 0 ? card.cardChildRow : -1);
        if (idx && preview.tasksModel) preview.tasksModel.requestClose(idx);
        if (preview.activeCardCount <= 1) {
            preview.closeNow();
        } else {
            preview.cancelClose();
            postCloseSyncTimer.restart();
        }
    }

    function syncCardsModel() {
        if (!visible) return;
        const desired = [];
        const fallbackTitleCounts = {};
        if (preview.isGroupParent && groupChildInst.count > 0) {
            for (let i = 0; i < groupChildInst.count; i++) {
                const obj = groupChildInst.objectAt(i);
                if (!obj) continue;
                const uid = String(obj.winUuid || "");
                const title = String(obj.winTitle || (preview.itemData && preview.itemData.title) || "Window");
                const tCount = (fallbackTitleCounts[title] || 0) + 1;
                fallbackTitleCounts[title] = tCount;
                desired.push({
                    cardKey: uid !== "" ? ("uuid:" + uid) : ("title:" + title + "#" + tCount),
                    cardChildRow: i,
                    winTitle: title,
                    winIcon: (obj.winIcon !== undefined && obj.winIcon !== null && obj.winIcon !== "") ? obj.winIcon : (preview.itemData ? preview.itemData.icon : ""),
                    winUuid: uid,
                    winActive: !!obj.winActive,
                    winMinimized: !!obj.winMinimized,
                    winClosable: obj.winClosable !== false
                });
            }
        } else if (itemData && itemData.isWindow !== false) {
            if (preview.isGroupParent && Object.keys(preview._cardPool || {}).length > 0) {
                return;
            }
            const uid = String(preview.singleUuid || "");
            const title = String((itemData && itemData.title) || "Window");
            desired.push({
                cardKey: uid !== "" ? ("uuid:" + uid) : ("title:" + title + "#1"),
                cardChildRow: -1,
                winTitle: title,
                winIcon: (itemData && itemData.icon !== undefined) ? itemData.icon : "",
                winUuid: uid,
                winActive: !!(itemData && itemData.isActive),
                winMinimized: !!(itemData && itemData.isMinimized),
                winClosable: !(itemData && itemData.isClosable === false)
            });
        }

        const wantKeys = {};
        for (let i = 0; i < desired.length; i++) wantKeys[desired[i].cardKey] = true;

        const oldPool = preview._cardPool || {};
        const nextPool = {};
        const oldKeys = Object.keys(oldPool);
        for (let i = 0; i < oldKeys.length; i++) {
            const key = oldKeys[i];
            if (!wantKeys[key]) {
                const oldCard = oldPool[key];
                if (oldCard) {
                    if (preview.hoveredPeekUuid && oldCard.winUuid === preview.hoveredPeekUuid) {
                        preview.releaseCardPeek(oldCard.winUuid);
                    }
                    oldCard.visible = false;
                    oldCard.parent = null;
                    oldCard.destroy();
                }
            }
        }

        const orderedCards = [];
        for (let i = 0; i < desired.length; i++) {
            const d = desired[i];
            let card = oldPool[d.cardKey];
            if (card) {
                card.cardKey = d.cardKey;
                card.cardChildRow = d.cardChildRow;
                card.winTitle = d.winTitle;
                card.winIcon = d.winIcon;
                card.winUuid = d.winUuid;
                card.winActive = d.winActive;
                card.winMinimized = d.winMinimized;
                card.winClosable = d.winClosable;
            } else {
                card = previewCardComp.createObject(groupCardsRow, {
                    cardKey: d.cardKey,
                    cardChildRow: d.cardChildRow,
                    winTitle: d.winTitle,
                    winIcon: d.winIcon,
                    winUuid: d.winUuid,
                    winActive: d.winActive,
                    winMinimized: d.winMinimized,
                    winClosable: d.winClosable
                });
            }
            if (card) {
                nextPool[d.cardKey] = card;
                orderedCards.push(card);
            }
        }

        preview._cardPool = nextPool;
        preview.activeCardCount = orderedCards.length;
        if (desired.length > 0 && desired[0].winUuid) {
            preview.trackedWinUuid = desired[0].winUuid;
        }
    }

    function updatePosition(gx, gy, scr) {
        anchorX = gx;
        anchorY = gy;
        if (scr && scr.width > 0) screenRect = scr;
    }

    function scheduleClose() {
        if (!visible && !open) return;
        if (preview.hovered) return;
        closeGraceTimer.restart();
    }

    function cancelClose() {
        closeGraceTimer.stop();
        leaveCloseTimer.stop();
    }

    function closeNow() {
        closeGraceTimer.stop();
        leaveCloseTimer.stop();
        peekDwellTimer.stop();
        peekGraceTimer.stop();
        hoveredPeekUuid = "";
        dockPeek.cancelPeek();
        open = false;
        if (reduceMotion || presence <= 0.01) {
            hidePreviewNow();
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

    mainItem: Item {
        id: shell
        readonly property real maxAllowedW: Math.max(240, preview.screenRect.width - 24)
        readonly property real stripW: preview.isGroup || preview.activeCardCount > 1
            ? Math.min(maxAllowedW, Math.max(preview.cardWidth, groupCardsRow.implicitWidth))
            : preview.cardWidth
        width: Math.round(stripW + 16)
        height: preview.cardHeight + 16

        Native.DockPeek {
            id: dockPeek
            objectName: "dockPeekBridge"
        }

        Native.DockPointerTracker {
            id: previewPointerTracker
            objectName: "dockPreviewPointerTracker"
            targetWindow: preview
            active: preview.visible && preview.open
            hitRect: Qt.rect(0, 0, shell.width, shell.height)
            onPointerLeft: {
                if (preview.visible && preview.open) leaveCloseTimer.restart();
            }
        }

        Timer {
            id: hideSafetyTimer
            interval: 220
            repeat: false
            onTriggered: {
                if (!preview.open && preview.visible) preview.hidePreviewNow();
            }
        }

        Timer {
            id: peekDwellTimer
            interval: dockPeek.peeking ? 35 : 260
            repeat: false
            onTriggered: {
                if (preview.visible && preview.open && preview.hoveredPeekUuid !== "") {
                    dockPeek.peekWindow(preview.hoveredPeekUuid);
                }
            }
        }

        Timer {
            id: peekGraceTimer
            interval: 85
            repeat: false
            onTriggered: {
                if (preview.hoveredPeekUuid === "") {
                    dockPeek.cancelPeek();
                }
            }
        }

        HoverHandler {
            id: previewHover
            enabled: preview.visible && preview.open
            onHoveredChanged: {
                if (!preview.visible || !preview.open) return;
                if (hovered) {
                    preview.enteredPreview = true;
                    closeGraceTimer.stop();
                    leaveCloseTimer.stop();
                } else {
                    leaveCloseTimer.restart();
                }
            }
        }

        Timer {
            id: closeGraceTimer
            interval: 170
            repeat: false
            onTriggered: {
                const dockHasThis = !!(preview.rootItem && preview.rootItem.hoveredItem && preview.rootItem.hoveredItem.itemIndex === preview.targetRow);
                if (!preview.hovered && !dockHasThis) {
                    preview.closeNow();
                }
            }
        }

        Timer {
            id: leaveCloseTimer
            interval: 120
            repeat: false
            onTriggered: {
                const dockHasAny = !!(preview.rootItem && preview.rootItem.hoveredItem);
                if (!preview.hovered && !dockHasAny) {
                    preview.closeNow();
                }
            }
        }

        Timer {
            id: modelSyncTimer
            interval: 16
            repeat: false
            onTriggered: preview.syncFromTasksModel()
        }

        Timer {
            id: postCloseSyncTimer
            interval: 90
            repeat: false
            onTriggered: preview.syncFromTasksModel()
        }

        Connections {
            target: preview.tasksModel
            enabled: preview.visible
            ignoreUnknownSignals: true
            function onRowsInserted() { modelSyncTimer.restart(); }
            function onRowsRemoved() { modelSyncTimer.restart(); }
            function onRowsMoved() { modelSyncTimer.restart(); }
            function onDataChanged() { modelSyncTimer.restart(); }
            function onModelReset() { modelSyncTimer.restart(); }
            function onLayoutChanged() { modelSyncTimer.restart(); }
        }

        Binding {
            target: groupPreviewModel
            property: "rootIndex"
            value: (preview.tasksModel && preview.tasksModel.makeModelIndex)
                ? preview.tasksModel.makeModelIndex(Math.max(-1, preview.targetRow), -1)
                : groupPreviewModel.rootIndex
            when: !!preview.tasksModel && preview.isGroupParent && preview.visible && preview.targetRow >= 0
            restoreMode: Binding.RestoreNone
        }

        DelegateModel {
            id: groupPreviewModel
            model: (preview.isGroupParent && preview.visible && preview.targetRow >= 0) ? preview.tasksModel : null
            delegate: QtObject {
                property string winTitle: String(model.display || (preview.itemData && preview.itemData.title) || "Window")
                property var winIcon: model.decoration || (preview.itemData ? preview.itemData.icon : "")
                property string winUuid: (model.WinIdList && model.WinIdList.length > 0) ? String(model.WinIdList[0] || "") : ""
                property bool winActive: !!model.IsActive
                property bool winMinimized: !!model.IsMinimized
                property bool winClosable: model.IsClosable !== false
            }
        }

        Instantiator {
            id: groupChildInst
            model: groupPreviewModel
            onObjectAdded: Qt.callLater(preview.syncFromTasksModel)
            onObjectRemoved: Qt.callLater(preview.syncFromTasksModel)
        }

        Component {
            id: previewCardComp
            PreviewCard {
                width: preview.cardWidth
                height: preview.cardHeight
                streamEnabled: preview.visible && preview.open
                onActivated: preview.activateCard(this)
                onClosed: preview.closeCard(this)
            }
        }

        Rectangle {
            id: cardContainer
            objectName: "dockPreviewSurface"
            anchors.fill: parent
            radius: Style.radiusCard
            color: Style.popoverSolid
            border.width: 0.75
            border.color: Style.edgeHover
            antialiasing: true
            opacity: preview.presence
            scale: 0.94 + 0.06 * preview.presence
            y: 6 * (1 - preview.presence)

            Rectangle {
                x: parent.radius
                y: 0.75
                width: Math.max(0, parent.width - parent.radius * 2)
                height: 0.5
                color: Style.rimSheen
            }

            // Unified preview strip: preserves live PipeWire ScreencastingRequest across 2 -> 1 ungrouping!
            Flickable {
                visible: true
                anchors.fill: parent
                anchors.margins: 8
                contentWidth: groupCardsRow.implicitWidth
                contentHeight: preview.cardHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                interactive: contentWidth > width

                Row {
                    id: groupCardsRow
                    objectName: "dockPreviewCardsRow"
                    spacing: 8
                }
            }
        }
    }

    component PreviewCard: Rectangle {
        id: pcard
        objectName: "dockPreviewCard"
        property string cardKey: ""
        property int cardChildRow: -1
        property string winTitle: ""
        property var winIcon: ""
        property string winUuid: ""
        property bool winActive: false
        property bool winMinimized: false
        property bool winClosable: true
        property bool streamEnabled: false
        readonly property bool cardHovered: cardMouse.containsMouse || cardCloseMouse.containsMouse
        readonly property bool isPeeking: dockPeek.peeking && pcard.winUuid !== "" && dockPeek.activePeekUuid === pcard.winUuid

        onCardHoveredChanged: {
            if (cardHovered && streamEnabled && winUuid !== "") {
                preview.requestCardPeek(winUuid);
            } else {
                preview.releaseCardPeek(winUuid);
            }
        }
        onStreamEnabledChanged: {
            if (!streamEnabled) {
                preview.releaseCardPeek(winUuid);
            } else if (cardHovered && winUuid !== "") {
                preview.requestCardPeek(winUuid);
            }
        }
        onWinUuidChanged: {
            if (cardHovered && streamEnabled && winUuid !== "") {
                preview.requestCardPeek(winUuid);
            }
        }

        signal activated()
        signal closed()

        radius: Style.radiusField + 2
        color: pcard.cardHovered ? "#242834" : (winActive ? "#1c202a" : "#14171f")
        border.width: pcard.isPeeking ? 1.5 : (winActive ? 1.0 : 0.75)
        border.color: pcard.isPeeking ? Style.gold : (pcard.cardHovered ? Style.edgeHover : (winActive ? Style.gold : Style.edge))
        antialiasing: true

        Behavior on color {
            enabled: !preview.reduceMotion
            ColorAnimation { duration: 110 }
        }

        TaskManager.ScreencastingRequest {
            id: screencastReq
            uuid: (pcard.streamEnabled && pcard.winUuid !== "") ? pcard.winUuid : ""
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 7
            spacing: 6

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Kirigami.Icon {
                    Layout.alignment: Qt.AlignVCenter
                    width: 14
                    height: 14
                    source: pcard.winIcon || ""
                }

                Text {
                    Layout.fillWidth: true
                    text: pcard.winTitle
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    color: pcard.winActive ? Style.textPrimary : Style.textBody
                    font.family: Style.fontText
                    font.pixelSize: 12
                    font.weight: pcard.winActive ? Font.DemiBold : Font.Medium
                }

                Rectangle {
                    id: cardCloseBtn
                    objectName: "dockPreviewCloseBtn"
                    Layout.alignment: Qt.AlignVCenter
                    Layout.preferredWidth: 24
                    Layout.preferredHeight: 24
                    visible: pcard.winClosable && (cardMouse.containsMouse || cardCloseMouse.containsMouse)
                    width: 24
                    height: 24
                    radius: 6
                    color: cardCloseMouse.containsMouse ? "#e5ff453a" : "#26ffffff"
                    border.width: 0.75
                    border.color: cardCloseMouse.containsMouse ? "#66ffffff" : "#24ffffff"

                    Text {
                        anchors.centerIn: parent
                        text: "✕"
                        color: Style.textPrimary
                        font.family: Style.fontText
                        font.pixelSize: 12
                        font.weight: Font.Bold
                    }

                    MouseArea {
                        id: cardCloseMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        onClicked: mouse => {
                            mouse.accepted = true;
                            pcard.closed();
                        }
                    }
                }
            }

            Rectangle {
                id: thumbFrame
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: 7
                color: "#12151d"
                border.width: 0.5
                border.color: "#2cffffff"
                clip: true

                // Clean icon backdrop briefly while PipeWire stream connects (works even for minimized windows on KWin Wayland)
                Kirigami.Icon {
                    anchors.centerIn: parent
                    width: 34
                    height: 34
                    source: pcard.winIcon || ""
                    opacity: 0.90
                    visible: pwThumb.nodeId === 0 || !pwThumb.ready
                }

                PipeWire.PipeWireSourceItem {
                    id: pwThumb
                    objectName: "dockLiveThumbnail"
                    anchors.fill: parent
                    anchors.margins: 1
                    nodeId: pcard.streamEnabled ? screencastReq.nodeId : 0
                    allowDmaBuf: true
                    visible: true
                    opacity: (nodeId > 0 && ready) ? 1 : 0
                }
            }
        }

        MouseArea {
            id: cardMouse
            anchors.fill: parent
            anchors.rightMargin: cardCloseBtn.visible ? 30 : 0
            hoverEnabled: true
            onClicked: pcard.activated()
        }
    }
}
