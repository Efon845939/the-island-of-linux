"""Verify location-aware / clickable multi-day weather and non-live VOD (Disney+) media handling."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic")

from PySide6.QtCore import QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtQuick import QQuickItem

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "com.arvin.dynamicisland/contents"
UI = PKG / "ui"
CODE = PKG / "code"
_tmp_ui_ctx = None
if not (UI / "native/libislandglass.so").exists():
    _tmp_ui_ctx = tempfile.TemporaryDirectory()
    _sb = Path(_tmp_ui_ctx.name) / "ui"
    shutil.copytree(UI, _sb, ignore=shutil.ignore_patterns("native"))
    shutil.copytree(ROOT / "tests/offscreen/native_stub", _sb / "native")
    UI = _sb
sys.path.insert(0, str(CODE))

import linux_tools as lt  # noqa: E402

# 1. Verify Disney+ VOD does not trigger YouTube fallback or livestream status in linux_tools
assert lt._is_yt_media_context("", "https://www.disneyplus.com/play/9e7b1111", "", "Thunderbolts* | Disney+", "Disney+") is False
assert lt._is_yt_media_context("", "", "/tmp/firefox-mpris-1.png", "Thunderbolts* | Disney+", "Disney+") is False
assert lt._is_yt_media_context("", "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "", "Rick Astley", "") is True
pos, pos_known, length_us, eff_rate, seek_ts = lt._resolve_browser_timeline(
    "org.mpris.MediaPlayer2.firefox.instance_1_2200",
    "Thunderbolts* | Disney+",
    "Disney+",
    "https://www.disneyplus.com/play/9e7b1111-2222-3333-4444-555566667777",
    0,
    0,
    "Playing",
    1.0,
    None,
)
assert length_us == 0 and eff_rate == 1.0, (pos, pos_known, length_us, eff_rate, seek_ts)

# 2. Verify QML WeatherView clickable multi-day forecast & PillFace non-live VOD text
msgs = []
qInstallMessageHandler(lambda k, c, m: msgs.append(str(m)))
app = QGuiApplication([])

qml = f"""
import QtQuick
import QtQuick.Window
import "{UI.as_uri()}" as Island
import "{(UI / 'MediaStatus.js').as_uri()}" as MediaStatus

