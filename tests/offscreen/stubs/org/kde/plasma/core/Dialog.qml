import QtQuick
import QtQuick.Window

Window {
    id: dlg
    enum BackgroundHints {
        NoBackground = 0,
        StandardBackground = 1,
        DefaultBackground = 2
    }
    enum WindowType {
        Normal = 0,
        Dock = 1,
        DialogWindow = 2,
        PopupMenu = 3,
        Tooltip = 4,
        Notification = 5,
        OnScreenDisplay = 6,
        CriticalNotification = 7
    }
    property Item mainItem: null
    property int backgroundHints: 0
    property int location: 0
    property int type: 0
    property bool outputOnly: false
    property bool hideOnWindowDeactivate: false
    color: "transparent"
    width: mainItem ? Math.max(1, mainItem.implicitWidth || mainItem.width) : 100
    height: mainItem ? Math.max(1, mainItem.implicitHeight || mainItem.height) : 100
    onMainItemChanged: {
        if (mainItem) mainItem.parent = dlg.contentItem;
    }
}
