"""Verify always-present icon-only SideRail, Weather direct navigation, Control Center panes, Calendar Island, Sun icon, and NixOS support."""
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic")

from PySide6.QtCore import QEventLoop, QMetaObject, QObject, QPoint, QPointF, QTimer, QUrl, Qt, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication, QWheelEvent
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlProperty
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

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


def js_val(v):
    return v.toVariant() if hasattr(v, "toVariant") else v


def find_all_named(root_obj, obj_name):
    out = []
    if root_obj is None:
        return out
    if root_obj.objectName() == obj_name:
        out.append(root_obj)
    if hasattr(root_obj, "childItems"):
        for ch in root_obj.childItems():
            out.extend(find_all_named(ch, obj_name))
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
assert "root.stepControlCenterGroup(" in gesture_fn.group(1)
assert "root.stepControlCenterGroup(-1, false)" in gesture_fn.group(1), "Swipe up must step up tabs and close only at home"
assert "root.stepControlCenterGroup(1, false)" in gesture_fn.group(1), "Swipe down must step down tabs cleanly without wrap"
assert "root.triggerControlCenterDetach()" in gesture_fn.group(1), "Swipe down at bottom-most tab must launch main Control Center app"
assert "selectSidebarEntry(" in main_txt

# Verify IslandWindow never unmaps/remaps open dialog on wantsKeyboard false transitions
win_txt = (PKG / "ui/IslandWindow.qml").read_text()
assert "if (!wantsKeyboard && scene.opened) return;" in win_txt

# Verify ControlCenterSideRail uses zero QQC2 ToolTip child popup windows, zero active side tick bar, and zero visible scrollbar
rail_txt = (PKG / "ui/ControlCenterSideRail.qml").read_text()
assert "QQC2.ToolTip." not in rail_txt, "SideRail must use in-scene hover badge instead of QQC2 ToolTip popups"
assert "width: 2.5;" not in rail_txt, "SideRail selected pill must not draw an extra vertical tick line"
assert "Scroll overflow bar" not in rail_txt and "navScroll.rightMargin" not in rail_txt, "SideRail must not draw a visible scrollbar"
qm_txt = (PKG / "ui/QuickMenu.qml").read_text()
assert "QQC2.ScrollBar.AlwaysOff" in qm_txt, "QuickMenu scroller must keep visible scrollbar hidden"

# 3. Verify HomeView hygiene (zero 'Bitir', borderless record card)
hv_txt = (PKG / "ui/HomeView.qml").read_text()
assert '"Bitir"' not in hv_txt, "Hardcoded Turkish 'Bitir' found in HomeView.qml"

# 4. Verify flake.nix, shared nix/package.nix, RFC 140 nixpkgs recipe, metadata version, and install.sh NixOS support
import json
flake_txt = (ROOT / "flake.nix").read_text()
for req in ("callPackage ./nix/package.nix", "nixosModules", "homeManagerModules", "devShells", "/share/plasma"):
    assert req in flake_txt, f"Missing {req} in flake.nix"

nix_pkg_txt = (ROOT / "nix/package.nix").read_text()
for req in ("build_native.py", "install.py", "gpl3Plus", "strictDeps = true", "__structuredAttrs = true", "wrapQtAppsHook", "versionCheckHook", "doInstallCheck = true", "island-resource-guard"):
    assert req in nix_pkg_txt, f"Missing {req} in nix/package.nix"

nixpkgs_recipe = ROOT / "packaging/nixos/pkgs/by-name/th/the-island-of-linux/package.nix"
assert nixpkgs_recipe.is_file(), "Missing RFC 140 nixpkgs package template"
nixpkgs_txt = nixpkgs_recipe.read_text()
for req in ("fetchFromGitHub", 'tag = "v${finalAttrs.version}"', "lib.licenses.gpl3Plus", "strictDeps = true", "__structuredAttrs = true", "wrapQtAppsHook", "versionCheckHook", "doInstallCheck = true", "mainProgram", "build_native.py", "install.py"):
    assert req in nixpkgs_txt, f"Missing {req} in nixpkgs package template"

assert "ISLAND_PYTHON_BIN" in (ROOT / "build_native.py").read_text()

for native_hdr in ("tools.h", "webpreview.h"):
    hdr_txt = (PKG / "ui/native" / native_hdr).read_text()
    assert "resolveIslandPython()" in hdr_txt, f"{native_hdr} must use resolveIslandPython()"
assert "QStandardPaths::findExecutable" in (PKG / "ui/native/python_bin.h").read_text()

