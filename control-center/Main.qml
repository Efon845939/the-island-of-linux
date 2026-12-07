import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import "../com.arvin.dynamicisland/contents/ui" as Island
import "../com.arvin.dynamicisland/contents/ui/IslandStyle.js" as Style

ApplicationWindow {
    id: win
    property bool mediaOnly: false
    property int page: mediaOnly ? 5 : 0
    property int detachEpoch: 0

    width: mediaOnly ? 1180 : 1140
    height: mediaOnly ? 800 : 770
    minimumWidth: 860
    minimumHeight: 620
    visible: true
    title: mediaOnly ? "Island · Medya Merkezi" : "Island · Kontrol Merkezi"
    color: "#060608"
    font.family: Style.fontText

    palette.window: "#060608"
    palette.windowText: Style.textPrimary
    palette.text: Style.textPrimary
    palette.base: "#121216"
    palette.button: "#1b1b21"
    palette.buttonText: Style.textPrimary
    palette.accent: "#f4f4f6"
    palette.highlight: "#f4f4f6"
    palette.highlightedText: "#0a0a0c"

    function shutdownMedia() { mediaCenter.stopPlayback(); }
    onClosing: shutdownMedia()

    // Defensive accessors so lightweight QML test mocks without process properties emit zero warnings.
    readonly property var stats: (monitor && monitor.data && monitor.data.powerstate) ? monitor.data.powerstate : ({})
    readonly property var battery: (stats && stats.state) ? stats.state : ({})
    readonly property var radios: (monitor && monitor.data && monitor.data.toggles) ? monitor.data.toggles : ({})
    readonly property var procSummary: (monitor && monitor.processSummary) ? monitor.processSummary : ({})
    readonly property var rawApps: (monitor && monitor.appMemoryList) ? monitor.appMemoryList : []
    readonly property var rawBg: (monitor && monitor.backgroundProcesses) ? monitor.backgroundProcesses : []
    readonly property bool procsReady: !!(monitor && monitor.processesReady === true)
    readonly property bool procBusy: !!(monitor && monitor.processBusy === true)
    readonly property bool procPaused: !!(monitor && monitor.processesPaused === true)
    readonly property string procNotice: (monitor && monitor.processMessage) ? String(monitor.processMessage) : ""
    readonly property var pageNames: ["RAM ve İşlemler", "Ses ve mikrofon", "Güç ve fanlar", "Bağlantılar", "Yerel yapay zekâ", "Medya merkezi"]
    readonly property var pageIcons: ["chart", "volume", "fan", "wifi", "sparkles", "music"]

    property string searchQuery: ""
    property string sortMode: "ram"           // "ram" | "cpu" | "name"
    property string bgFilterScope: "user"     // "user" | "all"
    property string splitFocus: "both"        // "both" | "apps" | "bg"
    property string expandedAppKey: ""
    property string confirmKind: ""           // "app" | "proc"
    property string confirmId: ""
    property string confirmTitle: ""
    property bool confirmForce: false

    // Coordinated "detached piece from Dynamic Island" reveal transition.
    property real revealScale: 1.0
    property real revealY: 0.0
    property real revealOpacity: 1.0
    ParallelAnimation {
        id: detachRevealAnim
        running: false
        NumberAnimation { target: win; property: "revealScale"; from: 0.80; to: 1.0; duration: 380; easing.type: Easing.OutCubic }
        NumberAnimation { target: win; property: "revealY"; from: -28; to: 0; duration: 380; easing.type: Easing.OutCubic }
        NumberAnimation { target: win; property: "revealOpacity"; from: 0.16; to: 1.0; duration: 240; easing.type: Easing.OutQuad }
    }
    function playDetachReveal() {
        if (win.mediaOnly) return;
        detachRevealAnim.restart();
    }
    onDetachEpochChanged: if (detachEpoch > 0) Qt.callLater(win.playDetachReveal)

    function pct(value) { return typeof value === "number" && value >= 0 ? Math.round(value) + "%" : "—" }
    function radioName(which) {
        const name = radios[which + "Name"];
        return name ? String(name) : radios[which] === true ? "Açık" : radios[which] === false ? "Kapalı" : "Okunamadı";
    }
    function ramColor(pctVal) {
        if (pctVal >= 20) return "#ff6b63";
        if (pctVal >= 8) return "#f0c36d";
        return "#e5e5ea";
    }
    function totalRamColor(pctVal) {
        if (pctVal >= 85) return "#ff6b63";
        if (pctVal >= 65) return "#f0c36d";
        return "#e5e5ea";
    }
    function syncListModels() {
        const q = String(win.searchQuery || "").trim().toLocaleLowerCase();
        const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
        const sortBy = win.sortMode;

        // 1) Sync Application RAM list cleanly in-place (zero scroll reset!)
        let appItems = (win.rawApps || []).slice();
        if (tokens.length > 0) {
            appItems = appItems.filter(it => {
                const hay = (String(it.title || "") + " " + String(it.key || "") + " " + String(it.primaryPid || "")).toLocaleLowerCase();
                return tokens.every(t => hay.indexOf(t) >= 0);
            });
        }
        if (sortBy === "cpu") appItems.sort((a, b) => (b.cpuPercent - a.cpuPercent) || (b.rssBytes - a.rssBytes));
        else if (sortBy === "name") appItems.sort((a, b) => String(a.title || "").localeCompare(String(b.title || "")));
        else appItems.sort((a, b) => b.rssBytes - a.rssBytes);

        const appsY = appListView ? appListView.contentY : 0;
        const appScalarKeys = ["title", "icon", "rssText", "ramPercent", "cpuPercent", "cpuText", "processCount", "primaryPid", "canClose", "isProtected", "childrenJson"];
        for (let i = 0; i < appItems.length; i++) {
            const it = appItems[i] || {};
            const rec = {
                rowKey: String(it.key || i),
                title: String(it.title || ""),
                icon: String(it.icon || "application-x-executable"),
                rssText: String(it.rssText || "0 B"),
                ramPercent: Number(it.ramPercent || 0),
                cpuPercent: Number(it.cpuPercent || 0),
                cpuText: String(it.cpuText || "0.0%"),
                processCount: Number(it.processCount || 1),
                primaryPid: Number(it.primaryPid || 0),
                canClose: it.canClose === true,
                isProtected: it.protected === true,
                childrenJson: JSON.stringify(it.children || [])
            };
            if (i < appsModel.count) {
                const cur = appsModel.get(i);
                if (cur.rowKey !== rec.rowKey) appsModel.setProperty(i, "rowKey", rec.rowKey);
                for (let k = 0; k < appScalarKeys.length; k++) {
                    const key = appScalarKeys[k];
                    if (cur[key] !== rec[key]) appsModel.setProperty(i, key, rec[key]);
                }
            } else {
                appsModel.append(rec);
            }
        }
        while (appsModel.count > appItems.length) appsModel.remove(appsModel.count - 1);
        if (appListView && appsY > 0 && !appListView.dragging && !appListView.flicking) {
            Qt.callLater(() => {
                const maxY = Math.max(0, appListView.contentHeight - appListView.height);
                const c = Math.min(appsY, maxY);
                if (Math.abs(appListView.contentY - c) > 1 && !appListView.dragging && !appListView.flicking) appListView.contentY = c;
            });
        }

        // 2) Sync Background Processes cleanly in-place (zero scroll reset!)
        let bgItems = (win.rawBg || []).filter(it => win.bgFilterScope === "all" || it.isUser === true);
        if (tokens.length > 0) {
            bgItems = bgItems.filter(it => {
                const hay = (String(it.title || "") + " " + String(it.category || "") + " " + String(it.command || "") + " " + String(it.pid || "")).toLocaleLowerCase();
                return tokens.every(t => hay.indexOf(t) >= 0);
            });
        }
        if (sortBy === "cpu") bgItems.sort((a, b) => (b.cpuPercent - a.cpuPercent) || (b.rssBytes - a.rssBytes));
        else if (sortBy === "name") bgItems.sort((a, b) => String(a.title || "").localeCompare(String(b.title || "")));
        else bgItems.sort((a, b) => b.rssBytes - a.rssBytes);

        const bgY = bgListView ? bgListView.contentY : 0;
        const bgScalarKeys = ["pid", "title", "category", "command", "status", "rssText", "ramPercent", "cpuText", "isUser", "canKill"];
        for (let i = 0; i < bgItems.length; i++) {
            const it = bgItems[i] || {};
            const rec = {
                rowKey: String(it.id || i),
                pid: Number(it.pid || 0),
                title: String(it.title || ""),
                category: String(it.category || "Arka plan"),
                command: String(it.command || ""),
                status: String(it.status || "Etkin"),
                rssText: String(it.rssText || "0 B"),
                ramPercent: Number(it.ramPercent || 0),
                cpuText: String(it.cpuText || "0.0%"),
                isUser: it.isUser === true,
                canKill: it.canKill === true
            };
            if (i < bgModel.count) {
                const cur = bgModel.get(i);
                if (cur.rowKey !== rec.rowKey) bgModel.setProperty(i, "rowKey", rec.rowKey);
                for (let k = 0; k < bgScalarKeys.length; k++) {
                    const key = bgScalarKeys[k];
                    if (cur[key] !== rec[key]) bgModel.setProperty(i, key, rec[key]);
                }
            } else {
                bgModel.append(rec);
            }
        }
        while (bgModel.count > bgItems.length) bgModel.remove(bgModel.count - 1);
        if (bgListView && bgY > 0 && !bgListView.dragging && !bgListView.flicking) {
            Qt.callLater(() => {
                const maxY = Math.max(0, bgListView.contentHeight - bgListView.height);
                const c = Math.min(bgY, maxY);
                if (Math.abs(bgListView.contentY - c) > 1 && !bgListView.dragging && !bgListView.flicking) bgListView.contentY = c;
            });
        }
    }

    ListModel { id: appsModel }
    ListModel { id: bgModel }

    Connections {
        target: monitor
        ignoreUnknownSignals: true
        function onProcessesChanged() { win.syncListModels(); }
    }
    onSearchQueryChanged: syncListModels()
    onSortModeChanged: syncListModels()
    onBgFilterScopeChanged: syncListModels()

    Island.AudioBackend { id: audio; routeOsd: false }
    Island.BrightnessBackend { id: light }
    Island.PowerControls { id: power }

    Timer {
        interval: 5000; repeat: true; running: win.visible && !win.mediaOnly; triggeredOnStart: true
        onTriggered: if (monitor && typeof monitor.refresh === "function") monitor.refresh()
    }
    Timer {
        interval: 2500; repeat: true
        running: win.visible && !win.mediaOnly && win.page === 0 && !win.procPaused && win.confirmId === ""
            && (!appListView || (!appListView.dragging && !appListView.flicking))
            && (!bgListView || (!bgListView.dragging && !bgListView.flicking))
        triggeredOnStart: true
        onTriggered: if (monitor && typeof monitor.refreshProcesses === "function") monitor.refreshProcesses()
    }
    Timer {
        interval: 4500; running: win.procNotice !== ""; repeat: false
        onTriggered: if (monitor && typeof monitor.clearProcessMessage === "function") monitor.clearProcessMessage()
    }

    Component.onCompleted: {
        if (!mediaOnly) {
            if (monitor && typeof monitor.refreshModels === "function") monitor.refreshModels();
            if (monitor && typeof monitor.refreshProcesses === "function") monitor.refreshProcesses();
            if (win.detachEpoch > 0) win.playDetachReveal();
        }
    }
    onMediaOnlyChanged: {
        if (!mediaOnly) {
            if (monitor && typeof monitor.refresh === "function") monitor.refresh();
            if (monitor && typeof monitor.refreshModels === "function") monitor.refreshModels();
            if (monitor && typeof monitor.refreshProcesses === "function") monitor.refreshProcesses();
        }
    }

    // Dynamic Island dark liquid-glass UI building blocks
    component MutedLabel: Label {
        color: Style.textSecondary
        font.family: Style.fontText
        font.pixelSize: 12
        wrapMode: Text.WordWrap
    }
    component MetricHeroNum: Label {
        color: Style.textPrimary
        font.family: Style.fontNumbers
        font.pixelSize: 26
        font.weight: Font.DemiBold
        font.features: ({ "tnum": 1 })
    }
    component GlassCard: Rectangle {
        color: "#0e0f13"
        radius: 18
        border.width: 1
        border.color: "#1bffffff"
        Layout.fillWidth: true
    }
    component PillBtn: AbstractButton {
        id: pbtn
        property bool active: false
        property bool danger: false
        property string iconName: ""
        implicitHeight: 32
        implicitWidth: Math.max(32, pbtnRow.implicitWidth + 22)
        hoverEnabled: true
        padding: 0
        scale: down ? 0.96 : 1.0
        Behavior on scale { NumberAnimation { duration: 110; easing.type: Easing.OutCubic } }
        background: Rectangle {
            radius: height / 2
            color: pbtn.danger
                ? (pbtn.down ? "#55ff5c54" : pbtn.hovered ? "#42ff5c54" : "#2aff5c54")
                : pbtn.active
                    ? (pbtn.down ? "#ffffff" : pbtn.hovered ? "#ededf2" : "#f4f4f6")
                    : (pbtn.down ? "#2affffff" : pbtn.hovered ? "#1fffffff" : "#14ffffff")
            border.width: 1
            border.color: pbtn.danger ? "#55ff6b63" : pbtn.active ? "#ffffff" : "#18ffffff"
        }
        contentItem: Item {
            implicitWidth: pbtnRow.implicitWidth
            implicitHeight: pbtnRow.implicitHeight
            RowLayout {
                id: pbtnRow
                anchors.centerIn: parent
                spacing: 6
                Island.IslandIcon {
                    visible: pbtn.iconName !== ""
                    iconName: pbtn.iconName
                    width: 14; height: 14
                    Layout.preferredWidth: 14; Layout.preferredHeight: 14
                    tint: pbtn.active ? "#0a0a0c" : pbtn.danger ? "#ff9b96" : Style.textPrimary
                }
                Label {
                    visible: pbtn.text !== ""
                    text: pbtn.text
                    color: pbtn.active ? "#0a0a0c" : pbtn.danger ? "#ffaba6" : Style.textPrimary
                    font.family: Style.fontText
                    font.pixelSize: 12
                    font.weight: Font.Medium
                }
            }
        }
    }
    component SoftSlider: Slider {
        id: sld
        implicitHeight: 22
        background: Rectangle {
            x: sld.leftPadding
            y: sld.topPadding + sld.availableHeight / 2 - height / 2
            width: sld.availableWidth
            height: 6
            radius: 3
            color: "#22ffffff"
            Rectangle {
                width: sld.visualPosition * parent.width
                height: parent.height
                radius: 3
                color: "#f4f4f6"
            }
        }
        handle: Rectangle {
            x: sld.leftPadding + sld.visualPosition * (sld.availableWidth - width)
            y: sld.topPadding + sld.availableHeight / 2 - height / 2
            width: 16; height: 16; radius: 8
            color: "#ffffff"
            border.width: 1; border.color: "#33000000"
        }
    }
    component RuleLine: Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: "#14ffffff" }

    Item {
        id: shellFrame
        anchors.fill: parent
        scale: win.mediaOnly ? 1.0 : win.revealScale
        opacity: win.mediaOnly ? 1.0 : win.revealOpacity
        transform: Translate { y: win.mediaOnly ? 0 : win.revealY }
        transformOrigin: Item.Top

        // Subtle ambient obsidian radial highlight behind the top header
        Rectangle {
            visible: !win.mediaOnly
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: "#101219" }
                GradientStop { position: 0.35; color: "#09090c" }
                GradientStop { position: 1.0; color: "#060608" }
            }
        }

        RowLayout {
            anchors.fill: parent
            spacing: 0

            // Left Island Nav Rail
            Rectangle {
                visible: !win.mediaOnly
                Layout.preferredWidth: 214
                Layout.fillHeight: true
                color: "#0b0b0e"
                border.width: 0
                Rectangle { anchors.right: parent.right; width: 1; anchors.top: parent.top; anchors.bottom: parent.bottom; color: "#14ffffff" }

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 16
                    spacing: 6

                    // Island pill emblem header
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 54
                        radius: 27
                        color: "#15161c"
                        border.width: 1
                        border.color: "#1fffffff"
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 14
                            anchors.rightMargin: 14
                            spacing: 10
                            Rectangle {
                                width: 22; height: 12; radius: 6; color: "#050507"; border.width: 1; border.color: "#38ffffff"
                                Rectangle {
                                    width: 6; height: 6; radius: 3; anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
                                    color: win.procPaused ? "#f0c36d" : "#30d158"
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                Label { text: "Dynamic Island"; color: Style.textPrimary; font.pixelSize: 13; font.weight: Font.DemiBold }
                                Label { text: "Kontrol Merkezi"; color: Style.textSecondary; font.pixelSize: 11 }
                            }
                        }
                    }

                    Item { implicitHeight: 8 }

                    Repeater {
                        model: win.pageNames
                        delegate: AbstractButton {
                            id: navBtn
                            required property string modelData
                            required property int index
                            readonly property bool selected: win.page === index
                            Layout.fillWidth: true
                            implicitHeight: 40
                            hoverEnabled: true
                            background: Rectangle {
                                radius: 13
                                color: navBtn.selected ? "#24ffffff" : navBtn.hovered ? "#12ffffff" : "transparent"
                                border.width: 1
                                border.color: navBtn.selected ? "#28ffffff" : "transparent"
                            }
                            contentItem: RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 12
                                anchors.rightMargin: 12
                                spacing: 10
                                Island.IslandIcon {
                                    iconName: win.pageIcons[navBtn.index] || "sparkles"
                                    width: 15; height: 15
                                    Layout.preferredWidth: 15; Layout.preferredHeight: 15
                                    tint: navBtn.selected ? "#ffffff" : Style.textSecondary
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: navBtn.modelData
                                    color: navBtn.selected ? "#ffffff" : Style.textBody
                                    font.pixelSize: 13
                                    font.weight: navBtn.selected ? Font.DemiBold : Font.Normal
                                    elide: Text.ElideRight
                                }
                            }
                            onClicked: {
                                win.page = index;
                                if (index === 5) win.mediaOnly = true;
                            }
                        }
                    }

                    Item { Layout.fillHeight: true }

                    // Live bottom RAM status capsule inside rail
                    GlassCard {
                        implicitHeight: 74
                        radius: 15
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 12
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "BELLEK"; color: Style.textTertiary; font.pixelSize: 10; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                Label {
                                    text: win.procsReady ? (win.procSummary.ramPercent + "%") : win.pct(win.stats.ramPercent)
                                    color: Style.textPrimary; font.family: Style.fontNumbers; font.pixelSize: 11; font.weight: Font.DemiBold
                                    font.features: ({ "tnum": 1 })
                                }
                            }
                            Rectangle {
                                Layout.fillWidth: true; implicitHeight: 6; radius: 3; color: "#1cffffff"
                                Rectangle {
                                    width: parent.width * Math.max(0, Math.min(1, Number(win.procsReady ? win.procSummary.ramPercent : (win.stats.ramPercent || 0)) / 100))
                                    height: parent.height; radius: 3
                                    color: win.totalRamColor(Number(win.procSummary.ramPercent || 0))
                                    Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                text: win.procsReady ? (String(win.procSummary.ramUsedText || "—") + " / " + String(win.procSummary.ramTotalText || "—")) : "Veri alınıyor…"
                                color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: 11
                                font.features: ({ "tnum": 1 })
                            }
                        }
                    }
                }
            }

            // Main Viewport
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: win.mediaOnly ? 0 : 22
                spacing: win.mediaOnly ? 0 : 14

                // Top Header Bar
                RowLayout {
                    Layout.fillWidth: true
                    visible: !win.mediaOnly
                    spacing: 10

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Label {
                            Layout.fillWidth: true
                            text: win.pageNames[win.page]
                            color: Style.textPrimary
                            font.family: Style.fontDisplay
                            font.pixelSize: 22
                            font.weight: Font.DemiBold
                        }
                        Label {
                            Layout.fillWidth: true
                            text: win.page === 0
                                ? ((win.procSummary.appCount || 0) + " uygulama · " + (win.procSummary.backgroundCount || 0) + " arka plan işlemi")
                                : "Fedora · KDE Plasma · Canlı sistem denetimi"
                            color: Style.textSecondary
                            font.pixelSize: 12
                        }
                    }

                    PillBtn {
                        visible: win.page === 0
                        iconName: win.procPaused ? "play" : "pause"
                        text: win.procPaused ? "Duraklatıldı" : "Canlı · 2.5sn"
                        active: !win.procPaused
                        onClicked: if (monitor && typeof monitor.setProcessesPaused === "function") monitor.setProcessesPaused(!win.procPaused)
                    }

                    PillBtn {
                        iconName: "reset"
                        text: "Yenile"
                        onClicked: {
                            if (win.page === 5) { library.rescan(); library.refreshJellyfin(); }
                            else {
                                if (monitor && typeof monitor.refresh === "function") monitor.refresh();
                                if (monitor && typeof monitor.refreshProcesses === "function") monitor.refreshProcesses();
                            }
                        }
                    }
                }

                // Inline status or error banner
                Rectangle {
                    visible: !win.mediaOnly && (win.procNotice !== "" || (monitor && monitor.errors && monitor.errors.length > 0))
                    Layout.fillWidth: true
                    implicitHeight: 34
                    radius: 12
                    color: (monitor && monitor.errors && monitor.errors.length > 0 && win.procNotice === "") ? "#26e0524a" : "#1830d158"
                    border.width: 1
                    border.color: (monitor && monitor.errors && monitor.errors.length > 0 && win.procNotice === "") ? "#44ff6b63" : "#3a30d158"
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                        Label {
                            Layout.fillWidth: true
                            text: win.procNotice !== "" ? win.procNotice : (monitor && monitor.errors ? monitor.errors.join(" · ") : "")
                            color: Style.textPrimary; font.pixelSize: 12; elide: Text.ElideRight
                        }
                    }
                }

                StackLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    currentIndex: win.page

                    // =========================================================================
                    // PAGE 0: HERO — APPLICATION RAM USAGE & BACKGROUND PROCESSES + QUICK STRIP
                    // =========================================================================
                    ColumnLayout {
                        spacing: 12

                        // Compact Telemetry + Quick Daily Controls Bar
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10

                            GlassCard {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 3
                                implicitHeight: 82
                                radius: 16
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 16; spacing: 18
                                        ColumnLayout {
                                        spacing: 2
                                        Label { text: "TOPLAM RAM"; color: Style.textTertiary; font.pixelSize: 10; font.weight: Font.DemiBold }
                                        RowLayout {
                                            spacing: 6
                                            MetricHeroNum { text: win.procsReady ? String(win.procSummary.ramUsedText || "—") : win.pct(win.stats.ramPercent); font.pixelSize: 22 }
                                            Label { text: win.procsReady ? ("/ " + String(win.procSummary.ramTotalText || "—") + " · %" + String(win.procSummary.ramPercent || 0)) : ""; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: 12; font.features: ({ "tnum": 1 }) }
                                        }
                                        Label { text: win.procsReady ? ("Boşta " + String(win.procSummary.ramAvailableText || "—") + " · Takas " + String(win.procSummary.swapUsedText || "0 B")) : ""; color: Style.textTertiary; font.pixelSize: 11 }
                                    }
                                    Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 10; Layout.bottomMargin: 10; color: "#18ffffff" }
                                    ColumnLayout {
                                        spacing: 2
                                        Label { text: "UYGULAMALAR"; color: Style.textTertiary; font.pixelSize: 10; font.weight: Font.DemiBold }
                                        MetricHeroNum { text: win.procsReady ? String(win.procSummary.appRamText || "—") : "—"; font.pixelSize: 22; color: "#d7f7df" }
                                        Label { text: win.procsReady ? ("RAM'in %" + String(win.procSummary.appRamPercent || 0) + "'i · " + String(win.procSummary.appCount || 0) + " uygulama") : ""; color: Style.textTertiary; font.pixelSize: 11 }
                                    }
                                    Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 10; Layout.bottomMargin: 10; color: "#18ffffff" }
                                    ColumnLayout {
                                        spacing: 2
                                        Label { text: "CPU · PİL"; color: Style.textTertiary; font.pixelSize: 10; font.weight: Font.DemiBold }
                                        MetricHeroNum { text: win.procsReady ? ("%" + win.procSummary.cpuPercent) : win.pct(win.stats.cpuPercent); font.pixelSize: 22 }
                                        Label { text: "Pil " + win.pct(win.battery.level); color: Style.textTertiary; font.pixelSize: 11 }
                                    }
                                }
                            }

                            // Compact Instant Hardware Controls Card (Audio, Brightness, Radios)
                            GlassCard {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 2
                                implicitHeight: 82
                                radius: 16
                                ColumnLayout {
                                    anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.topMargin: 10; anchors.bottomMargin: 10; spacing: 6
                                    RowLayout {
                                        Layout.fillWidth: true; spacing: 8
                                        Island.IslandIcon { iconName: audio.muted ? "mute" : "volume"; width: 14; height: 14; Layout.preferredWidth: 14; Layout.preferredHeight: 14; tint: Style.textSecondary }
                                        SoftSlider { Layout.fillWidth: true; from: 0; to: 100; value: audio.percent; enabled: audio.available; onMoved: audio.setPercent(value) }
                                        Label { text: audio.available ? audio.percent + "%" : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: 11; Layout.preferredWidth: 32; horizontalAlignment: Text.AlignRight }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true; spacing: 8
                                        Island.IslandIcon { iconName: "sun"; width: 14; height: 14; Layout.preferredWidth: 14; Layout.preferredHeight: 14; tint: Style.textSecondary }
                                        SoftSlider { Layout.fillWidth: true; from: 5; to: 100; value: light.percent; enabled: light.available; onMoved: light.setPercent(value) }
                                        Label { text: light.available ? light.percent + "%" : "—"; color: Style.textSecondary; font.family: Style.fontNumbers; font.pixelSize: 11; Layout.preferredWidth: 32; horizontalAlignment: Text.AlignRight }
                                    }
                                }
                            }
                        }

                        // Filter, Sort & View Controls Row
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8

                            Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: 34
                                radius: 17
                                color: "#121319"
                                border.width: 1
                                border.color: searchInput.activeFocus ? "#55ffffff" : "#1cffffff"
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 10; spacing: 6
                                    TextField {
                                        id: searchInput
                                        Layout.fillWidth: true
                                        placeholderText: "Uygulama, arka plan işlemi veya PID ara…"
                                        text: win.searchQuery
                                        color: Style.textPrimary
                                        placeholderTextColor: Style.textTertiary
                                        font.pixelSize: 12
                                        selectByMouse: true
                                        background: Item {}
                                        onTextEdited: win.searchQuery = text
                                    }
                                    PillBtn {
                                        visible: win.searchQuery !== ""
                                        implicitHeight: 22; implicitWidth: 22
                                        iconName: "close"
                                        onClicked: win.searchQuery = ""
                                    }
                                }
                            }

                            PillBtn { text: "RAM ↓"; active: win.sortMode === "ram"; onClicked: win.sortMode = "ram" }
                            PillBtn { text: "CPU ↓"; active: win.sortMode === "cpu"; onClicked: win.sortMode = "cpu" }
                            PillBtn { text: "Ad"; active: win.sortMode === "name"; onClicked: win.sortMode = "name" }
                            Rectangle { width: 1; height: 18; color: "#1cffffff" }
                            PillBtn { text: "Benim"; active: win.bgFilterScope === "user"; onClicked: win.bgFilterScope = "user" }
                            PillBtn { text: "Tümü"; active: win.bgFilterScope === "all"; onClicked: win.bgFilterScope = "all" }
                        }

                        // Inline Confirmation Strip (when killing an app or process)
                        Rectangle {
                            visible: win.confirmId !== ""
                            Layout.fillWidth: true
                            implicitHeight: 46
                            radius: 14
                            color: "#22e0524a"
                            border.width: 1
                            border.color: "#55ff6b63"
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12; spacing: 10
                                Label {
                                    Layout.fillWidth: true
                                    text: (win.confirmKind === "app" ? "Uygulama kapatılsın mı: " : (win.confirmForce ? "Zorla kapatılsın mı: " : "İşlem sonlandırılsın mı: ")) + win.confirmTitle
                                    color: Style.textPrimary; font.pixelSize: 13; font.weight: Font.Medium; elide: Text.ElideRight
                                }
                                PillBtn {
                                    text: "Vazgeç"
                                    onClicked: { win.confirmKind = ""; win.confirmId = ""; win.confirmTitle = ""; win.confirmForce = false; }
                                }
                                PillBtn {
                                    danger: true
                                    text: win.confirmForce ? "Zorla sonlandır" : "Onayla ve kapat"
                                    onClicked: {
                                        const kind = win.confirmKind;
                                        const target = win.confirmId;
                                        const force = win.confirmForce;
                                        win.confirmKind = ""; win.confirmId = ""; win.confirmTitle = ""; win.confirmForce = false;
                                        if (kind === "app" && monitor && typeof monitor.terminateApp === "function") monitor.terminateApp(target, force);
                                        else if (kind === "proc" && monitor && typeof monitor.terminateProcess === "function") monitor.terminateProcess(target, force);
                                    }
                                }
                            }
                        }

                        // Compact Pane Switcher on narrower widths (< 960px)
                        RowLayout {
                            visible: win.width < 960
                            Layout.fillWidth: true
                            spacing: 6
                            PillBtn { Layout.fillWidth: true; text: "İkisi"; active: win.splitFocus === "both"; onClicked: win.splitFocus = "both" }
                            PillBtn { Layout.fillWidth: true; text: "Uygulamalar (" + appsModel.count + ")"; active: win.splitFocus === "apps"; onClicked: win.splitFocus = "apps" }
                            PillBtn { Layout.fillWidth: true; text: "Arka Plan (" + bgModel.count + ")"; active: win.splitFocus === "bg"; onClicked: win.splitFocus = "bg" }
                        }

                        // DUAL HERO PANES: Application RAM Usage + Background Processes
                        GridLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            columns: win.width >= 960 ? 2 : 1
                            columnSpacing: 12
                            rowSpacing: 12

                            // LEFT PANE: Application RAM Usage
                            GlassCard {
                                visible: win.width >= 960 || win.splitFocus === "both" || win.splitFocus === "apps"
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                Layout.preferredWidth: 11
                                radius: 18
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 14; spacing: 10
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Label { text: "Uygulamaların RAM Harcamaları"; color: Style.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                        Rectangle {
                                            radius: 10; color: "#18ffffff"; implicitWidth: appCountLbl.implicitWidth + 14; implicitHeight: 22
                                            Label { id: appCountLbl; anchors.centerIn: parent; text: appsModel.count + " uygulama · " + (win.procSummary.appRamText || "—"); color: Style.textSecondary; font.pixelSize: 11; font.family: Style.fontNumbers }
                                        }
                                    }

                                    ListView {
                                        id: appListView
                                        objectName: "controlCenterAppsList"
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        clip: true
                                        spacing: 8
                                        model: appsModel
                                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                                        delegate: Rectangle {
                                            id: appRow
                                            required property string rowKey
                                            required property string title
                                            required property string icon
                                            required property string rssText
                                            required property real ramPercent
                                            required property real cpuPercent
                                            required property string cpuText
                                            required property int processCount
                                            required property int primaryPid
                                            required property bool canClose
                                            required property bool isProtected
                                            required property string childrenJson
                                            readonly property bool expanded: win.expandedAppKey === appRow.rowKey
                                            readonly property var childProcs: {
                                                if (!expanded) return [];
                                                try { return JSON.parse(childrenJson || "[]"); } catch (e) { return []; }
                                            }
                                            width: appListView.width
                                            implicitHeight: appRowCol.implicitHeight + 20
                                            height: implicitHeight
                                            radius: 14
                                            color: appHover.hovered ? "#171920" : "#121319"
                                            border.width: 1
                                            border.color: appRow.expanded ? "#30ffffff" : "#14ffffff"
                                            HoverHandler { id: appHover }

                                            ColumnLayout {
                                                id: appRowCol
                                                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                                anchors.margins: 10
                                                spacing: 7

                                                RowLayout {
                                                    Layout.fillWidth: true
                                                    spacing: 10

                                                    Rectangle {
                                                        width: 30; height: 30; radius: 8
                                                        color: "#1b1d26"; border.width: 1; border.color: "#22ffffff"
                                                        Label {
                                                            anchors.centerIn: parent
                                                            text: appRow.title.slice(0, 1).toUpperCase()
                                                            color: Style.textSecondary; font.pixelSize: 13; font.weight: Font.DemiBold
                                                        }
                                                        Kirigami.Icon {
                                                            anchors.centerIn: parent
                                                            width: 24; height: 24
                                                            source: appRow.icon || "application-x-executable"
                                                        }
                                                    }

                                                    ColumnLayout {
                                                        Layout.fillWidth: true
                                                        spacing: 2
                                                        RowLayout {
                                                            Layout.fillWidth: true; spacing: 6
                                                            Label {
                                                                Layout.fillWidth: true
                                                                text: appRow.title
                                                                color: Style.textPrimary; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight
                                                            }
                                                            Label {
                                                                text: appRow.rssText
                                                                color: win.ramColor(appRow.ramPercent)
                                                                font.family: Style.fontNumbers; font.pixelSize: 14; font.weight: Font.DemiBold
                                                                font.features: ({ "tnum": 1 })
                                                            }
                                                        }
                                                        RowLayout {
                                                            Layout.fillWidth: true; spacing: 8
                                                            Label {
                                                                text: "%" + appRow.ramPercent.toFixed(1) + " RAM · CPU " + appRow.cpuText + " · " + appRow.processCount + " işlem"
                                                                color: Style.textSecondary; font.pixelSize: 11; font.family: Style.fontNumbers; Layout.fillWidth: true; elide: Text.ElideRight
                                                            }
                                                            Label {
                                                                visible: appRow.isProtected
                                                                text: "Sistem"
                                                                color: Style.textTertiary; font.pixelSize: 11
                                                            }
                                                        }
                                                        Rectangle {
                                                            Layout.fillWidth: true; implicitHeight: 4; radius: 2; color: "#18ffffff"
                                                            Rectangle {
                                                                width: parent.width * Math.max(0.03, Math.min(1, appRow.ramPercent / 35.0))
                                                                height: parent.height; radius: 2
                                                                color: win.ramColor(appRow.ramPercent)
                                                            }
                                                        }
                                                    }

                                                    PillBtn {
                                                        implicitHeight: 26; implicitWidth: 26
                                                        iconName: "chevron"
                                                        rotation: appRow.expanded ? 180 : 0
                                                        Behavior on rotation { NumberAnimation { duration: 150 } }
                                                        onClicked: win.expandedAppKey = (appRow.expanded ? "" : appRow.rowKey)
                                                    }
                                                    PillBtn {
                                                        visible: appRow.canClose
                                                        implicitHeight: 26
                                                        text: "Kapat"
                                                        onClicked: {
                                                            win.confirmKind = "app";
                                                            win.confirmId = appRow.rowKey;
                                                            win.confirmTitle = appRow.title + " (" + appRow.processCount + " işlem)";
                                                            win.confirmForce = false;
                                                        }
                                                    }
                                                }

                                                // Expandable per-process breakdown inside each app
                                                ColumnLayout {
                                                    visible: appRow.expanded && appRow.childProcs.length > 0
                                                    Layout.fillWidth: true
                                                    Layout.topMargin: 4
                                                    spacing: 4
                                                    RuleLine {}
                                                    Repeater {
                                                        model: appRow.childProcs
                                                        delegate: RowLayout {
                                                            required property var modelData
                                                            Layout.fillWidth: true; spacing: 8
                                                            Label { Layout.fillWidth: true; text: modelData.name + "  · PID " + modelData.pid; color: Style.textSecondary; font.pixelSize: 11; elide: Text.ElideRight }
                                                            Label { text: modelData.cpuText; color: Style.textTertiary; font.pixelSize: 11; font.family: Style.fontNumbers }
                                                            Label { text: modelData.rssText; color: Style.textBody; font.pixelSize: 11; font.family: Style.fontNumbers; Layout.preferredWidth: 58; horizontalAlignment: Text.AlignRight }
                                                            PillBtn {
                                                                visible: modelData.canKill === true
                                                                implicitHeight: 20
                                                                text: "Bitir"
                                                                onClicked: {
                                                                    win.confirmKind = "proc";
                                                                    win.confirmId = String(modelData.id);
                                                                    win.confirmTitle = modelData.name + " (PID " + modelData.pid + ")";
                                                                    win.confirmForce = false;
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                        Label {
                                            anchors.centerIn: parent
                                            visible: appsModel.count === 0
                                            text: win.procsReady ? "Eşleşen uygulama bulunamadı" : "Uygulama bellek verisi okunuyor…"
                                            color: Style.textSecondary; font.pixelSize: 13
                                        }
                                    }
                                }
                            }

                            // RIGHT PANE: Background Processes
                            GlassCard {
                                visible: win.width >= 960 || win.splitFocus === "both" || win.splitFocus === "bg"
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                Layout.preferredWidth: 9
                                radius: 18
                                ColumnLayout {
                                    anchors.fill: parent; anchors.margins: 14; spacing: 10
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Label { text: "Arka Plan İşlemleri"; color: Style.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                        Rectangle {
                                            radius: 10; color: "#18ffffff"; implicitWidth: bgCountLbl.implicitWidth + 14; implicitHeight: 22
                                            Label { id: bgCountLbl; anchors.centerIn: parent; text: bgModel.count + " işlem · " + (win.bgFilterScope === "user" ? "Kullanıcı" : "Tümü"); color: Style.textSecondary; font.pixelSize: 11 }
                                        }
                                    }

                                    ListView {
                                        id: bgListView
                                        objectName: "controlCenterBgList"
                                        Layout.fillWidth: true
                                        Layout.fillHeight: true
                                        clip: true
                                        spacing: 6
                                        model: bgModel
                                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

                                        delegate: Rectangle {
                                            id: bgRow
                                            required property string rowKey
                                            required property int pid
                                            required property string title
                                            required property string category
                                            required property string command
                                            required property string status
                                            required property string rssText
                                            required property real ramPercent
                                            required property string cpuText
                                            required property bool isUser
                                            required property bool canKill
                                            width: bgListView.width
                                            implicitHeight: 58
                                            height: implicitHeight
                                            radius: 12
                                            color: bgHover.hovered ? "#171920" : "#111217"
                                            border.width: 1
                                            border.color: "#12ffffff"
                                            HoverHandler { id: bgHover }

                                            RowLayout {
                                                anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; spacing: 8
                                                Rectangle {
                                                    width: 7; height: 7; radius: 3.5
                                                    color: bgRow.status === "Çalışıyor" ? "#30d158" : bgRow.isUser ? "#8a92a4" : "#5b5e68"
                                                }
                                                ColumnLayout {
                                                    Layout.fillWidth: true; spacing: 2
                                                    RowLayout {
                                                        Layout.fillWidth: true; spacing: 6
                                                        Label { text: bgRow.title; color: Style.textPrimary; font.pixelSize: 13; font.weight: Font.Medium; Layout.fillWidth: true; elide: Text.ElideRight }
                                                        Label { text: bgRow.rssText; color: Style.textPrimary; font.family: Style.fontNumbers; font.pixelSize: 13; font.weight: Font.DemiBold; font.features: ({ "tnum": 1 }) }
                                                    }
                                                    RowLayout {
                                                        Layout.fillWidth: true; spacing: 6
                                                        Label {
                                                            Layout.fillWidth: true
                                                            text: bgRow.category + " · PID " + bgRow.pid + " · CPU " + bgRow.cpuText
                                                            color: Style.textSecondary; font.pixelSize: 11; elide: Text.ElideRight
                                                        }
                                                    }
                                                }
                                                PillBtn {
                                                    visible: bgRow.canKill
                                                    implicitHeight: 24
                                                    implicitWidth: Math.max(46, text.length * 7 + 16)
                                                    text: "Bitir"
                                                    onClicked: {
                                                        win.confirmKind = "proc";
                                                        win.confirmId = bgRow.rowKey;
                                                        win.confirmTitle = bgRow.title + " (PID " + bgRow.pid + ")";
                                                        win.confirmForce = false;
                                                    }
                                                }
                                                PillBtn {
                                                    visible: bgRow.canKill
                                                    danger: true
                                                    implicitHeight: 24
                                                    implicitWidth: Math.max(46, text.length * 7 + 16)
                                                    text: "Zorla"
                                                    onClicked: {
                                                        win.confirmKind = "proc";
                                                        win.confirmId = bgRow.rowKey;
                                                        win.confirmTitle = bgRow.title + " (PID " + bgRow.pid + ")";
                                                        win.confirmForce = true;
                                                    }
                                                }
                                            }
                                        }
                                        Label {
                                            anchors.centerIn: parent
                                            visible: bgModel.count === 0
                                            text: win.procsReady ? "Eşleşen arka plan işlemi yok" : "Arka plan işlemleri okunuyor…"
                                            color: Style.textSecondary; font.pixelSize: 13
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // =========================================================================
                    // PAGE 1: AUDIO & MICROPHONE
                    // =========================================================================
                    ColumnLayout {
                        spacing: 16
                        GlassCard {
                            implicitHeight: 160
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 20; spacing: 12
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 2
                                        Label { text: "Sistem Çıkışı"; color: Style.textPrimary; font.pixelSize: 16; font.weight: Font.DemiBold }
                                        MutedLabel { text: audio.description || "Varsayılan ses çıkışı" }
                                    }
                                    PillBtn { text: audio.muted ? "Sesi aç" : "Sessize al"; active: audio.muted; enabled: audio.available; onClicked: audio.toggleMute() }
                                }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 12
                                    SoftSlider { Layout.fillWidth: true; from: 0; to: 100; value: audio.percent; enabled: audio.available; onMoved: audio.setPercent(value) }
                                    Label { text: audio.available ? audio.percent + "%" : "—"; color: Style.textPrimary; font.family: Style.fontNumbers; font.pixelSize: 15; Layout.preferredWidth: 46; horizontalAlignment: Text.AlignRight }
                                }
                            }
                        }
                        GlassCard {
                            implicitHeight: 154
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 20; spacing: 12
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 2
                                        Label { text: "Mikrofon"; color: Style.textPrimary; font.pixelSize: 16; font.weight: Font.DemiBold }
                                        MutedLabel { text: audio.micAvailable ? "Giriş seviyesi %" + audio.micPercent : "Mikrofon bulunamadı" }
                                    }
                                    PillBtn { text: audio.micMuted ? "Mikrofonu aç" : "Mikrofonu sustur"; active: audio.micMuted; enabled: audio.micAvailable; onClicked: audio.toggleMicMute() }
                                }
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 12
                                    SoftSlider { Layout.fillWidth: true; from: 0; to: 100; value: audio.micPercent; enabled: audio.micAvailable; onMoved: audio.setMicPercent(value) }
                                    Label { text: audio.micAvailable ? audio.micPercent + "%" : "—"; color: Style.textPrimary; font.family: Style.fontNumbers; font.pixelSize: 15; Layout.preferredWidth: 46; horizontalAlignment: Text.AlignRight }
                                }
                            }
                        }
                        Item { Layout.fillHeight: true }
                    }

                    // =========================================================================
                    // PAGE 2: POWER & FANS
                    // =========================================================================
                    ColumnLayout {
                        spacing: 16
                        GlassCard {
                            implicitHeight: 168
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 20; spacing: 12
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 14
                                    MetricHeroNum { text: win.pct(win.battery.level) }
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 2
                                        Label { text: win.battery.status || "Pil durumu okunuyor"; color: Style.textPrimary; font.pixelSize: 15; font.weight: Font.DemiBold }
                                        MutedLabel { text: "Platform profili · " + (win.stats.platformProfile || "—") }
                                    }
                                }
                                RowLayout {
                                    spacing: 8
                                    Repeater {
                                        model: power.profiles.profiles || []
                                        delegate: PillBtn {
                                            required property string modelData
                                            text: modelData === "power-saver" ? "Güç tasarrufu" : modelData === "balanced" ? "Dengeli" : "Performans"
                                            active: power.profiles.activeProfile === modelData
                                            onClicked: {
                                                if (power.profiles.activeProfile === modelData) return;
                                                power.profiles.profileError = "";
                                                power.profiles.setProfile(modelData);
                                            }
                                        }
                                    }
                                }
                                MutedLabel { visible: !!power.profiles.profileError; text: "Güç profili değiştirilemedi: " + power.profiles.profileError; color: "#ff8b86" }
                            }
                        }
                        GlassCard {
                            implicitHeight: Math.max(120, fansCol.implicitHeight + 40)
                            ColumnLayout {
                                id: fansCol
                                anchors.fill: parent; anchors.margins: 20; spacing: 10
                                Label { text: "Fanlar ve Soğutma"; color: Style.textPrimary; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Repeater {
                                    model: win.stats.fans || []
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        MutedLabel { text: modelData.label; Layout.fillWidth: true }
                                        Label { text: modelData.rpm + " RPM"; color: Style.textPrimary; font.family: Style.fontNumbers; font.pixelSize: 14; font.weight: Font.DemiBold }
                                    }
                                }
                                MutedLabel { visible: !(win.stats.fans || []).length; text: "Fan devir bilgisi henüz alınamadı." }
                            }
                        }
                        Item { Layout.fillHeight: true }
                    }

                    // =========================================================================
                    // PAGE 3: CONNECTIVITY
                    // =========================================================================
                    ColumnLayout {
                        spacing: 14
                        Repeater {
                            model: ["wifi", "bluetooth"]
                            delegate: GlassCard {
                                required property string modelData
                                implicitHeight: 96
                                RowLayout {
                                    anchors.fill: parent; anchors.margins: 20; spacing: 14
                                    Island.IslandIcon { iconName: modelData === "wifi" ? "wifi" : "bluetooth"; width: 22; height: 22; Layout.preferredWidth: 22; Layout.preferredHeight: 22; tint: win.radios[modelData] === true ? "#ffffff" : Style.textTertiary }
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 3
                                        Label { text: modelData === "wifi" ? "Wi-Fi" : "Bluetooth"; color: Style.textPrimary; font.pixelSize: 16; font.weight: Font.DemiBold }
                                        MutedLabel { text: win.radioName(modelData) }
                                    }
                                    PillBtn {
                                        text: win.radios[modelData] === true ? "Açık" : "Kapalı"
                                        active: win.radios[modelData] === true
                                        enabled: typeof win.radios[modelData] === "boolean" && !(monitor && monitor.radioBusy)
                                        onClicked: if (monitor && typeof monitor.toggleRadio === "function") monitor.toggleRadio(modelData, !(win.radios[modelData] === true))
                                    }
                                }
                            }
                        }
                        MutedLabel { text: "Ağ parolaları ve gizli bağlantı alanları okunmaz." }
                        Item { Layout.fillHeight: true }
                    }

                    // =========================================================================
                    // PAGE 4: LOCAL AI (OLLAMA)
                    // =========================================================================
                    ColumnLayout {
                        spacing: 14
                        GlassCard {
                            implicitHeight: Math.max(180, aiCol.implicitHeight + 40)
                            ColumnLayout {
                                id: aiCol
                                anchors.fill: parent; anchors.margins: 20; spacing: 12
                                RowLayout {
                                    Layout.fillWidth: true
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 2
                                        Label { text: "Yerel Modeller (Ollama)"; color: Style.textPrimary; font.pixelSize: 16; font.weight: Font.DemiBold }
                                        MutedLabel { text: "127.0.0.1:11434 · Yüklü modeller" }
                                    }
                                    PillBtn { iconName: "reset"; text: "Modelleri yenile"; onClicked: if (monitor && typeof monitor.refreshModels === "function") monitor.refreshModels() }
                                }
                                RuleLine {}
                                Repeater {
                                    model: (monitor && monitor.models) ? monitor.models : []
                                    delegate: Label { required property string modelData; text: "•  " + modelData; color: Style.textPrimary; font.pixelSize: 14 }
                                }
                                MutedLabel { visible: !(monitor && monitor.models && monitor.models.length > 0); text: "Yüklü model listesi henüz alınamadı." }
                            }
                        }
                        Item { Layout.fillHeight: true }
                    }

                    // =========================================================================
                    // PAGE 5: MEDIA CENTER
                    // =========================================================================
                    MediaCenter {
                        id: mediaCenter
                        objectName: "mediaCenter"
                        standalone: win.mediaOnly
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        onControlCenterRequested: {
                            win.mediaOnly = false;
                            win.page = 0;
                        }
                    }
                }
            }
        }
    }
}
