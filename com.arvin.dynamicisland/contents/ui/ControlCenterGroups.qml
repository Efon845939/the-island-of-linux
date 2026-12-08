// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Effects
import "IslandStyle.js" as Style
import "I18n.js" as I18n

// Focused Control Center group panes shown on swipe-down (media, connectivity, display, schedule).
Item {
    id: groupHost
    required property var rootItem
    required property var homeView
    property string activeGroup: "media"

    objectName: "ccGroupHost"
    implicitHeight: activePaneHeight + 6

    readonly property real activePaneHeight: activeGroup === "media" ? mediaPane.implicitHeight
        : activeGroup === "connectivity" ? connectivityPane.implicitHeight
        : activeGroup === "display" ? displayPane.implicitHeight
        : activeGroup === "schedule" ? schedulePane.implicitHeight
        : 240
    readonly property int fScale: rootItem && typeof rootItem.setting === "function" ? rootItem.setting("fontScale", 115) : 115

    // ── Group 1: Media & Outputs ──
    ColumnLayout {
        id: mediaPane
        objectName: "ccGroupMediaPane"
        visible: groupHost.activeGroup === "media"
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: I18n.t(groupHost.rootItem, "cc.group.media")
                textFormat: Text.PlainText
                color: Style.textPrimary
                font.family: Style.fontDisplay
                font.pixelSize: Style.px(15, groupHost.fScale)
                font.weight: Font.DemiBold
            }
            QQC2.AbstractButton {
                implicitHeight: 24; implicitWidth: openMediaLbl.implicitWidth + 16; hoverEnabled: true
                onClicked: if (groupHost.rootItem) groupHost.rootItem.activeTab = 0
                background: Rectangle { radius: 12; color: parent.hovered ? Style.fillHover : Style.fill }
                contentItem: Text {
                    id: openMediaLbl; anchors.centerIn: parent
                    text: I18n.t(groupHost.rootItem, "nav.media"); textFormat: Text.PlainText
                    color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale)
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: mediaInner.implicitHeight + 20
            radius: Style.radiusCard
            color: Style.fill
            RowLayout {
                id: mediaInner
                anchors.fill: parent; anchors.margins: 10; spacing: 12
                Item {
                    Layout.preferredWidth: 58; Layout.preferredHeight: 58
                    Rectangle { anchors.fill: parent; radius: Style.radiusArt; color: Style.solidHigh }
                    Rectangle { id: ccArtMask; anchors.fill: parent; radius: Style.radiusArt; color: "black"; layer.enabled: true; visible: false }
                    Image {
                        anchors.fill: parent
                        source: groupHost.rootItem && groupHost.rootItem.effectiveArtUrl ? groupHost.rootItem.effectiveArtUrl : ""
                        fillMode: Image.PreserveAspectCrop; asynchronous: true; visible: status === Image.Ready
                        layer.enabled: true
                        layer.effect: MultiEffect { maskEnabled: true; maskSource: ccArtMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0 }
                    }
                    IslandIcon { anchors.centerIn: parent; width: 22; height: 22; iconName: "music"; visible: !groupHost.rootItem || !groupHost.rootItem.effectiveArtUrl; tint: Style.gold }
                }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 2
                    Text {
                        Layout.fillWidth: true
                        text: (groupHost.rootItem && groupHost.rootItem.currentPlayer) ? String(groupHost.rootItem.currentPlayer.track || groupHost.rootItem.currentPlayer.identity || I18n.t(groupHost.rootItem, "media.idle")) : I18n.t(groupHost.rootItem, "media.idle")
                        textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontDisplay
                        font.pixelSize: Style.px(Style.sizeLabel, groupHost.fScale); font.weight: Font.DemiBold; elide: Text.ElideRight
                    }
                    Text {
                        Layout.fillWidth: true
                        text: (groupHost.rootItem && groupHost.rootItem.currentPlayer) ? String(groupHost.rootItem.currentPlayer.artist || "") : ""
                        textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontText
                        font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); elide: Text.ElideRight
                    }
                }
                IslandButton {
                    text: I18n.t(groupHost.rootItem, "media.prev"); iconName: "previous"
                    enabled: !!(groupHost.rootItem && groupHost.rootItem.currentPlayer && groupHost.rootItem.currentPlayer.canGoPrevious)
                    onClicked: if (groupHost.rootItem && groupHost.rootItem.currentPlayer) groupHost.rootItem.currentPlayer.Previous()
                    reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                }
                IslandButton {
                    prominent: true
                    text: (groupHost.rootItem && groupHost.rootItem.isPlaying) ? I18n.t(groupHost.rootItem, "media.pause") : I18n.t(groupHost.rootItem, "media.play")
                    iconName: (groupHost.rootItem && groupHost.rootItem.isPlaying) ? "pause" : "play"
                    enabled: !!(groupHost.rootItem && groupHost.rootItem.currentPlayer)
                    onClicked: if (groupHost.rootItem && groupHost.rootItem.currentPlayer) groupHost.rootItem.currentPlayer.PlayPause()
                    reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                }
                IslandButton {
                    text: I18n.t(groupHost.rootItem, "media.next"); iconName: "next"
                    enabled: !!(groupHost.rootItem && groupHost.rootItem.currentPlayer && groupHost.rootItem.currentPlayer.canGoNext)
                    onClicked: if (groupHost.rootItem && groupHost.rootItem.currentPlayer) groupHost.rootItem.currentPlayer.Next()
                    reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: sinkListCol.implicitHeight + 16
            radius: Style.radiusCard
            color: Style.fill
            ColumnLayout {
                id: sinkListCol
                anchors.fill: parent; anchors.margins: 8; spacing: 5
                Text {
                    text: I18n.t(groupHost.rootItem, "sound.output")
                    textFormat: Text.PlainText; color: Style.textSecondary
                    font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.weight: Font.DemiBold
                }
                Repeater {
                    model: groupHost.rootItem && groupHost.rootItem.audio ? groupHost.rootItem.audio.sinks : []
                    delegate: QQC2.AbstractButton {
                        id: sinkBtn
                        required property var model
                        Layout.fillWidth: true; implicitHeight: 32; padding: 0; leftPadding: 10; rightPadding: 10; hoverEnabled: true
                        readonly property bool isDefault: !!model.Default
                        onClicked: {
                            if (groupHost.rootItem && groupHost.rootItem.audio && typeof groupHost.rootItem.audio.setDefaultSink === "function") {
                                groupHost.rootItem.audio.setDefaultSink(model.PulseObject);
                            } else if (model.PulseObject) {
                                model.PulseObject.default = true;
                            }
                        }
                        background: Rectangle {
                            radius: 9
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
    ColumnLayout {
        id: connectivityPane
        objectName: "ccGroupConnectivityPane"
        visible: groupHost.activeGroup === "connectivity"
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        spacing: 10

        Text {
            text: I18n.t(groupHost.rootItem, "cc.group.connectivity")
            textFormat: Text.PlainText; color: Style.textPrimary
            font.family: Style.fontDisplay; font.pixelSize: Style.px(15, groupHost.fScale); font.weight: Font.DemiBold
        }

        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Rectangle {
                Layout.fillWidth: true; Layout.preferredWidth: 0; implicitHeight: 62; radius: Style.radiusCard; color: Style.fill
                IslandIcon {
                    id: connWifiIcon
                    anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
                    width: 18; height: 18
                    iconName: groupHost.homeView.wired ? "ethernet" : (groupHost.homeView.radios.wifi ? "wifi" : "wifi-off")
                    tint: (groupHost.homeView.wired || groupHost.homeView.radios.wifi) ? Style.gold : Style.textSecondary
                }
                Column {
                    anchors.left: connWifiIcon.right; anchors.leftMargin: 10; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                    spacing: 1
                    Text { width: parent.width; elide: Text.ElideRight; text: groupHost.homeView.wired ? "Ethernet" : I18n.t(groupHost.rootItem, "home.wifi"); textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold }
                    Text { width: parent.width; elide: Text.ElideRight; text: groupHost.homeView.wired ? String((groupHost.rootItem && groupHost.rootItem.wiredName) || "Connected") : String((groupHost.homeView.radioNames && groupHost.homeView.radioNames.wifi) || (groupHost.homeView.radios.wifi ? "On" : "Off")); textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale) }
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: groupHost.homeView.toggleRadio("wifi") }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.preferredWidth: 0; implicitHeight: 62; radius: Style.radiusCard; color: Style.fill
                IslandIcon {
                    id: connBtIcon
                    anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
                    width: 18; height: 18
                    iconName: groupHost.homeView.radios.bluetooth ? "bluetooth" : "bluetooth-off"
                    tint: groupHost.homeView.radios.bluetooth ? Style.gold : Style.textSecondary
                }
                Column {
                    anchors.left: connBtIcon.right; anchors.leftMargin: 10; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter
                    spacing: 1
                    Text { width: parent.width; elide: Text.ElideRight; text: I18n.t(groupHost.rootItem, "home.bluetooth"); textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold }
                    Text { width: parent.width; elide: Text.ElideRight; text: String((groupHost.homeView.radioNames && groupHost.homeView.radioNames.bluetooth) || (groupHost.homeView.radios.bluetooth ? "On" : "Off")); textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale) }
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: groupHost.homeView.toggleRadio("bluetooth") }
            }
        }

        Rectangle {
            Layout.fillWidth: true; implicitHeight: pwrCol.implicitHeight + 18; radius: Style.radiusCard; color: Style.fill
            ColumnLayout {
                id: pwrCol
                anchors.fill: parent; anchors.margins: 10; spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    Text { Layout.fillWidth: true; text: I18n.t(groupHost.rootItem, "home.battery") + (groupHost.homeView.batteryLevel >= 0 ? (" · " + groupHost.homeView.batteryLevel + "%") : ""); textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold }
                    QQC2.AbstractButton {
                        implicitHeight: 24; implicitWidth: lpLbl.implicitWidth + 16; hoverEnabled: true
                        onClicked: groupHost.homeView.toggleSaver()
                        background: Rectangle { radius: 12; color: (groupHost.homeView.lowPowerActive || groupHost.homeView.saver) ? Style.goldFill : Style.fillHover }
                        contentItem: Text { id: lpLbl; anchors.centerIn: parent; text: I18n.t(groupHost.rootItem, "home.low_power"); textFormat: Text.PlainText; color: (groupHost.homeView.lowPowerActive || groupHost.homeView.saver) ? Style.gold : Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale) }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 6
                    Repeater {
                        model: ["power-saver", "balanced", "performance"]
                        delegate: QQC2.AbstractButton {
                            id: profBtn
                            required property string modelData
                            readonly property bool activeProf: groupHost.homeView.activeProfile === modelData
                            Layout.fillWidth: true; Layout.preferredWidth: 0; implicitHeight: 32; padding: 0; leftPadding: 8; rightPadding: 8; hoverEnabled: true
                            enabled: groupHost.homeView.profileList.indexOf(modelData) >= 0
                            opacity: enabled ? 1.0 : 0.4
                            onClicked: groupHost.homeView.setProfile(modelData)
                            background: Rectangle { radius: 9; color: profBtn.activeProf ? Style.goldFill : (profBtn.hovered ? Style.fillHover : "#10ffffff") }
                            contentItem: Item {
                                Row {
                                    anchors.centerIn: parent; spacing: 6
                                    IslandIcon { anchors.verticalCenter: parent.verticalCenter; width: 13; height: 13; iconName: profBtn.modelData === "power-saver" ? "leaf" : (profBtn.modelData === "performance" ? "performance" : "balanced"); tint: profBtn.activeProf ? Style.gold : Style.ink }
                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: profBtn.modelData === "power-saver" ? I18n.t(groupHost.rootItem, "home.low_power") : (profBtn.modelData === "performance" ? "Performance" : "Balanced")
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

    // ── Group 3: Display & Audio ──
    ColumnLayout {
        id: displayPane
        objectName: "ccGroupDisplayPane"
        visible: groupHost.activeGroup === "display"
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        spacing: 10

        Text {
            text: I18n.t(groupHost.rootItem, "cc.group.display")
            textFormat: Text.PlainText; color: Style.textPrimary
            font.family: Style.fontDisplay; font.pixelSize: Style.px(15, groupHost.fScale); font.weight: Font.DemiBold
        }

        Rectangle {
            Layout.fillWidth: true; implicitHeight: dispCol.implicitHeight + 20; radius: Style.radiusCard; color: Style.fill
            ColumnLayout {
                id: dispCol
                anchors.fill: parent; anchors.margins: 10; spacing: 12
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    IslandButton {
                        quiet: true; implicitWidth: 32; implicitHeight: 32; iconName: "sun"
                        text: I18n.t(groupHost.rootItem, "home.brightness")
                        enabled: !!(groupHost.rootItem && groupHost.rootItem.screenPower && groupHost.rootItem.screenPower.available)
                        prominent: !!(groupHost.rootItem && groupHost.rootItem.screenPower && groupHost.rootItem.screenPower.off)
                        onClicked: if (groupHost.rootItem && groupHost.rootItem.screenPower) groupHost.rootItem.screenPower.toggle()
                        reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                    }
                    NotchLevelSlider {
                        Layout.fillWidth: true; from: 1; to: 100; thickness: 5
                        enabled: !!(groupHost.rootItem && groupHost.rootItem.brightness && groupHost.rootItem.brightness.available)
                        value: (groupHost.rootItem && groupHost.rootItem.brightness && groupHost.rootItem.brightness.available) ? Number(groupHost.rootItem.brightness.percent || 1) : 100
                        onMoved: if (groupHost.rootItem && groupHost.rootItem.brightness) groupHost.rootItem.brightness.setPercent(value)
                    }
                    Text { Layout.preferredWidth: 36; horizontalAlignment: Text.AlignRight; text: (groupHost.rootItem && groupHost.rootItem.brightness && groupHost.rootItem.brightness.available) ? (groupHost.rootItem.brightness.percent + "%") : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.features: ({ "tnum": 1 }) }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    visible: !!(groupHost.rootItem && groupHost.rootItem.keyboardBrightness && groupHost.rootItem.keyboardBrightness.available)
                    IslandIcon { width: 18; height: 18; Layout.leftMargin: 7; iconName: "keyboard-brightness"; tint: Style.ink }
                    NotchLevelSlider {
                        Layout.fillWidth: true; from: 0; to: 100; thickness: 5
                        value: (groupHost.rootItem && groupHost.rootItem.keyboardBrightness) ? Number(groupHost.rootItem.keyboardBrightness.percent || 0) : 0
                        onMoved: if (groupHost.rootItem && groupHost.rootItem.keyboardBrightness) groupHost.rootItem.keyboardBrightness.setPercent(value)
                    }
                    Text { Layout.preferredWidth: 36; horizontalAlignment: Text.AlignRight; text: (groupHost.rootItem && groupHost.rootItem.keyboardBrightness) ? (groupHost.rootItem.keyboardBrightness.percent + "%") : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.features: ({ "tnum": 1 }) }
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    IslandButton {
                        quiet: true; implicitWidth: 32; implicitHeight: 32
                        iconName: (groupHost.rootItem && groupHost.rootItem.audio && groupHost.rootItem.audio.muted) ? "mute" : "volume"
                        text: I18n.t(groupHost.rootItem, "sound.muted")
                        prominent: !!(groupHost.rootItem && groupHost.rootItem.audio && groupHost.rootItem.audio.muted)
                        onClicked: if (groupHost.rootItem && groupHost.rootItem.audio) groupHost.rootItem.audio.toggleMute()
                        reducedMotion: groupHost.rootItem ? groupHost.rootItem.reduceMotion === true : false
                    }
                    NotchLevelSlider {
                        Layout.fillWidth: true; from: 0; to: 100; thickness: 5
                        value: (groupHost.rootItem && groupHost.rootItem.audio) ? Number(groupHost.rootItem.audio.percent || 0) : 0
                        onMoved: if (groupHost.rootItem && groupHost.rootItem.audio) groupHost.rootItem.audio.setPercent(value)
                    }
                    Text { Layout.preferredWidth: 36; horizontalAlignment: Text.AlignRight; text: (groupHost.rootItem && groupHost.rootItem.audio) ? (groupHost.rootItem.audio.percent + "%") : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.features: ({ "tnum": 1 }) }
                }
            }
        }
    }

    // ── Group 4: Weather & Schedule ──
    ColumnLayout {
        id: schedulePane
        objectName: "ccGroupSchedulePane"
        visible: groupHost.activeGroup === "schedule"
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        spacing: 10

        readonly property var forecastArr: (groupHost.rootItem && Array.isArray(groupHost.rootItem.forecastList)) ? groupHost.rootItem.forecastList : []
        readonly property var upcomingList: {
            const cal = groupHost.rootItem && groupHost.rootItem.calendarData ? groupHost.rootItem.calendarData : null;
            if (!cal || !Array.isArray(cal.events)) return [];
            const now = Date.now();
            return cal.events.filter(e => Number(e.end || e.start) >= now).slice(0, 3);
        }

        Text {
            text: I18n.t(groupHost.rootItem, "cc.group.schedule")
            textFormat: Text.PlainText; color: Style.textPrimary
            font.family: Style.fontDisplay; font.pixelSize: Style.px(15, groupHost.fScale); font.weight: Font.DemiBold
        }

        Rectangle {
            Layout.fillWidth: true; implicitHeight: 82; radius: Style.radiusCard; color: Style.fill
            RowLayout {
                anchors.fill: parent; anchors.margins: 12; spacing: 12
                WeatherGlyph {
                    Layout.preferredWidth: 42; Layout.preferredHeight: 42
                    iconName: (groupHost.rootItem && groupHost.rootItem.weatherIcon) ? String(groupHost.rootItem.weatherIcon) : "weather-clouds"
                    animated: !(groupHost.rootItem && groupHost.rootItem.reduceMotion === true)
                }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 2
                    Text {
                        Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText
                        text: (groupHost.rootItem && groupHost.rootItem.weatherCity) ? String(groupHost.rootItem.weatherCity) : I18n.t(groupHost.rootItem, "nav.weather")
                        color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeCaption, groupHost.fScale); font.weight: Font.DemiBold
                    }
                    Text {
                        Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText
                        text: (groupHost.rootItem && groupHost.rootItem.weatherDesc) ? String(groupHost.rootItem.weatherDesc) : ""
                        color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale)
                    }
                }
                Text {
                    text: (groupHost.rootItem && groupHost.rootItem.weatherTemp) ? String(groupHost.rootItem.weatherTemp) : "--°"
                    textFormat: Text.PlainText; color: Style.textPrimary
                    font.family: Style.fontNumbers; font.pixelSize: Style.px(24, groupHost.fScale); font.weight: Font.Light; font.features: ({ "tnum": 1 })
                }
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (groupHost.rootItem) groupHost.rootItem.activeTab = 3 }
        }

        Rectangle {
            Layout.fillWidth: true; implicitHeight: schedCalCol.implicitHeight + 16; radius: Style.radiusCard; color: Style.fill
            ColumnLayout {
                id: schedCalCol
                anchors.fill: parent; anchors.margins: 10; spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    Text { Layout.fillWidth: true; text: I18n.t(groupHost.rootItem, "nav.calendar"); textFormat: Text.PlainText; color: Style.textSecondary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale); font.weight: Font.DemiBold }
                    Text { text: I18n.t(groupHost.rootItem, "cal.open_full"); textFormat: Text.PlainText; color: Style.gold; font.family: Style.fontText; font.pixelSize: 10 }
                }
                Text {
                    visible: schedulePane.upcomingList.length === 0
                    text: I18n.t(groupHost.rootItem, "cal.no_events"); textFormat: Text.PlainText
                    color: Style.textTertiary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale)
                }
                Repeater {
                    model: schedulePane.upcomingList
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true; spacing: 8
                        Rectangle { width: 3; height: 14; radius: 1.5; color: modelData.color || Style.gold }
                        Text { Layout.fillWidth: true; elide: Text.ElideRight; text: String(modelData.title || I18n.t(groupHost.rootItem, "cal.event_default")); textFormat: Text.PlainText; color: Style.textPrimary; font.family: Style.fontText; font.pixelSize: Style.px(Style.sizeMicro, groupHost.fScale) }
                    }
                }
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (groupHost.rootItem) groupHost.rootItem.activeTab = 4 }
        }
    }
}
