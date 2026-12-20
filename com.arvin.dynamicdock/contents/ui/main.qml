// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Window
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.plasma.private.volume as PA
import org.kde.taskmanager as TaskManager

/**
 * Dynamic Dock orchestrator backed by Plasma's TaskManager.
 * Hosted in an invisible click-through bottom Panel while rendering the actual glass capsule
 * in DockWindow so open/close glide animations remain silky independently of KDE AnimationDurationFactor.
 */
PlasmoidItem {
    id: dockRoot
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation

    readonly property int iconSize: {
        const v = Number(Plasmoid.configuration.iconSize);
        return (isFinite(v) && v >= 32 && v <= 68) ? Math.round(v) : 52;
    }
    readonly property bool dodgeWindows: Plasmoid.configuration.dodgeWindows !== false
    readonly property bool autoHide: Plasmoid.configuration.autoHide !== false
    readonly property bool glassEnabled: Plasmoid.configuration.glassEnabled !== false
    readonly property bool outlineEnabled: Plasmoid.configuration.outlineEnabled === true
    readonly property bool reduceMotion: Plasmoid.configuration.animationsEnabled === false
    readonly property bool showLabels: Plasmoid.configuration.showLabels !== false
    readonly property bool showPreviews: Plasmoid.configuration.showPreviews !== false
    readonly property bool filterByScreen: Plasmoid.configuration.filterByScreen === true

    PA.SinkInputModel { id: dockStreams }
    property int audioRevision: 0
    Connections {
        target: dockStreams
        function onDataChanged() { dockRoot.audioRevision++; }
        function onCountChanged() { dockRoot.audioRevision++; }
        function onModelReset() { dockRoot.audioRevision++; }
    }
    function _appTokens(itemData) {
        const tokens = [];
        const add = function(raw) {
            const s = String(raw || "").trim().toLowerCase();
            if (s.length >= 2 && tokens.indexOf(s) === -1) tokens.push(s);
        };
        if (!itemData) return tokens;
        add(itemData.title);
        add(itemData.appName);
        const lu = String(itemData.launcherUrl || "").trim().toLowerCase();
        if (lu) {
            const base = lu.replace(/^applications:/, "").replace(/\.desktop$/, "").replace(/^.*[\/\\]/, "");
            add(base);
            const parts = base.split(/[._-]+/);
            for (let i = 0; i < parts.length; i++) {
                const p = parts[i];
                if (p.length >= 3 && p !== "app" && p !== "org" && p !== "com" && p !== "net" && p !== "kde" && p !== "desktop" && p !== "default" && p !== "chrome" && p !== "web") {
                    add(p);
                }
            }
        }
        return tokens;
    }
    function _matchingStreams(itemData) {
        const dep = dockRoot.audioRevision;
        const tokens = _appTokens(itemData);
        if (!tokens.length) return [];
        const hits = [];
        for (let i = 0; i < dockStreams.count; ++i) {
            const idx = dockStreams.index(i, 0);
            const po = dockStreams.data(idx, dockStreams.role("PulseObject"));
            if (!po) continue;
            const props = po.properties || {};
            const hay = [
                po.name,
                po.description,
                po.client && po.client.name,
                props["application.name"],
                props["application.process.binary"],
                props["media.name"],
                props["window.title"],
                props["application.icon_name"]
            ].map(v => String(v || "").toLowerCase()).filter(v => v.length > 0).join(" | ");
            if (!hay) continue;
            let matched = false;
            for (let t = 0; t < tokens.length; t++) {
                if (hay.indexOf(tokens[t]) !== -1) {
                    matched = true;
                    break;
                }
            }
            if (matched) hits.push(po);
        }
        return hits;
    }
    function appAudioInfo(itemData) {
        const hits = _matchingStreams(itemData);
        if (!hits.length) return { hasAudio: false, muted: false, count: 0 };
        const allMuted = hits.every(po => !!po.muted);
        return { hasAudio: true, muted: allMuted, count: hits.length };
    }
    function toggleAppMute(itemData) {
        const hits = _matchingStreams(itemData);
        if (!hits.length) return false;
        const targetMuted = !hits.every(po => !!po.muted);
        for (let i = 0; i < hits.length; i++) {
            hits[i].muted = targetMuted;
        }
        dockRoot.audioRevision++;
        return true;
    }

    readonly property int slotWidth: iconSize + 14
    readonly property int capsuleHeight: iconSize + 20
    readonly property int horizontalPad: 18
    readonly property rect currentScreenRect: {
        if (Plasmoid.containment && Plasmoid.containment.screenGeometry && Plasmoid.containment.screenGeometry.width > 0) {
            return Plasmoid.containment.screenGeometry;
        }
        return Qt.rect(0, 0, 1920, 1080);
    }
    readonly property bool editModeActive: !!(Plasmoid.containment && Plasmoid.containment.corona && Plasmoid.containment.corona.editMode)

    property bool syncingLaunchers: false
    property var hoveredItem: null
    onHoveredItemChanged: {
        if (!hoveredItem) {
            previewDwellTimer.stop();
            tooltip.activeTip = false;
            preview.scheduleClose();
        }
    }
    onEditModeActiveChanged: {
        if (!editModeActive && edgeSummoned && wantsHide && !pointerKeepingDock) {
            retractTimer.restart();
        }
    }
    property int firstUnpinnedRow: -1
    property bool overlappingWindow: false
    property bool edgeSummoned: false
    property bool anyDemandingAttention: false
    readonly property int popoverOpenRow: popover.visible ? popover.targetRow : -1
    readonly property int previewOpenRow: (preview.visible && preview.open) ? preview.targetRow : -1
    readonly property bool dockHovered: dockWindow.dockHovered
    readonly property bool pointerKeepingDock: dockWindow.dockHovered || popover.visible || preview.visible || preview.hovered
    readonly property bool wantsHide: autoHide || (dodgeWindows && overlappingWindow)
    readonly property bool shouldShowDock: !wantsHide || edgeSummoned || pointerKeepingDock || editModeActive || anyDemandingAttention

    onPointerKeepingDockChanged: {
        if (pointerKeepingDock) {
            retractTimer.stop();
        } else if (edgeSummoned && wantsHide) {
            retractTimer.restart();
        }
    }

    onEdgeSummonedChanged: {
        if (!edgeSummoned) retractTimer.stop();
    }

    onWantsHideChanged: {
        if (!wantsHide) {
            edgeSummoned = false;
            retractTimer.stop();
        } else if (edgeSummoned && !pointerKeepingDock) {
            retractTimer.restart();
        }
    }

    function openConfigure() {
        popover.closePopover();
        const action = Plasmoid.internalAction("configure");
        if (action) action.trigger();
    }

    function clearHover() {
        hoveredItem = null;
        previewDwellTimer.stop();
        tooltip.activeTip = false;
        preview.scheduleClose();
    }

    function tooltipKey(dockItem) {
        if (!dockItem) return "";
        return String(dockItem.launcherUrl || dockItem.itemTitle || "") + "#" + String(dockItem.itemIndex);
    }

    function syncTooltipAnchor() {
        if (!hoveredItem || popover.visible || !dockWindow.shouldShow) return;
        const pt = dockWindow.itemAnchor(hoveredItem);
        if (tooltip.activeTip) {
            tooltip.anchorX = pt.x;
            tooltip.anchorY = pt.y;
        }
        if (preview.visible && preview.targetRow === hoveredItem.itemIndex) {
            preview.updatePosition(pt.x, pt.y, currentScreenRect);
        }
    }

    function liveSnapshotForPreview(targetRow, launcherUrl, matchUuid) {
        return dockWindow.previewSnapshotFor(targetRow, launcherUrl, matchUuid);
    }

    Timer {
        id: previewDwellTimer
        interval: 300
        repeat: false
        onTriggered: {
            const hi = dockRoot.hoveredItem;
            if (!hi || !hi.isWindow || !dockRoot.showPreviews || popover.visible || !dockWindow.shouldShow) return;
            const pt = dockWindow.itemAnchor(hi);
            tooltip.activeTip = false;
            preview.showFor(hi.itemIndex, hi.snapshotData(), pt.x, pt.y, dockRoot.currentScreenRect);
        }
    }

    // Priority dwell for switching away from an already-open preview (prevents diagonal aim toward 2+ window cards from snapping to adjacent icons).
    Timer {
        id: previewSwitchTimer
        interval: (preview.itemData && preview.itemData.winIds && preview.itemData.winIds.length > 1) ? 240 : 165
        repeat: false
        onTriggered: {
            const hi = dockRoot.hoveredItem;
            if (!hi || !hi.isWindow || !dockRoot.showPreviews || popover.visible || !dockWindow.shouldShow || preview.hovered) return;
            const pt = dockWindow.itemAnchor(hi);
            tooltip.activeTip = false;
            preview.showFor(hi.itemIndex, hi.snapshotData(), pt.x, pt.y, dockRoot.currentScreenRect);
        }
    }

    function refreshTooltip(dockItem, inside) {
        if (inside) {
            hoveredItem = dockItem;
        } else if (hoveredItem === dockItem) {
            hoveredItem = null;
        }
        if (hoveredItem && !popover.visible && dockWindow.shouldShow) {
            const pt = dockWindow.itemAnchor(hoveredItem);
            if (showPreviews && hoveredItem.isWindow) {
                if (preview.visible && preview.open) {
                    previewDwellTimer.stop();
                    tooltip.activeTip = false;
                    if (hoveredItem.itemIndex === preview.targetRow) {
                        previewSwitchTimer.stop();
                        preview.cancelClose();
                    } else if (!preview.hovered) {
                        previewSwitchTimer.restart();
                    }
                } else {
                    previewSwitchTimer.stop();
                    preview.cancelClose();
                    if (showLabels) {
                        const count = hoveredItem.isGroupParent ? hoveredItem.childCount : 1;
                        tooltip.present(tooltipKey(hoveredItem), hoveredItem.itemTitle, count, pt.x, pt.y, currentScreenRect);
                    }
                    previewDwellTimer.restart();
                }
            } else {
                previewDwellTimer.stop();
                previewSwitchTimer.stop();
                preview.closeNow();
                if (showLabels) {
                    const count = hoveredItem.isGroupParent ? hoveredItem.childCount : (hoveredItem.isWindow ? 1 : 0);
                    tooltip.present(tooltipKey(hoveredItem), hoveredItem.itemTitle, count, pt.x, pt.y, currentScreenRect);
                } else {
                    tooltip.activeTip = false;
                }
            }
        } else {
            previewDwellTimer.stop();
            previewSwitchTimer.stop();
            tooltip.activeTip = false;
            if (!hoveredItem) preview.scheduleClose();
        }
    }

    Connections {
        target: dockRoot.hoveredItem
        ignoreUnknownSignals: true
        function onXChanged() { dockRoot.syncTooltipAnchor(); }
        function onItemIndexChanged() { dockRoot.refreshTooltip(dockRoot.hoveredItem, true); }
        function onItemTitleChanged() { dockRoot.refreshTooltip(dockRoot.hoveredItem, true); }
        function onChildCountChanged() { dockRoot.refreshTooltip(dockRoot.hoveredItem, true); }
    }

    Connections {
        target: dockRoot.hoveredItem ? dockRoot.hoveredItem.parent : null
        ignoreUnknownSignals: true
        function onXChanged() { dockRoot.syncTooltipAnchor(); }
    }

    Plasma5Support.DataSource {
        id: launchIntentSource
        engine: "executable"
        connectedSources: []
        onNewData: (sourceName, data) => disconnectSource(sourceName)
    }

    function notifyLaunchIntent() {
        launchIntentSource.connectSource("dbus-send --session --type=method_call --dest=org.kde.kglobalaccel /component/kwin org.kde.kglobalaccel.Component.invokeShortcut string:EfonIslandLaunchIntent");
    }

    function handleLeftClick(dockItem) {
        if (!dockItem || dockItem.itemIndex < 0) return;
        previewDwellTimer.stop();
        tooltip.activeTip = false;
        preview.closeNow();
        const idx = tasksModel.makeModelIndex(dockItem.itemIndex, -1);
        if (dockItem.isGroupParent && dockItem.childCount > 1) {
            const pt = dockWindow.itemAnchor(dockItem);
            popover.showFor("group", dockItem.itemIndex, dockItem.snapshotData(), pt.x, pt.y, currentScreenRect);
            return;
        }
        if (popover.visible) popover.closePopover();
        if (dockItem.isWindow && dockItem.isActive && !dockItem.isMinimized) {
            tasksModel.requestToggleMinimized(idx);
        } else {
            notifyLaunchIntent();
            tasksModel.requestActivate(idx);
        }
    }

    function handleMiddleClick(dockItem) {
        if (!dockItem || dockItem.itemIndex < 0) return;
        previewDwellTimer.stop();
        tooltip.activeTip = false;
        preview.closeNow();
        if (popover.visible) popover.closePopover();
        notifyLaunchIntent();
        tasksModel.requestNewInstance(tasksModel.makeModelIndex(dockItem.itemIndex, -1));
    }

    function handleRightClick(dockItem) {
        if (!dockItem || dockItem.itemIndex < 0) return;
        previewDwellTimer.stop();
        tooltip.activeTip = false;
        preview.closeNow();
        const pt = dockWindow.itemAnchor(dockItem);
        popover.showFor("menu", dockItem.itemIndex, dockItem.snapshotData(), pt.x, pt.y, currentScreenRect);
    }

    function handleWheel(dockItem, deltaY) {
        if (!dockItem || dockItem.itemIndex < 0 || !dockItem.isWindow) return;
        tasksModel.requestActivate(tasksModel.makeModelIndex(dockItem.itemIndex, -1));
    }

    function handleReorder(rowIndex, delta) {
        const nextIndex = rowIndex + delta;
        if (rowIndex < 0 || nextIndex < 0 || nextIndex >= tasksModel.count) return;
        tooltip.activeTip = false;
        if (tasksModel.move(rowIndex, nextIndex)) {
            tasksModel.syncLaunchers();
        }
    }

    PanelTransparentGuard {
        rootItem: dockRoot
    }

    PanelInputGuard {
        targetWindow: dockRoot.Window.window
        active: !dockRoot.editModeActive
    }

    TaskManager.ActivityInfo {
        id: activityInfo
        onCurrentActivityChanged: overlapDebounce.restart()
    }

    TaskManager.VirtualDesktopInfo {
        id: virtualDesktopInfo
        onCurrentDesktopChanged: overlapDebounce.restart()
    }

    TaskManager.TasksModel {
        id: tasksModel
        objectName: "dockTasksModel"
        filterByVirtualDesktop: true
        filterByCurrentVirtualDesktop: true
        filterByActivity: true
        filterByScreen: dockRoot.filterByScreen
        virtualDesktop: virtualDesktopInfo.currentDesktop
        activity: activityInfo.currentActivity
        screenGeometry: dockRoot.currentScreenRect
        separateLaunchers: false
        launchInPlace: true
        hideActivatedLaunchers: true
        groupMode: TaskManager.TasksModel.GroupApplications
        groupInline: false
        sortMode: TaskManager.TasksModel.SortManual
        taskReorderingEnabled: true

        Component.onCompleted: {
            dockRoot.syncingLaunchers = true;
            launcherList = Plasmoid.configuration.launchers || [];
            dockRoot.syncingLaunchers = false;
        }

        onLauncherListChanged: {
            Qt.callLater(dockWindow.updateDividerIndex);
            if (dockRoot.syncingLaunchers) return;
            const current = JSON.stringify(Plasmoid.configuration.launchers || []);
            const next = JSON.stringify(launcherList || []);
            if (current !== next) {
                Plasmoid.configuration.launchers = launcherList;
            }
        }
        onCountChanged: {
            Qt.callLater(dockWindow.updateDividerIndex);
            Qt.callLater(dockWindow.updateAttentionState);
        }
        onRowsMoved: {
            Qt.callLater(dockWindow.updateDividerIndex);
            Qt.callLater(dockWindow.updateAttentionState);
        }
    }

    TaskManager.TasksModel {
        id: dodgeModel
        objectName: "dockDodgeModel"
        filterByCurrentVirtualDesktop: true
        filterByActivity: true
        filterByScreen: dockRoot.filterByScreen
        filterByRegion: TaskManager.RegionFilterMode.Intersect
        filterHidden: true
        filterMinimized: true
        virtualDesktop: virtualDesktopInfo.currentDesktop
        screenGeometry: dockRoot.currentScreenRect
        activity: activityInfo.currentActivity
        groupMode: TaskManager.TasksModel.GroupDisabled
        regionGeometry: {
            const w = Math.max(240, Math.round(dockWindow.currentCapsuleWidth > 0 ? dockWindow.currentCapsuleWidth : dockRoot.slotWidth * 6));
            const h = dockRoot.capsuleHeight + dockWindow.bottomGap;
            return Qt.rect(
                Math.round(dockRoot.currentScreenRect.x + (dockRoot.currentScreenRect.width - w) / 2),
                Math.round(dockRoot.currentScreenRect.y + dockRoot.currentScreenRect.height - h),
                w,
                h
            );
        }
        onCountChanged: overlapDebounce.restart()
        Component.onCompleted: overlapDebounce.restart()
    }

    Timer {
        id: overlapDebounce
        interval: 40
        repeat: false
        onTriggered: dockRoot.overlappingWindow = dodgeModel.count > 0
    }

    Timer {
        id: retractTimer
        interval: 420
        repeat: false
        onTriggered: {
            if (!dockRoot.pointerKeepingDock && dockRoot.wantsHide) {
                dockRoot.edgeSummoned = false;
            }
        }
    }

    Connections {
        target: Plasmoid.configuration
        function onLaunchersChanged() {
            const cfgList = Plasmoid.configuration.launchers || [];
            if (JSON.stringify(tasksModel.launcherList || []) === JSON.stringify(cfgList)) return;
            dockRoot.syncingLaunchers = true;
            tasksModel.launcherList = cfgList;
            dockRoot.syncingLaunchers = false;
        }
    }

    DockWindow {
        id: dockWindow
        objectName: "dockWindowDialog"
        rootItem: dockRoot
        tasksModel: tasksModel
        screenRect: dockRoot.currentScreenRect
        shouldShow: dockRoot.shouldShowDock
        reduceMotion: dockRoot.reduceMotion
        onShouldShowChanged: {
            if (!shouldShow) dockRoot.clearHover();
        }
    }

    DockEdgeSensor {
        id: edgeSensor
        objectName: "dockEdgeSensor"
        screenRect: dockRoot.currentScreenRect
        sensorWidth: Math.max(160, dockWindow.targetCapsuleWidth - 16)
        enabledSensor: dockRoot.wantsHide && !dockWindow.visible && !dockRoot.editModeActive
        onSummonRequested: {
            dockRoot.edgeSummoned = true;
            if (!dockRoot.pointerKeepingDock) {
                retractTimer.restart();
            } else {
                retractTimer.stop();
            }
        }
    }

    DockTooltip {
        id: tooltip
        objectName: "dockTooltipDialog"
        reduceMotion: dockRoot.reduceMotion
        outlineEnabled: dockRoot.outlineEnabled
    }

    DockPreview {
        id: preview
        objectName: "dockPreviewDialog"
        rootItem: dockRoot
        tasksModel: tasksModel
        reduceMotion: dockRoot.reduceMotion
    }

    DockPopover {
        id: popover
        rootItem: dockRoot
        tasksModel: tasksModel
        reduceMotion: dockRoot.reduceMotion
        onVisibleChanged: {
            if (!visible && dockRoot.hoveredItem && dockRoot.showLabels && dockWindow.shouldShow) {
                dockRoot.refreshTooltip(dockRoot.hoveredItem, true);
            }
        }
    }

    // Minimal host placeholder inside invisible Panel 3 (the live UI lives in DockWindow)
    fullRepresentation: Item {
        implicitWidth: 1
        implicitHeight: 1
    }
}
