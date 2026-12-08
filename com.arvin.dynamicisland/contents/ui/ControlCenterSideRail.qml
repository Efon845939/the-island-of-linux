// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import "IslandStyle.js" as Style
import "ShortcutOrder.js" as ShortcutOrder
import "ControlCenterCatalog.js" as CCCatalog
import "I18n.js" as I18n

// Sleek Apple-style vertical Control Center side rail:
//   1) Top Customize button
//   2) Customizable Control Group tabs
//   3) Divider + module Shortcut buttons moved from bottom hub when pulled down
Rectangle {
    id: rail
    required property var rootItem
    property string activeGroup: "home"
    property bool customizeMode: false
    property string groupOrderSetting: CCCatalog.defaultGroupOrderString
    property string hiddenGroupsSetting: ""

    signal groupSelected(string groupId)
    signal customizeToggled()

    objectName: "controlCenterSideRail"
    implicitWidth: 42
    implicitHeight: Math.max(240, railCol.implicitHeight + 16)
    radius: Style.radiusCard
    color: Style.fill

    readonly property var groupsModel: CCCatalog.visibleGroups(rail.groupOrderSetting, rail.hiddenGroupsSetting, rail.rootItem)
    readonly property string shortcutOrderVal: rail.rootItem && typeof rail.rootItem.setting === "function"
        ? String(rail.rootItem.setting("shortcutOrder", ShortcutOrder.defaultString) || ShortcutOrder.defaultString)
        : ShortcutOrder.defaultString
    readonly property var shortcutEntries: ShortcutOrder.entries(rail.shortcutOrderVal, rail.rootItem)
        .filter(function(entry) {
            return !rail.rootItem || typeof rail.rootItem.setting !== "function"
                || rail.rootItem.setting(entry.key, true) !== false;
        })
    readonly property bool eventToday: {
        const cal = rail.rootItem && rail.rootItem.calendarData ? rail.rootItem.calendarData : null;
        if (!cal || !cal.events) return false;
        const d = new Date();
        const start = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
        const end = start + 86400000;
        return cal.events.some(function(ev) { return Number(ev.start) >= start && Number(ev.start) < end; });
    }

    WheelHandler {
        target: null
        onWheel: event => {
            const list = rail.groupsModel;
            if (!list || list.length <= 1 || !event.angleDelta.y) return;
            let idx = 0;
            for (let i = 0; i < list.length; i++) {
                if (list[i].id === rail.activeGroup) { idx = i; break; }
            }
            const step = event.angleDelta.y < 0 ? 1 : -1;
            const nextIdx = (idx + step + list.length) % list.length;
            rail.groupSelected(list[nextIdx].id);
            event.accepted = true;
        }
    }

    ColumnLayout {
        id: railCol
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 6
        anchors.topMargin: 7
        spacing: 3

        QQC2.AbstractButton {
            id: customizeBtn
            objectName: "ccCustomizeButton"
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: 28
            implicitHeight: 28
            padding: 0
            hoverEnabled: true
            Accessible.name: rail.customizeMode ? I18n.t(rail.rootItem, "cc.done") : I18n.t(rail.rootItem, "cc.customize")
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: 450
            QQC2.ToolTip.text: Accessible.name
            onClicked: rail.customizeToggled()
            background: Rectangle {
                radius: 15
                color: rail.customizeMode
                    ? (customizeBtn.down || customizeBtn.hovered ? Style.goldFillHover : Style.goldFill)
                    : (customizeBtn.down ? Style.fillPress : customizeBtn.hovered ? Style.fillHover : "#18ffffff")
            }
            contentItem: Item {
                IslandIcon {
                    anchors.centerIn: parent
                    width: 14; height: 14
                    iconName: rail.customizeMode ? "check" : "pencil"
                    tint: rail.customizeMode ? Style.gold : Style.ink
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.leftMargin: 5
            Layout.rightMargin: 5
            implicitHeight: 1
            color: Style.edge
        }

        Repeater {
            model: rail.groupsModel
            delegate: QQC2.AbstractButton {
                id: grpBtn
                required property var modelData
                readonly property bool selected: !rail.customizeMode && rail.activeGroup === modelData.id
                objectName: "ccGroupTab_" + modelData.id
                Layout.alignment: Qt.AlignHCenter
                implicitWidth: 28
                implicitHeight: 28
                padding: 0
                hoverEnabled: true
                Accessible.name: String(modelData.title || modelData.id)
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: 450
                QQC2.ToolTip.text: Accessible.name
                onClicked: rail.groupSelected(modelData.id)
                background: Rectangle {
                    radius: 15
                    color: grpBtn.selected
                        ? (grpBtn.down || grpBtn.hovered ? Style.goldFillHover : Style.goldFill)
                        : (grpBtn.down ? Style.fillPress : grpBtn.hovered ? Style.fillHover : "transparent")
                }
                contentItem: Item {
                    IslandIcon {
                        anchors.centerIn: parent
                        width: 15; height: 15
                        iconName: String(modelData.icon || "grid")
                        tint: grpBtn.selected ? Style.gold : Style.ink
                    }
                }
            }
        }

        Rectangle {
            visible: rail.shortcutEntries.length > 0
            Layout.fillWidth: true
            Layout.leftMargin: 5
            Layout.rightMargin: 5
            implicitHeight: 1
            color: Style.edge
        }

        Repeater {
            model: rail.shortcutEntries
            delegate: QQC2.AbstractButton {
                id: shortBtn
                required property var modelData
                objectName: "ccSideShortcut_" + modelData.tab
                Layout.alignment: Qt.AlignHCenter
                implicitWidth: 28
                implicitHeight: 25
                padding: 0
                hoverEnabled: true
                Accessible.name: String(modelData.title || "")
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: 450
                QQC2.ToolTip.text: Accessible.name
                onClicked: if (rail.rootItem) rail.rootItem.activeTab = modelData.tab
                background: Rectangle {
                    radius: 14
                    color: shortBtn.down ? Style.fillPress : shortBtn.hovered ? Style.fillHover : "transparent"
                }
                contentItem: Item {
                    IslandIcon {
                        anchors.centerIn: parent
                        width: 14; height: 14
                        iconName: String(modelData.icon || "grid")
                        tint: Style.textSecondary
                    }
                    Rectangle {
                        visible: modelData.tab === 4 && rail.eventToday
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 3
                        width: 5; height: 5; radius: 2.5
                        color: Style.danger
                    }
                }
            }
        }
    }
}
