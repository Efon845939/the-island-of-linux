import QtQuick
QtObject {
    property var targetWindow
    property rect surfaceRect
    property real radius
    property real topRadius: -1
    property rect secondaryRect: Qt.rect(0, 0, 0, 0)
    property real secondaryRadius: 24
    property bool glassEnabled
    property bool blurAvailable: true
}
