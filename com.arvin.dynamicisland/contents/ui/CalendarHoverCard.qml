// SPDX-License-Identifier: GPL-3.0-or-later
// Expanded Calendar Island revealed when hovering the Calendar Satellite pill.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.plasma.core as PlasmaCore
import "IslandStyle.js" as Style
import "LinkText.js" as LinkText
import "I18n.js" as I18n

QtObject {
    id: controller
    required property var rootItem
    required property var satellite
    required property var agenda

    property bool open: false
    property date viewMonth: new Date(new Date().getFullYear(), new Date().getMonth(), 1)
    property date selectedDate: new Date()
    property bool customDaySelected: false

    readonly property int cardWidth: 484
    readonly property var months: rootItem ? I18n.months(rootItem) : ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    readonly property var weekdays: rootItem ? I18n.weekdays(rootItem) : ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
    readonly property var allEvents: (rootItem && rootItem.calendarData && Array.isArray(rootItem.calendarData.events)) ? rootItem.calendarData.events : []
    readonly property bool pointerInside: !!(satellite && satellite.capsuleHovered === true) || cardHover.hovered
    readonly property bool allowed: !!(satellite && satellite.permitted === true && satellite.surfaceBlocked !== true
        && rootItem && rootItem.setting("showCalendarHoverCard", true)
        && rootItem.islandVisible !== true && rootItem.gestureStage === 0)

    function dateKey(d) { return Qt.formatDate(d, "yyyy-MM-dd"); }
    function dayAt(index) { return new Date(viewMonth.getFullYear(), viewMonth.getMonth(), 1 - ((viewMonth.getDay() + 6) % 7) + index); }
    function dayEvents(d) {
        const s = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
        const e = s + 86400000;
        return allEvents.filter(ev => new Date(ev.start).getTime() < e && new Date(ev.end).getTime() > s);
    }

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
    onOpenChanged: {
        if (open) {
            const now = new Date();
            selectedDate = now;
            viewMonth = new Date(now.getFullYear(), now.getMonth(), 1);
            customDaySelected = false;
        }
    }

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
        interval: 230
        repeat: false
        onTriggered: {
            if (!controller.pointerInside) controller.open = false;
        }
    }

    property var _hoverWindow: PlasmaCore.Dialog {
        id: hoverCard
        objectName: "calendarSatelliteHoverCard"
        property real shown: (controller.open && controller.allowed) ? 1 : 0
        Behavior on shown { enabled: !(controller.rootItem && controller.rootItem.reduceMotion); NumberAnimation { duration: 170; easing.type: Easing.OutCubic } }
        visible: shown > 0.01 && controller.allowed
        title: "Dynamic Calendar Island"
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
                height: Math.max(246, Math.round(mainRow.implicitHeight + 32))
                radius: 26
                color: Style.surfaceSolid
                border.width: 0
                opacity: hoverCard.shown
                scale: 0.94 + 0.06 * hoverCard.shown
                transformOrigin: (controller.satellite && controller.satellite.placeRight) ? Item.TopLeft : Item.TopRight

                HoverHandler { id: cardHover }

                RowLayout {
                    id: mainRow
                    x: 18
                    y: 16
                    width: controller.cardWidth - 36
                    spacing: 14

                    // Left pane: Expanded Calendar Island Month Grid
                    ColumnLayout {
                        Layout.preferredWidth: 214
                        Layout.minimumWidth: 214
                        Layout.alignment: Qt.AlignTop
                        spacing: 8

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            QQC2.AbstractButton {
                                implicitWidth: 22; implicitHeight: 22
                                hoverEnabled: true
                                onClicked: controller.viewMonth = new Date(controller.viewMonth.getFullYear(), controller.viewMonth.getMonth() - 1, 1)
                                background: Rectangle { radius: 11; color: parent.hovered ? Style.fillHover : Style.fill }
                                contentItem: IslandIcon { anchors.centerIn: parent; width: 12; height: 12; iconName: "go-previous"; tint: Style.ink }
                            }
                            Text {
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignHCenter
                                text: controller.months[controller.viewMonth.getMonth()] + " " + controller.viewMonth.getFullYear()
                                textFormat: Text.PlainText
                                color: Style.textPrimary
                                font.family: Style.fontDisplay
                                font.pixelSize: Style.px(13, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                font.weight: Font.DemiBold
                            }
                            QQC2.AbstractButton {
                                visible: controller.customDaySelected || controller.dateKey(controller.viewMonth) !== controller.dateKey(new Date(new Date().getFullYear(), new Date().getMonth(), 1))
                                implicitWidth: todayJumpTxt.implicitWidth + 10; implicitHeight: 20
                                hoverEnabled: true
                                onClicked: {
                                    const now = new Date();
                                    controller.viewMonth = new Date(now.getFullYear(), now.getMonth(), 1);
                                    controller.selectedDate = now;
                                    controller.customDaySelected = false;
                                }
                                background: Rectangle { radius: 10; color: parent.hovered ? Style.fillHover : Style.fill }
                                contentItem: Text {
                                    id: todayJumpTxt
                                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                    text: controller.rootItem ? I18n.t(controller.rootItem, "cal.today") : "Today"
                                    color: Style.textPrimary
                                    font.family: Style.fontText
                                    font.pixelSize: Style.px(9.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                }
                            }
                            QQC2.AbstractButton {
                                implicitWidth: 22; implicitHeight: 22
                                hoverEnabled: true
                                onClicked: controller.viewMonth = new Date(controller.viewMonth.getFullYear(), controller.viewMonth.getMonth() + 1, 1)
                                background: Rectangle { radius: 11; color: parent.hovered ? Style.fillHover : Style.fill }
                                contentItem: IslandIcon { anchors.centerIn: parent; width: 12; height: 12; iconName: "go-next"; tint: Style.ink }
                            }
                        }

                        GridLayout {
                            columns: 7
                            columnSpacing: 2
                            rowSpacing: 2
                            Layout.fillWidth: true

                            Repeater {
                                model: controller.weekdays
                                delegate: Text {
                                    required property string modelData
                                    Layout.fillWidth: true
                                    horizontalAlignment: Text.AlignHCenter
                                    text: modelData
                                    color: Style.textTertiary
                                    font.family: Style.fontText
                                    font.pixelSize: Style.px(9, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                    font.weight: Font.Medium
                                }
                            }

                            Repeater {
                                model: 42
                                delegate: QQC2.AbstractButton {
                                    id: dayCell
                                    required property int index
                                    readonly property date dateVal: controller.dayAt(index)
                                    readonly property bool inMonth: dateVal.getMonth() === controller.viewMonth.getMonth()
                                    readonly property bool isToday: controller.dateKey(dateVal) === controller.dateKey(new Date())
                                    readonly property bool isChosen: controller.customDaySelected && controller.dateKey(dateVal) === controller.dateKey(controller.selectedDate)
                                    readonly property bool hasEv: controller.dayEvents(dateVal).length > 0

                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 25
                                    padding: 0
                                    hoverEnabled: true
                                    onClicked: {
                                        controller.selectedDate = dayCell.dateVal;
                                        controller.customDaySelected = true;
                                    }
                                    background: Rectangle {
                                        radius: 9
                                        color: dayCell.isChosen ? Style.goldFillHover
                                            : dayCell.isToday ? Style.fillHover
                                            : dayCell.hovered ? Style.fill : "transparent"
                                    }
                                    contentItem: Item {
                                        Text {
                                            anchors.centerIn: parent
                                            text: dayCell.dateVal.getDate()
                                            color: dayCell.isToday ? Style.gold : (dayCell.inMonth ? Style.textPrimary : Style.textDisabled)
                                            font.family: Style.fontNumbers
                                            font.pixelSize: Style.px(10.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                            font.weight: (dayCell.isToday || dayCell.isChosen) ? Font.DemiBold : Font.Normal
                                            font.features: ({ "tnum": 1 })
                                        }
                                        Rectangle {
                                            visible: dayCell.hasEv
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            anchors.bottom: parent.bottom
                                            anchors.bottomMargin: 2
                                            width: 4; height: 4; radius: 2
                                            color: dayCell.isToday ? Style.danger : Style.gold
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // Hairline vertical divider
                    Rectangle {
                        Layout.preferredWidth: 1
                        Layout.fillHeight: true
                        Layout.minimumHeight: 210
                        color: "#14ffffff"
                    }

                    // Right pane: Agenda details + upcoming queue
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop
                        spacing: 8

                        // Status & Countdown Header
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Rectangle {
                                width: 7; height: 7; radius: 3.5
                                color: (controller.agenda && controller.agenda.ongoing) ? Style.green : Style.gold
                            }
                            Text {
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                                text: controller.customDaySelected
                                    ? (controller.selectedDate.getDate() + " " + controller.months[controller.selectedDate.getMonth()] + " · " + controller.weekdays[(controller.selectedDate.getDay() + 6) % 7])
                                    : ((controller.agenda && controller.agenda.ongoing)
                                        ? (controller.rootItem ? I18n.t(controller.rootItem, "cal.happening_now") : "Happening Now")
                                        : ((controller.agenda && controller.agenda.todayTotalCount > 1)
                                            ? ((controller.rootItem ? I18n.t(controller.rootItem, "cal.upcoming") : "Upcoming") + " · " + controller.agenda.todayTotalCount)
                                            : (controller.rootItem ? I18n.t(controller.rootItem, "cal.upcoming_event") : "Upcoming Event")))
                                textFormat: Text.PlainText
                                color: (controller.agenda && controller.agenda.ongoing && !controller.customDaySelected) ? Style.green : Style.gold
                                font.family: Style.fontText
                                font.pixelSize: Style.px(10.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                font.weight: Font.DemiBold
                            }
                            Rectangle {
                                visible: !controller.customDaySelected && !!(controller.agenda && controller.agenda.countdown !== "")
                                radius: 9
                                height: 18
                                Layout.preferredWidth: cdPillTxt.implicitWidth + 12
                                color: Style.fill
                                Text {
                                    id: cdPillTxt
                                    anchors.centerIn: parent
                                    text: controller.agenda ? controller.agenda.countdown : ""
                                    textFormat: Text.PlainText
                                    color: Style.textPrimary
                                    font.family: Style.fontNumbers
                                    font.pixelSize: Style.px(9.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                    font.features: ({ "tnum": 1 })
                                }
                            }
                        }

                        // Featured / Active event flat obsidian island tile (borderless)
                        Rectangle {
                            visible: !controller.customDaySelected && !!(controller.agenda && controller.agenda.title !== "")
                            Layout.fillWidth: true
                            implicitHeight: featCol.implicitHeight + 16
                            radius: Style.radiusField
                            color: Style.fill

                            ColumnLayout {
                                id: featCol
                                anchors.fill: parent
                                anchors.margins: 8
                                spacing: 5

                                Text {
                                    objectName: "calendarHoverFullTitle"
                                    Layout.fillWidth: true
                                    text: controller.agenda ? controller.agenda.title : ""
                                    textFormat: Text.PlainText
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    color: Style.textPrimary
                                    font.family: Style.fontText
                                    font.pixelSize: Style.px(12.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                    font.weight: Font.DemiBold
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 5
                                    IslandIcon { width: 12; height: 12; iconName: "calendar"; tint: Style.textSecondary }
                                    Text {
                                        objectName: "calendarHoverTimeRange"
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                        text: !controller.agenda ? "" : (controller.agenda.durationLabel ? (controller.agenda.timeRange + " · " + controller.agenda.durationLabel) : controller.agenda.timeRange)
                                        textFormat: Text.PlainText
                                        color: Style.textSecondary
                                        font.family: Style.fontNumbers
                                        font.pixelSize: Style.px(10.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                        font.features: ({ "tnum": 1 })
                                    }
                                }

                                Rectangle {
                                    visible: !!(controller.agenda && controller.agenda.ongoing && controller.agenda.progress > 0)
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 4
                                    radius: 2
                                    color: Style.trackSoft
                                    Rectangle {
                                        width: controller.agenda ? Math.max(4, Math.round(parent.width * controller.agenda.progress)) : 0
                                        height: parent.height
                                        radius: 2
                                        color: Style.green
                                    }
                                }

                                Text {
                                    objectName: "calendarHoverLocation"
                                    visible: !!(controller.agenda && controller.agenda.locationText !== "")
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                    text: controller.agenda ? controller.agenda.locationText : ""
                                    textFormat: Text.PlainText
                                    color: Style.textTertiary
                                    font.family: Style.fontText
                                    font.pixelSize: Style.px(10, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                }

                                Text {
                                    objectName: "calendarHoverDescription"
                                    visible: !!(controller.agenda && controller.agenda.descriptionText !== "")
                                    Layout.fillWidth: true
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    wrapMode: Text.WordWrap
                                    text: controller.agenda ? controller.agenda.descriptionText : ""
                                    textFormat: Text.PlainText
                                    color: Style.textSecondary
                                    font.family: Style.fontText
                                    font.pixelSize: Style.px(10, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                }

                                QQC2.AbstractButton {
                                    objectName: "calendarHoverJoinBtn"
                                    visible: !!(controller.agenda && controller.agenda.meetingUrl !== "")
                                    Layout.preferredHeight: 22
                                    Layout.preferredWidth: joinTxt.implicitWidth + 16
                                    hoverEnabled: true
                                    onClicked: {
                                        controller.open = false;
                                        if (controller.agenda && LinkText.isValidWebUrl(controller.agenda.meetingUrl)) {
                                            Qt.openUrlExternally(controller.agenda.meetingUrl);
                                        }
                                    }
                                    background: Rectangle { radius: 11; color: parent.hovered ? Style.fillHover : Style.fillPress }
                                    contentItem: Text {
                                        id: joinTxt
                                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                        text: "Join Meeting"
                                        textFormat: Text.PlainText
                                        color: Style.textPrimary
                                        font.family: Style.fontText
                                        font.pixelSize: Style.px(10, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                        font.weight: Font.DemiBold
                                    }
                                }
                            }
                        }

                        // Events list for selected date OR Up Next queue
                        ColumnLayout {
                            objectName: "calendarHoverUpcomingCol"
                            Layout.fillWidth: true
                            spacing: 4

                            readonly property var shownRows: controller.customDaySelected
                                ? controller.dayEvents(controller.selectedDate).slice(0, 4)
                                : (controller.agenda && Array.isArray(controller.agenda.upcomingEvents) ? controller.agenda.upcomingEvents.slice(0, 3) : [])

                            Text {
                                visible: controller.customDaySelected && parent.shownRows.length === 0
                                text: controller.rootItem ? I18n.t(controller.rootItem, "cal.no_events") : "No events on this day"
                                color: Style.textTertiary
                                font.family: Style.fontText
                                font.pixelSize: Style.px(10.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                            }

                            Repeater {
                                model: parent.shownRows
                                delegate: QQC2.AbstractButton {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 26
                                    padding: 0; hoverEnabled: true
                                    onClicked: {
                                        controller.open = false;
                                        if (controller.rootItem && typeof controller.rootItem.openCalendarEvent === "function") {
                                            controller.rootItem.openCalendarEvent(modelData);
                                        } else {
                                            controller.openMainEvent();
                                        }
                                    }
                                    background: Rectangle { radius: 8; color: parent.hovered ? Style.fillHover : Style.fill }
                                    contentItem: Item {
                                        Text {
                                            id: upTimeLbl
                                            anchors.left: parent.left; anchors.leftMargin: 8; anchors.verticalCenter: parent.verticalCenter
                                            text: modelData.timeBadge || (modelData.allDay ? (controller.rootItem ? I18n.t(controller.rootItem, "cal.all_day") : "All day") : Qt.formatTime(new Date(modelData.start), "HH:mm"))
                                            textFormat: Text.PlainText
                                            color: Style.gold
                                            font.family: Style.fontNumbers
                                            font.pixelSize: Style.px(9.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                            font.features: ({ "tnum": 1 })
                                        }
                                        Text {
                                            anchors.left: upTimeLbl.right; anchors.leftMargin: 6; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                                            elide: Text.ElideRight
                                            text: modelData.title || ""
                                            textFormat: Text.PlainText
                                            color: Style.textPrimary
                                            font.family: Style.fontText
                                            font.pixelSize: Style.px(10.5, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                        }
                                    }
                                }
                            }
                        }

                        Item { Layout.fillHeight: true }

                        QQC2.AbstractButton {
                            objectName: "calHoverOpenFullBtn"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 26
                            hoverEnabled: true
                            onClicked: controller.openMainEvent()
                            background: Rectangle { radius: 13; color: parent.hovered ? Style.fillHover : Style.fill }
                            contentItem: Text {
                                horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                text: controller.rootItem ? I18n.t(controller.rootItem, "cal.open_full") : "Open full Calendar"
                                textFormat: Text.PlainText
                                color: Style.textSecondary
                                font.family: Style.fontText
                                font.pixelSize: Style.px(10, controller.rootItem ? controller.rootItem.setting("fontScale", 115) : 115)
                                font.weight: Font.Medium
                            }
                        }
                    }
                }
            }
        }
    }
}
