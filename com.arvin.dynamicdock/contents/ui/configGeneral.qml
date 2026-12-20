// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.FormLayout {
    id: cfgPage
    property alias cfg_iconSize: iconSizeSpin.value
    property alias cfg_dodgeWindows: dodgeCheck.checked
    property alias cfg_autoHide: autoHideCheck.checked
    property alias cfg_glassEnabled: glassCheck.checked
    property alias cfg_outlineEnabled: outlineCheck.checked
    property alias cfg_animationsEnabled: animCheck.checked
    property alias cfg_showLabels: labelsCheck.checked
    property alias cfg_showPreviews: previewsCheck.checked
    property alias cfg_filterByScreen: screenCheck.checked

    QQC2.SpinBox {
        id: iconSizeSpin
        Kirigami.FormData.label: "Simge boyutu (px):"
        from: 32
        to: 68
        stepSize: 2
    }

    QQC2.CheckBox {
        id: dodgeCheck
        Kirigami.FormData.label: "Davranış:"
        text: "Pencere değdiğinde yumuşakça gizle (alt kenardan aç)"
    }

    QQC2.CheckBox {
        id: autoHideCheck
        text: "Masaüstünde iken de otomatik gizle (alt kenardan aç)"
    }

    QQC2.CheckBox {
        id: glassCheck
        Kirigami.FormData.label: "Yüzey:"
        text: "Ada stili siyah cam + KWin arka bulanıklığı"
    }

    QQC2.CheckBox {
        id: outlineCheck
        text: "İnce dış çizgi ve üst ışık parıltısı"
    }

    QQC2.CheckBox {
        id: animCheck
        Kirigami.FormData.label: "Hareket:"
        text: "Yaylı hover ve akıcı pencere açılışı"
    }

    QQC2.CheckBox {
        id: labelsCheck
        text: "İmleç üstündeyken SF Pro kapsül etiket göster"
    }

    QQC2.CheckBox {
        id: previewsCheck
        text: "Açık uygulamanın üzerinde bekleyince canlı pencere önizlemesi göster"
    }

    QQC2.CheckBox {
        id: screenCheck
        Kirigami.FormData.label: "Pencereler:"
        text: "Yalnızca bu ekrandaki uygulamaları göster"
    }
}
