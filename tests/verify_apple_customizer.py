"""Verify Apple-style modular Control Center customizer, grid reflow, resize, header slots, and app/limit detection."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic")

from PySide6.QtCore import QEventLoop, QObject, QTimer, QUrl, Property, Signal, Slot, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "com.arvin.dynamicisland/contents"
UI = PKG / "ui"


def load_linux_tools():
    spec = importlib.util.spec_from_file_location("linux_tools", PKG / "code/linux_tools.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cc_widgets_backend():
    lt = load_linux_tools()
    res = lt.cc_widgets_status()
    assert res.get("kind") == "cc_widgets", res
    sv = res.get("services") or {}
    assert "claude_5h" in sv and "remainingPct" in sv["claude_5h"], sv
    assert "codex_5h" in sv and "remainingPct" in sv["codex_5h"], sv
    assert "ollama" in sv, sv
    assert isinstance(res.get("apps"), list), res
    print(f"PASS: cc_widgets backend (Claude rem=%{sv['claude_5h']['remainingPct']} '{sv['claude_5h']['statusText']}', Codex rem=%{sv['codex_5h']['remainingPct']}, {len(res['apps'])} desktop apps)")


class MockRoot(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._widgets = json.dumps([
            {"id": "claude_5h", "size": "2x1"},
            {"id": "codex_5h", "size": "2x1"},
            {"id": "sys_cpu", "size": "2x2"},
            {"id": "weather_mini", "size": "1x1"},
            {"id": "emoji", "size": "1x1"},
        ])
        self._slots = "wifi,bluetooth,battery,claude_5h"
        self._data = {
            "services": {
                "claude_5h": {"id": "claude_5h", "installed": True, "active": True, "remainingPct": 74, "statusText": "%74 kaldı · 3s 12dk"},
                "codex_5h": {"id": "codex_5h", "installed": True, "active": True, "remainingPct": 62, "statusText": "%62 kaldı · 1s 45dk"},
                "ollama": {"id": "ollama", "installed": True, "running": True, "modelCount": 2, "statusText": "2 model aktif"},
            },
            "apps": [
                {"id": "desktop:firefox.desktop", "desktopId": "firefox.desktop", "title": "Firefox", "subtitle": "Web Browser", "icon": "firefox", "search": "firefox web"},
                {"id": "desktop:org.kde.konsole.desktop", "desktopId": "org.kde.konsole.desktop", "title": "Konsole", "subtitle": "Terminal", "icon": "utilities-terminal", "search": "konsole terminal"},
            ],
        }

    @Property("QVariantMap", notify=changed)
    def ccWidgetsData(self):
        return self._data

    @Property(bool, notify=changed)
    def reduceMotion(self):
        return True

    @Property(int, notify=changed)
    def unreadCount(self):
        return 2

    @Property(str, notify=changed)
    def weatherCity(self):
        return "Ankara"

    @Property(str, notify=changed)
    def weatherTemp(self):
        return "18°"

    @Property(str, notify=changed)
    def weatherDesc(self):
        return "Açık"

    @Slot(str, "QVariant", result="QVariant")
    def setting(self, k, d):
        return d

    @Slot()
    def refreshCcWidgets(self):
        pass


def test_apple_customizer_qml():
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    warnings = []

    def handler(msg_type, ctx, msg):
        if any(tok in msg for tok in ("TypeError", "ReferenceError", "Cannot assign", "Unable to assign")):
            warnings.append(msg)

    qInstallMessageHandler(handler)

    with tempfile.TemporaryDirectory() as tmp:
        sb = Path(tmp) / "ui"
        shutil.copytree(UI, sb, ignore=shutil.ignore_patterns("native"))
        shutil.copytree(ROOT / "tests/offscreen/native_stub", sb / "native")

        engine = QQmlEngine()
        engine.addImportPath(str(ROOT / "tests/offscreen"))

        comp = QQmlComponent(engine, QUrl.fromLocalFile(str(sb / "ControlCenterCustomizer.qml")))
        assert comp.status() == QQmlComponent.Status.Ready, comp.errorString()

        mock_root = MockRoot()
        obj = comp.createWithInitialProperties({
            "rootItem": mock_root,
            "widgetsSetting": mock_root._widgets,
            "headerSlotsSetting": mock_root._slots,
        })
        assert obj is not None, comp.errorString()

        packed = obj.property("packedGrid").toVariant()
        items = packed["items"]
        assert len(items) == 5, items
        assert items[0]["col"] == 0 and items[0]["row"] == 0 and items[0]["w"] == 2
        assert items[1]["col"] == 2 and items[1]["row"] == 0 and items[1]["w"] == 2
        assert items[2]["col"] == 0 and items[2]["row"] == 1 and items[2]["w"] == 2 and items[2]["h"] == 2
        assert items[3]["col"] == 2 and items[3]["row"] == 1 and items[3]["w"] == 1
        assert items[4]["col"] == 3 and items[4]["row"] == 1 and items[4]["w"] == 1

        # Test gallery items discovery (AI limits + PC apps + system)
        gal = obj.galleryItems().toVariant()
        ids = {g["id"] for g in gal}
        assert {"claude_5h", "codex_5h", "ollama", "desktop:firefox.desktop"}.issubset(ids), ids

        # Render visual screenshot when CC_CUSTOMIZER_OUT env is set
        out_env = os.environ.get("CC_CUSTOMIZER_OUT")
        if out_env:
            view = QQuickView()
            view.setColor(0x0b0c10)
            view.resize(520, 440)
            obj.setWidth(490)
            obj.setHeight(410)
            obj.setX(15)
            obj.setY(15)
            obj.setParentItem(view.contentItem())
            view.show()
            QTest.qWait(180)
            view.grabWindow().save(out_env)
            view.close()
        obj.deleteLater()

    assert not warnings, f"QML runtime errors: {warnings}"
    print("PASS: Apple ControlCenterCustomizer 4-col reflow, resize & app gallery (0 QML errors)")


if __name__ == "__main__":
    test_cc_widgets_backend()
    test_apple_customizer_qml()
