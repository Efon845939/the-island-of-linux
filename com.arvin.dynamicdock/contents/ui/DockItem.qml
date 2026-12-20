// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import org.kde.kirigami as Kirigami
import "DockStyle.js" as Style

/**
 * Single app slot inside Dynamic Dock. Keeps steady slot width/height for jitter-free
 * hover and zero Wayland PanelView churn, while animating icon scale/lift via springs.
 */
Item {
    id: item
    required property var tasksModel
    property int itemIndex: -1
    property string itemTitle: ""
    property var itemIcon: ""
    property string launcherUrl: ""
    property bool isWindow: false
    property bool isLauncher: false
    property bool hasLauncher: false
    property bool isActive: false
    property bool isMinimized: false
    property bool isGroupParent: false
    property int childCount: 0
    property bool isDemandingAttention: false
    property bool isStartup: false
    property bool isClosable: true
    property bool isMaximizable: true
    property bool isMinimizable: true
    property bool isKeepAbove: false
    property var winIdList: []

    property int iconSize: 52
    property int slotWidth: iconSize + 14
    property int capsuleHeight: iconSize + 20
    property int bottomBleed: 8
    property bool reduceMotion: false
    property bool popoverOpenHere: false
    property bool previewOpenHere: false

    readonly property bool areaContainsMouse: area.containsMouse
    readonly property bool hovered: area.containsMouse || popoverOpenHere || previewOpenHere
    readonly property bool pressed: area.pressedButtons !== Qt.NoButton

    signal hoverStateChanged(var dockItem, bool inside)
    signal leftClicked(var dockItem)
    signal middleClicked(var dockItem)
    signal rightClicked(var dockItem)
    signal wheelScrolled(var dockItem, int deltaY)
    signal reorderStep(int rowIndex, int delta)

    width: slotWidth
    height: capsuleHeight

    function snapshotData() {
        return {
            title: itemTitle,
            icon: itemIcon,
            launcherUrl: launcherUrl,
            isWindow: isWindow,
            isLauncher: isLauncher,
            hasLauncher: hasLauncher,
            isActive: isActive,
            isMinimized: isMinimized,
            isGroupParent: isGroupParent,
            childCount: childCount,
            isDemandingAttention: isDemandingAttention,
            isClosable: isClosable,
            isMaximizable: isMaximizable,
            isMinimizable: isMinimizable,
            isKeepAbove: isKeepAbove,
            winIds: winIdList || []
        };
    }

    // Concentric soft tile backdrop behind active/hovered icon (stops above base pill indicator)
    Rectangle {
        id: tileBg
        objectName: "dockItemTile"
        anchors.horizontalCenter: parent.horizontalCenter
        y: 5 + iconHost.liftOffset * 0.45
        width: item.iconSize + 8
        height: item.iconSize + 6
        radius: Math.min(20, width / 2)
        color: item.pressed ? Style.fillPress
            : item.hovered ? Style.fillHover
            : (item.isActive ? Style.tileActiveGlow : "transparent")
        antialiasing: true

        Behavior on color {
            enabled: !item.reduceMotion
            ColorAnimation { duration: 120; easing.type: Easing.OutCubic }
        }
    }

    Item {
        id: iconHost
        objectName: "dockIconHost"
        width: item.iconSize
        height: item.iconSize
        anchors.horizontalCenter: parent.horizontalCenter
        property real liftOffset: item.pressed ? 1 : (item.hovered ? -5 : 0)
        y: Math.round((item.height - height) / 2) - 2 + liftOffset
        scale: item.pressed ? 0.90 : (item.hovered ? 1.16 : 1.0)
        transformOrigin: Item.Bottom

        Behavior on liftOffset {
            enabled: !item.reduceMotion
            SpringAnimation { spring: 5.2; damping: 0.74; mass: 1 }
        }
        Behavior on scale {
            enabled: !item.reduceMotion
            SpringAnimation { spring: 5.2; damping: 0.74; mass: 1 }
        }

        opacity: 1
        SequentialAnimation on opacity {
            running: item.isStartup && !item.isWindow && !item.reduceMotion
            loops: Animation.Infinite
            NumberAnimation { to: 0.45; duration: 480; easing.type: Easing.InOutSine }
            NumberAnimation { to: 1.0; duration: 480; easing.type: Easing.InOutSine }
            onRunningChanged: if (!running) iconHost.opacity = 1
        }

        Kirigami.Icon {
            anchors.fill: parent
            source: item.itemIcon
            smooth: true
            active: item.hovered
        }

        // Group count badge (multi-window apps)
        Rectangle {
            id: countBadge
            visible: item.childCount > 1
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.topMargin: -3
            anchors.rightMargin: -4
            width: Math.max(17, badgeText.implicitWidth + 7)
            height: 17
            radius: 8.5
            color: Style.textPrimary
            border.width: 1.5
            border.color: Style.surfaceSolid
            antialiasing: true

            Text {
                id: badgeText
                anchors.centerIn: parent
                text: String(item.childCount)
                textFormat: Text.PlainText
                color: Style.surfaceSolid
                font.family: Style.fontNumbers
                font.pixelSize: 10
                font.weight: Font.Bold
                font.features: ({ "tnum": 1 })
            }
        }
    }

    // Active / Running / Attention pill indicator at the base of the icon
    Rectangle {
        id: indicator
        objectName: "dockIndicator"
        visible: item.isWindow || item.isStartup
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 5
        width: item.isActive ? (item.childCount > 1 ? 18 : 14) : (item.childCount > 1 ? 9 : 5)
        height: item.isActive ? 3 : 4
        radius: height / 2
        color: item.isDemandingAttention ? Style.danger
            : item.isActive ? Style.indicatorActive
            : item.isMinimized ? Style.indicatorMinimized
            : Style.indicatorRunning
        antialiasing: true

        Behavior on width {
            enabled: !item.reduceMotion
            NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
        }
        Behavior on height {
            enabled: !item.reduceMotion
            NumberAnimation { duration: 140; easing.type: Easing.OutCubic }
        }
        Behavior on color {
            enabled: !item.reduceMotion
            ColorAnimation { duration: 140 }
        }

        SequentialAnimation on opacity {
            running: item.isDemandingAttention && !item.reduceMotion
            loops: Animation.Infinite
            NumberAnimation { to: 0.35; duration: 420; easing.type: Easing.InOutSine }
            NumberAnimation { to: 1.0; duration: 420; easing.type: Easing.InOutSine }
            onRunningChanged: if (!running) indicator.opacity = 1
        }
    }

    MouseArea {
        id: area
        objectName: "dockItemMouseArea"
        anchors.fill: parent
        anchors.leftMargin: -3
        anchors.rightMargin: -3
        anchors.bottomMargin: -item.bottomBleed
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
        property real pressRowX: 0
        property bool draggingReorder: false

        onEntered: item.hoverStateChanged(item, true)
        onExited: item.hoverStateChanged(item, false)

        onPressed: mouse => {
            if (mouse.button === Qt.LeftButton && item.parent) {
                pressRowX = area.mapToItem(item.parent, mouse.x, 0).x;
                draggingReorder = false;
            }
        }

        onPositionChanged: mouse => {
            if (!(mouse.buttons & Qt.LeftButton) || !item.parent) return;
            const currentRowX = area.mapToItem(item.parent, mouse.x, 0).x;
            const dx = currentRowX - pressRowX;
            const threshold = item.slotWidth * 0.72;
            if (Math.abs(dx) >= threshold) {
                const step = dx > 0 ? 1 : -1;
                draggingReorder = true;
                pressRowX += step * item.slotWidth;
                item.reorderStep(item.itemIndex, step);
            }
        }

        onReleased: mouse => {
            if (mouse.button === Qt.LeftButton) {
                const wasDrag = draggingReorder;
                draggingReorder = false;
                if (wasDrag) return;
                if (containsMouse) item.leftClicked(item);
            } else if (mouse.button === Qt.MiddleButton && containsMouse) {
                item.middleClicked(item);
            } else if (mouse.button === Qt.RightButton && containsMouse) {
                item.rightClicked(item);
            }
        }

        onWheel: wheel => {
            if (wheel.angleDelta.y !== 0) {
                item.wheelScrolled(item, wheel.angleDelta.y);
                wheel.accepted = true;
            }
        }
    }
}
