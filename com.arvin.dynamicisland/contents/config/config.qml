import QtQuick
import org.kde.plasma.configuration
ConfigModel {
    ConfigCategory { name: "Layout"; icon: "preferences-desktop-display"; source: "configLayout.qml" }
    ConfigCategory { name: "Content"; icon: "view-grid"; source: "configContent.qml" }
    ConfigCategory { name: "Activity"; icon: "notifications"; source: "configActivity.qml" }
    ConfigCategory { name: "Assistant"; icon: "folder-open"; source: "configAssistant.qml" }
    ConfigCategory { name: "Behavior"; icon: "preferences-desktop-effects"; source: "configBehavior.qml" }
}
