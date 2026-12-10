// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import "IslandStyle.js" as Style
import "ControlCenterCatalog.js" as CCCatalog
import "I18n.js" as I18n

// Inline Control Center editor: pure Column + Flickable with zero Layout feedback loops.
Item {
    id: customizer
    required property var rootItem
    property string groupOrderSetting: CCCatalog.defaultGroupOrderString
    property string hiddenGroupsSetting: ""
    property string hiddenTilesSetting: ""
    property string tileUsageSetting: "{}"

    signal writeSetting(string key, string value)
    signal resetAll()
    signal doneRequested()

    objectName: "ccCustomizerPane"
    readonly property int fScale: customizer.rootItem && typeof customizer.rootItem.setting === "function" ? customizer.rootItem.setting("fontScale", 115) : 115
    readonly property real naturalHeight: 332
    implicitHeight: naturalHeight

    Item {
        id: customHead
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        height: 28

        Text {
            anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
            anchors.right: resetBtn.left; anchors.rightMargin: 8
            elide: Text.ElideRight
            text: I18n.t(customizer.rootItem, "cc.customize")
            textFormat: Text.PlainText
            color: Style.textPrimary
            font.family: Style.fontDisplay
            font.pixelSize: Style.px(15, customizer.fScale)
            font.weight: Font.DemiBold
        }
        QQC2.AbstractButton {
            id: resetBtn
            objectName: "ccResetCustomizeBtn"
            anchors.right: doneBtn.left; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
            height: 24; width: resetTxt.implicitWidth + 18; padding: 0; hoverEnabled: true
            onClicked: customizer.resetAll()
            background: Rectangle {
                radius: 12
                color: resetBtn.down ? Style.fillPress : resetBtn.hovered ? Style.fillHover : Style.fill
            }
            contentItem: Item {
                Text {
                    id: resetTxt; anchors.centerIn: parent
                    text: I18n.t(customizer.rootItem, "cc.reset"); textFormat: Text.PlainText
                    color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, customizer.fScale); font.weight: Font.Medium
                }
            }
        }
        QQC2.AbstractButton {
            id: doneBtn
            objectName: "ccDoneCustomizeBtn"
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            height: 24; width: doneTxt.implicitWidth + 20; padding: 0; hoverEnabled: true
            onClicked: customizer.doneRequested()
            background: Rectangle {
                radius: 12
                color: doneBtn.down || doneBtn.hovered ? Style.goldFillHover : Style.goldFill
            }
            contentItem: Item {
                Text {
                    id: doneTxt; anchors.centerIn: parent
                    text: I18n.t(customizer.rootItem, "cc.done"); textFormat: Text.PlainText
                    color: Style.gold; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, customizer.fScale); font.weight: Font.DemiBold
                }
            }
        }
    }

    Flickable {
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: customHead.bottom; anchors.topMargin: 10
        anchors.bottom: parent.bottom
        clip: true
        contentWidth: width
        contentHeight: customizerCol.implicitHeight
        boundsBehavior: Flickable.StopAtBounds

        Column {
            id: customizerCol
            width: parent.width
            spacing: 8

            Text {
                text: I18n.t(customizer.rootItem, "cc.groups_label")
                textFormat: Text.PlainText
                color: Style.textSecondary
                font.family: Style.fontText
                font.pixelSize: Style.px(Style.sizeMicro, customizer.fScale)
                font.weight: Font.DemiBold
            }

            Repeater {
                model: CCCatalog.allGroups(customizer.groupOrderSetting, customizer.hiddenGroupsSetting, customizer.rootItem)
                delegate: Rectangle {
                    id: grpRow
                    required property var modelData
                    required property int index
                    width: customizerCol.width
                    height: 34
                    radius: 11
                    color: modelData.hidden ? "#0fffffff" : Style.fill

                    IslandIcon {
                        id: grpIco
                        anchors.left: parent.left; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter
                        width: 15; height: 15
                        iconName: String(grpRow.modelData.icon || "grid")
                        tint: grpRow.modelData.hidden ? Style.textTertiary : Style.ink
                    }
                    Text {
                        anchors.left: grpIco.right; anchors.leftMargin: 8
                        anchors.right: moveUpBtn.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                        text: String(grpRow.modelData.title || grpRow.modelData.id)
                        textFormat: Text.PlainText
                        color: grpRow.modelData.hidden ? Style.textTertiary : Style.textPrimary
                        font.family: Style.fontText
                        font.pixelSize: Style.px(Style.sizeCaption, customizer.fScale)
                        font.weight: Font.Medium
                        elide: Text.ElideRight
                    }
                    QQC2.AbstractButton {
                        id: moveUpBtn
                        objectName: "ccMoveUp_" + grpRow.modelData.id
                        anchors.right: moveDnBtn.left; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
                        enabled: grpRow.index > 0
                        width: 24; height: 24; padding: 0; hoverEnabled: true
                        onClicked: customizer.writeSetting("ccGroupOrder", CCCatalog.moveGroupOrder(customizer.groupOrderSetting, grpRow.modelData.id, -1))
                        background: Rectangle { radius: 8; color: moveUpBtn.enabled && moveUpBtn.hovered ? Style.fillHover : "transparent" }
                        contentItem: Item { IslandIcon { anchors.centerIn: parent; width: 12; height: 12; rotation: 180; iconName: "chevron"; tint: moveUpBtn.enabled ? Style.textSecondary : Style.textTertiary } }
                    }
                    QQC2.AbstractButton {
                        id: moveDnBtn
                        objectName: "ccMoveDown_" + grpRow.modelData.id
                        anchors.right: toggleGrpBtn.left; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
                        enabled: grpRow.index < CCCatalog.defaultGroupOrder.length - 1
                        width: 24; height: 24; padding: 0; hoverEnabled: true
                        onClicked: customizer.writeSetting("ccGroupOrder", CCCatalog.moveGroupOrder(customizer.groupOrderSetting, grpRow.modelData.id, 1))
                        background: Rectangle { radius: 8; color: moveDnBtn.enabled && moveDnBtn.hovered ? Style.fillHover : "transparent" }
                        contentItem: Item { IslandIcon { anchors.centerIn: parent; width: 12; height: 12; iconName: "chevron"; tint: moveDnBtn.enabled ? Style.textSecondary : Style.textTertiary } }
                    }
                    QQC2.AbstractButton {
                        id: toggleGrpBtn
                        objectName: "ccToggleGroup_" + grpRow.modelData.id
                        anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                        enabled: grpRow.modelData.id !== "home"
                        width: 44; height: 22; padding: 0; hoverEnabled: true
                        onClicked: customizer.writeSetting("ccHiddenGroups", CCCatalog.toggleCsvToken(customizer.hiddenGroupsSetting, grpRow.modelData.id))
                        background: Rectangle { radius: 11; color: !grpRow.modelData.hidden ? Style.goldFill : Style.fillHover }
                        contentItem: Item {
                            Text {
                                anchors.centerIn: parent
                                text: grpRow.modelData.hidden ? "Off" : "On"; textFormat: Text.PlainText
                                color: grpRow.modelData.hidden ? Style.textTertiary : Style.gold
                                font.family: Style.fontText; font.pixelSize: 10; font.weight: Font.DemiBold
                            }
                        }
                    }
                }
            }

            Text {
                topPadding: 4
                text: I18n.t(customizer.rootItem, "cc.tiles_label")
                textFormat: Text.PlainText
                color: Style.textSecondary
                font.family: Style.fontText
                font.pixelSize: Style.px(Style.sizeMicro, customizer.fScale)
                font.weight: Font.DemiBold
            }

            Grid {
                width: parent.width
                columns: 2
                columnSpacing: 6
                rowSpacing: 6
                readonly property real cellW: Math.floor((width - columnSpacing) / 2)
                Repeater {
                    model: CCCatalog.tilesForCustomizer(customizer.hiddenTilesSetting, customizer.rootItem, customizer.tileUsageSetting)
                    delegate: QQC2.AbstractButton {
                        id: tileToggle
                        required property var modelData
                        objectName: "ccTileToggle_" + modelData.id
                        width: parent.cellW
                        height: 32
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
                                id: tileToggleCount
                                visible: Number(tileToggle.modelData.usageCount || 0) > 0
                                anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                                text: "×" + Number(tileToggle.modelData.usageCount || 0)
                                textFormat: Text.PlainText
                                color: tileToggle.modelData.visible ? Style.gold : Style.textTertiary
                                font.family: Style.fontNumbers
                                font.pixelSize: Style.px(10, customizer.fScale)
                                font.weight: Font.DemiBold
                                font.features: ({ "tnum": 1 })
                            }
                            Text {
                                anchors.left: tileToggleIco.right; anchors.leftMargin: 7
                                anchors.right: tileToggleCount.visible ? tileToggleCount.left : parent.right; anchors.rightMargin: tileToggleCount.visible ? 6 : 10; anchors.verticalCenter: parent.verticalCenter
                                text: String(tileToggle.modelData.title || tileToggle.modelData.id)
                                textFormat: Text.PlainText
                                color: tileToggle.modelData.visible ? Style.textPrimary : Style.textTertiary
                                font.family: Style.fontText
                                font.pixelSize: Style.px(Style.sizeMicro, customizer.fScale)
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
