// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import "IslandStyle.js" as Style
import "ControlCenterCatalog.js" as CCCatalog
import "I18n.js" as I18n

// Inline Control Center editor: reorder/show Control Groups & toggle Home controls/widgets.
ColumnLayout {
    id: customizer
    required property var rootItem
    property string groupOrderSetting: CCCatalog.defaultGroupOrderString
    property string hiddenGroupsSetting: ""
    property string hiddenTilesSetting: ""

    signal writeSetting(string key, string value)
    signal resetAll()
    signal doneRequested()

    objectName: "ccCustomizerPane"
    spacing: 10
    readonly property real naturalHeight: Math.min(450, Math.max(300, Math.ceil(customizerCol.implicitHeight + customHead.implicitHeight + 14)))

    RowLayout {
        id: customHead
        Layout.fillWidth: true
        spacing: 8
        Text {
            Layout.fillWidth: true
            text: I18n.t(customizer.rootItem, "cc.customize")
            textFormat: Text.PlainText
            color: Style.textPrimary
            font.family: Style.fontDisplay
            font.pixelSize: Style.px(15, customizer.rootItem ? customizer.rootItem.setting("fontScale", 115) : 115)
            font.weight: Font.DemiBold
        }
        QQC2.AbstractButton {
            objectName: "ccResetCustomizeBtn"
            implicitHeight: 26
            implicitWidth: resetTxt.implicitWidth + 18
            hoverEnabled: true
            onClicked: customizer.resetAll()
            background: Rectangle {
                radius: 13
                color: parent.down ? Style.fillPress : parent.hovered ? Style.fillHover : Style.fill
            }
            contentItem: Text {
                id: resetTxt
                anchors.centerIn: parent
                text: I18n.t(customizer.rootItem, "cc.reset")
                textFormat: Text.PlainText
                color: Style.textSecondary
                font.family: Style.fontText
                font.pixelSize: Style.px(Style.sizeMicro, customizer.rootItem ? customizer.rootItem.setting("fontScale", 115) : 115)
                font.weight: Font.Medium
            }
        }
        QQC2.AbstractButton {
            objectName: "ccDoneCustomizeBtn"
            implicitHeight: 26
            implicitWidth: doneTxt.implicitWidth + 20
            hoverEnabled: true
            onClicked: customizer.doneRequested()
            background: Rectangle {
                radius: 13
                color: parent.down || parent.hovered ? Style.goldFillHover : Style.goldFill
            }
            contentItem: Text {
                id: doneTxt
                anchors.centerIn: parent
                text: I18n.t(customizer.rootItem, "cc.done")
                textFormat: Text.PlainText
                color: Style.gold
                font.family: Style.fontText
                font.pixelSize: Style.px(Style.sizeMicro, customizer.rootItem ? customizer.rootItem.setting("fontScale", 115) : 115)
                font.weight: Font.DemiBold
            }
        }
    }

    Flickable {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredHeight: 330
        clip: true
        contentWidth: width
        contentHeight: customizerCol.implicitHeight
        boundsBehavior: Flickable.StopAtBounds

        ColumnLayout {
            id: customizerCol
            width: parent.width
            spacing: 10

            Text {
                text: I18n.t(customizer.rootItem, "cc.groups_label")
                textFormat: Text.PlainText
                color: Style.textSecondary
                font.family: Style.fontText
                font.pixelSize: Style.px(Style.sizeMicro, customizer.rootItem ? customizer.rootItem.setting("fontScale", 115) : 115)
                font.weight: Font.DemiBold
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    model: CCCatalog.allGroups(customizer.groupOrderSetting, customizer.hiddenGroupsSetting, customizer.rootItem)
                    delegate: Rectangle {
                        id: grpRow
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        implicitHeight: 36
                        radius: 11
                        color: modelData.hidden ? "#0fffffff" : Style.fill

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 10
                            anchors.rightMargin: 8
                            spacing: 8
                            IslandIcon {
                                width: 15; height: 15
                                iconName: String(grpRow.modelData.icon || "grid")
                                tint: grpRow.modelData.hidden ? Style.textTertiary : Style.ink
                            }
                            Text {
                                Layout.fillWidth: true
                                text: String(grpRow.modelData.title || grpRow.modelData.id)
                                textFormat: Text.PlainText
                                color: grpRow.modelData.hidden ? Style.textTertiary : Style.textPrimary
                                font.family: Style.fontText
                                font.pixelSize: Style.px(Style.sizeCaption, customizer.rootItem ? customizer.rootItem.setting("fontScale", 115) : 115)
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                            }
                            QQC2.AbstractButton {
                                id: moveUpBtn
                                objectName: "ccMoveUp_" + grpRow.modelData.id
                                enabled: grpRow.index > 0
                                implicitWidth: 24; implicitHeight: 24; padding: 0; hoverEnabled: true
                                onClicked: customizer.writeSetting("ccGroupOrder", CCCatalog.moveGroupOrder(customizer.groupOrderSetting, grpRow.modelData.id, -1))
                                background: Rectangle { radius: 8; color: moveUpBtn.enabled && moveUpBtn.hovered ? Style.fillHover : "transparent" }
                                contentItem: Item { IslandIcon { anchors.centerIn: parent; width: 12; height: 12; rotation: 180; iconName: "chevron"; tint: moveUpBtn.enabled ? Style.textSecondary : Style.textTertiary } }
                            }
                            QQC2.AbstractButton {
                                id: moveDnBtn
                                objectName: "ccMoveDown_" + grpRow.modelData.id
                                enabled: grpRow.index < 4
                                implicitWidth: 24; implicitHeight: 24; padding: 0; hoverEnabled: true
                                onClicked: customizer.writeSetting("ccGroupOrder", CCCatalog.moveGroupOrder(customizer.groupOrderSetting, grpRow.modelData.id, 1))
                                background: Rectangle { radius: 8; color: moveDnBtn.enabled && moveDnBtn.hovered ? Style.fillHover : "transparent" }
                                contentItem: Item { IslandIcon { anchors.centerIn: parent; width: 12; height: 12; iconName: "chevron"; tint: moveDnBtn.enabled ? Style.textSecondary : Style.textTertiary } }
                            }
                            QQC2.AbstractButton {
                                id: toggleGrpBtn
                                objectName: "ccToggleGroup_" + grpRow.modelData.id
                                enabled: grpRow.modelData.id !== "home"
                                implicitWidth: 46; implicitHeight: 22; padding: 0; hoverEnabled: true
                                onClicked: customizer.writeSetting("ccHiddenGroups", CCCatalog.toggleCsvToken(customizer.hiddenGroupsSetting, grpRow.modelData.id))
                                background: Rectangle {
                                    radius: 11
                                    color: !grpRow.modelData.hidden ? Style.goldFill : Style.fillHover
                                }
                                contentItem: Item {
                                    Text {
                                        anchors.centerIn: parent
                                        text: grpRow.modelData.hidden ? "Off" : "On"
                                        textFormat: Text.PlainText
                                        color: grpRow.modelData.hidden ? Style.textTertiary : Style.gold
                                        font.family: Style.fontText
                                        font.pixelSize: 10
                                        font.weight: Font.DemiBold
                                    }
                                }
                            }
                        }
                    }
                }
            }

            Text {
                Layout.topMargin: 4
                text: I18n.t(customizer.rootItem, "cc.tiles_label")
                textFormat: Text.PlainText
                color: Style.textSecondary
                font.family: Style.fontText
                font.pixelSize: Style.px(Style.sizeMicro, customizer.rootItem ? customizer.rootItem.setting("fontScale", 115) : 115)
                font.weight: Font.DemiBold
            }

            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 6
                rowSpacing: 6
                Repeater {
                    model: CCCatalog.tilesForCustomizer(customizer.hiddenTilesSetting, customizer.rootItem)
                    delegate: QQC2.AbstractButton {
                        id: tileToggle
                        required property var modelData
                        objectName: "ccTileToggle_" + modelData.id
                        Layout.fillWidth: true
                        Layout.preferredWidth: 0
                        implicitHeight: 34
                        padding: 0; hoverEnabled: true
                        onClicked: customizer.writeSetting("ccHiddenTiles", CCCatalog.toggleCsvToken(customizer.hiddenTilesSetting, modelData.id))
                        background: Rectangle {
                            radius: 10
                            color: tileToggle.modelData.visible
                                ? (tileToggle.hovered ? Style.goldFillHover : Style.goldFill)
                                : (tileToggle.hovered ? Style.fillHover : "#0fffffff")
                        }
                        contentItem: Item {
                            IslandIcon {
                                id: tileToggleIco
                                anchors.left: parent.left; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter
                                width: 14; height: 14
                                iconName: String(tileToggle.modelData.icon || "grid")
                                tint: tileToggle.modelData.visible ? Style.gold : Style.textTertiary
                            }
                            Text {
                                anchors.left: tileToggleIco.right; anchors.leftMargin: 7; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                                text: String(tileToggle.modelData.title || tileToggle.modelData.id)
                                textFormat: Text.PlainText
                                color: tileToggle.modelData.visible ? Style.textPrimary : Style.textTertiary
                                font.family: Style.fontText
                                font.pixelSize: Style.px(Style.sizeMicro, customizer.rootItem ? customizer.rootItem.setting("fontScale", 115) : 115)
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
        }
    }
}
