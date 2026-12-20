// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Window
import org.kde.plasma.core as PlasmaCore

/**
 * Slim bottom-center screen-edge wake zone when DockWindow has smoothly slid down
 * behind an overlapping/maximized window.
 */
PlasmaCore.Dialog {
    id: sensor
    property rect screenRect: Qt.rect(0, 0, 1920, 1080)
    property real sensorWidth: 520
    property bool enabledSensor: false
    readonly property bool edgeHovered: sensorHover.hovered

    signal summonRequested()

    title: "Efon Dynamic Dock Edge Sensor"
    visible: enabledSensor
    opacity: 1
    backgroundHints: PlasmaCore.Dialog.NoBackground
    location: PlasmaCore.Types.Floating
    type: PlasmaCore.Dialog.Notification
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
    hideOnWindowDeactivate: false

    x: Math.round(screenRect.x + (screenRect.width - mainItem.width) / 2)
    y: Math.round(screenRect.y + screenRect.height - mainItem.height)

    onEnabledSensorChanged: {
        if (!enabledSensor) dwellTimer.stop();
    }

    mainItem: Item {
        id: strip
        width: Math.max(160, Math.round(sensor.sensorWidth))
        height: 2

        Rectangle {
            anchors.fill: parent
            color: "#01000000"
        }

        HoverHandler {
            id: sensorHover
            enabled: sensor.enabledSensor
            onHoveredChanged: {
                if (hovered && sensor.enabledSensor) {
                    dwellTimer.restart();
                } else {
                    dwellTimer.stop();
                }
            }
        }

        Timer {
            id: dwellTimer
            interval: 140
            repeat: false
            onTriggered: {
                if (sensorHover.hovered && sensor.enabledSensor) {
                    sensor.summonRequested();
                }
            }
        }
    }
}