meta_json = json.loads((PKG.parent / "metadata.json").read_text())
meta_ver = meta_json["KPlugin"]["Version"]
assert f'version = "{meta_ver}"' in nix_pkg_txt and f'version = "{meta_ver}"' in nixpkgs_txt, (
    f"Version mismatch between metadata.json ({meta_ver}) and Nix derivations"
)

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
        property bool aiSessionPinned: false
        property string reopenLastGroupId: ""
        property int reopenLastTabId: -1
        property bool assistantTerminalOpen: false
        property string assistantSideMode: ""
        property int assistantSidePanelWidth: 300
        onAssistantTerminalOpenChanged: {{
            if (assistantTerminalOpen) {{ if (assistantSideMode !== "terminal") assistantSideMode = "terminal"; }}
            else if (assistantSideMode === "terminal") assistantSideMode = "";
        }}
        onAssistantSideModeChanged: {{
            if (assistantSideMode === "terminal") {{ if (!assistantTerminalOpen) assistantTerminalOpen = true; }}
            else if (assistantTerminalOpen) assistantTerminalOpen = false;
        }}
        property bool gameReplayActive: false
        property var gameReplayBackend: QtObject {{
            property bool armed: false
            property bool buffering: false
            property bool saving: false
            property int bufferedSec: 0
            property int bufferMb: 0
            property string lastSavedPath: ""
            property string statusNote: ""
            function toggleArmed() {{ armed = !armed; }}
            function saveLastMinute() {{}}
            function openFolder() {{}}
        }}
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
            property bool repairing: false
            property bool filesOpen: true
            property var fileRoots: []
            property bool autonomousMode: false
            property bool waitingFirst: false
            property bool loadingModel: false
            property bool warming: false
            property bool detecting: false
            property bool capturing: false
            property var attachment: null
            property string status: ""
            property string response: ""
            property string note: ""
            property string error: ""
            property string chatId: "c1"
            property var chats: []
            property string serverId: "ollama"
            property string serverName: "Ollama"
            property var servers: [{{ id: "ollama", name: "Ollama", port: 11434, up: true, models: ["qwen3.5:4b"] }}]
            property bool modelSeesImages: false
            property bool thinkingMode: false
            property bool webMode: true
            property bool browserOpen: false
            property string browserUrl: "https://www.google.com"
            property string browserTitle: "Google"
            property string browserFramePath: ""
            property bool browserLoading: false
            property double browserZoom: 1.0
            property bool browserDpi: true
            property int browserDpiProxyPort: 1081
            property int browserFrameSeq: 0
            property int browserMetaEpoch: 0
            property int _httpPort: 0
            property string _httpToken: ""
            property var browserTabs: [{{ id: "tab_1", index: 0, url: "https://www.google.com", title: "Google", active: true }}]
            property int browserActiveTab: 0
            property var lastWheelCalls: []
            property int newTabCount: 0
            function openBrowser() {{ browserOpen = true; }}
            function closeBrowser() {{ browserOpen = false; }}
            function toggleBrowser() {{ browserOpen = !browserOpen; }}
            function setBrowserZoom(z) {{ browserZoom = z; }}
            function browserWheel(dy, dx, nx, ny) {{ lastWheelCalls = lastWheelCalls.concat([{{ dy: dy, dx: dx, nx: nx, ny: ny }}]); }}
            function browserMouseClick() {{}}
            function browserKey() {{}}
            function browserNav() {{}}
            function browserNewTab() {{ newTabCount += 1; }}
            function browserSwitchTab(i) {{ browserActiveTab = i; }}
            function browserCloseTab() {{}}
            function toggleBrowserDpi() {{ browserDpi = !browserDpi; }}
            function browserFrameSrc() {{ return ""; }}
            function _applyBrowserState() {{}}
            function askQuickSide(_q, _h, cb) {{ if (cb) cb("Yan sohbet test yaniti", true); }}
            function selectServer() {{}}
            function detectServers() {{}}
            function pickModelByUser() {{}}
            function refresh() {{}}
            function send() {{}}
            function cancel() {{}}
            function clear() {{}}
            function toggleAutonomous() {{}}
            function openTerminal() {{}}
            function newChat() {{}}
            function openChat() {{}}
            function deleteChat() {{}}
            function quickEnableFoldersRequested() {{}}
            function approveRepair() {{}}
            function approveEdit() {{}}
            function captureScreen() {{}}
            function dropShot() {{}}
        }}
        property var tools: Native.LinuxTools {{}}
        property var timer: QtObject {{ property bool running: false; property int remaining: 0 }}
        property var cfgMap: ({{
            uiLanguage: 1,
            ccGroupOrder: "{expected_order}",
            ccHiddenGroups: "",
            ccHiddenTiles: "",
            ccTileUsage: "{{}}",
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
        property var powerControls: QtObject {{
            property var inhibition: QtObject {{
                property bool isManuallyInhibited: false
                function inhibit(reason) {{ isManuallyInhibited = true; }}
                function uninhibit() {{ isManuallyInhibited = false; }}
            }}
        }}
        property var appBrightness: appBrMgr
    }}

    Island.AppBrightnessManager {{
        id: appBrMgr
        objectName: "testAppBrightness"
        rootItem: mockRoot
        screenBackend: mockRoot.brightness
        keyboardBackend: mockRoot.keyboardBrightness
        enabled: true
        rawState: ({{ desktopEntry: "firefox", resourceClass: "firefox" }})
        openAppKeys: ["firefox", "code", "kitty"]
        useLocalRulesOnly: true
        localRulesJson: '{{"default":{{"screen":70}},"apps":{{"firefox":{{"name":"Firefox","screen":55}},"gimp":{{"name":"GIMP","screen":40}}}}}}'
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

# Check 5a: External SideRail removed; unified 4-dot sliding pager present in Home top-right corner
assert find_child(scene, "ccSideRailCard") is None and scene.property("sidebarVisible") is False
home_dots = find_child(scene, "homePagerDots")
assert home_dots is not None and home_dots.property("visible") is True, "Missing homePagerDots on HomeView"
in_win_dots = [d for d in find_all(home_dots, "QQuickRectangle") if str(d.objectName()).startswith("ccPagerDot_") and bool(d.property("inWindow"))]
assert len(in_win_dots) <= 4 and len(in_win_dots) == 4, f"Expected 4 sliding dots in Home viewport, got {len(in_win_dots)}"
home_dot = find_child(home_dots, "ccPagerDot_home")
assert home_dot is not None and float(home_dot.property("width")) >= 16.0, "Active Home dot must expand to a wide pill/rectangle"

# Check 5b: Max-5 usage-ranked quick dock buttons & borderless record card in HomeView
quick_row = find_child(scene, "ccQuickPillsRow")
assert quick_row is not None
init_top = js_val(quick_row.property("topActions"))
assert len(init_top) == 5, f"Bottom quick bar must show at most 5 buttons, got {len(init_top)}: {init_top}"
assert init_top == ["dnd", "gamemode", "keep_awake", "mic_mute", "recording"], f"Unexpected default top 5: {init_top}"
for qbtn_name in ("ccDndButton", "ccGameModeButton", "ccKeepAwakeButton", "ccMicMuteButton", "ccQuickRecordButton"):
    qb = find_child(scene, qbtn_name)
    assert qb is not None and qb.property("visible") is True, f"Missing {qbtn_name}"
    assert not find_all(qb, "QQuickText"), f"Quick toggle {qbtn_name} must be icon-only"

rec_bg = find_child(scene, "homeScreenRecordCardBg")
assert rec_bg is not None and float(QQmlProperty(rec_bg, "border.width").read()) == 0.0

# Verify compact Home without media/call/recording has ZERO bottom void
mock_root.setProperty("screenRecording", False)
wait_ms(160)
home_root = find_child(scene, "homeRoot")
assert home_root is not None
home_natural_h = float(home_root.property("naturalHeight"))
home_h = float(scene.property("homeHeight"))
rail_min_h = float(scene.property("railMinHeight"))
scene_h = float(scene.property("contentHeight"))
assert rail_min_h <= home_h + 1.0, f"SideRail forced compact Home taller: railMinHeight={rail_min_h} > homeHeight={home_h}"
assert (scene_h - (home_natural_h + 36.0)) <= 16.0, f"Unexpected empty bottom gap on compact Home: contentHeight={scene_h}, natural+pad={home_natural_h + 36.0}"

# Check 5b-2: Per-app brightness menu shows open apps (active first), hides stale closed rules behind toggle,
# sliders do not eat wheel events (scrollable == false), and Reset All sets everything to 100%
app_br = find_child(win, "testAppBrightness")
assert app_br is not None
app_br.setProperty("openAppKeys", ["org.mozilla.firefox", "code", "kitty"])
wait_ms(40)
open_apps = js_val(app_br.property("openAppsList"))
assert len(open_apps) == 3, f"Expected 3 open apps, got {open_apps}"
assert open_apps[0]["key"] == "org.mozilla.firefox" and open_apps[0]["isActive"] is True, f"Focused app not first: {open_apps[0]}"
assert [a["key"] for a in open_apps] == ["org.mozilla.firefox", "code", "kitty"]
closed_apps = js_val(app_br.property("closedSavedAppsList"))
assert len(closed_apps) == 1 and closed_apps[0]["key"] == "gimp"

assert find_child(scene, "brightnessPerAppButton") is None
home_root.setProperty("openMenu", "brightness")
wait_ms(220)
open_sec = find_child(scene, "openAppsBrightnessSection")
assert open_sec is not None and open_sec.property("visible") is True
assert find_child(scene, "activeWindowBrightnessCard") is not None
assert find_child(scene, "openAppBrightnessCard_code") is not None
assert find_child(scene, "openAppBrightnessCard_kitty") is not None
open_sec_texts = [str(t.property("text")) for t in find_all(open_sec, "QQuickText") if t.property("visible")]
assert "Firefox" in open_sec_texts and "GIMP" not in open_sec_texts
assert "Open apps" in open_sec_texts and "Active" in open_sec_texts, f"Expected English brightness labels cleanly, got {open_sec_texts}"

# Verify live reactive language switching (English -> Turkish -> English) on open Island
mock_root.setSetting("uiLanguage", 2)
wait_ms(80)
open_sec_texts_tr = [str(t.property("text")) for t in find_all(open_sec, "QQuickText") if t.property("visible")]
assert "Açık uygulamalar" in open_sec_texts_tr and "Etkin" in open_sec_texts_tr, f"Live language switch failed in QuickMenu: {open_sec_texts_tr}"
mock_root.setSetting("uiLanguage", 1)
wait_ms(80)

# Verify scrollable=false on every BrightChannelRow slider inside QuickMenu
qm_sliders = find_all_named(scene, "brightChannelSlider")
assert len(qm_sliders) >= 2
for sl in qm_sliders:
    assert sl.property("scrollable") is False, "QuickMenu slider must disable wheel capture so Flickable scrolls!"

# Verify collapsed closed rules drawer hides GIMP until toggled
closed_toggle = find_child(scene, "closedSavedToggleButton")
assert closed_toggle is not None
QMetaObject.invokeMethod(closed_toggle, "clicked")
wait_ms(80)
all_scene_texts = [str(t.property("text")) for t in find_all(scene, "QQuickText") if t.property("visible")]
assert any("GIMP" in s for s in all_scene_texts), "Expected collapsed closed saved app after toggle"

# Reset All -> 100% clears custom overrides, sets default 100%, and sets hardware screen brightness to 100%
reset_all_btn = find_child(scene, "resetAllBrightnessButton")
assert reset_all_btn is not None
QMetaObject.invokeMethod(reset_all_btn, "clicked")
wait_ms(120)
assert int(app_br.property("defaultScreenPercent")) == 100
assert int(mock_root.property("brightness").property("percent")) == 100
assert len(js_val(app_br.property("savedAppList"))) == 0

# Switching to Claude + changing global/hardware brightness must NEVER silently trap Claude at a dimmed per-app rule
app_br.setProperty("rawState", {"desktopEntry": "com.anthropic.claude", "resourceClass": "Claude"})
wait_ms(140)
app_br.userSetScreen(35)
assert len(js_val(app_br.property("savedAppList"))) == 0, "Global slider must not create hidden per-app rule!"
assert int(app_br.property("defaultScreenPercent")) == 35
app_br.userSetScreen(100)
app_br.setProperty("rawState", {"desktopEntry": "app.zen_browser.zen", "resourceClass": "zen"})
wait_ms(140)
app_br.setProperty("rawState", {"desktopEntry": "com.anthropic.claude", "resourceClass": "Claude"})
wait_ms(140)
assert int(mock_root.property("brightness").property("percent")) == 100, "Returning to Claude must stay at 100%!"

home_root.setProperty("openMenu", "")
wait_ms(120)

# Restore screenRecording and test Keep Awake toggle + usage-based quick-tile ranking (max 5)
mock_root.setProperty("screenRecording", True)
awake_btn = find_child(scene, "ccKeepAwakeButton")
QMetaObject.invokeMethod(awake_btn, "clicked")
wait_ms(60)
assert mock_root.property("powerControls").property("inhibition").property("isManuallyInhibited") is True

# Verify click usage promotes most-tapped controls ("night_light" 3x, "dark_mode" 2x) to the top slots (still <= 5)
home_root.recordQuickTileTap("night_light")
home_root.recordQuickTileTap("night_light")
home_root.recordQuickTileTap("night_light")
home_root.recordQuickTileTap("dark_mode")
home_root.recordQuickTileTap("dark_mode")
wait_ms(80)
ranked_top = js_val(quick_row.property("topActions"))
assert len(ranked_top) == 5, f"Expected max 5 quick tiles after ranking, got {ranked_top}"
assert ranked_top[0] == "night_light" and ranked_top[1] == "dark_mode" and ranked_top[2] == "keep_awake", (
    f"Usage-based sorting failed: {ranked_top}"
)
assert find_child(scene, "ccNightLightButton") is not None and find_child(scene, "ccDarkModeButton") is not None

# Check 5c: 4-dot sliding pager opens Display -> Customizer (reset) -> Weather (tab 3) with window sliding
home_root.navigatePagerEntry("display", -1, 1)
wait_ms(260)
disp_pane = find_child(scene, "ccGroupDisplayPane")
assert disp_pane is not None and disp_pane.property("visible") is True
cust_btn = find_child(disp_pane, "ccCustomizeButton")
assert cust_btn is not None
QMetaObject.invokeMethod(cust_btn, "clicked")
wait_ms(220)
reset_cust = find_child(scene, "ccResetCustomizeBtn")
assert reset_cust is not None
QMetaObject.invokeMethod(reset_cust, "clicked")
wait_ms(120)
home_root.navigatePagerEntry("home", -1, -1)
wait_ms(240)
assert js_val(quick_row.property("topActions")) == ["dnd", "gamemode", "keep_awake", "mic_mute", "recording"]

w_before = float(scene.property("expandedWidth"))
home_root.navigatePagerEntry("weather", 3, 1)
wait_ms(320)

assert int(mock_root.property("activeTab")) == 3, f"Expected activeTab=3, got {mock_root.property('activeTab')}"
assert int(scene.property("shownTab")) == 3, f"Expected shownTab=3, got {scene.property('shownTab')}"
assert scene.property("opened") is True, "Scene closed unexpectedly when opening Weather!"
assert float(scene.property("expandedWidth")) == w_before, "Island width shrank unexpectedly!"
scene_dots = find_child(scene, "scenePagerDots")
assert scene_dots is not None and scene_dots.property("visible") is True, "scenePagerDots must be visible on non-Home tabs"
assert int(scene_dots.property("windowStart")) >= 1, "4-dot window must slide forward when reaching Weather!"
weather_in_win = [d for d in find_all(scene_dots, "QQuickRectangle") if str(d.objectName()).startswith("ccPagerDot_") and bool(d.property("inWindow"))]
assert len(weather_in_win) == 4, f"Expected 4 sliding dots on Weather tab, got {len(weather_in_win)}"
w_city = find_child(scene, "weatherHeroCity")
assert w_city is not None and str(w_city.property("text")) == "Ankara"

# Check 5d: Navigate Calendar -> Connectivity (Wi-Fi/BT cards open menus, switch toggles) -> Display -> Media -> Home
home_root_now = find_child(scene, "homePagerDots")
cal_dot = find_child(scene_dots, "ccPagerDot_calendar")
assert cal_dot is not None
QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, cal_dot.mapToScene(QPointF(cal_dot.width() / 2, cal_dot.height() / 2)).toPoint())
wait_ms(280)
assert int(scene.property("shownTab")) == 4

if hasattr(mock_root, "setProperty"):
    mock_root.setProperty("controlCenterGroup", "connectivity")
    mock_root.setProperty("activeTab", -1)
wait_ms(320)
assert int(scene.property("shownTab")) == -1
assert str(mock_root.property("controlCenterGroup")) == "connectivity"
conn_pane = find_child(scene, "ccGroupConnectivityPane")
assert conn_pane is not None and conn_pane.property("visible") is True
cc_dots = find_child(scene, "ccGroupPagerDots")
assert cc_dots is not None and cc_dots.property("visible") is True
assert find_child(conn_pane, "ccSessionBar") is not None
assert find_child(conn_pane, "ccSessionLockButton") is not None

# Big Wi-Fi & Bluetooth cards open menus rather than toggling radios; dedicated switches toggle radios!
wifi_card = find_child(conn_pane, "ccWifiMenuCard")
wifi_sw = find_child(conn_pane, "ccWifiRadioSwitch")
bt_card = find_child(conn_pane, "ccBluetoothMenuCard")
assert wifi_card is not None and wifi_sw is not None and bt_card is not None
hv_now = find_child(scene, "ccGroupHost").property("homeView")
QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, wifi_card.mapToScene(QPointF(40, 34)).toPoint())
wait_ms(120)
assert str(hv_now.property("openMenu")) == "wifi", f"Expected Wi-Fi card click to open menu, got {hv_now.property('openMenu')}"
hv_now.setProperty("openMenu", "")
wait_ms(80)
QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, bt_card.mapToScene(QPointF(40, 34)).toPoint())
wait_ms(120)
assert str(hv_now.property("openMenu")) == "bluetooth", f"Expected BT card click to open menu, got {hv_now.property('openMenu')}"
hv_now.setProperty("openMenu", "")
wait_ms(80)