Window {{
    id: win
    width: 600; height: 520; visible: true
    color: "#111216"
    property int fetchCalls: 0
    property bool fetchForceArg: false

    QtObject {{
        id: mockRoot
        function setting(k, d) {{
            if (k === "uiLanguage") return 1;
            if (k === "weatherAutoLocation") return true;
            if (k === "showMedia") return true;
            if (k === "showClock") return true;
            return d;
        }}
        function fetchWeather(forceGeo) {{
            win.fetchCalls++;
            win.fetchForceArg = !!forceGeo;
        }}
        function formatDurationSec(s) {{
            var m = Math.floor(s / 60), r = Math.floor(s % 60);
            return (m < 10 ? "0" : "") + m + ":" + (r < 10 ? "0" : "") + r;
        }}
        property bool reduceMotion: true
        property bool compactSuppressed: false
        property bool pillResting: false
        property bool dnd: false
        property int activeTab: 3
        property bool hasAlert: false
        property bool indicatorActive: false
        property string weatherCity: "Ankara"
        property string weatherTemp: "19°"
        property string weatherDesc: "Mostly Clear"
        property string weatherIcon: "weather-few-clouds"
        property string weatherApparent: "18°"
        property string weatherMinMax: "12° / 21°"
        property string weatherHumidity: "%58"
        property string weatherWind: "14 km/h"
        property int weatherPrecipProb: 10
        property bool weatherAutoLocation: true
        property var forecastList: [
            {{
                dayIndex: 0, isToday: true, day: "Today", fullDay: "Today · 7 Dec",
                icon: "weather-few-clouds", temp: "19°", desc: "Mostly Clear",
                apparent: "18°", minMax: "12° / 21°", humidity: "%58", wind: "14 km/h", precipProb: 10
            }},
            {{
                dayIndex: 1, isToday: false, day: "Tue", fullDay: "Tue · 8 Dec",
                icon: "weather-clear", temp: "22°", desc: "Clear",
                apparent: "21°", minMax: "13° / 22°", humidity: "%48", wind: "11 km/h", precipProb: 5
            }},
            {{
                dayIndex: 2, isToday: false, day: "Wed", fullDay: "Wed · 9 Dec",
                icon: "weather-showers-scattered", temp: "23°", desc: "Drizzle",
                apparent: "22°", minMax: "15° / 24°", humidity: "%72", wind: "19 km/h", precipProb: 35
            }},
            {{
                dayIndex: 3, isToday: false, day: "Thu", fullDay: "Thu · 10 Dec",
                icon: "weather-clouds", temp: "17°", desc: "Cloudy",
                apparent: "16°", minMax: "10° / 17°", humidity: "%64", wind: "16 km/h", precipProb: 20
            }},
            {{
                dayIndex: 4, isToday: false, day: "Fri", fullDay: "Fri · 11 Dec",
                icon: "weather-showers", temp: "14°", desc: "Rain",
                apparent: "12°", minMax: "9° / 14°", humidity: "%84", wind: "25 km/h", precipProb: 80
            }}
        ]

        // Non-live VOD player (Disney+ movie with omitted mpris:length)
        property bool hasMedia: true
        property var audio: QtObject {{ property bool available: true; property bool muted: false; property int percent: 70; function toggleMute() {{}} function setPercent(p) {{}} }}
        property bool isPlaying: true
        property bool mediaIsLive: MediaStatus.isLiveTitle(currentPlayer.track)
        property bool mediaPositionKnown: true
        property bool mediaPositionEstimated: false
        property bool mediaMetaPending: false
        property double mediaLengthUs: 0
        property var currentPlayer: ({{
            track: "Thunderbolts* | Disney+",
            artist: "Disney+",
            identity: "Firefox",
            length: 0,
            position: 325000000,
            canSeek: false,
            canControl: true,
            canPause: true,
            canPlay: true,
            canGoNext: false,
            canGoPrevious: false,
            rate: 1,
            Previous: function() {{}},
            PlayPause: function() {{}},
            Next: function() {{}},
            updatePosition: function() {{}}
        }})
        property var mediaExtras: QtObject {{ property string lyrics: ""; property var queue: ({{ busy: false, data: ({{ items: [] }}), error: "" }}); function loadLyrics(){{}} function loadQueue(){{}} }}
    }}

    Island.WeatherView {{
        id: wv
        objectName: "weatherView"
        width: 520
        rootItem: mockRoot
    }}

    Island.MediaView {{
        id: mv
        objectName: "mediaView"
        y: 260
        width: 520
        rootItem: mockRoot
    }}

    property bool vodLiveFlag: MediaStatus.isLiveTitle("Thunderbolts* | Disney+")
    property bool realLiveFlag: MediaStatus.isLiveTitle("[LIVE] 24/7 Lofi Stream")
}}
"""

eng = QQmlEngine()
eng.addImportPath(str(ROOT / "tests/offscreen/stubs"))
comp = QQmlComponent(eng)
comp.setData(qml.encode("utf-8"), QUrl.fromLocalFile(str(ROOT / "tests/_verify_weather_media.qml")))
win = comp.create()
assert win is not None, [e.toString() for e in comp.errors()]

# Check WeatherView initial state (Today)
wv = win.findChild(QQuickItem, "weatherView")
assert wv.findChild(QQuickItem, "weatherHeroCity").property("text") == "Ankara"
assert wv.findChild(QQuickItem, "weatherHeroTemp").property("text") == "19°"
assert wv.findChild(QQuickItem, "weatherHeroFeels").property("text") == "Feels 18°", wv.findChild(QQuickItem, "weatherHeroFeels").property("text")
assert wv.findChild(QQuickItem, "weatherHeroHumidity").property("text") == "Humidity %58"
assert wv.findChild(QQuickItem, "weatherHeroWind").property("text") == "Wind 14 km/h"
assert wv.findChild(QQuickItem, "weatherHeroPrecip").property("text") == "Rain 10%"

# Select day card index 2 (Wed · 23° · Drizzle)
wv.setProperty("selectedIndex", 2)
assert wv.findChild(QQuickItem, "weatherHeroTemp").property("text") == "23°"
assert wv.findChild(QQuickItem, "weatherHeroDesc").property("text") == "Drizzle"
assert wv.findChild(QQuickItem, "weatherHeroFeels").property("text") == "Feels 22°"
assert wv.findChild(QQuickItem, "weatherHeroMinMax").property("text") == "Low / High 15° / 24°"
assert wv.findChild(QQuickItem, "weatherHeroHumidity").property("text") == "Humidity %72"
assert wv.findChild(QQuickItem, "weatherHeroWind").property("text") == "Wind 19 km/h"
assert wv.findChild(QQuickItem, "weatherHeroPrecip").property("text") == "Rain 35%"

# Return to Today
wv.setProperty("selectedIndex", 0)
assert wv.findChild(QQuickItem, "weatherHeroTemp").property("text") == "19°"

# Verify VOD (Disney+) vs real livestream in MediaView + MediaStatus
assert win.property("vodLiveFlag") is False
assert win.property("realLiveFlag") is True
mv = win.findChild(QQuickItem, "mediaView")
assert mv.property("live") is False, "Disney+ VOD must not flag MediaView.live = true"

# Check main.qml weather endpoints use HTTPS only and implement multi-day + location resolver
main_qml_text = (UI / "main.qml").read_text(encoding="utf-8")
for required_url in (
    "https://ipwho.is/",
    "https://get.geojs.io/v1/ip/geo.json",
    "https://geocoding-api.open-meteo.com/v1/search",
    "https://api.open-meteo.com/v1/forecast",
):
    assert required_url in main_qml_text, f"Missing expected HTTPS endpoint {required_url}"
assert "rebuildWeatherFromRaw" in main_qml_text and "_timezoneFallbackCity" in main_qml_text

bad = [m for m in msgs if "ReferenceError" in m or "TypeError" in m or "Binding loop" in m]
assert not bad, bad

print("PASS: Weather location/clickable 5-day view & Disney+ non-live VOD verification passed.")
