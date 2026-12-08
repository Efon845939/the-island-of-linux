"""Verify always-present icon-only SideRail, Weather direct navigation, Control Center panes, Calendar Island, Sun icon, and NixOS support."""
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic")

from PySide6.QtCore import QEventLoop, QMetaObject, QObject, QTimer, QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlProperty
from PySide6.QtQuick import QQuickItem

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "com.arvin.dynamicisland/contents"
UI = PKG / "ui"

_tmp_ui_ctx = None
if not (UI / "native/libislandglass.so").exists():
    _tmp_ui_ctx = tempfile.TemporaryDirectory()
    _sb = Path(_tmp_ui_ctx.name) / "ui"
    shutil.copytree(UI, _sb, ignore=shutil.ignore_patterns("native"))
    shutil.copytree(ROOT / "tests/offscreen/native_stub", _sb / "native")
    UI = _sb


def find_child(root_obj, obj_name):
    if root_obj is None:
        return None
    if root_obj.objectName() == obj_name:
        return root_obj
    direct = root_obj.findChild(QObject, obj_name)
    if direct is not None:
        return direct
    if hasattr(root_obj, "contentItem") and root_obj.contentItem() is not None:
        found = find_child(root_obj.contentItem(), obj_name)
        if found is not None:
            return found
    if hasattr(root_obj, "childItems"):
        for ch in root_obj.childItems():
            found = find_child(ch, obj_name)
            if found is not None:
                return found
    return None


def find_all(root_obj, cls_name):
    out = []
    if root_obj is None:
        return out
    if root_obj.metaObject().className().startswith(cls_name):
        out.append(root_obj)
    if hasattr(root_obj, "childItems"):
        for ch in root_obj.childItems():
            out.extend(find_all(ch, cls_name))
    return out


# 1. Verify main.xml & SettingsPage.qml schema parity
tree = ET.parse(PKG / "config/main.xml")
entries = {e.attrib["name"]: e.findtext("{*}default", "") for e in tree.getroot().findall(".//{*}entry")}
assert entries.get("pairControlCenterWithIsland") == "false", entries.get("pairControlCenterWithIsland")
expected_order = "home,connectivity,display,media,sound,weather,calendar,ai,tools,game"
assert entries.get("ccGroupOrder") == expected_order, entries.get("ccGroupOrder")
for key in ("ccGroupOrder", "ccHiddenGroups", "ccHiddenTiles"):
    assert key in entries, f"Missing {key} in main.xml"

settings_txt = (PKG / "ui/SettingsPage.qml").read_text()
assert "property bool cfg_pairControlCenterWithIsland: false" in settings_txt
assert f'property string cfg_ccGroupOrder: "{expected_order}"' in settings_txt
for key in ("ccGroupOrder", "ccHiddenGroups", "ccHiddenTiles"):
    assert f"property string cfg_{key}" in settings_txt, f"Missing cfg_{key} in SettingsPage.qml"

# 2. Verify main.qml swipe & always-on sidebar contracts
main_txt = (PKG / "ui/main.qml").read_text()
open_fn = re.search(r"function openIsland\(fromGesture\)\s*\{(.*?)\n    \}", main_txt, re.S)
assert open_fn, "openIsland function missing"
assert "controlCenterExpanded = true;" in open_fn.group(1)
assert '!fromGesture && root.setting("pairControlCenterWithIsland", false)' in open_fn.group(1)

gesture_fn = re.search(r"function gestureStep\([^)]*\)\s*\{(.*?)\n    \}", main_txt, re.S)
assert gesture_fn, "gestureStep function missing"
assert "triggerControlCenterDetach" not in gesture_fn.group(1)
assert "root.stepControlCenterGroup(" in gesture_fn.group(1)
assert "selectSidebarEntry(" in main_txt

# Verify IslandWindow never unmaps/remaps open dialog on wantsKeyboard false transitions
win_txt = (PKG / "ui/IslandWindow.qml").read_text()
assert "if (!wantsKeyboard && scene.opened) return;" in win_txt

# Verify ControlCenterSideRail uses zero QQC2 ToolTip child popup windows
rail_txt = (PKG / "ui/ControlCenterSideRail.qml").read_text()
assert "QQC2.ToolTip." not in rail_txt, "SideRail must use in-scene hover badge instead of QQC2 ToolTip popups"

# 3. Verify HomeView hygiene (zero 'Bitir', borderless record card)
hv_txt = (PKG / "ui/HomeView.qml").read_text()
assert '"Bitir"' not in hv_txt, "Hardcoded Turkish 'Bitir' found in HomeView.qml"