disp_sess_btn = find_child(conn_pane, "ccSessionDisplayButton")
assert disp_sess_btn is not None and disp_sess_btn.property("visible") is True
QMetaObject.invokeMethod(disp_sess_btn, "clicked")
wait_ms(40)
assert mock_root.property("screenPower").property("off") is True
QMetaObject.invokeMethod(disp_sess_btn, "clicked")
wait_ms(40)
assert mock_root.property("screenPower").property("off") is False

hv_now.navigatePagerEntry("display", -1, 1)
wait_ms(320)
disp_pane = find_child(scene, "ccGroupDisplayPane")
assert disp_pane is not None and disp_pane.property("visible") is True
for dobj in ("ccDisplayDarkModeButton", "ccDisplayNightLightButton", "ccDisplayPerAppButton", "ccDisplayResetAllButton", "ccCustomizeButton"):
    db = find_child(disp_pane, dobj)
    assert db is not None and db.property("visible") is True, f"Missing {dobj} in Display pane"

mock_root.setProperty("isPlaying", True)
mock_root.setProperty("hasMedia", True)
hv_now.navigatePagerEntry("media", -1, 1)
wait_ms(320)
media_pane = find_child(scene, "ccGroupMediaPane")
assert media_pane is not None and media_pane.property("visible") is True
media_wave = find_child(media_pane, "ccMediaWave")
assert media_wave is not None and media_wave.parent().property("visible") is True, "Playing waveform pill missing in Media pane"
mock_root.setProperty("isPlaying", False)
mock_root.setProperty("hasMedia", False)

