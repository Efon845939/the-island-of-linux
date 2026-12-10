"""Verify EmojiPickerPopup.qml, EmojiData.js, and linux_tools.py emoji_picker / GIF89a backend."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic")

from PySide6.QtCore import QEventLoop, QObject, QRect, QTimer, QUrl, Property, Signal, Slot, qInstallMessageHandler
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


def test_python_emoji_backend():
    lt = load_linux_tools()
    prep = lt.emoji_picker_action("prepare_dir", "{}")
    rdir = Path(prep["dir"])
    assert rdir.is_dir() and not rdir.is_symlink()

    for gid in ("party", "heart", "fire", "lol", "wave", "clap", "think", "rocket", "star", "100"):
        data = lt._build_reaction_gif(gid, "#f0c36d")
        assert data.startswith(b"GIF89a"), f"{gid} missing GIF89a header"
        assert data.endswith(b"\x3b"), f"{gid} missing GIF trailer"
        assert b"NETSCAPE2.0" in data, f"{gid} missing loop extension"

    try:
        lt.emoji_picker_action("copy_png", json.dumps({"path": "/etc/passwd"}))
        raise AssertionError("copy_png should reject path outside runtime_dir")
    except ValueError:
        pass

    print("PASS: linux_tools emoji_picker & GIF89a generation")


class MockRootItem(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._open = True
        self._cx = 420
        self._cy = 260
        self._recent = ["🔥", "😎"]
        self.copied_texts = []
        self.copied_gifs = []
        self._ctx = {
            "outputValid": True,
            "outputRect": QRect(0, 0, 1920, 1080),
        }

    @Property(bool, notify=changed)
    def emojiPickerOpen(self):
        return self._open

    @emojiPickerOpen.setter
    def emojiPickerOpen(self, v):
        self._open = bool(v)
        self.changed.emit()

    @Property(int, notify=changed)
    def emojiCursorX(self):
        return self._cx

    @Property(int, notify=changed)
    def emojiCursorY(self):
        return self._cy

    @Property("QVariant", notify=changed)
    def emojiRecentList(self):
        return self._recent

    @Property(str, notify=changed)
    def emojiRuntimeDir(self):
        return ""

    @Property(str, notify=changed)
    def accentColor(self):
        return "#f0c36d"

    @Property(str, notify=changed)
    def islandSurfaceColor(self):
        return "#f00e1015"

    @Property(bool, notify=changed)
    def nativeGlassReady(self):
        return False

    @Property(bool, notify=changed)
    def blurEnabled(self):
        return False

    @Property("QVariantMap", notify=changed)
    def contextState(self):
        return self._ctx

    @Slot(str)
    def copyEmojiText(self, ch):
        self.copied_texts.append(ch)

    @Slot(str, str, str)
    def copyEmojiGif(self, gid, accent, title):
        self.copied_gifs.append((gid, accent, title))

    @Slot(str, str)
    def copyEmojiPng(self, path, title):
        pass

    @Slot()
    def closeEmojiPicker(self):
        self._open = False
        self.changed.emit()


def test_qml_emoji_picker():
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    warnings = []

    def handler(msg_type, ctx, msg):
        if "QML" in msg or "EmojiPickerPopup" in msg or "EmojiData" in msg:
            if "TypeError" in msg or "ReferenceError" in msg or "is not defined" in msg or "Cannot" in msg:
                warnings.append(msg)

    qInstallMessageHandler(handler)

    with tempfile.TemporaryDirectory() as tmp:
        sb = Path(tmp) / "ui"
        shutil.copytree(UI, sb, ignore=shutil.ignore_patterns("native"))
        shutil.copytree(ROOT / "tests/offscreen/native_stub", sb / "native")

        engine = QQmlEngine()
        engine.addImportPath(str(ROOT / "tests/offscreen"))

        comp = QQmlComponent(engine, QUrl.fromLocalFile(str(sb / "EmojiPickerPopup.qml")))
        assert comp.status() == QQmlComponent.Status.Ready, comp.errorString()

        mock_root = MockRootItem()
        popup = comp.createWithInitialProperties({"rootItem": mock_root})
        assert popup is not None, comp.errorString()

        loop = QEventLoop()
        QTimer.singleShot(300, loop.quit)
        loop.exec()

        assert len(popup.filteredEmojis().toVariant()) > 20
        popup.setProperty("searchQuery", "ateş")
        assert any(it["ch"] == "🔥" for it in popup.filteredEmojis().toVariant())
        popup.setProperty("searchQuery", "")

        popup.setProperty("activeTab", "kaomoji")
        assert len(popup.filteredKaomojis().toVariant()) >= 6

        popup.setProperty("activeTab", "symbol")
        assert len(popup.filteredSymbols().toVariant()) >= 10

        popup.setProperty("activeTab", "gif")
        assert len(popup.filteredGifs().toVariant()) == 10

        popup.setProperty("activeTab", "sticker")
        assert len(popup.filteredStickers().toVariant()) == 12

        popup.setProperty("activeTab", "emoji")
        popup.copyTextItem("🚀")
        assert mock_root.copied_texts == ["🚀"]

        # Render mainItem into QQuickView to capture visual screenshot
        main_item = popup.property("mainItem")
        view = QQuickView()
        view.setColor(0x090b10)
        view.resize(int(main_item.width()), int(main_item.height()))
        main_item.setParentItem(view.contentItem())
        popup.setProperty("morphProgress", 1.0)
        view.show()
        QTest.qWait(120)
        out_png = Path(os.environ.get("EMOJI_SCREENSHOT_OUT") or (Path(tmp) / "verify_emoji_picker.png"))
        view.grabWindow().save(str(out_png))
        view.close()
        popup.deleteLater()

    assert not warnings, f"QML runtime errors/warnings: {warnings}"
    print("PASS: EmojiPickerPopup.qml tabs, search, copy, and screenshot render")


if __name__ == "__main__":
    test_python_emoji_backend()
    test_qml_emoji_picker()