# 4. Verify flake.nix and install.sh NixOS support
flake_txt = (ROOT / "flake.nix").read_text()
for req in ("libislandglass.so", "nixosModules", "homeManagerModules", "devShells", "gpl3Plus"):
    assert req in flake_txt, f"Missing {req} in flake.nix"
install_txt = (ROOT / "install.sh").read_text()
assert "nixos)" in install_txt, "install.sh missing NixOS detection"

# 5. Live Offscreen QML verification with full IslandScene + persistent SideRail + Weather direct click
msgs = []
qInstallMessageHandler(lambda k, c, m: msgs.append(str(m)))
app = QGuiApplication([])

qml = f"""
import QtQuick
import QtQuick.Window
import "{UI.as_uri()}" as Island
import "{(UI / 'native').as_uri()}" as Native

Window {{
    id: win
    width: 780; height: 640; visible: true
    color: "#111216"

    QtObject {{
        id: mockRoot
        property bool islandVisible: true
        property bool reduceMotion: false
        property bool metaOpened: false
        property int activeTab: -1
        property bool controlCenterExpanded: true
        property string controlCenterGroup: "home"
        property int controlCenterStepDir: 1
        property bool controlCenterCustomize: false
        property int ccRevision: 0
        property real expandedWidth: 540
        property real compactWidth: 200
        property real compactHeight: 38
        property real islandScale: 1
        property real homeMenuExtra: 0
        property string launcherSeed: ""
        property bool hasMedia: false
        property bool isPlaying: false
        property var currentPlayer: null
        property string effectiveArtUrl: ""
        property bool indicatorActive: false
        property bool gameContextActive: false
        property bool wiredConnected: false
        property var radioState: ({{ wifi: true, bluetooth: false }})
        property var radioQueue: ({{}})
        property var radioErrors: ({{}})
        property var radioNames: ({{ wifi: "Office", bluetooth: "" }})
        property string radioPending: ""
        property int unreadCount: 0
        property var laptopBattery: ({{ level: 82, status: "Discharging" }})
        property bool screenRecording: true
        property bool meetingRecordingActive: false
        property bool dnd: false
        property bool manualGameMode: false
        property string shortTimeString: "14:25"
        property string shortDateString: "Tue, Dec 8"
        property string secondString: "08"
        property string dateString: "Tue, Dec 8"
        property string weatherCity: "Ankara"
        property string weatherTemp: "21°"
        property string weatherDesc: "Clear"
        property string weatherIcon: "weather-clear"
        property string weatherApparent: "20°"
        property string weatherMinMax: "12° / 22°"
        property string weatherHumidity: "%35"
        property string weatherWind: "8 km/h"
        property int weatherPrecipProb: 0
        property bool weatherAutoLocation: true
        property string mediaDetailMode: "lyrics"
        property var forecastList: [
            {{ day: "Today", fullDay: "Today · Dec 8", temp: "21°", desc: "Clear", icon: "weather-clear", apparent: "20°", minMax: "12° / 22°", humidity: "%35", wind: "8 km/h", precipProb: 0 }},
            {{ day: "Wed", fullDay: "Wed · Dec 9", temp: "19°", desc: "Clouds", icon: "weather-clouds", apparent: "18°", minMax: "11° / 19°", humidity: "%45", wind: "12 km/h", precipProb: 20 }}
        ]
        property var calendarData: ({{
            signedIn: true,
            events: [
                {{ id: "ev1", title: "Design Review", start: Date.now() + 1800000, end: Date.now() + 5400000, allDay: false, calendarName: "Work", color: "#0a84ff", location: "Room A", htmlLink: "" }}
            ]
        }})
        property var notificationArchive: Native.IslandData {{}}
        property var assistant: QtObject {{
            property bool busy: false
            property bool holdOpen: false
            property var messages: []
            property string model: "qwen3.5:4b"
            property var models: ["qwen3.5:4b"]
            property var pendingRepair: null
            property var pendingEdit: null
        }}
        property var tools: Native.LinuxTools {{}}
        property var timer: QtObject {{ property bool running: false; property int remaining: 0 }}
        property var cfgMap: ({{
            uiLanguage: 1,
            ccGroupOrder: "{expected_order}",
            ccHiddenGroups: "",
            ccHiddenTiles: "",
            showVolumeControl: true,
            showBrightnessControl: true,
            showSystemMeter: true,
            showClock: true,
            showDate: true
        }})
        function setting(k, d) {{
            return cfgMap[k] !== undefined ? cfgMap[k] : d;
        }}
        function setSetting(k, v) {{
            var next = Object.assign({{}}, cfgMap);
            next[k] = v;
            cfgMap = next;
            ccRevision += 1;
        }}
        function selectSidebarEntry(id, tabId) {{
            var targetTab = Number(tabId);
            controlCenterCustomize = false;
            controlCenterExpanded = true;
            if (targetTab >= 0) {{
                controlCenterGroup = id;
                activeTab = targetTab;
            }} else {{
                controlCenterGroup = String(id || "home");
                if (activeTab !== -1) activeTab = -1;
            }}
        }}
        function toggleControlCenterCustomize() {{
            controlCenterExpanded = true;
            if (activeTab !== -1) {{
                controlCenterCustomize = true;
                activeTab = -1;
            }} else {{
                controlCenterCustomize = !controlCenterCustomize;
            }}
        }}
        function toggleDnd() {{ dnd = !dnd; }}
        function configureIsland() {{}}
        function refreshRadios() {{}}
        function stopRecording() {{}}
        function fetchWeather() {{}}
        function openCalendarEvent(ev) {{ activeTab = 4; }}
        function closeIsland() {{}}
        property var audio: QtObject {{
            property int percent: 65
            property bool muted: false
            property bool available: true
            property var sinks: []
            property var streams: []
            property string description: "Speakers"
            function setPercent(v) {{ percent = v; }}
            function toggleMute() {{ muted = !muted; }}
            function refreshAppList() {{}}
        }}
        property var brightness: QtObject {{
            property bool available: true
            property int percent: 75
            function setPercent(v) {{ percent = v; }}
        }}
        property var keyboardBrightness: QtObject {{
            property bool available: false
            property int percent: 0
        }}
        property var screenPower: QtObject {{
            property bool available: true
            property bool off: false
            function toggle() {{ off = !off; }}
        }}
    }}

    QtObject {{
        id: mockSat
        property bool permitted: true
        property bool surfaceBlocked: false
        property bool capsuleHovered: false
        property rect effDisplay: Qt.rect(0, 0, 1920, 1080)
        property bool placeRight: true
        property real targetX: 600
        property real targetY: 10
        property real capsuleWidth: 160
        property real capsuleHeight: 34
        function showEvent() {{ mockRoot.activeTab = 4; }}
    }}

    QtObject {{
        id: mockAgenda
        property bool hasEvent: true
        property string title: "Design Review"
        property string countdown: "in 30m"
        property string timeRange: "14:55 – 15:55"
        property double startMs: mockRoot.calendarData.events[0].start
        property double endMs: mockRoot.calendarData.events[0].end
        property real progress: 0.0
        property bool ongoing: false
        property string locationText: "Room A"
        property string descriptionText: ""
        property string meetingUrl: ""
        property color accentColor: "#0a84ff"
    }}

    Island.IslandScene {{
        id: scene
        objectName: "testScene"
        anchors.fill: parent
        rootItem: mockRoot
        opened: true
        nativeGlass: true
    }}

    Island.CalendarHoverCard {{
        id: calHover
        objectName: "testCalHover"
        rootItem: mockRoot
        satellite: mockSat
        agenda: mockAgenda
    }}

    Island.WeatherGlyph {{
        id: sunGlyph
        objectName: "testSunGlyph"
        iconName: "weather-clear"
        animated: true
        width: 48; height: 48
    }}
}}
"""