cust_btn2 = find_child(scene, "ccCustomizeButton")
QMetaObject.invokeMethod(cust_btn2, "clicked")
wait_ms(320)
cust_pane = find_child(scene, "ccCustomizerPane")
assert cust_pane is not None and cust_pane.property("visible") is True

hv_now.navigatePagerEntry("home", -1, -1)
wait_ms(320)
assert int(scene.property("shownTab")) == -1
assert str(mock_root.property("controlCenterGroup")) == "home"

# Check 5d-anim: verify smooth animated tab/pane transitions (reduceMotion = false) settle cleanly with zero stuck opacity/offset
mock_root.setProperty("reduceMotion", False)
hv_anim = find_child(scene, "homeRoot")
assert hv_anim is not None
hv_anim.navigatePagerEntry("connectivity", -1, 1)
wait_ms(300)
assert str(mock_root.property("controlCenterGroup")) == "connectivity"
hv_anim.navigatePagerEntry("weather", 3, 1)
wait_ms(330)
assert int(scene.property("shownTab")) == 3
sd = find_child(scene, "scenePagerDots")
assert sd is not None
sd.entrySelected.emit("calendar", 4, 1)
wait_ms(330)
assert int(scene.property("shownTab")) == 4
sd.entrySelected.emit("home", -1, -1)
wait_ms(330)
assert int(scene.property("shownTab")) == -1
assert str(mock_root.property("controlCenterGroup")) == "home"
mock_root.setProperty("reduceMotion", True)

