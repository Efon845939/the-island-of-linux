// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Effects
import "IslandStyle.js" as Style
import "ControlCenterCatalog.js" as CCCatalog
import "I18n.js" as I18n

// Focused Control Center group panes with clean Apple bento aesthetic and zero Layout cycles.
Item {
    id: groupHost
    required property var rootItem
    required property var homeView
    property string activeGroup: "media"
    property string groupOrderSetting: CCCatalog.defaultGroupOrderString
    property string hiddenGroupsSetting: ""

    objectName: "ccGroupHost"
    readonly property int fScale: rootItem && typeof rootItem.setting === "function" ? rootItem.setting("fontScale", 115) : 115
    readonly property var groupsModel: CCCatalog.visibleGroups(groupHost.groupOrderSetting, groupHost.hiddenGroupsSetting, groupHost.rootItem)

    readonly property real activePaneHeight: headerRow.height + 12 + (
        activeGroup === "media" ? mediaPane.implicitHeight
        : activeGroup === "connectivity" ? connectivityPane.implicitHeight
        : activeGroup === "display" ? displayPane.implicitHeight
        : activeGroup === "schedule" ? schedulePane.implicitHeight
        : 220
    )
    implicitHeight: activePaneHeight

    // Top group title + interactive swipe indicator dots
    Item {
        id: headerRow
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        height: 28

        Text {
            anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
            anchors.right: dotsRow.left; anchors.rightMargin: 10
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: {
                for (let i = 0; i < groupHost.groupsModel.length; i++) {
                    if (groupHost.groupsModel[i].id === groupHost.activeGroup) return String(groupHost.groupsModel[i].title || "");
                }
                return I18n.t(groupHost.rootItem, "cc.title");
            }
            color: Style.textPrimary
            font.family: Style.fontDisplay
            font.pixelSize: Style.px(16, groupHost.fScale)
            font.weight: Font.DemiBold
        }

        Row {
            id: dotsRow
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            spacing: 5
            Repeater {
                model: groupHost.groupsModel
                delegate: Rectangle {
                    required property var modelData
                    readonly property bool cur: modelData.id === groupHost.activeGroup
                    width: cur ? 16 : 6
                    height: 6
                    radius: 3
                    color: cur ? Style.gold : (dotMouse.containsMouse ? "#77ffffff" : "#2effffff")
                    Behavior on width { enabled: !(groupHost.rootItem && groupHost.rootItem.reduceMotion); NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                    Behavior on color { enabled: !(groupHost.rootItem && groupHost.rootItem.reduceMotion); ColorAnimation { duration: 130 } }
                    MouseArea {
                        id: dotMouse
                        anchors.fill: parent
                        anchors.margins: -3
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: groupHost.homeView.selectControlGroup(modelData.id)
                    }
                }
            }
        }
    }

    // ── Group 1: Media & Outputs ──
    Column {
        id: mediaPane
        objectName: "ccGroupMediaPane"
        visible: groupHost.activeGroup === "media"
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: headerRow.bottom; anchors.topMargin: 12
        spacing: 10

        readonly property double effLength: (groupHost.rootItem && groupHost.rootItem.mediaLengthUs > 0)
            ? Number(groupHost.rootItem.mediaLengthUs)
            : ((groupHost.rootItem && groupHost.rootItem.currentPlayer) ? Number(groupHost.rootItem.currentPlayer.length || 0) : 0)
        readonly property double effPos: (groupHost.rootItem && groupHost.rootItem.mediaPositionUs >= 0)
            ? Number(groupHost.rootItem.mediaPositionUs)
            : ((groupHost.rootItem && groupHost.rootItem.currentPlayer) ? Number(groupHost.rootItem.currentPlayer.position || 0) : 0)

        Rectangle {
            width: parent.width
            height: 112
            radius: Style.radiusCard
            color: Style.fill

            Item {
                id: ccArtBox
                anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
                width: 66; height: 66
                Rectangle { anchors.fill: parent; radius: Style.radiusArt; color: Style.solidHigh }
                Rectangle { id: ccArtMask; anchors.fill: parent; radius: Style.radiusArt; color: "black"; layer.enabled: true; visible: false }
                Image {
                    anchors.fill: parent
                    source: groupHost.rootItem && groupHost.rootItem.effectiveArtUrl ? groupHost.rootItem.effectiveArtUrl : ""
                    fillMode: Image.PreserveAspectCrop; asynchronous: true; visible: status === Image.Ready
                    layer.enabled: true
                    layer.effect: MultiEffect { maskEnabled: true; maskSource: ccArtMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0 }
                }
                IslandIcon { anchors.centerIn: parent; width: 24; height: 24; iconName: "music"; visible: !groupHost.rootItem || !groupHost.rootItem.effectiveArtUrl; tint: Style.gold }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (groupHost.rootItem) groupHost.rootItem.activeTab = 0 }
            }

            Column {
                anchors.left: ccArtBox.right; anchors.leftMargin: 12
                anchors.right: mediaBtnsRow.left; anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: (groupHost.rootItem && groupHost.rootItem.currentPlayer) ? String(groupHost.rootItem.currentPlayer.track || groupHost.rootItem.currentPlayer.identity || I18n.t(groupHost.rootItem, "media.idle")) : I18n.t(groupHost.rootItem, "media.idle")
                    color: Style.textPrimary; font.family: Style.fontDisplay
                    font.pixelSize: Style.px(14, groupHost.fScale); font.weight: Font.DemiBold
                }
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: (groupHost.rootItem && groupHost.rootItem.currentPlayer && groupHost.rootItem.currentPlayer.artist) ? String(groupHost.rootItem.currentPlayer.artist) : I18n.t(groupHost.rootItem, "nav.media")
                    color: Style.textSecondary; font.family: Style.fontText
                    font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale)
                }
                NotchLevelSlider {
                    width: parent.width
                    from: 0; to: Math.max(1, mediaPane.effLength > 0 ? mediaPane.effLength : 1)
                    value: Math.min(to, Math.max(0, mediaPane.effPos))
                    scrollable: false; thickness: 5
                    enabled: !!(groupHost.rootItem && groupHost.rootItem.currentPlayer && groupHost.rootItem.currentPlayer.canSeek && mediaPane.effLength > 0)
                    onMoved: if (groupHost.rootItem && groupHost.rootItem.currentPlayer && groupHost.rootItem.currentPlayer.canSeek) {
                        const target = Math.round(value);
                        groupHost.rootItem.currentPlayer.position = target;
                        if (groupHost.rootItem.seekMediaPosition) groupHost.rootItem.seekMediaPosition(target);
                    }
                }
            }

            Row {
                id: mediaBtnsRow
                anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                IslandButton {
                    implicitWidth: 32; implicitHeight: 32; iconSize: 16
                    text: I18n.t(groupHost.rootItem, "media.prev"); iconName: "previous"
                    enabled: !!(groupHost.rootItem && groupHost.rootItem.currentPlayer && groupHost.rootItem.currentPlayer.canGoPrevious)
                    onClicked: if (groupHost.rootItem && groupHost.rootItem.currentPlayer) groupHost.rootItem.currentPlayer.Previous()
                    reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                }
                IslandButton {
                    implicitWidth: 34; implicitHeight: 34; iconSize: 17; prominent: true
                    text: (groupHost.rootItem && groupHost.rootItem.isPlaying) ? I18n.t(groupHost.rootItem, "media.pause") : I18n.t(groupHost.rootItem, "media.play")
                    iconName: (groupHost.rootItem && groupHost.rootItem.isPlaying) ? "pause" : "play"
                    enabled: !!(groupHost.rootItem && groupHost.rootItem.currentPlayer)
                    onClicked: if (groupHost.rootItem && groupHost.rootItem.currentPlayer) groupHost.rootItem.currentPlayer.PlayPause()
                    reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                }
                IslandButton {
                    implicitWidth: 32; implicitHeight: 32; iconSize: 16
                    text: I18n.t(groupHost.rootItem, "media.next"); iconName: "next"
                    enabled: !!(groupHost.rootItem && groupHost.rootItem.currentPlayer && groupHost.rootItem.currentPlayer.canGoNext)
                    onClicked: if (groupHost.rootItem && groupHost.rootItem.currentPlayer) groupHost.rootItem.currentPlayer.Next()
                    reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                }
            }
        }

        Rectangle {
            width: parent.width
            height: sinkListCol.implicitHeight + 20
            radius: Style.radiusCard
            color: Style.fill
            Column {
                id: sinkListCol
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
                spacing: 6
                Item {
                    width: parent.width; height: 18
                    Text {
                        anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                        text: I18n.t(groupHost.rootItem, "sound.output")
                        textFormat: Text.PlainText; color: Style.textSecondary
                        font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.weight: Font.DemiBold
                    }
                    Text {
                        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                        text: I18n.t(groupHost.rootItem, "nav.sound") + " ›"
                        textFormat: Text.PlainText; color: Style.gold
                        font.family: Style.fontText; font.pixelSize: 10; font.weight: Font.Medium
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (groupHost.rootItem) groupHost.rootItem.activeTab = 2 }
                    }
                }
                Text {
                    visible: !groupHost.rootItem || !groupHost.rootItem.audio || !groupHost.rootItem.audio.sinks || groupHost.rootItem.audio.sinks.count === 0
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: (groupHost.rootItem && groupHost.rootItem.audio && groupHost.rootItem.audio.description) ? String(groupHost.rootItem.audio.description) : I18n.t(groupHost.rootItem, "sound.output")
                    color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale)
                }
                Repeater {
                    model: groupHost.rootItem && groupHost.rootItem.audio ? groupHost.rootItem.audio.sinks : []
                    delegate: QQC2.AbstractButton {
                        id: sinkBtn
                        required property var model
                        width: sinkListCol.width; height: 34; padding: 0; hoverEnabled: true
                        readonly property bool isDefault: !!model.Default
                        onClicked: {
                            if (groupHost.rootItem && groupHost.rootItem.audio && typeof groupHost.rootItem.audio.setDefaultSink === "function") {
                                groupHost.rootItem.audio.setDefaultSink(model.PulseObject);
                            } else if (model.PulseObject) {
                                model.PulseObject.default = true;
                            }
                        }
                        background: Rectangle {
                            radius: 10
                            color: sinkBtn.isDefault ? Style.goldFill : sinkBtn.hovered ? Style.fillHover : "#10ffffff"
                        }
                        contentItem: Item {
                            IslandIcon { id: sinkVolIco; anchors.left: parent.left; anchors.leftMargin: 10; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; iconName: "volume"; tint: sinkBtn.isDefault ? Style.gold : Style.ink }
                            IslandIcon { id: sinkChkIco; visible: sinkBtn.isDefault; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; width: 12; height: 12; iconName: "check"; tint: Style.gold }
                            Text {
                                anchors.left: sinkVolIco.right; anchors.leftMargin: 8
                                anchors.right: sinkChkIco.visible ? sinkChkIco.left : parent.right; anchors.rightMargin: sinkChkIco.visible ? 8 : 10
                                anchors.verticalCenter: parent.verticalCenter
                                elide: Text.ElideRight; textFormat: Text.PlainText
                                text: String(sinkBtn.model.Description || sinkBtn.model.Name || "")
                                color: sinkBtn.isDefault ? Style.gold : Style.textPrimary
                                font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale)
                            }
                        }
                    }
                }
            }
        }
    }

    // ── Group 2: Network & Power ──
    Column {
        id: connectivityPane
        objectName: "ccGroupConnectivityPane"
        visible: groupHost.activeGroup === "connectivity"
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: headerRow.bottom; anchors.topMargin: 12
        spacing: 10

        Row {
            width: parent.width
            spacing: 10
            readonly property real halfW: Math.floor((width - spacing) / 2)

            Rectangle {
                width: parent.halfW; height: 68; radius: Style.radiusCard
                color: (groupHost.homeView.wired || groupHost.homeView.radios.wifi) ? "#19ffffff" : Style.fill
                IslandIcon {
                    id: connWifiIcon
                    anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
                    width: 20; height: 20
                    iconName: groupHost.homeView.wired ? "ethernet" : (groupHost.homeView.radios.wifi ? "wifi" : "wifi-off")
                    tint: (groupHost.homeView.wired || groupHost.homeView.radios.wifi) ? Style.gold : Style.textSecondary
                }
                Column {
                    anchors.left: connWifiIcon.right; anchors.leftMargin: 11; anchors.right: wifiStateDot.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Text { width: parent.width; elide: Text.ElideRight; text: groupHost.homeView.wired ? "Ethernet" : I18n.t(groupHost.rootItem, "home.wifi"); textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold }
                    Text { width: parent.width; elide: Text.ElideRight; text: groupHost.homeView.wired ? String((groupHost.rootItem && groupHost.rootItem.wiredName) || "Connected") : String((groupHost.homeView.radioNames && groupHost.homeView.radioNames.wifi) || (groupHost.homeView.radios.wifi ? "Connected" : "Off")); textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale) }
                }
                Rectangle {
                    id: wifiStateDot
                    anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                    width: 7; height: 7; radius: 3.5
                    color: (groupHost.homeView.wired || groupHost.homeView.radios.wifi) ? "#30d158" : Style.textTertiary
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: groupHost.homeView.toggleRadio("wifi") }
            }

            Rectangle {
                width: parent.halfW; height: 68; radius: Style.radiusCard
                color: groupHost.homeView.radios.bluetooth ? "#19ffffff" : Style.fill
                IslandIcon {
                    id: connBtIcon
                    anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
                    width: 20; height: 20
                    iconName: groupHost.homeView.radios.bluetooth ? "bluetooth" : "bluetooth-off"
                    tint: groupHost.homeView.radios.bluetooth ? Style.gold : Style.textSecondary
                }
                Column {
                    anchors.left: connBtIcon.right; anchors.leftMargin: 11; anchors.right: btStateDot.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Text { width: parent.width; elide: Text.ElideRight; text: I18n.t(groupHost.rootItem, "home.bluetooth"); textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold }
                    Text { width: parent.width; elide: Text.ElideRight; text: String((groupHost.homeView.radioNames && groupHost.homeView.radioNames.bluetooth) || (groupHost.homeView.radios.bluetooth ? "On" : "Off")); textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale) }
                }
                Rectangle {
                    id: btStateDot
                    anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                    width: 7; height: 7; radius: 3.5
                    color: groupHost.homeView.radios.bluetooth ? "#0a84ff" : Style.textTertiary
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: groupHost.homeView.toggleRadio("bluetooth") }
            }
        }

        Rectangle {
            width: parent.width
            height: 92
            radius: Style.radiusCard
            color: Style.fill
            Column {
                anchors.fill: parent; anchors.margins: 12
                spacing: 10
                Item {
                    width: parent.width; height: 24
                    Text {
                        anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                        text: I18n.t(groupHost.rootItem, "home.battery") + (groupHost.homeView.batteryLevel >= 0 ? (" · " + groupHost.homeView.batteryLevel + "%") : "")
                        textFormat: Text.PlainText; color: Style.textPrimary
                        font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold
                    }
                    QQC2.AbstractButton {
                        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                        height: 24; width: lpLbl.implicitWidth + 18; padding: 0; hoverEnabled: true
                        onClicked: groupHost.homeView.toggleSaver()
                        background: Rectangle { radius: 12; color: (groupHost.homeView.lowPowerActive || groupHost.homeView.saver) ? Style.goldFill : Style.fillHover }
                        contentItem: Item {
                            Text { id: lpLbl; anchors.centerIn: parent; text: I18n.t(groupHost.rootItem, "home.low_power"); textFormat: Text.PlainText; color: (groupHost.homeView.lowPowerActive || groupHost.homeView.saver) ? Style.gold : Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.weight: Font.Medium }
                        }
                    }
                }

                // Segmented Power Profile selector
                Rectangle {
                    width: parent.width; height: 34; radius: 11; color: "#12000000"
                    Row {
                        anchors.fill: parent; anchors.margins: 3; spacing: 3
                        readonly property real segW: (width - 6) / 3
                        Repeater {
                            model: ["power-saver", "balanced", "performance"]
                            delegate: QQC2.AbstractButton {
                                id: profBtn
                                required property string modelData
                                readonly property bool activeProf: groupHost.homeView.activeProfile === modelData
                                width: parent.segW; height: parent.height; padding: 0; hoverEnabled: true
                                enabled: groupHost.homeView.profileList.indexOf(modelData) >= 0
                                opacity: enabled ? 1.0 : 0.45
                                onClicked: groupHost.homeView.setProfile(modelData)
                                background: Rectangle { radius: 8; color: profBtn.activeProf ? Style.goldFill : (profBtn.hovered ? Style.fillHover : "transparent") }
                                contentItem: Item {
                                    Row {
                                        anchors.centerIn: parent; spacing: 5
                                        IslandIcon { anchors.verticalCenter: parent.verticalCenter; width: 13; height: 13; iconName: profBtn.modelData === "power-saver" ? "leaf" : (profBtn.modelData === "performance" ? "performance" : "balanced"); tint: profBtn.activeProf ? Style.gold : Style.ink }
                                        Text {
                                            anchors.verticalCenter: parent.verticalCenter
                                            text: profBtn.modelData === "power-saver" ? "Quiet" : (profBtn.modelData === "performance" ? "Performance" : "Balanced")
                                            textFormat: Text.PlainText; color: profBtn.activeProf ? Style.gold : Style.textPrimary
                                            font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.weight: Font.Medium
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ── Group 3: Display & Audio ──
    Column {
        id: displayPane
        objectName: "ccGroupDisplayPane"
        visible: groupHost.activeGroup === "display"
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: headerRow.bottom; anchors.topMargin: 12
        spacing: 10

        Rectangle {
            width: parent.width
            height: dispCol.implicitHeight + 24
            radius: Style.radiusCard
            color: Style.fill
            Column {
                id: dispCol
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 12
                spacing: 12

                Item {
                    width: parent.width; height: 32
                    IslandButton {
                        id: dispBtn; anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                        quiet: true; implicitWidth: 32; implicitHeight: 32; iconName: "sun"
                        text: I18n.t(groupHost.rootItem, "home.brightness")
                        enabled: !!(groupHost.rootItem && groupHost.rootItem.screenPower && groupHost.rootItem.screenPower.available)
                        prominent: !!(groupHost.rootItem && groupHost.rootItem.screenPower && groupHost.rootItem.screenPower.off)
                        onClicked: if (groupHost.rootItem && groupHost.rootItem.screenPower) groupHost.rootItem.screenPower.toggle()
                        reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                    }
                    NotchLevelSlider {
                        anchors.left: dispBtn.right; anchors.leftMargin: 10
                        anchors.right: dispPct.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                        from: 1; to: 100; thickness: 5
                        enabled: !!(groupHost.rootItem && groupHost.rootItem.brightness && groupHost.rootItem.brightness.available)
                        value: (groupHost.rootItem && groupHost.rootItem.brightness && groupHost.rootItem.brightness.available) ? Number(groupHost.rootItem.brightness.percent || 1) : 100
                        onMoved: if (groupHost.rootItem && groupHost.rootItem.brightness) groupHost.rootItem.brightness.setPercent(value)
                    }
                    Text { id: dispPct; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: 38; horizontalAlignment: Text.AlignRight; text: (groupHost.rootItem && groupHost.rootItem.brightness && groupHost.rootItem.brightness.available) ? (groupHost.rootItem.brightness.percent + "%") : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.features: ({ "tnum": 1 }) }
                }

                Item {
                    width: parent.width; height: 32
                    visible: !!(groupHost.rootItem && groupHost.rootItem.keyboardBrightness && groupHost.rootItem.keyboardBrightness.available)
                    IslandIcon { id: kbdIco; anchors.left: parent.left; anchors.leftMargin: 7; anchors.verticalCenter: parent.verticalCenter; width: 18; height: 18; iconName: "keyboard-brightness"; tint: Style.ink }
                    NotchLevelSlider {
                        anchors.left: kbdIco.right; anchors.leftMargin: 17
                        anchors.right: kbdPct.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                        from: 0; to: 100; thickness: 5
                        value: (groupHost.rootItem && groupHost.rootItem.keyboardBrightness) ? Number(groupHost.rootItem.keyboardBrightness.percent || 0) : 0
                        onMoved: if (groupHost.rootItem && groupHost.rootItem.keyboardBrightness) groupHost.rootItem.keyboardBrightness.setPercent(value)
                    }
                    Text { id: kbdPct; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: 38; horizontalAlignment: Text.AlignRight; text: (groupHost.rootItem && groupHost.rootItem.keyboardBrightness) ? (groupHost.rootItem.keyboardBrightness.percent + "%") : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.features: ({ "tnum": 1 }) }
                }

                Item {
                    width: parent.width; height: 32
                    IslandButton {
                        id: volBtn; anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
                        quiet: true; implicitWidth: 32; implicitHeight: 32
                        iconName: (groupHost.rootItem && groupHost.rootItem.audio && groupHost.rootItem.audio.muted) ? "mute" : "volume"
                        text: I18n.t(groupHost.rootItem, "sound.muted")
                        prominent: !!(groupHost.rootItem && groupHost.rootItem.audio && groupHost.rootItem.audio.muted)
                        onClicked: if (groupHost.rootItem && groupHost.rootItem.audio) groupHost.rootItem.audio.toggleMute()
                        reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                    }
                    NotchLevelSlider {
                        anchors.left: volBtn.right; anchors.leftMargin: 10
                        anchors.right: volPct.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
                        from: 0; to: 100; thickness: 5
                        value: (groupHost.rootItem && groupHost.rootItem.audio) ? Number(groupHost.rootItem.audio.percent || 0) : 0
                        onMoved: if (groupHost.rootItem && groupHost.rootItem.audio) groupHost.rootItem.audio.setPercent(value)
                    }
                    Text { id: volPct; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: 38; horizontalAlignment: Text.AlignRight; text: (groupHost.rootItem && groupHost.rootItem.audio) ? (groupHost.rootItem.audio.percent + "%") : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.features: ({ "tnum": 1 }) }
                }
            }
        }
    }

    // ── Group 4: Weather & Schedule ──
    Column {
        id: schedulePane
        objectName: "ccGroupSchedulePane"
        visible: groupHost.activeGroup === "schedule"
        anchors.left: parent.left; anchors.right: parent.right
        anchors.top: headerRow.bottom; anchors.topMargin: 12
        spacing: 10

        readonly property var upcomingList: {
            const cal = groupHost.rootItem && groupHost.rootItem.calendarData ? groupHost.rootItem.calendarData : null;
            if (!cal || !Array.isArray(cal.events)) return [];
            const now = Date.now();
            return cal.events.filter(e => Number(e.end || e.start) >= now).slice(0, 3);
        }

        Rectangle {
            width: parent.width; height: 84; radius: Style.radiusCard; color: Style.fill
            WeatherGlyph {
                id: schedWeatherGlyph
                anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
                width: 44; height: 44
                iconName: (groupHost.rootItem && groupHost.rootItem.weatherIcon) ? String(groupHost.rootItem.weatherIcon) : "weather-clouds"
                animated: !(groupHost.rootItem && groupHost.rootItem.reduceMotion === true)
            }
            Column {
                anchors.left: schedWeatherGlyph.right; anchors.leftMargin: 12
                anchors.right: schedWeatherTemp.left; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                spacing: 2
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: (groupHost.rootItem && groupHost.rootItem.weatherCity) ? String(groupHost.rootItem.weatherCity) : I18n.t(groupHost.rootItem, "nav.weather")
                    color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold
                }
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: (groupHost.rootItem && groupHost.rootItem.weatherDesc) ? String(groupHost.rootItem.weatherDesc) : ""
                    color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale)
                }
            }
            Text {
                id: schedWeatherTemp
                anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                text: (groupHost.rootItem && groupHost.rootItem.weatherTemp) ? String(groupHost.rootItem.weatherTemp) : "--°"
                textFormat: Text.PlainText; color: Style.textPrimary
                font.family: Style.fontNumbers; font.pixelSize: Style.px(26, groupHost.fScale); font.weight: Font.Light; font.features: ({ "tnum": 1 })
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (groupHost.rootItem) groupHost.rootItem.activeTab = 3 }
        }

        Rectangle {
            width: parent.width; height: schedCalCol.implicitHeight + 20; radius: Style.radiusCard; color: Style.fill
            Column {
                id: schedCalCol
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
                spacing: 7
                Item {
                    width: parent.width; height: 18
                    Text { anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; text: I18n.t(groupHost.rootItem, "nav.calendar"); textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.weight: Font.DemiBold }
                    Text { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: I18n.t(groupHost.rootItem, "cal.open_full") + " ›"; textFormat: Text.PlainText; color: Style.gold; font.family: Style.fontText; font.pixelSize: 10; font.weight: Font.Medium }
                }
                Text {
                    visible: schedulePane.upcomingList.length === 0
                    text: I18n.t(groupHost.rootItem, "cal.no_events"); textFormat: Text.PlainText
                    color: Style.textTertiary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale)
                }
                Repeater {
                    model: schedulePane.upcomingList
                    delegate: Item {
                        required property var modelData
                        width: schedCalCol.width; height: 22
                        Rectangle { id: evBar; anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; width: 3; height: 14; radius: 1.5; color: modelData.color || Style.gold }
                        Text { anchors.left: evBar.right; anchors.leftMargin: 8; anchors.right: evTime.left; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: String(modelData.title || I18n.t(groupHost.rootItem, "cal.event_default")); textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale) }
                        Text { id: evTime; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: Qt.formatTime(new Date(modelData.start), "HH:mm"); textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: 10; font.features: ({ "tnum": 1 }) }
                    }
                }
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (groupHost.rootItem) groupHost.rootItem.activeTab = 4 }
        }
    }
}
