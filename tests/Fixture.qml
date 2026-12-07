import QtQuick
import QtQuick.Window
import org.kde.notificationmanager as NM
import org.kde.plasma.private.mpris as MP
import "../com.arvin.dynamicisland/contents/ui/native" as Native
import "../com.arvin.dynamicisland/contents/ui"
Window {
 width: 700; height: 560; visible: true; color: "#19171f"
 QtObject {
  id: mock
  property string mediaDetailMode: "lyrics"
  property var mediaExtras: MediaExtrasBackend { player:mock.currentPlayer }
  property var timer: TimerBackend {}
  property var tools: Native.LinuxTools { helper: Qt.resolvedUrl("../com.arvin.dynamicisland/contents/code/linux_tools.py") }
  property var preferences: ({})
  function setting(key,fallback) { return preferences[key]===undefined ? fallback : preferences[key]; }
  function configureIsland() {}
  property real expandedWidth: setting("sizeMode",1)===0 ? 560 : setting("sizeMode",1)===2 ? setting("customExpandedWidth",640) : 640
  property bool reduceMotion: false
  property bool expanded: true
  property int activeTab: -1
  property real compactWidth: 200
  property real compactHeight: 46
  property bool islandVisible: false
  property bool hasAlert: false
  property string alertTitle: "Test"
  property string alertMessage: "Bildirim"
  property string alertIcon: "notifications"
  property string alertPicture: ""
  property bool alertIsPrivate: false
  property var audio: AudioBackend {}
  property var notifications: NM.Notifications { showExpired: true }
  property var mpris: MP.Mpris2Model {}
  property var currentPlayer: mpris.currentPlayer
  property bool hasMedia: !!currentPlayer
  property bool isPlaying: false
  property real homeMenuExtra: 0
  property bool wiredConnected: false
  property string wiredName: ""
  property string secondString: "00"
  function holdAlert() {}
  function releaseAlert() {}
  property bool dnd: false
  property bool isCallActive: false
  property var notificationArchive: Native.IslandData { sourceModel: mock.notifications }
  property int notifCount: notificationArchive.entries.length
  property int unreadCount: notificationArchive.unreadCount
  property var calendarData: notificationArchive.calendar
  property var assistant: AssistantBackend {}
  property var brightness: BrightnessBackend {}
  property var screenPower: Native.ScreenPower {}
  property bool indicatorActive: false
  property string indicatorIcon: "audio-volume-high"
  property string indicatorLabel: "Ses"
  property int indicatorValue: 50
  property int indicatorMaximum: 100
  property string shortDateString: "2 Kas"
  property bool compactSuppressed: false
  property string shortTimeString: "20:42"
  property string timeString: "20:42:00"
  property string dateString: "2 Kasım 2026"
  property string weatherTemp: "18°"
  property string weatherCity: "İstanbul"
  property string weatherDesc: "Parçalı Bulutlu"
  property string weatherIcon: "weather-clouds"
  property string weatherApparent: "17°"
  property string weatherMinMax: "14° / 20°"
  property string weatherHumidity: "%65"
  property string weatherWind: "12 km/h"
  property var forecastList: []
  property string launcherSeed: ""
  property int controlCenterDetachSeq: 0
  function openControlCenter() { controlCenterDetachSeq += 1; }
  function runOllama() {}
  function openTab(tab) { activeTab = tab; }
 }
 IslandScene { id: card; objectName: "scene"; anchors.horizontalCenter: parent.horizontalCenter; y: 20; rootItem: mock }
 function selectTab(tab) { mock.activeTab=tab; }
 function setPreferences(value) { mock.preferences=value; }
 function setOpen(value) { card.opened=value; }
}
