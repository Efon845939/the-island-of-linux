// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import "IslandStyle.js" as Style
import "ControlCenterCatalog.js" as CCCatalog
import "I18n.js" as I18n

// Always-present, Noctalia-inspired floating glass capsule icon rail nested concentrically inside the expanded island.
// Uses an in-scene micro-badge tooltip on hover rather than external popup windows to avoid Wayland hover/focus drops.
Item {
    id: rail
    required property var rootItem
    property string activeGroup: "home"
    property int activeTab: -1
    property bool customizeMode: false
    property string groupOrderSetting: CCCatalog.defaultGroupOrderString
    property string hiddenGroupsSetting: ""
    property real outerCornerRadius: 40

    signal groupSelected(string groupId, int tabId)
    signal customizeToggled()
    signal settingsRequested()

    objectName: "controlCenterSideRail"
    readonly property var groupsModel: {
        const _lang = I18n.langCode(rail.rootItem);
        void _lang;
        return CCCatalog.visibleGroups(rail.groupOrderSetting, rail.hiddenGroupsSetting, rail.rootItem);
    }
    readonly property string resolvedActiveId: CCCatalog.activeGroupIdFor(rail.activeTab, rail.activeGroup)
    readonly property real itemHeight: 28
    readonly property real navSpacing: 3
    readonly property real navHeight: groupsModel.length * itemHeight + Math.max(0, groupsModel.length - 1) * navSpacing
    readonly property real footerHeight: 35
    readonly property real cardPadV: 14
    readonly property real idealCardHeight: navHeight + 8 + footerHeight + cardPadV
    // Fit at least 5 square-pill nav icons when Home is compact so zero dead bottom gap is added;
    // when taller views open, the capsule hugs all nav icons without internal empty space.
    readonly property real minVisibleNavHeight: Math.min(navHeight, 5 * itemHeight + 4 * navSpacing)
    readonly property real minRequiredHeight: minVisibleNavHeight + 8 + footerHeight + cardPadV

    implicitWidth: 50
    implicitHeight: idealCardHeight

    property Item hoveredTarget: null
    property string hoveredLabel: ""
    property bool tipVisible: false
    Timer {
        id: tipTimer
        interval: 320
        repeat: false
        onTriggered: if (rail.hoveredTarget && rail.hoveredLabel !== "") rail.tipVisible = true
    }
    function setHoverTip(item, label, hovered) {
        if (hovered) {
            hoveredTarget = item;
            hoveredLabel = String(label || "");
            if (!tipVisible) tipTimer.restart();
        } else if (hoveredTarget === item) {
            hoveredTarget = null;
            hoveredLabel = "";
            tipTimer.stop();
            tipVisible = false;
        }
    }

    readonly property bool eventToday: {
        const cal = rail.rootItem && rail.rootItem.calendarData ? rail.rootItem.calendarData : null;
        if (!cal || !cal.events) return false;
        const d = new Date();
        const start = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
        const end = start + 86400000;
        return cal.events.some(function(ev) {
            return Number(ev.start) < end && Number(ev.end || ev.start) >= start;
        });
    }

    onResolvedActiveIdChanged: ensureActiveVisible()

    function ensureActiveVisible() {
        const list = rail.groupsModel;
        if (!list || list.length === 0 || navScroll.contentHeight <= navScroll.height + 1) return;
        let idx = 0;
        for (let i = 0; i < list.length; i++) {
            if (list[i].id === rail.resolvedActiveId) { idx = i; break; }
        }
        const itemTop = idx * (rail.itemHeight + rail.navSpacing);
        const itemBot = itemTop + rail.itemHeight;
        if (itemTop < navScroll.contentY) {
            navScroll.contentY = itemTop;
        } else if (itemBot > navScroll.contentY + navScroll.height) {
            navScroll.contentY = Math.min(Math.max(0, navScroll.contentHeight - navScroll.height), itemBot - navScroll.height);
        }
    }

    WheelHandler {
        target: null
        onWheel: event => {
            if (!event.angleDelta.y) return;
            if (navScroll.contentHeight > navScroll.height + 2) {
                const maxY = Math.max(0, navScroll.contentHeight - navScroll.height);
                navScroll.contentY = Math.max(0, Math.min(maxY, navScroll.contentY - event.angleDelta.y * 0.45));
                event.accepted = true;
                return;
            }
            const list = rail.groupsModel;
            if (!list || list.length <= 1) return;
            let idx = 0;
            for (let i = 0; i < list.length; i++) {
                if (list[i].id === rail.resolvedActiveId) { idx = i; break; }
            }
            const step = event.angleDelta.y < 0 ? 1 : -1;
            const next = list[(idx + step + list.length) % list.length];
            if (rail.rootItem && rail.rootItem.controlCenterStepDir !== undefined) {
                rail.rootItem.controlCenterStepDir = step;
            }
            rail.groupSelected(next.id, next.tab);
            event.accepted = true;
        }
    }

    // In-scene floating pill tooltip on hover (no Wayland child popup).
    Rectangle {
        id: inSceneTip
        visible: opacity > 0.01
        opacity: rail.tipVisible && rail.hoveredTarget && rail.hoveredLabel !== "" ? 1 : 0
        z: 50
        x: -width - 14
        y: rail.hoveredTarget
            ? Math.max(0, Math.min(rail.height - height, rail.mapFromItem(rail.hoveredTarget, 0, rail.hoveredTarget.height / 2).y - height / 2))
            : 0
        width: tipText.implicitWidth + 16
        height: 24
        radius: 12
        color: "#e6141418"
        border.width: 0.75
        border.color: "#2affffff"
        Behavior on opacity { enabled: !(rail.rootItem && rail.rootItem.reduceMotion); NumberAnimation { duration: 120 } }
        Text {
            id: tipText
            anchors.centerIn: parent
            text: rail.hoveredLabel
            textFormat: Text.PlainText
            color: Style.textPrimary
            font.family: Style.fontText
            font.pixelSize: 11
            font.weight: Font.Medium
        }
    }

    // Nested concentric glass capsule container (Noctalia-inspired floating rail surface).
    Rectangle {
        id: railCard
        objectName: "ccSideRailCard"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        width: 50
        height: Math.min(parent.height, rail.idealCardHeight)
        radius: Math.max(15, Math.min(22, Math.round(rail.outerCornerRadius * 0.40)))
        color: "#11ffffff"
        border.width: 0.75
        border.color: "#1effffff"

        // Primary domain navigation icons (pure icons, hover tooltip only).
        Flickable {
            id: navScroll
            objectName: "controlCenterNavScroll"
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.topMargin: 7
            anchors.bottom: footerSep.top
            anchors.bottomMargin: 5
            clip: true
            contentWidth: width
            contentHeight: navCol.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            interactive: contentHeight > height + 2

            Column {
                id: navCol
                anchors.horizontalCenter: parent.horizontalCenter
                width: 36
                spacing: rail.navSpacing

                Repeater {
                    model: rail.groupsModel
                    delegate: QQC2.AbstractButton {
                        id: grpBtn
                        required property var modelData
                        readonly property bool selected: !rail.customizeMode && rail.resolvedActiveId === modelData.id
                        readonly property bool hasCalendarDot: modelData.id === "calendar" && rail.eventToday
                        readonly property bool hasGameDot: modelData.id === "game" && !!(rail.rootItem && (rail.rootItem.gameContextActive === true || rail.rootItem.manualGameMode === true))
                        objectName: "ccGroupTab_" + modelData.id
                        anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
                        width: 34; height: rail.itemHeight
                        padding: 0; hoverEnabled: true
                        Accessible.name: String(modelData.title || modelData.id)
                        onHoveredChanged: rail.setHoverTip(grpBtn, Accessible.name, hovered)
                        scale: grpBtn.down ? 0.92 : 1.0
                        Behavior on scale { enabled: !(rail.rootItem && rail.rootItem.reduceMotion); SpringAnimation { spring: 5.5; damping: 0.8 } }
                        onClicked: rail.groupSelected(modelData.id, Number(modelData.tab))
                        background: Rectangle {
                            radius: 10
                            color: grpBtn.selected
                                ? (grpBtn.down || grpBtn.hovered ? "#3cffffff" : "#26ffffff")
                                : (grpBtn.down ? Style.fillPress : grpBtn.hovered ? "#1affffff" : "transparent")
                            border.width: grpBtn.selected ? 0.75 : 0
                            border.color: "#42ffffff"
                            Behavior on color { enabled: !(rail.rootItem && rail.rootItem.reduceMotion); ColorAnimation { duration: 140 } }
                        }
                        contentItem: Item {
                            IslandIcon {
                                id: tabGlyph
                                anchors.centerIn: parent
                                width: 16; height: 16
                                iconName: String(modelData.icon || "grid")
                                tint: grpBtn.selected ? "#ffffff" : (grpBtn.hovered ? "#f5f5f7" : "#b8b8c2")
                            }
                            Rectangle {
                                visible: grpBtn.hasCalendarDot || grpBtn.hasGameDot
                                x: tabGlyph.x + tabGlyph.width - 2
                                y: tabGlyph.y - 2
                                width: 6; height: 6; radius: 3
                                border.width: 1.25; border.color: "#0b0b0e"
                                color: grpBtn.hasGameDot ? "#30d158" : Style.gold
                            }
                        }
                    }
                }
            }
        }

        Rectangle {
            id: footerSep
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: footerRow.top
            anchors.bottomMargin: 5
            width: 22; height: 1
            color: "#22ffffff"
        }

        // Bottom utility footer inside the rail capsule: Customize & Settings (sculpted twin pills).
        Row {
            id: footerRow
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 8
            spacing: 3

            QQC2.AbstractButton {
                id: customizeBtn
                objectName: "ccCustomizeButton"
                width: 19; height: 24
                padding: 0; hoverEnabled: true
                Accessible.name: rail.customizeMode ? I18n.t(rail.rootItem, "cc.done") : I18n.t(rail.rootItem, "cc.customize")
                onHoveredChanged: rail.setHoverTip(customizeBtn, Accessible.name, hovered)
                scale: down ? 0.93 : 1.0
                Behavior on scale { enabled: !(rail.rootItem && rail.rootItem.reduceMotion); SpringAnimation { spring: 5.5; damping: 0.8 } }
                onClicked: rail.customizeToggled()
                background: Rectangle {
                    radius: 10
                    color: rail.customizeMode
                        ? (customizeBtn.down || customizeBtn.hovered ? "#3cffffff" : "#26ffffff")
                        : (customizeBtn.down ? Style.fillPress : customizeBtn.hovered ? "#1effffff" : "#10ffffff")
                    border.width: 0.75
                    border.color: rail.customizeMode ? "#42ffffff" : "#16ffffff"
                }
                contentItem: Item {
                    IslandIcon {
                        anchors.centerIn: parent
                        width: 12; height: 12
                        iconName: rail.customizeMode ? "check" : "pencil"
                        tint: rail.customizeMode ? "#ffffff" : (customizeBtn.hovered ? "#ffffff" : "#bcbcc4")
                    }
                }
            }

            QQC2.AbstractButton {
                id: settingsBtn
                objectName: "ccSettingsButton"
                width: 19; height: 24
                padding: 0; hoverEnabled: true
                Accessible.name: I18n.t(rail.rootItem, "nav.settings")
                onHoveredChanged: rail.setHoverTip(settingsBtn, Accessible.name, hovered)
                scale: down ? 0.93 : 1.0
                Behavior on scale { enabled: !(rail.rootItem && rail.rootItem.reduceMotion); SpringAnimation { spring: 5.5; damping: 0.8 } }
                onClicked: {
                    rail.settingsRequested();
                    if (rail.rootItem && typeof rail.rootItem.configureIsland === "function") rail.rootItem.configureIsland();
                }
                background: Rectangle {
                    radius: 10
                    color: settingsBtn.down ? Style.fillPress : settingsBtn.hovered ? "#1effffff" : "#10ffffff"
                    border.width: 0.75
                    border.color: "#16ffffff"
                }
                contentItem: Item {
                    IslandIcon {
                        anchors.centerIn: parent
                        width: 12; height: 12
                        iconName: "settings"
                        tint: settingsBtn.hovered ? "#ffffff" : "#bcbcc4"
                    }
                }
            }
        }
    }
}
