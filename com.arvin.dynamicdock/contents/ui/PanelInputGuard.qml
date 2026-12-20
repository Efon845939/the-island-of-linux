// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick

/**
 * Sets Qt.WindowTransparentForInput on the invisible bottom Panel 3 host window so
 * desktop clicks and maximized windows work unobstructed beneath the floating DockWindow.
 */
QtObject {
    id: guard
    property var targetWindow: null
    property bool active: false
    property var guardedWindow: null
    property bool originallyTransparent: false

    function restore() {
        if (guardedWindow) {
            const flags = guardedWindow.flags;
            guardedWindow.flags = originallyTransparent
                ? (flags | Qt.WindowTransparentForInput)
                : (flags & ~Qt.WindowTransparentForInput);
        }
        guardedWindow = null;
    }

    function sync() {
        if (guardedWindow && (guardedWindow !== targetWindow || !active)) {
            restore();
        }
        if (!active || !targetWindow) return;
        if (!guardedWindow) {
            guardedWindow = targetWindow;
            originallyTransparent = (targetWindow.flags & Qt.WindowTransparentForInput) !== 0;
        }
        if (!(targetWindow.flags & Qt.WindowTransparentForInput)) {
            targetWindow.flags |= Qt.WindowTransparentForInput;
        }
    }

    onTargetWindowChanged: sync()
    onActiveChanged: sync()
    Component.onCompleted: sync()
    Component.onDestruction: restore()
}
