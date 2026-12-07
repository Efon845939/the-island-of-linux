import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import QtWebEngine
import "../com.arvin.dynamicisland/contents/ui/LinkText.js" as LinkText

Rectangle {
    id: platform
    required property url initialUrl
    required property string serviceName
    property string platformId: ""
    property string storagePath: typeof platformStorage !== "undefined" ? platformStorage : ""
    property string cachePath: typeof platformCache !== "undefined" ? platformCache : ""
    property string errorText: ""
    property string captureNote: ""
    property int _accountEpoch: 0
    property bool ownsFullscreen: false
    signal closed()
    color: "#060608"

    readonly property string activePlatformId: {
        void _accountEpoch
        if (platformId !== "") return platformId
        if (typeof library !== "undefined" && library)
            return library.platformIdForUrl((site.url && site.url.toString() !== "") ? site.url.toString() : initialUrl.toString())
        return ""
    }
    readonly property bool accountConnected: {
        void _accountEpoch
        return activePlatformId !== "" && typeof library !== "undefined" && library ? library.isPlatformConnected(activePlatformId) : false
    }

    Connections {
        target: typeof library !== "undefined" ? library : null
        function onChanged() { platform._accountEpoch += 1 }
    }

    Timer { id: noteTimer; interval: 3500; onTriggered: platform.captureNote = "" }

    function showNote(text) {
        captureNote = text
        noteTimer.restart()
    }

    function captureCurrentPage() {
        if (typeof library === "undefined" || !library || activePlatformId === "") return
        const fallbackUrl = site.url.toString()
        const fallbackTitle = site.title || serviceName
        const pid = activePlatformId
        site.runJavaScript(
            "(function(){var m=document.querySelector('meta[property=\"og:image\"]');"
            + "var im=document.querySelector('img[src^=\"https://\"]');"
            + "return {url:location.href,title:document.title,cover:(m&&m.content)||(im&&im.currentSrc)||''};})()",
            function(res) {
                const u = (res && res.url) ? res.url : fallbackUrl
                const t = (res && res.title) ? res.title : fallbackTitle
                const c = (res && res.cover) ? res.cover : ""
                const ok = library.addPlatformEntry(pid, u, t, c)
                showNote(ok ? "Ortak Kütüphaneye eklendi" : "Önce bir film/dizi sayfası aç veya zaten ekli")
            }
        )
    }

    function importVisibleCatalog() {
        if (typeof library === "undefined" || !library || activePlatformId === "") return
        const pid = activePlatformId
        const fallbackUrl = site.url.toString()
        const fallbackTitle = site.title || serviceName
        site.runJavaScript(
            "(function(){var out=[],seen={};"
            + "var re=new RegExp('/(title|watch|video|series|movie|movies|detail|browse/entity|program|icerik|film|dizi)/','i');"
            + "var links=document.querySelectorAll('a[href]');"
            + "for(var i=0;i<links.length && out.length<60;i++){"
            + "var a=links[i],href=a.href||'';"
            + "if(!href||seen[href]||!re.test(href))continue;"
            + "var img=a.querySelector('img')||(a.parentElement&&a.parentElement.querySelector('img'));"
            + "var label=a.getAttribute('aria-label')||a.getAttribute('title')||(img&&img.alt)||(a.innerText||'');"
            + "label=label.replace(/\\s+/g,' ').trim();"
            + "if(!label||label.length<2)continue;"
            + "seen[href]=1;"
            + "out.push({url:href,title:label,cover:(img&&(img.currentSrc||img.src))||''});"
            + "}"
            + "return out;})()",
            function(rows) {
                if (rows && rows.length > 0) {
                    const list = []
                    for (let i = 0; i < rows.length; i++) list.push(rows[i])
                    const count = library.importPlatformEntries(pid, list)
                    showNote(count > 0 ? (count + " içerik Ortak Kütüphaneye aktarıldı") : "Ekrandaki içerikler zaten kütüphanede")
                } else if (/\/(title|watch|video|series|movie|detail|program|icerik)\//i.test(fallbackUrl)) {
                    const ok = library.addPlatformEntry(pid, fallbackUrl, fallbackTitle, "")
                    showNote(ok ? "İçerik Ortak Kütüphaneye eklendi" : "Bu içerik zaten kütüphanede")
                } else {
                    showNote("Aktarılacak içerik kartı bulunamadı — bir başlık açıp '+ Bu İçeriği Ekle'yi kullan")
                }
            }
        )
    }

    component ToolBtn: Button {
        id: tb
        property bool prominent: false
        implicitHeight: 32; Layout.minimumHeight: 32; padding: 10; hoverEnabled: true
        background: Rectangle {
            radius: 16
            color: tb.prominent ? (tb.down ? "#ffffff" : tb.hovered ? "#ededf2" : "#f4f4f6") : (tb.down ? "#2affffff" : tb.hovered ? "#20ffffff" : "#14ffffff")
            border.width: 1
            border.color: tb.prominent ? "#ffffff" : "#1cffffff"
            opacity: tb.enabled ? 1 : 0.4
        }
        contentItem: Label {
            text: tb.text
            color: tb.prominent ? "#0a0a0c" : (tb.enabled ? "#f2f2f6" : "#666")
            font.pixelSize: 12
            font.weight: tb.prominent ? Font.DemiBold : Font.Normal
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    function restoreWindow() {
        if (ownsFullscreen) { Window.window.showNormal(); ownsFullscreen = false; }
    }
    Component.onDestruction: restoreWindow()

    ColumnLayout {
        anchors.fill: parent; spacing: 0
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 62; color: "#0b0b0e"
            Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 1; color: "#16ffffff" }
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 16; spacing: 8
                ToolBtn { text: "‹  Kütüphaneye dön"; onClicked: { platform.restoreWindow(); platform.closed(); } }
                ToolBtn { text: "Geri"; enabled: site.canGoBack; onClicked: site.goBack() }
                ToolBtn { text: site.loading ? "Durdur" : "Yenile"; onClicked: site.loading ? site.stop() : site.reload() }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 1
                    RowLayout {
                        spacing: 8; Layout.fillWidth: true
                        Label { text: platform.serviceName; color: "#f2f2f6"; font.pixelSize: 14; font.weight: Font.DemiBold }
                        Button {
                            visible: platform.activePlatformId !== ""
                            implicitHeight: 24; padding: 6; hoverEnabled: true
                            background: Rectangle {
                                radius: 12
                                color: platform.accountConnected ? "#1e30d158" : "#18ffffff"
                                border.color: platform.accountConnected ? "#4430d158" : "#22ffffff"
                            }
                            contentItem: RowLayout {
                                spacing: 5
                                Rectangle { width: 6; height: 6; radius: 3; color: platform.accountConnected ? "#30d158" : "#9ca3af" }
                                Label { text: platform.accountConnected ? "Hesap bağlı" : "Giriş bekliyor"; color: platform.accountConnected ? "#d8ffe4" : "#a3a3ac"; font.pixelSize: 11 }
                            }
                            onClicked: if (typeof library !== "undefined" && library) library.setPlatformConnected(platform.activePlatformId, !platform.accountConnected)
                        }
                        Label {
                            visible: platform.captureNote !== ""
                            text: platform.captureNote; color: "#a6e8ba"; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true
                        }
                    }
                    Label { text: site.url.toString().replace(/^(https?:\/\/)([^/]+).*$/, "$2"); color: "#8a8a93"; font.pixelSize: 11; Layout.fillWidth: true; elide: Text.ElideMiddle; textFormat: Text.PlainText }
                }
                ToolBtn {
                    objectName: "platformAddCurrentButton"
                    visible: platform.activePlatformId !== ""
                    prominent: true
                    text: "+ Bu İçeriği Ekle"
                    onClicked: platform.captureCurrentPage()
                }
                ToolBtn {
                    objectName: "platformScanPageButton"
                    visible: platform.activePlatformId !== ""
                    text: "Sayfadakileri Aktar"
                    onClicked: platform.importVisibleCatalog()
                }
                ToolBtn { text: "Tarayıcıda aç"; onClicked: if (LinkText.isValidWebUrl(String(site.url || ""))) Qt.openUrlExternally(site.url) }
            }
        }
        ProgressBar { Layout.fillWidth: true; Layout.preferredHeight: 2; from: 0; to: 100; value: site.loadProgress; visible: site.loading }
        Label { visible: platform.errorText !== ""; text: platform.errorText; color: "#dac8ba"; wrapMode: Text.WordWrap; Layout.fillWidth: true; Layout.margins: 14; textFormat: Text.PlainText }
        WebEngineView {
            id: site; objectName: "platformSite"; Layout.fillWidth: true; Layout.fillHeight: true
            url: platform.initialUrl; backgroundColor: "#060608"
            profile: WebEngineProfile {
                storageName: "IslandPlatforms"; offTheRecord: platform.storagePath === ""
                persistentStoragePath: platform.storagePath; cachePath: platform.cachePath
                persistentCookiesPolicy: WebEngineProfile.AllowPersistentCookies
                persistentPermissionsPolicy: WebEngineProfile.AskEveryTime
                onDownloadRequested: function(download) { download.cancel(); platform.errorText = "Dosya indirmek için servisi tarayıcıda açabilirsin."; }
            }
            settings.fullScreenSupportEnabled: true
            settings.playbackRequiresUserGesture: true
            settings.localContentCanAccessFileUrls: false
            onUrlChanged: {
                if (typeof library !== "undefined" && library)
                    library.observePlatformUrl(platform.platformId, site.url.toString())
            }
            onLoadingChanged: function(request) {
                if (request.status === WebEngineView.LoadStartedStatus) platform.errorText = "";
                if (request.status === WebEngineView.LoadSucceededStatus && typeof library !== "undefined" && library)
                    library.observePlatformUrl(platform.platformId, site.url.toString())
                if (request.status === WebEngineView.LoadFailedStatus && request.errorCode !== -3)
                    platform.errorText = "Sayfa yüklenemedi. Yeniden deneyebilir veya tarayıcıda açabilirsin.";
            }
            onNavigationRequested: function(request) {
                const value = request.url.toString();
                if (!/^https?:\/\//i.test(value) && value !== "about:blank") request.action = WebEngineNavigationRequest.RejectRequest;
            }
            onNewWindowRequested: function(request) { request.openIn(site); }
            onCertificateError: function(error) { error.rejectCertificate(); platform.errorText = "Bu sitenin güvenli bağlantısı doğrulanamadı."; }
            onPermissionRequested: function(request) { request.deny(); }
            onFullScreenRequested: function(request) {
                request.accept(); platform.ownsFullscreen = request.toggleOn;
                if (request.toggleOn) platform.Window.window.showFullScreen(); else platform.Window.window.showNormal();
            }
        }
    }
    Shortcut { sequence: "Escape"; enabled: platform.ownsFullscreen; onActivated: { site.triggerWebAction(WebEngineView.ExitFullScreen); platform.restoreWindow(); } }
}