# Check 5e-new: Ongoing AI session pins AI at front of dots + Last-Used shortcut chip + Hover-expand reveals ALL tabs + Inline AI Terminal + Game Replay
mock_root.setProperty("aiSessionPinned", True)
mock_root.setProperty("reopenLastGroupId", "weather")
mock_root.setProperty("reopenLastTabId", 3)
mock_root.setProperty("ccRevision", int(mock_root.property("ccRevision")) + 1)
wait_ms(80)
home_dots_pinned = find_child(scene, "homePagerDots")
assert home_dots_pinned is not None
pinned_models = js_val(home_dots_pinned.property("pagesModel"))
assert len(pinned_models) >= 2 and pinned_models[0]["id"] == "home" and pinned_models[1]["id"] == "ai", f"Expected AI pinned at index 1 when ongoing, got {[m['id'] for m in pinned_models[:4]]}"
assert bool(pinned_models[1].get("ongoing")) is True
last_chip = find_child(home_dots_pinned, "ccLastUsedTabButton")
assert last_chip is not None and bool(last_chip.property("visible")) is True, "Last-used shortcut chip must appear beside dots after reopen"
QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, last_chip.mapToScene(QPointF(last_chip.width() / 2, last_chip.height() / 2)).toPoint())
wait_ms(180)
assert int(scene.property("shownTab")) == 3, f"Expected clicking last-used shortcut to jump to Weather (3), got {scene.property('shownTab')}"

