// SPDX-License-Identifier: GPL-3.0-or-later
// Floating agenda detail card revealed on hovering CalendarSatellite without altering capsule geometry.
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.plasma.core as PlasmaCore
import "IslandStyle.js" as Style
import "LinkText.js" as LinkText

QtObject {
    id: controller
    required property var rootItem
    required property var satellite
    required property var agenda

    property bool open: false
    readonly property int cardWidth: 300
    readonly property bool pointerInside: !!(satellite && satellite.capsuleHovered === true) || cardHover.hovered
    readonly property bool allowed: !!(satellite && satellite.permitted === true && satellite.surfaceBlocked !== true
        && rootItem && rootItem.setting("showCalendarHoverCard", true)
        && rootItem.islandVisible !== true && rootItem.gestureStage === 0)

    function openMainEvent() {
        open = false;
        if (satellite && typeof satellite.showEvent === "function") {
            satellite.showEvent();
        }
    }

    function syncHover() {
        if (!allowed) {
            hoverOpenTimer.stop();
            hoverCloseTimer.stop();
            open = false;
            return;
        }
        if (pointerInside) {
            hoverCloseTimer.stop();
            if (!open && !hoverOpenTimer.running) hoverOpenTimer.restart();
        } else {
            hoverOpenTimer.stop();
            if (open && !hoverCloseTimer.running) hoverCloseTimer.restart();
        }
    }

    onAllowedChanged: syncHover()
    onPointerInsideChanged: syncHover()

    property var _hoverOpenTimer: Timer {
        id: hoverOpenTimer
        interval: 160
        repeat: false
        onTriggered: {
            if (controller.allowed && controller.pointerInside) {
                if (controller.agenda && controller.agenda.enabled === true) {
                    controller.agenda.nowMs = Date.now();
                }
                controller.open = true;
            }
        }
    }

    property var _hoverCloseTimer: Timer {
        id: hoverCloseTimer
        interval: 220
        repeat: false
        onTriggered: {
            if (!controller.pointerInside) controller.open = false;
        }
    }

    property var _hoverWindow: PlasmaCore.Dialog {
        id: hoverCard
        objectName: "calendarSatelliteHoverCard"
        property real shown: (controller.open && controller.allowed) ? 1 : 0
        Behavior on shown { enabled: !(controller.rootItem && controller.rootItem.reduceMotion); NumberAnimation { duration: 155; easing.type: Easing.OutCubic } }
        visible: shown > 0.01 && controller.allowed
        title: "Efon Takvim Detay"
        backgroundHints: PlasmaCore.Dialog.NoBackground
        location: PlasmaCore.Types.Floating
        type: PlasmaCore.Dialog.CriticalNotification
        flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
        outputOnly: false
        hideOnWindowDeactivate: false

        readonly property rect dispRect: controller.satellite ? controller.satellite.effDisplay : Qt.rect(0, 0, 1920, 1080)
        readonly property real minX: dispRect.x + 12
        readonly property real maxX: Math.max(minX, dispRect.x + dispRect.width - controller.cardWidth - 12)
        readonly property real desiredX: controller.satellite
            ? (controller.satellite.placeRight
                ? controller.satellite.targetX
                : (controller.satellite.targetX + controller.satellite.capsuleWidth - controller.cardWidth))
            : 12
        x: Math.round(Math.max(minX, Math.min(maxX, desiredX)))
        y: controller.satellite ? Math.round(controller.satellite.targetY + controller.satellite.capsuleHeight + 8) : 52

        mainItem: Item {
            width: controller.cardWidth
            height: hoverCardSurface.height

            Rectangle {
                id: hoverCardSurface
                objectName: "calendarSatelliteHoverSurface"
                width: controller.cardWidth
                height: Math.max(48, Math.round(contentCol.implicitHeight + 22))
                radius: Style.radiusCard
                color: Style.popover
                border.width: 1
                border.color: Style.edgeHover
                opacity: hoverCard.shown
                scale: 0.94 + 0.06 * hoverCard.shown
                transformOrigin: (controller.satellite && controller.satellite.placeRight) ? Item.TopLeft : Item.TopRight

                HoverHandler {
                    id: cardHover
                }

                Column {
                    id: contentCol
                    x: 11
                    y: 11
                    width: controller.cardWidth - 22
                    spacing: 7

                    // 1. Header badge + countdown pill
                    Item {
                        width: contentCol.width
                        height: Math.max(statusBadgeTxt.implicitHeight, cdPill.visible ? cdPill.height : 0)
                        Row {
                            anchors.left: parent.left
                            anchors.right: cdPill.visible ? cdPill.left : parent.right
                            anchors.rightMargin: cdPill.visible ? 8 : 0
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 7; height: 7; radius: 3.5
                                color: (controller.agenda && controller.agenda.ongoing) ? Style.green : Style.gold
                            }
                            Text {
                                id: statusBadgeTxt
                                width: Math.max(20, parent.width - 13)
                                text: (controller.agenda && controller.agenda.ongoing)
                                    ? "Happening Now"
                                    : ((controller.agenda && controller.agenda.todayTotalCount > 1)
                                        ? ("Upcoming · " + controller.agenda.todayTotalCount + " today")
                                        : "Upcoming Event")
                                textFormat: Text.PlainText
                                color: (controller.agenda && controller.agenda.ongoing) ? Style.green : Style.gold
                                font.family: Style.fontText
                                font.pixelSize: Style.px(Style.sizeMicro, controller.rootItem.setting("fontScale", 115))
                                font.weight: Font.DemiBold
                                elide: Text.ElideRight
                            }
                        }
                        Rectangle {
                            id: cdPill
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            visible: !!(controller.agenda && controller.agenda.countdown !== "")
                            radius: height / 2
                            height: 19
                            width: cdPillTxt.implicitWidth + 12
                            color: (controller.agenda && controller.agenda.ongoing) ? Qt.rgba(48/255, 209/255, 88/255, 0.16) : Style.fill
                            border.width: 1
                            border.color: (controller.agenda && controller.agenda.ongoing) ? Qt.rgba(48/255, 209/255, 88/255, 0.35) : Style.edge
                            Text {
                                id: cdPillTxt
                                anchors.centerIn: parent
                                text: controller.agenda ? controller.agenda.countdown : ""
                                textFormat: Text.PlainText
                                color: (controller.agenda && controller.agenda.ongoing) ? Style.green : Style.textPrimary
                                font.family: Style.fontNumbers
                                font.pixelSize: Style.px(9.5, controller.rootItem.setting("fontScale", 115))
                                font.weight: Font.Medium
                                font.features: ({ "tnum": 1 })
                            }
                        }
                    }

                    // 2. Full event title (untruncated wrap)
                    Text {
                        objectName: "calendarHoverFullTitle"
                        width: contentCol.width
                        text: controller.agenda ? controller.agenda.title : ""
                        textFormat: Text.PlainText
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        color: Style.textPrimary
                        font.family: Style.fontText
                        font.pixelSize: Style.px(Style.sizeBody, controller.rootItem.setting("fontScale", 115))
                        font.weight: Font.DemiBold
                    }

                    // 3. Time range, duration & calendar label
                    Item {
                        width: contentCol.width
                        height: Math.max(14, timeRangeTxt.implicitHeight)
                        IslandIcon {
                            id: calTimeIco
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            width: 13; height: 13
                            iconName: "calendar"
                            tint: Style.textSecondary
                        }
                        Text {
                            id: calSourceTxt
                            visible: !!(controller.agenda && controller.agenda.calendarName !== "")
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            width: visible ? Math.min(110, implicitWidth) : 0
                            text: controller.agenda ? controller.agenda.calendarName : ""
                            textFormat: Text.PlainText
                            color: Style.textTertiary
                            font.family: Style.fontText
                            font.pixelSize: Style.px(9.5, controller.rootItem.setting("fontScale", 115))
                            elide: Text.ElideRight
                            maximumLineCount: 1
                        }
                        Text {
                            id: timeRangeTxt
                            objectName: "calendarHoverTimeRange"
                            anchors.left: calTimeIco.right
                            anchors.leftMargin: 6
                            anchors.right: calSourceTxt.visible ? calSourceTxt.left : parent.right
                            anchors.rightMargin: calSourceTxt.visible ? 8 : 0
                            anchors.verticalCenter: parent.verticalCenter
                            text: {
                                if (!controller.agenda) return "";
                                return controller.agenda.durationLabel
                                    ? (controller.agenda.timeRange + " · " + controller.agenda.durationLabel)
                                    : controller.agenda.timeRange;
                            }
                            textFormat: Text.PlainText
                            color: Style.textSecondary
                            font.family: Style.fontNumbers
                            font.pixelSize: Style.px(Style.sizeMicro, controller.rootItem.setting("fontScale", 115))
                            font.features: ({ "tnum": 1 })
                            elide: Text.ElideRight
                        }
                    }

                    // 4. Live progress track during an ongoing event
                    Rectangle {
                        visible: !!(controller.agenda && controller.agenda.ongoing && controller.agenda.progress > 0)
                        width: contentCol.width
                        height: 4
                        radius: 2
                        color: Style.fill
                        Rectangle {
                            width: controller.agenda ? Math.max(4, Math.round(parent.width * controller.agenda.progress)) : 0
                            height: parent.height
                            radius: 2
                            color: Style.green
                        }
                    }

                    // 5. Location
                    Row {
                        visible: !!(controller.agenda && controller.agenda.locationText !== "")
                        width: contentCol.width
                        spacing: 6
                        Text {
                            id: locPrefix
                            anchors.verticalCenter: parent.verticalCenter
                            text: "Location:"
                            textFormat: Text.PlainText
                            color: Style.textTertiary
                            font.family: Style.fontText
                            font.pixelSize: Style.px(9.5, controller.rootItem.setting("fontScale", 115))
                            font.weight: Font.Medium
                        }
                        Text {
                            objectName: "calendarHoverLocation"
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.max(20, parent.width - locPrefix.implicitWidth - 6)
                            text: controller.agenda ? controller.agenda.locationText : ""
                            textFormat: Text.PlainText
                            color: Style.textSecondary
                            font.family: Style.fontText
                            font.pixelSize: Style.px(Style.sizeMicro, controller.rootItem.setting("fontScale", 115))
                            elide: Text.ElideRight
                            maximumLineCount: 1
                        }
                    }

                    // 6. Description snippet
                    Text {
                        objectName: "calendarHoverDescription"
                        visible: !!(controller.agenda && controller.agenda.descriptionText !== "")
                        width: contentCol.width
                        text: controller.agenda ? controller.agenda.descriptionText : ""
                        textFormat: Text.PlainText
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        color: Style.textSecondary
                        font.family: Style.fontText
                        font.pixelSize: Style.px(Style.sizeMicro, controller.rootItem.setting("fontScale", 115))
                    }

                    // 7. Attendees count & Join Meeting action button
                    Item {
                        visible: !!(controller.agenda && (controller.agenda.attendeesCount > 0 || controller.agenda.meetingUrl !== ""))
                        width: contentCol.width
                        height: 22
                        Text {
                            visible: !!(controller.agenda && controller.agenda.attendeesCount > 0)
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: (controller.agenda ? controller.agenda.attendeesCount : 0) + " attendees"
                            textFormat: Text.PlainText
                            color: Style.textTertiary
                            font.family: Style.fontText
                            font.pixelSize: Style.px(9.5, controller.rootItem.setting("fontScale", 115))
                        }
                        QQC2.AbstractButton {
                            objectName: "calendarHoverJoinBtn"
                            visible: !!(controller.agenda && controller.agenda.meetingUrl !== "")
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            height: 22
                            width: joinTxt.implicitWidth + 14
                            hoverEnabled: true
                            onClicked: {
                                controller.open = false;
                                if (controller.agenda && LinkText.isValidWebUrl(controller.agenda.meetingUrl)) {
                                    Qt.openUrlExternally(controller.agenda.meetingUrl);
                                }
                            }
                            background: Rectangle {
                                radius: height / 2
                                color: parent.hovered ? Qt.rgba(48/255, 209/255, 88/255, 0.28) : Qt.rgba(48/255, 209/255, 88/255, 0.16)
                                border.width: 1
                                border.color: Qt.rgba(48/255, 209/255, 88/255, 0.42)
                            }
                            contentItem: Text {
                                id: joinTxt
                                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                text: "Join Meeting"
                                textFormat: Text.PlainText
                                color: Style.green
                                font.family: Style.fontText
                                font.pixelSize: Style.px(9.5, controller.rootItem.setting("fontScale", 115))
                                font.weight: Font.DemiBold
                            }
                        }
                    }

                    // 8. Upcoming queue ("Sıradaki")
                    Rectangle {
                        visible: !!(controller.agenda && controller.agenda.upcomingEvents && controller.agenda.upcomingEvents.length > 0)
                        width: contentCol.width
                        height: 1
                        color: Style.edge
                    }
                    Column {
                        objectName: "calendarHoverUpcomingCol"
                        visible: !!(controller.agenda && controller.agenda.upcomingEvents && controller.agenda.upcomingEvents.length > 0)
                        width: contentCol.width
                        spacing: 3
                        Text {
                            text: "Up next"
                            textFormat: Text.PlainText
                            color: Style.textTertiary
                            font.family: Style.fontText
                            font.pixelSize: Style.px(9.5, controller.rootItem.setting("fontScale", 115))
                            font.weight: Font.DemiBold
                        }
                        Repeater {
                            model: controller.agenda ? (controller.agenda.upcomingEvents || []) : []
                            delegate: QQC2.AbstractButton {
                                required property var modelData
                                width: contentCol.width
                                height: 22
                                padding: 0
                                hoverEnabled: true
                                onClicked: {
                                    controller.open = false;
                                    controller.rootItem.openCalendarEvent(modelData);
                                }
                                background: Rectangle {
                                    radius: 6
                                    color: parent.hovered ? Style.fill : "transparent"
                                }
                                contentItem: Item {
                                    anchors.fill: parent
                                    Text {
                                        id: upTimeTxt
                                        anchors.left: parent.left
                                        anchors.leftMargin: 4
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.timeBadge || ""
                                        textFormat: Text.PlainText
                                        color: Style.gold
                                        font.family: Style.fontNumbers
                                        font.pixelSize: Style.px(9.5, controller.rootItem.setting("fontScale", 115))
                                        font.weight: Font.Medium
                                        font.features: ({ "tnum": 1 })
                                    }
                                    Text {
                                        id: upCdTxt
                                        anchors.right: parent.right
                                        anchors.rightMargin: 4
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.countdown || ""
                                        textFormat: Text.PlainText
                                        color: Style.textTertiary
                                        font.family: Style.fontNumbers
                                        font.pixelSize: Style.px(9, controller.rootItem.setting("fontScale", 115))
                                        font.features: ({ "tnum": 1 })
                                    }
                                    Text {
                                        anchors.left: upTimeTxt.right
                                        anchors.leftMargin: 6
                                        anchors.right: upCdTxt.left
                                        anchors.rightMargin: 6
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: modelData.title || ""
                                        textFormat: Text.PlainText
                                        color: Style.textPrimary
                                        font.family: Style.fontText
                                        font.pixelSize: Style.px(Style.sizeMicro, controller.rootItem.setting("fontScale", 115))
                                        elide: Text.ElideRight
                                        maximumLineCount: 1
                                    }
                                }
                            }
                        }
                    }

                    // 9. Hint
                    Text {
                        width: contentCol.width
                        text: "Click to open in calendar"
                        textFormat: Text.PlainText
                        color: Style.textTertiary
                        font.family: Style.fontText
                        font.pixelSize: Style.px(9, controller.rootItem.setting("fontScale", 115))
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    z: -1
                    cursorShape: Qt.PointingHandCursor
                    onClicked: controller.openMainEvent()
                }
            }
        }
    }
}
