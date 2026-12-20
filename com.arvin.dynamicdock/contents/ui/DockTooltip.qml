// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Window
import org.kde.plasma.core as PlasmaCore
import "DockStyle.js" as Style

/**
 * Floating SF Pro black capsule tooltip positioned cleanly above the hovered dock icon.
 * Hosted inside a static transparent strip matching the monitor width so KWin Wayland never
 * resizes or repositions the top-level PlasmaCore.Dialog between icons (eliminating stale-X lag).
 */
PlasmaCore.Dialog {
    id: tip
    property bool reduceMotion: false
    property bool outlineEnabled: false
    property string labelText: ""
    property string sourceKey: ""
    property int windowCount: 0
    property bool activeTip: false
    property real anchorX: 0
    property real anchorY: 0
    property rect screenRect: Qt.rect(0, 0, 1920, 1080)
    property real presence: activeTip && labelText.length > 0 ? 1 : 0
    property real smoothX: 0
    property bool _snapLock: false
    property bool _snapPending: false
    property bool _shownOnce: false
    property string _lastKey: ""

    Behavior on presence {
        enabled: !tip.reduceMotion
        NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
    }

    property var slideAnimation: NumberAnimation {
        id: slideAnim
        target: tip
        property: "smoothX"
        duration: 110
        easing.type: Easing.OutCubic
    }

    function _snapToAnchor() {
        slideAnim.stop();
        smoothX = anchorX;
    }

    function present(key, title, count, ax, ay, scr) {
        const nextKey = String(key || title || "");
        const shouldSnap = !_shownOnce || !visible || presence <= 0.05 || nextKey !== _lastKey;
        _lastKey = nextKey;
        sourceKey = nextKey;
        _shownOnce = true;
        _snapPending = false;
        _snapLock = true;
        screenRect = scr;
        anchorY = ay;
        labelText = title;
        windowCount = count;
        anchorX = ax;
        if (shouldSnap || reduceMotion) {
            _snapToAnchor();
        } else {
            slideAnim.to = ax;
            slideAnim.restart();
        }
        _snapLock = false;
        activeTip = true;
    }

    onLabelTextChanged: {
        if (_snapLock) return;
        sourceKey = "";
        if (labelText !== _lastKey) {
            _lastKey = labelText;
            _shownOnce = true;
            _snapPending = true;
            _snapToAnchor();
            Qt.callLater(function() { tip._snapPending = false; });
        }
    }

    onAnchorXChanged: {
        if (_snapLock) return;
        if (_snapPending || reduceMotion || !visible || presence <= 0.05) {
            _snapPending = false;
            _snapToAnchor();
        } else {
            slideAnim.to = anchorX;
            slideAnim.restart();
        }
    }

    Component.onCompleted: {
        _lastKey = sourceKey !== "" ? sourceKey : labelText;
        _shownOnce = visible && labelText.length > 0;
        smoothX = anchorX;
    }

    title: "Efon Dynamic Dock Tooltip"
    visible: presence > 0.01 && labelText.length > 0
    opacity: 1
    backgroundHints: PlasmaCore.Dialog.NoBackground
    location: PlasmaCore.Types.Floating
    type: PlasmaCore.Dialog.CriticalNotification
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
    outputOnly: true
    hideOnWindowDeactivate: false

    x: Math.round(screenRect.x)
    y: Math.round(anchorY - container.height - 6)

    mainItem: Item {
        id: container
        width: Math.max(320, Math.round(tip.screenRect.width))
        height: 40

        Rectangle {
            id: surface
            objectName: "dockTooltipSurface"
            width: Math.max(64, Math.min(300, Math.ceil(rowItem.implicitWidth + 26)))
            height: 32
            readonly property real minCenterX: 8 + width / 2
            readonly property real maxCenterX: Math.max(minCenterX, container.width - 8 - width / 2)
            readonly property real localCenterX: tip.smoothX - tip.screenRect.x
            x: Math.round(Math.max(minCenterX, Math.min(maxCenterX, localCenterX)) - width / 2)
            y: Math.round(container.height - height - 4 + 5 * (1 - tip.presence))
            radius: height / 2
            color: Style.surfaceSolid
            border.width: tip.outlineEnabled ? 0.75 : 0
            border.color: Style.edge
            antialiasing: true
            opacity: tip.presence
            scale: 0.90 + 0.10 * tip.presence

            Rectangle {
                visible: tip.outlineEnabled
                x: parent.radius
                y: 0.75
                width: Math.max(0, parent.width - parent.radius * 2)
                height: 0.5
                color: Style.rimSheen
            }

            Row {
                id: rowItem
                anchors.centerIn: parent
                spacing: 6

                Text {
                    objectName: "dockTooltipText"
                    anchors.verticalCenter: parent.verticalCenter
                    text: tip.labelText
                    textFormat: Text.PlainText
                    color: Style.textPrimary
                    font.family: Style.fontText
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    width: Math.min(implicitWidth, 220)
                }

                Rectangle {
                    visible: tip.windowCount > 1
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(16, countLabel.implicitWidth + 8)
                    height: 16
                    radius: 8
                    color: Style.fill

                    Text {
                        id: countLabel
                        anchors.centerIn: parent
                        text: String(tip.windowCount)
                        textFormat: Text.PlainText
                        color: Style.textSecondary
                        font.family: Style.fontNumbers
                        font.pixelSize: 10
                        font.weight: Font.DemiBold
                        font.features: ({ "tnum": 1 })
                    }
                }
            }
        }
    }
}
