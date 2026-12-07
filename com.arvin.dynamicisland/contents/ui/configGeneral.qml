import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.FormLayout {
    id: page
    property alias cfg_glassEnabled: glass.checked
    property alias cfg_animationsEnabled: animations.checked
    property string cfg_userName: ""
    QQC2.CheckBox {
        id: animations
        Kirigami.FormData.label: "Motion:"
        text: "Smooth island animations"
        checked: true
    }
    QQC2.CheckBox {
        id: glass
        Kirigami.FormData.label: "Surface:"
        text: "Blurred glass surface"
        checked: true
    }
    QQC2.Label {
        Layout.fillWidth: true
        text: "Animates pill expansion, collapse, and tab transitions."
        wrapMode: Text.WordWrap
        opacity: 0.7
    }
}