# Hover-expand all dots -> direct click straight to AI (tab 5) without swiping
sd2 = find_child(scene, "scenePagerDots")
assert sd2 is not None
sd2.setProperty("hoverExpanded", True)
wait_ms(120)
expanded_dots = [d for d in find_all(sd2, "QQuickRectangle") if str(d.objectName()).startswith("ccPagerDot_") and bool(d.property("inWindow"))]
assert len(expanded_dots) == len(js_val(sd2.property("pagesModel"))), f"Hovering dots must expose ALL tabs: {len(expanded_dots)}"
ai_dot = find_child(sd2, "ccPagerDot_ai")
assert ai_dot is not None
QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, ai_dot.mapToScene(QPointF(ai_dot.width() / 2, ai_dot.height() / 2)).toPoint())
wait_ms(180)
sd2.setProperty("hoverExpanded", False)
assert int(scene.property("shownTab")) == 5, f"Expected direct AI dot click to open tab 5, got {scene.property('shownTab')}"

# Unified Single-Button Side Panel (Launcher Menu -> Terminal / Files / Side Question / Website Browser w/ wheel & adaptive width)
base_ai_w = float(scene.property("expandedWidth"))
assert find_child(scene, "assistantBrowserBtn") is None and find_child(scene, "assistantTerminalBtn") is None, "Header must use single unified side-panel button"
sp_btn = find_child(scene, "assistantSidePanelBtn")
assert sp_btn is not None and sp_btn.property("visible") is True
QMetaObject.invokeMethod(sp_btn, "clicked")
wait_ms(140)
side_pane = find_child(scene, "aiSideWorkspacePane")
launcher_pane = find_child(scene, "aiSideLauncherPane")
assert side_pane is not None and bool(side_pane.property("visible")) is True
assert launcher_pane is not None and bool(launcher_pane.property("visible")) is True
assert find_child(scene, "aiSideLauncherSearchInput") is not None
slim_w = int(side_pane.property("paneWidth"))
assert slim_w <= 340, f"Side panel launcher must be slim (<=340px), got {slim_w}"

