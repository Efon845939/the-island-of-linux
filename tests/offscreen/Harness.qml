import QtQuick
import QtQuick.Window
import "ui"
import "ui/native" as Native
import "ui/native/Fixtures.js" as Fixtures
Window {
 id: win; width: 640; height: 660; visible: true
 Image { anchors.fill: parent; source: "wall.png"; fillMode: Image.PreserveAspectCrop }
 CompactMetrics {
  id: metrics
  fontScale: mock.setting("fontScale",115); showClock: mock.setting("showClock",true); showDate: mock.setting("showDate",true)
  dateText: mock.shortDateString; leaf: mock.powerSaver; busy: mock.assistant.busy; dots: mock.pillDots; minIdle: mock.setting("idleWidth",150)
 }
 QtObject {
  id: mock
  property var preferences: ({ sizeMode: 0, outlineEnabled: false })
  function setting(key,fallback) { return preferences[key]===undefined ? fallback : preferences[key]; }
  function configureIsland() {} function closeIsland() { closeCount++; } function openIsland() {} function hoverIsland(i) {}
  // App search opened from the keyboard (main.qml openLauncher): keys typed before the field has focus.
  property string launcherSeed: ""; property bool launcherEnterPending: false; property int launcherFocusRequest: 0; property int closeCount: 0
  function holdAlert() {} function releaseAlert() {} function triggerAlert() {} function runOllama() {}
  function openTab(tab) { activeTab = tab; }
  property real expandedWidth: setting("sizeMode",1)===0 ? 480 : 540
  property real islandScale: 1
  property bool reduceMotion: !win.animate
  property int activeTab: -1
  // Same arithmetic as main.qml (CompactMetrics.qml is the shared source of the idle / rest widths).
  property bool pillResting: false
  property bool cameraActive: false
  property bool micActive: false
  readonly property bool unreadDot: setting("showUnread",true) && unreadCount > 0
  readonly property bool cameraDot: setting("showPrivacyDots",true) && cameraActive
  readonly property bool microphoneDot: setting("showPrivacyDots",true) && micActive
  readonly property bool pillWeather: !!weatherIcon
  property bool screenRecording: false
  property bool screenStoppable: true
  property int stopRecordingCalls: 0
  function stopRecording() { stopRecordingCalls++; }
  readonly property bool recordingDot: setting("showPrivacyDots",true) && screenRecording
  readonly property int pillDots: (unreadDot ? 1 : 0) + (cameraDot ? 1 : 0) + (microphoneDot ? 1 : 0) + (recordingDot ? 1 : 0)
  property real compactWidth: indicatorActive ? 340 : hasAlert ? 390 : isPlaying && setting("showMedia",true) ? setting("mediaWidth",360) + metrics.extras : (pillResting ? metrics.restWidth : metrics.idleWidth)
  property real compactHeight: 40
  property bool compactSuppressed: false
  property bool islandVisible: true
  property bool hasAlert: true
  property string alertTitle: "Google Chrome"
  property string alertMessage: "2.ÇEKİM \"BİR FİKRİN Mİ VAR?\" YARIŞMACILARI: bu çok uzun bir bildirim metni, üzerine gelince tamamı görünmeli çünkü kullanıcı sadece o bildirimin büyümesini istiyor ve bu satır uzadıkça alan da uzamalı."
  property string alertIcon: "notifications"
  property string alertPicture: ""
  property bool alertIsPrivate: false
  property var audio: QtObject { property bool muted: false; property int percent: 100; property bool available: true; property int revision: 0; property int sourceRevision: 0; property var sink: null; property var source: null; property var sinks: []; property var streams: []; property string sinkDescription: "SteelSeries Arctis 9"; property string description: ""; function toggleMute(){} function setPercent(p){} function showFeedback(){} function routeStream(){} }
  property var currentPlayer: QtObject { property string track: "Parça"; property string artist: "Sanatçı"; property string identity: "x"; property string artUrl: ""; property int length: 100; property int position: 30; property bool canSeek: true; property bool canControl: true; property bool canPause: true; property bool canGoNext: true; property bool canGoPrevious: true; function updatePosition(){} }
  property bool hasMedia: true
  property bool isPlaying: win.playing
  property bool dnd: false
  property var notificationArchive: Native.IslandData {}
  property int notifCount: 1
  property int unreadCount: 2
  property var calendarData: ({ updatedAt: "2026-11-02T20:00:00", events: [ { id:"1", title:"Kimya Dersi", start:"2026-11-06T18:00:00", end:"2026-11-06T19:00:00" }, { id:"2", title:"Iman Gadzhi AI Income Challenge (Etkinlik Süreci)", start:"2026-11-07T00:00:00", end:"2026-11-08T00:00:00", allDay:true } ] })
  property var assistant: QtObject { property bool busy: false; property bool holdOpen: false; property var messages: []; property string model: "x"; property var models: ["x"]; property bool modelSeesImages: false; property string status: ""; property string error: ""; property string note: ""; property string response: ""; property var pendingRepair: null; property var pendingEdit: null; property bool filesOpen: true; property var fileRoots: ["/home/user/Notlar"]; property bool autonomousMode: false; property bool repairing: false; property string repairMessage: ""; property bool repairStarted: false; property bool capturing: false; property var attachment: null; property bool waitingTool: false; property bool composing: false; property bool loadingModel: false; property bool warming: false; property string chatId: "c2"; property var chats: win.chatFixture; property string serverId: "ollama"; property string serverName: "Ollama"; property bool detecting: false; property var servers: win.serverFixture; function selectServer(id){ console.log("ACT selectServer", id) } function detectServers(){} function pickModelByUser(name){ model = name } function refresh(){} function send(){} function cancel(){} function clear(){} function toggleAutonomous(){ autonomousMode = !autonomousMode } function openTerminal(){} function newChat(){ console.log("ACT newChat") } function openChat(id){ console.log("ACT openChat", id); chatId = id } function deleteChat(id){ console.log("ACT deleteChat", id) } }
  property var brightness: QtObject { property int percent: 30; property bool available: true; function setPercent(p){} }
  property var screenPower: Native.ScreenPower {}
  property var tools: Native.LinuxTools {}
  property var timer: QtObject { property bool running: false; property int remaining: 0; function start(s){} function stop(){} }
  property var mediaExtras: QtObject { property string lyrics: ""; property var queue: [] }
  property string mediaDetailMode: "lyrics"
  property string toolsSection: ""
  property bool indicatorActive: false
  property string indicatorIcon: "audio-volume-high"
  property string indicatorLabel: "Ses"
  property int indicatorValue: 50
  property int indicatorMaximum: 100
  property string shortDateString: "5 Kas"
  property string shortTimeString: "17:44"
  property string secondString: "27"
  property string timeString: "17:44:27"
  property string dateString: "5 Kasım 2026, Perşembe"
  property string weatherTemp: "18°"; property string weatherCity: "İstanbul"; property string weatherDesc: "Parçalı Bulutlu"; property string weatherIcon: "weather-clouds"; property string weatherApparent: "17°"; property string weatherMinMax: "14° / 20°"; property string weatherHumidity: "%65"; property string weatherWind: "12 km/h"; property var forecastList: []
  property var radioState: ({ wifi: true, bluetooth: true })
  property var radioQueue: ({}); property string radioPending: ""; property var radioErrors: ({}); property var radioNames: ({ wifi: "FiberHome_5G", bluetooth: "" })
  property real homeMenuExtra: 0; property bool powerSaver: powerControls.profiles.activeProfile === "power-saver"; property var powerControls: QtObject { property var inhibition: QtObject { property bool isManuallyInhibited: true; function inhibit(r) { console.log("ACT inhibit", r); isManuallyInhibited = true } function uninhibit() { isManuallyInhibited = false } } property var profiles: QtObject { property bool isPowerProfileDaemonInstalled: true; property var profiles: ["performance","balanced","power-saver"]; property string activeProfile: "power-saver"; property bool stuck: false; property string profileError: ""; function setProfile(p) { console.log("ACT setProfile", p); if (!stuck) activeProfile = p } } } property bool wiredConnected: true; property string wiredName: "Kablolu bağlantı 1"
  property var laptopBattery: ({ level: 57, status: "Charging" })
  function refreshRadios(w) {} function setRadio(t,e) { console.log("SETRADIO",t,e); }
 }
 IslandScene { id: card; objectName: "scene"; anchors.horizontalCenter: parent.horizontalCenter; y: 0; openInset: 10; pillInset: 3; rootItem: mock; nativeGlass: true }
 DynamicPill { objectName: "pill"; rootItem: mock; anchors.horizontalCenter: parent.horizontalCenter; y: 610; width: 400; height: 44 }
 readonly property double now: Date.now()
 // Picker fixture: Ollama and LM Studio answer, llama.cpp does not, Jan runs but wants its key.
property var serverFixture: [
  { id: "ollama", name: "Ollama", port: 11434, kind: "ollama", checked: true, up: true, models: ["qwen3.5:4b", "llama3.2:latest"] },
  { id: "llamacpp", name: "llama.cpp", port: 8080, kind: "openai", checked: true, up: false, models: [] },
  { id: "lmstudio", name: "LM Studio", port: 1234, kind: "openai", checked: true, up: true, models: ["qwen2.5-7b-instruct"] },
  { id: "jan", name: "Jan", port: 1337, kind: "openai", checked: true, up: true, needsKey: true, models: [] } ]
property var chatFixture: [
  { id: "c1", title: "Okul Wi-Fi'ına neden bağlanamıyorum?", model: "qwen3.5:4b", updated: now - 15*60000, count: 6 },
  { id: "c2", title: "Notlar klasöründeki alışveriş listesini güncelle", model: "qwen3.5:4b", updated: now - 3*3600000, count: 4 },
  { id: "c3", title: "Bu ekran görüntüsündeki hata ne demek? Uzun bir başlık, satır sonunda kısalmalı", model: "qwen3.5:4b", updated: now - 26*3600000, count: 2 },
  { id: "c4", title: "Kimya ödevi için mol hesabı", model: "qwen2.5-7b-instruct", server: "lmstudio", updated: now - 9*86400000, count: 8 } ]
 property bool animate: false
 property bool playing: false
 property alias root: mock
 function setTab(tab) { mock.activeTab = tab; }
 function setOpen(v) { card.opened = v; }
 function setPrefs(v) { mock.preferences = v; }
 function setAlert(a, e) { card.alertOnly = a; card.alertExpanded = e; }
 function setEdit(v) { mock.assistant.pendingEdit = v; }
 function setWired(v) { mock.wiredConnected = v; }
 // Power scenarios: Plasma profile, sysfs charger state, platform profile and fan RPM.
 function setPower(profile, charge, level, threshold, platform, cpuRpm, gpuRpm) {
  mock.powerControls.profiles.activeProfile = profile;
  const status = charge === "charging" ? "Charging" : charge === "plugged" ? "Not charging" : "Discharging";
  Fixtures.power = { state: { ac: charge !== "battery", charge: charge, level: level, status: status, threshold: threshold },
                     platformProfile: platform, platformChoices: ["quiet", "balanced", "performance"],
                     fans: [ { label: "İşlemci", rpm: cpuRpm }, { label: "Ekran kartı", rpm: gpuRpm } ] };
  mock.laptopBattery = { level: level, status: status };
 }
 // Closed pill in idle mode (width from CompactMetrics, like main.qml); rest = the narrow clock-only form.
 function setIdlePill() { card.alertOnly = false; mock.hasAlert = false; mock.indicatorActive = false; mock.pillResting = false; }
 function setRest(v) { mock.pillResting = v; }
 function setDots(camera, mic) { mock.cameraActive = camera; mock.micActive = mic; }
 function setIndicator(v) { mock.indicatorActive = v; }
}
