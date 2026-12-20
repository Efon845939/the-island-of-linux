// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Window
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

/**
 * Clears Plasma's native panel SVG frame & shadow on the dock containment so only
 * Dynamic Dock's obsidian island capsule renders, while preserving native PanelView
 * auto-centering, Fit-Content sizing and Dodge Windows behavior.
 */
Item {
    id: guard
    required property var rootItem
    property var panelElement: null
    property var panelView: null
    property var containmentItem: null
    property bool hadOriginalHints: false
    property int originalHints: PlasmaCore.Types.DefaultBackground

    function resolveHosts() {
        let candidate = rootItem ? rootItem.parent : null;
        let foundElement = null;
        let foundView = null;
        while (candidate) {
            if (!foundElement && candidate.hasOwnProperty("floating")) {
                foundElement = candidate;
            }
            if (!foundView && candidate.hasOwnProperty("visibilityMode") && candidate.hasOwnProperty("thickness")) {
                foundView = candidate;
            }
            candidate = candidate.parent;
        }
        panelElement = foundElement;
        panelView = foundView || (rootItem && rootItem.Window ? rootItem.Window.window : null);
        if (typeof Plasmoid !== "undefined" && Plasmoid && Plasmoid.containment) {
            containmentItem = Plasmoid.containment;
            const targetCfg = containmentItem.Plasmoid || containmentItem;
            if (!hadOriginalHints && targetCfg && targetCfg.backgroundHints !== undefined) {
                originalHints = targetCfg.backgroundHints;
                hadOriginalHints = true;
            }
            if (targetCfg && targetCfg.backgroundHints !== undefined) {
                targetCfg.backgroundHints = PlasmaCore.Types.NoBackground;
            }
        }
        applyTransparency();
    }

    function applyTransparency() {
        if (!panelElement || !panelElement.children) return;
        for (let i = 0; i < panelElement.children.length; i++) {
            const child = panelElement.children[i];
            if (child && child.imagePath && child.imagePath.toString().indexOf("panel-background") >= 0) {
                child.opacity = 0;
            }
        }
    }

    function restore() {
        if (panelElement && panelElement.children) {
            for (let i = 0; i < panelElement.children.length; i++) {
                const child = panelElement.children[i];
                if (child && child.imagePath && child.imagePath.toString().indexOf("panel-background") >= 0) {
                    child.opacity = 1;
                }
            }
        }
        const targetCfg = containmentItem ? (containmentItem.Plasmoid || containmentItem) : null;
        if (hadOriginalHints && targetCfg && targetCfg.backgroundHints !== undefined) {
            targetCfg.backgroundHints = originalHints;
        }
    }

    Connections {
        target: guard.rootItem
        function onParentChanged() { guard.resolveHosts(); }
    }

    Connections {
        target: guard.panelElement
        function onChildrenChanged() { guard.applyTransparency(); }
    }

    Binding {
        target: guard.panelElement
        property: "topShadowMargin"
        value: guard.panelView ? -guard.panelView.height - 8 : -80
        when: guard.panelElement !== null
    }

    Binding {
        target: guard.panelElement
        property: "bottomShadowMargin"
        value: guard.panelView ? -guard.panelView.height - 8 : -80
        when: guard.panelElement !== null
    }

    Component.onCompleted: Qt.callLater(resolveHosts)
    Component.onDestruction: restore()
}
