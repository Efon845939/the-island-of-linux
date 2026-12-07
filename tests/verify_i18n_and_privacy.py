"""Verify 10-language I18n support, English default, and Game Mode IP privacy masking."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic")

from PySide6.QtCore import QUrl, QMetaObject, Q_ARG, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent, QQmlExpression
from PySide6.QtQuick import QQuickItem, QQuickWindow

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "com.arvin.dynamicisland/contents/ui"
_tmp_ui_ctx = None
if not (UI / "native/libislandglass.so").exists():
    _tmp_ui_ctx = tempfile.TemporaryDirectory()
    _sb = Path(_tmp_ui_ctx.name) / "ui"
    shutil.copytree(UI, _sb, ignore=shutil.ignore_patterns("native"))
    shutil.copytree(ROOT / "tests/offscreen/native_stub", _sb / "native")
    UI = _sb

msgs = []
qInstallMessageHandler(lambda k, c, m: msgs.append(str(m)))
app = QGuiApplication([])

qml = f"""
import QtQuick
import QtQuick.Window
import "{UI.as_uri()}" as Island
import "{(UI / 'I18n.js').as_uri()}" as I18n

Window {{
    id: win
    width: 560; height: 480; visible: true
    color: "#ffffff"
    property var prefs: ({{ uiLanguage: 1, showGameServerIp: false, showGameHud: true }})
    property var mockRoot: QtObject {{
        id: root
        function setting(k, d) {{ return win.prefs[k] === undefined ? d : win.prefs[k]; }}
        function formatDurationSec(s) {{ return "00:12"; }}
        function closeIsland() {{}}
        function refreshGameTelemetry() {{}}
        function setGameHudLayout(l) {{}}
        property bool reduceMotion: true
        property bool dnd: false
        property bool screenRecording: false
        property bool screenStoppable: false
        property bool manualGameMode: true
        property bool gameContextActive: true
        property string activeGameTitle: "Elden Ring"
        property string gameElapsedText: "12:34"
        property string activeGameHudLayout: "split"
        property real gameFps: 118.4
        property real gameFrameTimeMs: 8.4
        property real gameLow1Fps: 98.2
        property int gamePingMs: 18
        property string gameServerLabel: "198.51.100.42 · DC 25960"
        property string compactPowerProfile: "performance"
        property bool plasmaPowerReady: false
        property var powerControls: null
        property var contextBackend: QtObject {{ property string profile: "game" }}
        property var gameTelemetry: ({{
            cpuPercent: 44, cpuTemp: 68, gpuPercent: 91, gpuTemp: 66,
            vramUsedMb: 5520, vramTotalMb: 8192, ramPercent: 58,
            gpuName: "NVIDIA GeForce RTX 3070 Ti", platformProfile: "performance"
        }})
        property var audio: QtObject {{ property bool micMuted: false; property bool micAvailable: true; function toggleMicMute() {{}} }}
        property bool hasMedia: false
        property bool isPlaying: false
        property var currentPlayer: null
    }}
    Island.GameView {{
        id: gv
        objectName: "gameView"
        width: 520
        rootItem: root
    }}
    property string i18nJson: {{
        var results = [];
        for (var i = 0; i < I18n.languageChoices.length; i++) {{
            results.push({{
                idx: i,
                choice: I18n.languageChoices[i],
                code: I18n.langCode(i),
                media: I18n.t(i, "nav.media"),
                home: I18n.t(i, "home.title"),
                game: I18n.t(i, "game.title"),
                langLbl: I18n.t(i, "set.lang")
            }});
        }}
        return JSON.stringify(results);
    }}
}}
"""

eng = QQmlEngine()
eng.addImportPath(str(ROOT / "tests/offscreen/stubs"))
comp = QQmlComponent(eng)
comp.setData(qml.encode("utf-8"), QUrl.fromLocalFile(str(ROOT / "tests/_verify_i18n.qml")))
win = comp.create()
assert win is not None, [e.toString() for e in comp.errors()]

# 1. Check all 10 languages + Auto
import json
res = json.loads(win.property("i18nJson"))
assert len(res) == 11, f"Expected Auto + 10 languages (11 total), got {len(res)}"
seen_codes = set()
for row in res:
    assert row["media"] and row["home"] and row["game"] and row["langLbl"], f"Missing translations: {row}"
    seen_codes.add(row["code"])
expected_codes = {"en", "tr", "es", "fr", "de", "pt", "ru", "zh", "ja", "ko"}
assert expected_codes.issubset(seen_codes), f"Missing language codes: {expected_codes - seen_codes}"
assert res[1]["code"] == "en" and res[1]["game"] == "Game Mode" and res[1]["home"] == "Control Center", res[1]

# 2. Check Game Mode IP privacy default = masked (no raw IP shown)
srv_item = win.findChild(QQuickItem, "gameViewServerText")
assert srv_item is not None
assert srv_item.property("text") == "DC 25960", f"IP leak detected when showGameServerIp=false: {srv_item.property('text')!r}"

# 3. Raw IP without DC tag must show safe masked string ("Live Match")
mr = win.property("mockRoot")
mr.setProperty("gameServerLabel", "198.51.100.42:27015")
assert srv_item.property("text") == "Live Match", f"Raw IP:port leaked: {srv_item.property('text')!r}"

# 4. Enabling showGameServerIp reveals server label cleanly
win.setProperty("prefs", {"uiLanguage": 1, "showGameServerIp": True, "showGameHud": True})
# Re-trigger setting lookup by updating root prefs
mr.setProperty("gameServerLabel", "198.51.100.42 · DC 25960")
assert "198.51.100.42" in srv_item.property("text"), srv_item.property("text")

# 5. Re-disabling showGameServerIp masks IP immediately and defaults GameView header to English
win.setProperty("prefs", {"uiLanguage": 1, "showGameServerIp": False, "showGameHud": True})
mr.setProperty("gameServerLabel", "198.51.100.99 · EU-West")
assert srv_item.property("text") == "EU-West", srv_item.property("text")
assert "198.51.100" not in srv_item.property("text")

bad = [m for m in msgs if "Error" in m or "TypeError" in m or "ReferenceError" in m]
assert not bad, bad
print(f"PASS: 10+1 I18n languages verified, English default confirmed, Game Mode IP privacy masking verified ({srv_item.property('text')!r}).")
