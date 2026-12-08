// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import "IslandStyle.js" as Style
import "ShortcutOrder.js" as ShortcutOrder
import "ControlCenterCatalog.js" as CCCatalog
import "I18n.js" as I18n

// Flush, layerless side rail seated directly on the extended island surface
// (separated from the main controls only by a vertical hairline divider).
Item {
    id: rail
    required property var rootItem
    property string activeGroup: "home"
    property bool customizeMode: false
    property string groupOrderSetting: CCCatalog.defaultGroupOrderString
    property string hiddenGroupsSetting: ""

    signal groupSelected(string groupId)
    signal customizeToggled()

    objectName: "controlCenterSideRail"
    implicitWidth: 44
    implicitHeight: Math.max(220, railCol.implicitHeight + 4)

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
            rail.groupSelected(list[(idx + step + list.length) % list.length].id);
            event.accepted = true;
        }
    }

    Column {
        id: railCol
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: 2
        width: 34
        spacing: 3

        QQC2.AbstractButton {
            id: customizeBtn
            objectName: "ccCustomizeButton"
            anchors.horizontalCenter: parent.horizontalCenter
            width: 28; height: 26
            padding: 0; hoverEnabled: true
            Accessible.name: rail.customizeMode ? I18n.t(rail.rootItem, "cc.done") : I18n.t(rail.rootItem, "cc.customize")
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: 450
            QQC2.ToolTip.text: Accessible.name
            onClicked: rail.customizeToggled()
            background: Rectangle {
                radius: 15
                color: rail.customizeMode
                    ? (customizeBtn.down || customizeBtn.hovered ? Style.goldFillHover : Style.goldFill)
                    : (customizeBtn.down ? Style.fillPress : customizeBtn.hovered ? Style.fillHover : "transparent")
            }
            contentItem: Item {
                IslandIcon {
                    anchors.centerIn: parent
                    width: 14; height: 14
                    iconName: rail.customizeMode ? "check" : "pencil"
                    tint: rail.customizeMode ? Style.gold : Style.textSecondary
                }
            }
        }

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 18; height: 1
            color: "#1effffff"
        }

        Repeater {
            model: rail.groupsModel
            delegate: QQC2.AbstractButton {
                id: grpBtn
                required property var modelData
                readonly property bool selected: !rail.customizeMode && rail.activeGroup === modelData.id
                objectName: "ccGroupTab_" + modelData.id
                anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
                width: 30; height: 26
                padding: 0; hoverEnabled: true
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
                    Behavior on color { enabled: !(rail.rootItem && rail.rootItem.reduceMotion); ColorAnimation { duration: 130 } }
                }
                contentItem: Item {
                    Rectangle {
                        visible: grpBtn.selected
                        anchors.left: parent.left
                        anchors.leftMargin: -4
                        anchors.verticalCenter: parent.verticalCenter
                        width: 2.5; height: 14; radius: 1.25
                        color: Style.gold
                    }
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
            anchors.horizontalCenter: parent.horizontalCenter
            width: 18; height: 1
            color: "#1effffff"
        }

        Repeater {
            model: rail.shortcutEntries
            delegate: QQC2.AbstractButton {
                id: shortBtn
                required property var modelData
                objectName: "ccSideShortcut_" + modelData.tab
                anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
                width: 28; height: 22
                padding: 0; hoverEnabled: true
                Accessible.name: String(modelData.title || "")
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: 450
                QQC2.ToolTip.text: Accessible.name
                onClicked: if (rail.rootItem) rail.rootItem.activeTab = modelData.tab
                background: Rectangle {
                    radius: 13
                    color: shortBtn.down ? Style.fillPress : shortBtn.hovered ? Style.fillHover : "transparent"
                }
                contentItem: Item {
                    IslandIcon {
                        anchors.centerIn: parent
                        width: 14; height: 14
                        iconName: String(modelData.icon || "grid")
                        tint: shortBtn.hovered ? Style.ink : Style.textSecondary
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