def wait_ms(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


engine = QQmlEngine()
engine.addImportPath(str(ROOT / "tests/offscreen/stubs"))
comp = QQmlComponent(engine)
comp.setData(qml.encode("utf-8"), QUrl.fromLocalFile(str(UI / "_verify_cc.qml")))
assert not comp.isError(), "\n".join(e.toString() for e in comp.errors())
win = comp.create()
assert win is not None
wait_ms(220)

scene = find_child(win, "testScene")
assert scene is not None
mock_root = scene.property("rootItem")
scene.reserveForIsland()
wait_ms(120)

# Check 5a: Always-visible flush icon-only SideRail on opened Island
side_rail = find_child(scene, "controlCenterSideRail")
divider = find_child(scene, "ccSideRailDivider")
assert side_rail is not None and side_rail.property("visible") is True, "SideRail must always be visible on open Island"
assert divider is not None and float(divider.property("width")) == 1.0, "Clean 1px vertical hairline divider missing"
assert float(scene.property("ccSideExtra")) == 62.0

# Zero duplicate icons & pure icon-only rail buttons (no permanent Text labels inside rail tabs)
for g_id in ("home", "connectivity", "display", "media", "sound", "weather", "calendar", "ai", "tools"):
    tab_btn = find_child(side_rail, f"ccGroupTab_{g_id}")
    assert tab_btn is not None and tab_btn.property("visible"), f"Missing side tab {g_id}"
    texts = find_all(tab_btn, "QQuickText")
    assert not texts, f"Sidebar button {g_id} must be icon-only, found text nodes: {texts}"

assert find_child(side_rail, "ccCustomizeButton") is not None
assert find_child(side_rail, "ccSettingsButton") is not None

# Check 5b: Icon-only quick dock buttons & borderless record card in HomeView
for qbtn_name in ("ccDndButton", "ccGameModeButton", "ccQuickRecordButton"):
    qb = find_child(scene, qbtn_name)
    assert qb is not None and qb.property("visible") is True, f"Missing {qbtn_name}"
    assert not find_all(qb, "QQuickText"), f"Quick toggle {qbtn_name} must be icon-only"

rec_bg = find_child(scene, "homeScreenRecordCardBg")
assert rec_bg is not None and float(QQmlProperty(rec_bg, "border.width").read()) == 0.0

# Check 5c: Click Weather directly via sidebar -> must open Weather (tab 3), NEVER close/reopen/bounce Home!
w_before = float(scene.property("expandedWidth"))
weather_btn = find_child(side_rail, "ccGroupTab_weather")
QMetaObject.invokeMethod(weather_btn, "clicked")
wait_ms(320)

assert int(mock_root.property("activeTab")) == 3, f"Expected activeTab=3, got {mock_root.property('activeTab')}"
assert int(scene.property("shownTab")) == 3, f"Expected shownTab=3, got {scene.property('shownTab')}"
assert scene.property("opened") is True, "Scene closed unexpectedly when opening Weather!"
assert scene.property("sidebarVisible") is True, "SideRail vanished on Weather view!"
assert float(scene.property("expandedWidth")) == w_before, "Island width shrank under sidebar cursor!"
assert float(scene.property("contentHeight")) >= float(scene.property("railMinHeight")), "Island height dropped below SideRail!"
w_city = find_child(scene, "weatherHeroCity")
assert w_city is not None and str(w_city.property("text")) == "Ankara"

# Check 5d: Navigate Calendar -> Connectivity -> Display -> Media -> Customize -> Home via sidebar clicks
cal_btn = find_child(side_rail, "ccGroupTab_calendar")
QMetaObject.invokeMethod(cal_btn, "clicked")
wait_ms(260)
assert int(scene.property("shownTab")) == 4

conn_btn = find_child(side_rail, "ccGroupTab_connectivity")
QMetaObject.invokeMethod(conn_btn, "clicked")
wait_ms(320)
assert int(scene.property("shownTab")) == -1
assert str(mock_root.property("controlCenterGroup")) == "connectivity"
conn_pane = find_child(scene, "ccGroupConnectivityPane")
assert conn_pane is not None and conn_pane.property("visible") is True

disp_btn = find_child(side_rail, "ccGroupTab_display")
QMetaObject.invokeMethod(disp_btn, "clicked")
wait_ms(320)
disp_pane = find_child(scene, "ccGroupDisplayPane")
assert disp_pane is not None and disp_pane.property("visible") is True

media_btn = find_child(side_rail, "ccGroupTab_media")
QMetaObject.invokeMethod(media_btn, "clicked")
wait_ms(320)
media_pane = find_child(scene, "ccGroupMediaPane")
assert media_pane is not None and media_pane.property("visible") is True

cust_btn = find_child(side_rail, "ccCustomizeButton")
QMetaObject.invokeMethod(cust_btn, "clicked")
wait_ms(320)
cust_pane = find_child(scene, "ccCustomizerPane")
assert cust_pane is not None and cust_pane.property("visible") is True

home_btn = find_child(side_rail, "ccGroupTab_home")
QMetaObject.invokeMethod(home_btn, "clicked")
wait_ms(320)
assert int(scene.property("shownTab")) == -1
assert str(mock_root.property("controlCenterGroup")) == "home"

# Check 5e: CalendarHoverCard expanded two-pane Calendar Island
cal_hover = find_child(win, "testCalHover")
assert cal_hover is not None and int(cal_hover.property("cardWidth")) == 484
hover_win = cal_hover.property("_hoverWindow")
open_full_btn = find_child(hover_win, "calHoverOpenFullBtn")
assert open_full_btn is not None
open_full_btn.clicked.emit()
wait_ms(50)
assert int(mock_root.property("activeTab")) == 4

# Check 5f: WeatherGlyph stationary solid sun
sun = find_child(win, "testSunGlyph")
assert sun is not None and bool(sun.property("timerRunning")) is False

fatal = [m for m in msgs if any(k in m for k in ("ReferenceError", "TypeError", "SyntaxError", "Unable to assign", "Cannot assign", "polish()", "Cannot anchor", "Binding loop"))]
assert not fatal, "QML runtime errors:\n" + "\n".join(fatal)

print("Always-On Icon SideRail, Direct Weather Navigation, Home & Control Center Panes, Calendar Island, Sun Glyph, and NixOS checks PASSED.")