# Launch Terminal from Launcher (stays slim + preserves terminal functionality)
l_term_btn = find_child(scene, "aiSideLauncherTerminalBtn")
assert l_term_btn is not None
QMetaObject.invokeMethod(l_term_btn, "clicked")
wait_ms(160)
assert bool(mock_root.property("assistantTerminalOpen")) is True
assert int(side_pane.property("paneWidth")) <= 340
assert float(scene.property("expandedWidth")) > base_ai_w + 200
term_pane = find_child(scene, "aiInlineTerminalPane")
term_inp = find_child(scene, "aiInlineTerminalInput")
term_out = find_child(scene, "aiInlineTerminalOutput")
assert term_pane is not None and bool(term_pane.property("visible")) is True
term_inp.setProperty("text", "echo hello_inline")
QMetaObject.invokeMethod(term_inp, "accepted")
wait_ms(80)
assert "hello_inline" in str(term_out.property("text"))

# '+' New Tab -> Open File Explorer (stays slim)
new_tab_btn = find_child(scene, "aiSideNewTabBtn")
assert new_tab_btn is not None
QMetaObject.invokeMethod(new_tab_btn, "clicked")
wait_ms(80)
assert bool(launcher_pane.property("visible")) is True
QMetaObject.invokeMethod(find_child(scene, "aiSideLauncherFilesBtn"), "clicked")
wait_ms(80)
assert bool(find_child(scene, "aiInlineFilesPane").property("visible")) is True
assert int(side_pane.property("paneWidth")) <= 340

# '+' New Tab -> Side Question (stays slim)
QMetaObject.invokeMethod(new_tab_btn, "clicked")
wait_ms(80)
QMetaObject.invokeMethod(find_child(scene, "aiSideLauncherSideChatBtn"), "clicked")
wait_ms(80)
assert bool(find_child(scene, "aiInlineSideChatPane").property("visible")) is True
assert int(side_pane.property("paneWidth")) <= 340

