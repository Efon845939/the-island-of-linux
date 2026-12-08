"""Verify pull-down Control Center, side rail customization, borderless cards, Calendar Island, stationary sun icon, and NixOS support."""
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic")

from PySide6.QtCore import QObject, QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent, QQmlProperty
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


# 1. Verify main.xml & SettingsPage.qml schema parity
tree = ET.parse(PKG / "config/main.xml")
entries = {e.attrib["name"]: e.findtext("{*}default", "") for e in tree.getroot().findall(".//{*}entry")}
assert entries.get("pairControlCenterWithIsland") == "false", entries.get("pairControlCenterWithIsland")
for key in ("ccGroupOrder", "ccHiddenGroups", "ccHiddenTiles"):
    assert key in entries, f"Missing {key} in main.xml"

settings_txt = (PKG / "ui/SettingsPage.qml").read_text()
assert "property bool cfg_pairControlCenterWithIsland: false" in settings_txt
for key in ("ccGroupOrder", "ccHiddenGroups", "ccHiddenTiles"):
    assert f"property string cfg_{key}" in settings_txt, f"Missing cfg_{key} in SettingsPage.qml"

# 2. Verify main.qml swipe state contract (no auto-detach on 3-finger swipe down)
main_txt = (PKG / "ui/main.qml").read_text()
open_fn = re.search(r"function openIsland\(fromGesture\)\s*\{(.*?)\n    \}", main_txt, re.S)
assert open_fn, "openIsland function missing"
assert "controlCenterExpanded = false;" in open_fn.group(1)
assert '!fromGesture && root.setting("pairControlCenterWithIsland", false)' in open_fn.group(1)

gesture_fn = re.search(r"function gestureStep\([^)]*\)\s*\{(.*?)\n    \}", main_txt, re.S)
assert gesture_fn, "gestureStep function missing"
assert "triggerControlCenterDetach" not in gesture_fn.group(1)
assert "root.controlCenterExpanded = true;" in gesture_fn.group(1)
assert "root.controlCenterExpanded = false;" in gesture_fn.group(1)
assert "root.stepControlCenterGroup(" in gesture_fn.group(1)

# 3. Verify HomeView source hygiene (zero leftover 'Bitir' literal, no border on recording card bg)
hv_txt = (PKG / "ui/HomeView.qml").read_text()
assert '"Bitir"' not in hv_txt, "Hardcoded Turkish 'Bitir' found in HomeView.qml"

# 4. Verify flake.nix and install.sh NixOS support
flake_txt = (ROOT / "flake.nix").read_text()
for req in ("libislandglass.so", "nixosModules", "homeManagerModules", "devShells", "gpl3Plus"):
    assert req in flake_txt, f"Missing {req} in flake.nix"
install_txt = (ROOT / "install.sh").read_text()
assert "nixos)" in install_txt, "install.sh missing NixOS detection"

# 5. Live Offscreen QML verification (HomeView + SideRail + Customizer + Groups + CalendarHoverCard + WeatherGlyph)
msgs = []
qInstallMessageHandler(lambda k, c, m: msgs.append(str(m)))
app = QGuiApplication([])

