// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import "IslandStyle.js" as Style
import "ControlCenterCatalog.js" as CCCatalog
import "I18n.js" as I18n

// 4-dot sliding page indicator shared across Home and every Control Center tab.
// Shows at most 4 dots in a sliding window, morphs the active dot into a rounded pill,
// smoothly scales edge dots when more pages exist, and supports click + wheel navigation.
Item {
    id: pager
    required property var rootItem
    property string activeGroup: "home"
    property int activeTab: -1
    property string groupOrderSetting: CCCatalog.defaultGroupOrderString
    property string hiddenGroupsSetting: ""

    signal entrySelected(string groupId, int tabId, int stepDir)
    signal stepRequested(int stepDir)

    readonly property int maxVisibleDots: 4
    readonly property real dotSize: 6
    readonly property real activeDotWidth: 18
    readonly property real dotSpacing: 5
    readonly property real dotPitch: dotSize + dotSpacing
    readonly property bool reducedMotion: !!(rootItem && rootItem.reduceMotion === true)

    readonly property var pagesModel: {
        const _lang = I18n.langCode(pager.rootItem);
        const _rev = (pager.rootItem && pager.rootItem.ccRevision !== undefined) ? Number(pager.rootItem.ccRevision) : 0;
        void _lang;
        void _rev;
        const list = CCCatalog.visibleGroups(pager.groupOrderSetting, pager.hiddenGroupsSetting, pager.rootItem);
        return (list && list.length > 0) ? list : [CCCatalog.entryById("home", pager.rootItem)];
    }
    readonly property string resolvedActiveId: CCCatalog.activeGroupIdFor(pager.activeTab, pager.activeGroup)
    readonly property int currentIndex: {
        for (let i = 0; i < pagesModel.length; i++) {
            if (pagesModel[i].id === resolvedActiveId) return i;
        }
        return 0;
    }
    readonly property int visibleSlots: Math.min(maxVisibleDots, pagesModel.length)
    readonly property real viewportWidth: visibleSlots > 0
        ? (Math.max(0, visibleSlots - 1) * dotSize + activeDotWidth + Math.max(0, visibleSlots - 1) * dotSpacing)
        : activeDotWidth

    property int windowStart: 0
    function syncWindowStart() {
        const total = pagesModel.length;
        const cur = currentIndex;
        if (total <= maxVisibleDots || cur <= 0) {
            windowStart = 0;
            return;
        }
        if (cur >= total - 1) {
            windowStart = Math.max(0, total - maxVisibleDots);
            return;
        }
        if (cur >= windowStart + maxVisibleDots - 1) {
            windowStart = Math.min(total - maxVisibleDots, cur - (maxVisibleDots - 2));
        } else if (cur <= windowStart) {
            windowStart = Math.max(0, cur - 1);
        } else if (windowStart > total - maxVisibleDots) {
            windowStart = Math.max(0, total - maxVisibleDots);
        }
    }
    onCurrentIndexChanged: syncWindowStart()
    onPagesModelChanged: syncWindowStart()
    Component.onCompleted: syncWindowStart()

    visible: pagesModel.length > 1
    implicitWidth: viewportWidth
    implicitHeight: 16
    width: implicitWidth
    height: implicitHeight
    clip: true

    WheelHandler {
        target: null
        onWheel: event => {
            const delta = event.angleDelta.y !== 0 ? event.angleDelta.y : event.angleDelta.x;
            if (!delta) return;
            const step = delta < 0 ? 1 : -1;
            if (pager.rootItem && typeof pager.rootItem.stepControlCenterGroup === "function") {
                pager.rootItem.stepControlCenterGroup(-delta);
            } else {
                pager.stepRequested(step);
            }
            event.accepted = true;
        }
    }

    Row {
        id: dotsStrip
        objectName: "ccPagerDotsStrip"
        anchors.verticalCenter: parent.verticalCenter
        x: -pager.windowStart * pager.dotPitch
        spacing: pager.dotSpacing
        Behavior on x {
            enabled: !pager.reducedMotion
            NumberAnimation { duration: 220; easing.type: Easing.OutCubic }
        }

        Repeater {
            model: pager.pagesModel
            delegate: Rectangle {
                id: dotPill
                required property var modelData
                required property int index
                readonly property bool isCurrent: index === pager.currentIndex
                readonly property bool inWindow: index >= pager.windowStart && index < pager.windowStart + pager.maxVisibleDots
                readonly property bool isLeadingPeek: inWindow && !isCurrent && index === pager.windowStart && pager.windowStart > 0
                readonly property bool isTrailingPeek: inWindow && !isCurrent && index === pager.windowStart + pager.maxVisibleDots - 1 && (pager.windowStart + pager.maxVisibleDots) < pager.pagesModel.length

                objectName: "ccPagerDot_" + modelData.id
                anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                width: isCurrent ? pager.activeDotWidth : pager.dotSize
                height: pager.dotSize
                radius: pager.dotSize / 2
                scale: !inWindow ? 0.45 : (isLeadingPeek || isTrailingPeek ? 0.72 : 1.0)
                opacity: !inWindow ? 0.0 : (isLeadingPeek || isTrailingPeek ? 0.56 : 1.0)
                color: isCurrent ? Style.gold : (dotMouse.containsMouse ? "#90ffffff" : "#3cffffff")

                Behavior on width {
                    enabled: !pager.reducedMotion
                    NumberAnimation { duration: 200; easing.type: Easing.OutCubic }
                }
                Behavior on scale {
                    enabled: !pager.reducedMotion
                    NumberAnimation { duration: 190; easing.type: Easing.OutCubic }
                }
                Behavior on opacity {
                    enabled: !pager.reducedMotion
                    NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
                }
                Behavior on color {
                    enabled: !pager.reducedMotion
                    ColorAnimation { duration: 140 }
                }

                MouseArea {
                    id: dotMouse
                    anchors.fill: parent
                    anchors.margins: -3
                    enabled: dotPill.inWindow
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        const dir = dotPill.index >= pager.currentIndex ? 1 : -1;
                        if (pager.rootItem && pager.rootItem.controlCenterStepDir !== undefined) {
                            pager.rootItem.controlCenterStepDir = dir;
                        }
                        if (pager.rootItem && typeof pager.rootItem.selectSidebarEntry === "function") {
                            pager.rootItem.selectSidebarEntry(dotPill.modelData.id, Number(dotPill.modelData.tab));
                        } else {
                            pager.entrySelected(dotPill.modelData.id, Number(dotPill.modelData.tab), dir);
                        }
                    }
                }
            }
        }
    }
}