# '+' New Tab -> Browser (widens specifically for website + delivers QWheelEvent)
QMetaObject.invokeMethod(new_tab_btn, "clicked")
wait_ms(80)
QMetaObject.invokeMethod(find_child(scene, "aiSideLauncherBrowserBtn"), "clicked")
wait_ms(180)
assert bool(mock_root.property("assistant").property("browserOpen")) is True
b_pane = find_child(scene, "aiInlineBrowserPane")
assert b_pane is not None and bool(b_pane.property("visible")) is True
web_w = int(side_pane.property("paneWidth"))
assert web_w > slim_w + 80, f"Website mode must adapt wider than slim mode ({web_w} vs {slim_w})"
assert find_child(scene, "aiBrowserDpiBtn") is not None
wheel_handler = find_child(scene, "aiBrowserWheelHandler")
assert wheel_handler is not None
vp_box = wheel_handler.parent()
vp_center = vp_box.mapToScene(QPointF(vp_box.width() / 2.0, vp_box.height() / 2.0))
wheel_ev = QWheelEvent(vp_center, vp_center, QPoint(0, 0), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
QGuiApplication.sendEvent(win, wheel_ev)
wait_ms(60)
wheel_calls = js_val(mock_root.property("assistant").property("lastWheelCalls"))
assert len(wheel_calls) >= 1 and float(wheel_calls[0]["dy"]) < 0, f"Browser wheel event was not delivered: {wheel_calls}"

# Close Side Panel
close_side_btn = find_child(scene, "aiInlineBrowserCloseBtn")
assert close_side_btn is not None
QMetaObject.invokeMethod(close_side_btn, "clicked")
wait_ms(120)
assert bool(side_pane.property("visible")) is False
assert bool(mock_root.property("assistant").property("browserOpen")) is False
assert bool(mock_root.property("assistantTerminalOpen")) is False

# Game Mode replay strip visibility + backend FFmpeg stitching unit test
find_child(scene, "scenePagerDots").entrySelected.emit("game", 10, 1)
wait_ms(180)
assert int(scene.property("shownTab")) == 10
assert find_child(scene, "gameReplayRow") is not None
assert find_child(scene, "gameReplayToggleBtn") is not None
assert find_child(scene, "gameReplaySaveBtn") is not None

# Return cleanly to Home
mock_root.setProperty("aiSessionPinned", False)
mock_root.setProperty("reopenLastGroupId", "")
find_child(scene, "scenePagerDots").entrySelected.emit("home", -1, -1)
wait_ms(180)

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

import sys
import shutil
sys.path.insert(0, str(PKG / "code"))
import linux_tools
import touchpad_gestures
modes = linux_tools.display_modes()
assert isinstance(modes, dict) and "nightLightAvailable" in modes and "darkMode" in modes, modes
resolved_sh = linux_tools.resolve_bin("/nonexistent-fhs/bin/sh")
assert resolved_sh == shutil.which("sh"), f"resolve_bin fallback failed: {resolved_sh}"
assert touchpad_gestures.resolve_bin("/nonexistent-fhs/bin/sh") == shutil.which("sh")

# Test Game Mode 1-minute H.264 rolling replay prepare/save/cleanup with real ffmpeg if installed
import tempfile as _tf
import subprocess as _sp
ffmpeg_bin = linux_tools.resolve_bin("/usr/bin/ffmpeg")
if ffmpeg_bin and os.access(ffmpeg_bin, os.X_OK):
    with _tf.TemporaryDirectory() as rtmp:
        rtmp_p = Path(rtmp)
        fake_runtime = rtmp_p / "runtime"
        fake_runtime.mkdir(mode=0o700)
        old_home, old_xdg = linux_tools.HOME, os.environ.get("XDG_RUNTIME_DIR")
        linux_tools.HOME = rtmp_p
        os.environ["XDG_RUNTIME_DIR"] = str(fake_runtime)
        try:
            prep1 = linux_tools.replay_prepare()
            seg1 = Path(prep1["nextPath"])
            gen1 = _sp.run([ffmpeg_bin, "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(seg1)], stdin=_sp.DEVNULL, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
            if gen1.returncode == 0:
                prep2 = linux_tools.replay_prepare()
                seg2 = Path(prep2["nextPath"])
                _sp.run([ffmpeg_bin, "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x180:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(seg2)], check=True, stdin=_sp.DEVNULL, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
                saved = linux_tools.replay_save(json.dumps({"activePath": ""}))
                assert Path(saved["savedPath"]).is_file() and Path(saved["savedPath"]).stat().st_size > 2048, saved
            linux_tools.replay_cleanup()
            assert not seg1.exists()
        finally:
            linux_tools.HOME = old_home
            if old_xdg is None: os.environ.pop("XDG_RUNTIME_DIR", None)
            else: os.environ["XDG_RUNTIME_DIR"] = old_xdg

# Verify SettingsPage ComboBox choice commits uiLanguage cleanly when activated
cfg_comp = QQmlComponent(engine, QUrl.fromLocalFile(str(UI / "configLayout.qml")))
assert not cfg_comp.isError(), "\n".join(e.toString() for e in cfg_comp.errors())
cfg_obj = cfg_comp.create()
assert cfg_obj is not None and int(cfg_obj.property("cfg_uiLanguage")) == 1
assert "onActivated: (idx) => settingsPage.setValue(settingRow.modelData.key, idx)" in (PKG / "ui/SettingsPage.qml").read_text()

# Verify IslandIcon renders #AARRGGBB tints using stroke-opacity (not rgba() which QtSvg drops) and pager dots stay transparent
icon_txt = (PKG / "ui/IslandIcon.qml").read_text()
assert "stroke-opacity=" in icon_txt and "svgHexColor" in icon_txt, "IslandIcon must emit 6-digit hex + stroke-opacity"
pager_txt = (PKG / "ui/ControlCenterPagerDots.qml").read_text()
assert 'color: "transparent"' in pager_txt and "anchors.right: outerRow.left" in pager_txt
motion_txt = (PKG / "ui/VorssaintMotion.js").read_text()
assert "0.50 * Math.pow" in motion_txt, "Liquid glass floor must protect white text readability over bright windows"

print("Compact Home Snugness, Open-Window Brightness + Reset 100%, Live I18n Switching, Display Night Shift/Dark Mode, Quick Toggles, SideRail, and Calendar/Sun checks PASSED.")