qml = f"""
import QtQuick
import QtQuick.Window
import "{UI.as_uri()}" as Island

Window {{
    id: win
    width: 640; height: 560; visible: true
    color: "#111216"

    QtObject {{
        id: mockRoot
        property bool islandVisible: true
        property bool reduceMotion: true
        property int activeTab: -1
        property bool controlCenterExpanded: false
        property string controlCenterGroup: "home"
        property int controlCenterStepDir: 1
        property bool hasMedia: false
        property bool isPlaying: false
        property var currentPlayer: null
        property string effectiveArtUrl: ""
        property bool indicatorActive: false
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
        property bool gameContextActive: false
        property string shortTimeString: "14:25"
        property string secondString: "08"
        property string dateString: "Tue, Dec 8"
        property real homeMenuExtra: 0
        property string weatherCity: "Ankara"
        property string weatherTemp: "21°"
        property string weatherDesc: "Clear"
        property string weatherIcon: "weather-clear"
        property var forecastList: [
            {{ day: "Tue", fullDay: "Tuesday", temp: "21°", desc: "Clear", icon: "weather-clear", apparent: "21°", minMax: "12° / 22°", humidity: "35%", wind: "8 km/h", precipProb: 0 }}
        ]
        property var calendarData: ({{
            signedIn: true,
            events: [
                {{ id: "ev1", title: "Design Review", start: Date.now() + 1800000, end: Date.now() + 5400000, allDay: false, calendarName: "Work", color: "#0a84ff", location: "Room A", htmlLink: "" }}
            ]
        }})
        property var cfgMap: ({{
            uiLanguage: 1,
            ccGroupOrder: "home,media,connectivity,display,schedule",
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
        }}
        function toggleDnd() {{ dnd = !dnd; }}
        function configureIsland() {{}}
        function refreshRadios() {{}}
        function stopRecording() {{}}
        function openCalendarEvent(ev) {{ activeTab = 4; }}
        property var audio: QtObject {{
            property int percent: 65
            property bool muted: false
            property var sinks: []
            function setPercent(v) {{ percent = v; }}
            function toggleMute() {{ muted = !muted; }}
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

    Island.HomeView {{
        id: homeView
        objectName: "testHomeView"
        rootItem: mockRoot
        width: 540
        height: Math.max(300, implicitHeight)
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

engine = QQmlEngine()
engine.addImportPath(str(ROOT / "tests/offscreen/stubs"))
comp = QQmlComponent(engine)
comp.setData(qml.encode("utf-8"), QUrl.fromLocalFile(str(UI / "_verify_cc.qml")))
assert not comp.isError(), "\n".join(e.toString() for e in comp.errors())
win = comp.create()
assert win is not None
for _ in range(8):
    app.processEvents()

hv = find_child(win, "testHomeView")
mock_root = hv.property("rootItem")
assert hv is not None

# Check 5a: Clean Home (controlCenterExpanded == false)
hub_row = find_child(hv, "hubRow")
side_rail = find_child(hv, "controlCenterSideRail")
rec_bg = find_child(hv, "homeScreenRecordCardBg")
assert hub_row is not None and not hub_row.property("visible"), "Bottom IslandHub must stay hidden in clean Home"
assert side_rail is not None and not side_rail.property("visible"), "SideRail must stay hidden before swipe-down"
assert rec_bg is not None and float(QQmlProperty(rec_bg, "border.width").read()) == 0.0, "Screen record card must have borderless obsidian style"

# Check 5b: Pull-down Control Center (controlCenterExpanded == true)
mock_root.setProperty("controlCenterExpanded", True)
for _ in range(8):
    app.processEvents()

assert side_rail.property("visible") is True, "SideRail must appear in Control Center mode"
divider = find_child(hv, "ccSideRailDivider")
assert divider is not None and float(divider.property("width")) == 1.0, "Clean 1px vertical hairline divider missing"
for g_id in ("home", "media", "connectivity", "display", "schedule"):
    tab_btn = find_child(side_rail, f"ccGroupTab_{g_id}")
    assert tab_btn is not None and tab_btn.property("visible"), f"Missing side group tab {g_id}"
assert find_child(side_rail, "ccSideShortcut_3") is not None, "Weather shortcut missing inside SideRail"
assert find_child(side_rail, "ccSideShortcut_4") is not None, "Calendar shortcut missing inside SideRail"

# Verify bidirectional 3-finger horizontal group switch via controlCenterGroup
mock_root.setProperty("controlCenterStepDir", 1)
mock_root.setProperty("controlCenterGroup", "media")
for _ in range(10):
    app.processEvents()
assert str(hv.property("displayedGroup")) == "media", "3-finger group switch did not update displayedGroup"
media_pane = find_child(hv, "ccGroupMediaPane")
assert media_pane is not None and media_pane.property("visible") is True

# Verify side rail click switching
hv.selectControlGroup("connectivity")
for _ in range(8):
    app.processEvents()
conn_pane = find_child(hv, "ccGroupConnectivityPane")
assert conn_pane is not None and conn_pane.property("visible") is True

hv.selectControlGroup("display")
for _ in range(8):
    app.processEvents()
disp_pane = find_child(hv, "ccGroupDisplayPane")
assert disp_pane is not None and disp_pane.property("visible") is True

hv.selectControlGroup("schedule")
for _ in range(8):
    app.processEvents()
sched_pane = find_child(hv, "ccGroupSchedulePane")
assert sched_pane is not None and sched_pane.property("visible") is True

# Verify Customize toggle and tile hiding
hv.toggleCustomizeMode()
for _ in range(8):
    app.processEvents()
cust_pane = find_child(hv, "ccCustomizerPane")
assert cust_pane is not None and cust_pane.property("visible") is True

hv.selectControlGroup("home")
for _ in range(8):
    app.processEvents()
mock_root.setSetting("ccHiddenTiles", "wifi")
hv.setProperty("_ccRev", int(hv.property("_ccRev")) + 1)
for _ in range(6):
    app.processEvents()
assert hv.tileVisible("wifi") is False and hv.tileVisible("bluetooth") is True

# Check 5c: CalendarHoverCard expanded two-pane Calendar Island
cal_hover = find_child(win, "testCalHover")
assert cal_hover is not None
assert int(cal_hover.property("cardWidth")) == 484
hover_win = cal_hover.property("_hoverWindow")
assert hover_win is not None
cal_surface = find_child(hover_win, "calendarSatelliteHoverSurface")
assert cal_surface is not None and float(QQmlProperty(cal_surface, "border.width").read()) == 0.0
open_full_btn = find_child(hover_win, "calHoverOpenFullBtn")
assert open_full_btn is not None
mock_root.setProperty("activeTab", -1)
open_full_btn.clicked.emit()
for _ in range(4):
    app.processEvents()
assert int(mock_root.property("activeTab")) == 4, "Open full calendar button must route to Calendar tab 4"

# Check 5d: WeatherGlyph stationary solid sun
sun = find_child(win, "testSunGlyph")
assert sun is not None
assert bool(sun.property("timerRunning")) is False, "Clear weather must not spin continuous animation timer"
glyph_txt = (PKG / "ui/WeatherGlyph.qml").read_text()
assert "drawSun(12, 12, 4.9, 10.1, 0, 8)" in glyph_txt
assert "createRadialGradient" in glyph_txt

fatal = [m for m in msgs if any(k in m for k in ("ReferenceError", "TypeError", "SyntaxError", "Unable to assign", "Cannot assign", "polish()", "Cannot anchor", "Binding loop"))]
assert not fatal, "QML runtime errors:\n" + "\n".join(fatal)

print("Control Center, Side Rail Customization, Borderless Cards, Calendar Island, Sun Glyph, and NixOS checks PASSED.")
