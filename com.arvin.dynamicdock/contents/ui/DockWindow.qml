// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Window
import QtQml.Models
import org.kde.plasma.core as PlasmaCore
import "native" as Native
import "DockStyle.js" as Style

/**
 * Floating bottom-center Dynamic Island dock surface rendered inside its own PlasmaCore.Dialog.
 * Drives its own smooth slide/scale/opacity entrance and exit independently of KDE's global
 * AnimationDurationFactor (so Dodge Windows remains silky even when KDE animations = 0).
 */
PlasmaCore.Dialog {
    id: dockWin
    required property var rootItem
    required property var tasksModel
    property rect screenRect: Qt.rect(0, 0, 1920, 1080)
    property bool shouldShow: true
    property bool reduceMotion: false

    readonly property int topHeadroom: 18
    readonly property int bottomGap: 16
    readonly property int capsuleHeight: rootItem ? rootItem.capsuleHeight : 72
    readonly property int slotWidth: rootItem ? rootItem.slotWidth : 66
    readonly property int horizontalPad: rootItem ? rootItem.horizontalPad : 18
    property real restingCapsuleWidth: Math.max(slotWidth + horizontalPad * 2, iconStrip.width + horizontalPad * 2)
    Behavior on restingCapsuleWidth {
        enabled: !dockWin.reduceMotion && dockWin.shouldShow && dockWin.presence > 0.92
        NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
    }
    readonly property real targetCapsuleWidth: restingCapsuleWidth
    readonly property real currentCapsuleWidth: dockCapsule.width
    readonly property bool dockHovered: dockWin.visible && dockWin.shouldShow && dockHitHover.hovered && pointerTracker.inside

    property real presence: shouldShow ? 1 : 0
    Behavior on presence {
        enabled: !dockWin.reduceMotion
        NumberAnimation {
            duration: 150
            easing.type: Easing.OutCubic
        }
    }

    title: "Efon Dynamic Dock"
    visible: shouldShow || presence > 0.005
    opacity: 1
    backgroundHints: PlasmaCore.Dialog.NoBackground
    location: PlasmaCore.Types.Floating
    type: PlasmaCore.Dialog.CriticalNotification
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
    hideOnWindowDeactivate: false

    x: Math.round(screenRect.x + (screenRect.width - shellItem.width) / 2)
    y: Math.round(screenRect.y + screenRect.height - shellItem.height)

    function updateDividerIndex() {
        if (!rootItem) return;
        let seenPinned = false;
        let found = -1;
        for (let r = 0; r < dockRepeater.count; r++) {
            const it = dockRepeater.itemAt(r);
            if (!it) continue;
            if (it.currentHasLauncher) {
                if (found >= 0) { found = -1; break; }
                seenPinned = true;
            } else if (seenPinned && found < 0) {
                found = r;
            }
        }
        rootItem.firstUnpinnedRow = found;
    }

    function updateAttentionState() {
        if (!rootItem) return;
        let any = false;
        for (let r = 0; r < dockRepeater.count; r++) {
            const it = dockRepeater.itemAt(r);
            if (it && it.currentDemandingAttention) {
                const d = it.dockItem;
                const lu = String((d && d.launcherUrl) || "").toLowerCase();
                const title = String((d && d.itemTitle) || "").toLowerCase();
                if (lu.indexOf("claude") !== -1 || title === "claude") {
                    continue;
                }
                any = true;
                break;
            }
        }
        rootItem.anyDemandingAttention = any;
    }

    function itemAnchor(dockItem) {
        const capX = screenRect.x + (screenRect.width - dockCapsule.width) / 2;
        const capY = screenRect.y + screenRect.height - dockWin.bottomGap - dockWin.capsuleHeight;
        if (!dockItem) {
            return { x: capX + dockCapsule.width / 2, y: capY };
        }
        const ix = dockItem.mapToItem(dockCapsule, dockItem.width / 2, 0).x;
        return { x: capX + ix, y: capY };
    }

    function previewSnapshotFor(targetRow, launcherUrl, matchUuid) {
        const matchRow = function(it) {
            if (!it || !it.dockItem) return null;
            const d = it.dockItem;
            if (!d.isWindow) return null;
            return { row: d.itemIndex, data: d.snapshotData(), anchor: itemAnchor(d) };
        };
        if (targetRow >= 0 && targetRow < dockRepeater.count) {
            const direct = matchRow(dockRepeater.itemAt(targetRow));
            if (direct) {
                const wids = direct.data.winIds || [];
                const sameUuid = matchUuid && wids.some(u => String(u) === matchUuid);
                const sameUrl = launcherUrl && direct.data.launcherUrl === launcherUrl;
                if (sameUuid || sameUrl || (!matchUuid && !launcherUrl)) return direct;
            }
        }
        for (let i = 0; i < dockRepeater.count; i++) {
            const cand = matchRow(dockRepeater.itemAt(i));
            if (!cand) continue;
            const wids = cand.data.winIds || [];
            if (matchUuid && wids.some(u => String(u) === matchUuid)) return cand;
            if (launcherUrl && cand.data.launcherUrl === launcherUrl) return cand;
        }
        return null;
    }

    mainItem: Item {
        id: shellItem
        width: Math.round(dockWin.targetCapsuleWidth) + 24
        height: dockWin.capsuleHeight + dockWin.topHeadroom + dockWin.bottomGap

        Native.DockPointerTracker {
            id: pointerTracker
            objectName: "dockWindowPointerTracker"
            targetWindow: dockWin
            active: dockWin.visible && dockWin.shouldShow
            hitRect: Qt.rect(hitZone.x, hitZone.y, hitZone.width, hitZone.height)
            onPointerLeft: {
                if (dockWin.rootItem) dockWin.rootItem.clearHover();
            }
        }

        readonly property rect visibleGlassRect: {
            const gx = hitZone.x + capsuleHolder.x + dockCapsule.x;
            const gy = hitZone.y + capsuleHolder.y + dockCapsule.y;
            return Qt.rect(gx, gy, dockCapsule.width, dockCapsule.height);
        }
        readonly property bool blurActive: !!(rootItem && rootItem.glassEnabled) && !!(materialLoader.item && materialLoader.item.blurAvailable) && dockWin.presence > 0.12 && visibleGlassRect.width >= 8 && visibleGlassRect.height >= 8

        DelegateModel {
            id: dockModel
            model: dockWin.tasksModel
            delegate: Row {
                id: slotWrapper
                spacing: 6
                height: dockCapsule.height
                readonly property alias dockItem: tile
                readonly property bool currentHasLauncher: !!model.HasLauncher || !!model.IsLauncher
                readonly property bool currentDemandingAttention: !!model.IsDemandingAttention
                onCurrentHasLauncherChanged: Qt.callLater(dockWin.updateDividerIndex)
                onCurrentDemandingAttentionChanged: Qt.callLater(dockWin.updateAttentionState)
                Component.onCompleted: {
                    Qt.callLater(dockWin.updateDividerIndex);
                    Qt.callLater(dockWin.updateAttentionState);
                }
                Component.onDestruction: {
                    Qt.callLater(dockWin.updateDividerIndex);
                    Qt.callLater(dockWin.updateAttentionState);
                }

                // Hairline divider between pinned apps and unpinned running apps
                Rectangle {
                    objectName: "dockDivider"
                    visible: index > 0 && !!dockWin.rootItem && index === dockWin.rootItem.firstUnpinnedRow
                    anchors.verticalCenter: parent.verticalCenter
                    width: 1
                    height: Math.round((dockWin.rootItem ? dockWin.rootItem.iconSize : 52) * 0.54)
                    radius: 0.5
                    color: Style.divider
                }

                DockItem {
                    id: tile
                    tasksModel: dockWin.tasksModel
                    itemIndex: index
                    itemTitle: String(model.AppName || model.display || "Uygulama")
                    itemIcon: model.decoration
                    launcherUrl: String(model.LauncherUrlWithoutIcon || model.LauncherUrl || "")
                    isWindow: !!model.IsWindow
                    isLauncher: !!model.IsLauncher
                    hasLauncher: !!model.HasLauncher
                    isActive: !!model.IsActive
                    isMinimized: !!model.IsMinimized
                    isGroupParent: !!model.IsGroupParent
                    childCount: Number(model.ChildCount) || 0
                    isDemandingAttention: !!model.IsDemandingAttention
                    isStartup: !!model.IsStartup
                    isClosable: model.IsClosable !== false
                    isMaximizable: model.IsMaximizable !== false
                    isMinimizable: model.IsMinimizable !== false
                    isKeepAbove: !!model.IsKeepAbove
                    winIdList: model.WinIdList || []

                    iconSize: dockWin.rootItem ? dockWin.rootItem.iconSize : 52
                    slotWidth: dockWin.slotWidth
                    capsuleHeight: dockWin.capsuleHeight
                    bottomBleed: dockWin.bottomGap
                    reduceMotion: dockWin.reduceMotion
                    popoverOpenHere: !!(dockWin.rootItem && dockWin.rootItem.popoverOpenRow === index)
                    previewOpenHere: !!(dockWin.rootItem && dockWin.rootItem.previewOpenRow === index)

                    onHoverStateChanged: (d, inside) => { if (dockWin.rootItem) dockWin.rootItem.refreshTooltip(d, inside); }
                    onLeftClicked: d => { if (dockWin.rootItem) dockWin.rootItem.handleLeftClick(d); }
                    onMiddleClicked: d => { if (dockWin.rootItem) dockWin.rootItem.handleMiddleClick(d); }
                    onRightClicked: d => { if (dockWin.rootItem) dockWin.rootItem.handleRightClick(d); }
                    onWheelScrolled: (d, deltaY) => { if (dockWin.rootItem) dockWin.rootItem.handleWheel(d, deltaY); }
                    onReorderStep: (row, delta) => { if (dockWin.rootItem) dockWin.rootItem.handleReorder(row, delta); }
                }
            }
        }

        Loader {
            id: materialLoader
            source: Qt.resolvedUrl("DockMaterialLoader.qml")
            onLoaded: {
                item.targetWindow = dockWin;
                item.surfaceRect = Qt.binding(function() { return shellItem.visibleGlassRect; });
                item.radius = Qt.binding(function() { return dockCapsule.radius; });
                item.glassEnabled = Qt.binding(function() {
                    return !!(dockWin.rootItem && dockWin.rootItem.glassEnabled)
                        && dockWin.visible
                        && dockWin.presence > 0.12
                        && shellItem.visibleGlassRect.width >= 8
                        && shellItem.visibleGlassRect.height >= 8;
                });
            }
        }

        // Hover region wraps both the capsule icons and bottom/side padding so parent HoverHandler
        // stays hovered even when a child DockItem MouseArea accepts hover events.
        Item {
            id: hitZone
            objectName: "dockHitZone"
            x: Math.round((shellItem.width - dockWin.targetCapsuleWidth) / 2) - 8
            y: dockWin.topHeadroom - 4
            width: dockWin.targetCapsuleWidth + 16
            height: dockWin.capsuleHeight + dockWin.bottomGap + 4
            clip: true

            // Keep the entire floating bottomGap down to the screen edge interactive on Wayland
            // while dockCapsule visibly floats above the edge.
            Rectangle {
                objectName: "dockHitCatcher"
                anchors.fill: parent
                color: "#01000000"
            }

            HoverHandler {
                id: dockHitHover
                enabled: dockWin.shouldShow
                onHoveredChanged: {
                    if (!hovered && dockWin.rootItem) dockWin.rootItem.clearHover();
                }
            }

            Timer {
                id: hoverSanityTimer
                interval: 120
                repeat: true
                running: !!(dockWin.visible && dockWin.rootItem && (dockWin.rootItem.hoveredItem !== null || dockHitHover.hovered))
                onTriggered: {
                    if (!dockWin.rootItem) return;
                    const hi = dockWin.rootItem.hoveredItem;
                    if (!dockHitHover.hovered || !pointerTracker.inside || (hi && !hi.areaContainsMouse)) {
                        dockWin.rootItem.clearHover();
                    }
                }
            }

            Item {
                id: capsuleHolder
                width: dockWin.targetCapsuleWidth
                height: dockWin.capsuleHeight
                x: 8
                y: 4

                // Bloom smoothly from a 10px center dot into the full floating capsule (and contract cleanly back into a dot on close).
                readonly property real dotSize: 10
                readonly property real expandT: dockWin.reduceMotion
                    ? (dockWin.shouldShow ? 1 : 0)
                    : Math.max(0, Math.min(1, (dockWin.presence - 0.04) / 0.96))
                readonly property real heightT: dockWin.reduceMotion
                    ? expandT
                    : Math.min(1, Math.pow(expandT, 0.80))

            Rectangle {
                id: dockCapsule
                objectName: "dockCapsule"
                anchors.centerIn: parent
                width: Math.round(capsuleHolder.dotSize + (dockWin.targetCapsuleWidth - capsuleHolder.dotSize) * capsuleHolder.expandT)
                height: Math.round(capsuleHolder.dotSize + (dockWin.capsuleHeight - capsuleHolder.dotSize) * capsuleHolder.heightT)
                radius: Math.min(28, height / 2)
                color: shellItem.blurActive ? Style.dockGlass : Style.surfaceSolid
                border.width: (dockWin.rootItem && dockWin.rootItem.outlineEnabled) ? 0.75 : 0
                border.color: dockWin.dockHovered ? Style.edgeHover : Style.edge
                opacity: dockWin.reduceMotion ? 1 : Math.max(0, Math.min(1, dockWin.presence / 0.16))
                // Never toggle clip on dockCapsule: Qt 6 caches clipped hover bounds for child MouseAreas
                // and cuts off DockItem's -bottomGap bottomBleed hitbox at the visible capsule edge.
                clip: false
                antialiasing: true
                onWidthChanged: if (dockWin.rootItem && typeof dockWin.rootItem.syncTooltipAnchor === "function") dockWin.rootItem.syncTooltipAnchor()

                Behavior on border.color {
                    enabled: !dockWin.reduceMotion
                    ColorAnimation { duration: 140 }
                }

                // Crisp top inner rim sheen (matches GlassSurface.qml)
                Rectangle {
                    objectName: "dockCapsuleRimSheen"
                    visible: !!(dockWin.rootItem && dockWin.rootItem.outlineEnabled) && dockCapsule.width > dockCapsule.radius * 2 + 4
                    x: parent.radius
                    y: 0.75
                    width: Math.max(0, parent.width - parent.radius * 2)
                    height: 0.5
                    color: Style.rimSheen
                }

                Row {
                    id: iconStrip
                    anchors.centerIn: parent
                    height: dockWin.capsuleHeight
                    spacing: 6
                    opacity: dockWin.reduceMotion ? 1 : Math.max(0, Math.min(1, (dockWin.presence - 0.40) / 0.42))
                    scale: dockWin.reduceMotion ? 1 : Math.max(0.28, Math.min(1, (dockCapsule.width - 16) / Math.max(1, iconStrip.width)))
                    transformOrigin: Item.Center

                    Repeater {
                        id: dockRepeater
                        model: dockModel
                        onCountChanged: {
                            Qt.callLater(dockWin.updateDividerIndex);
                            Qt.callLater(dockWin.updateAttentionState);
                        }
                    }
                }
            }
            }
        }
    }
}
