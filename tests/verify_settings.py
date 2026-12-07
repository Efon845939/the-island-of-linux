#!/usr/bin/env python3
"""Load each settings page; check schema, ranges and configuration bindings."""
import os
import shutil
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET
from PySide6.QtCore import QUrl, QTimer, QEventLoop, QMetaObject, Q_ARG, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQml import QQmlEngine, QQmlComponent
app = QGuiApplication([])
messages: list[str] = []
qInstallMessageHandler(lambda _kind, _context, message: messages.append(message))
base = Path(__file__).resolve().parents[1]
ui = base / 'com.arvin.dynamicisland/contents/ui'
_tmp_ui_ctx = None
if not (ui / 'native/libislandglass.so').exists():
    _tmp_ui_ctx = tempfile.TemporaryDirectory()
    _sb = Path(_tmp_ui_ctx.name) / 'ui'
    shutil.copytree(ui, _sb, ignore=shutil.ignore_patterns('native'))
    shutil.copytree(base / 'tests/offscreen/native_stub', _sb / 'native')
    ui = _sb
ns = {'k': 'http://www.kde.org/standards/kcfg/1.0'}
schema = ET.parse(base / 'com.arvin.dynamicisland/contents/config/main.xml')
entries = {entry.attrib['name']: entry for entry in schema.findall('.//k:entry', ns)}
engine = QQmlEngine()
engine.addImportPath(str(base / 'tests/offscreen/stubs'))
count = 0
for page in ['Layout', 'Content', 'Activity', 'Behavior']:
    path = ui / f'config{page}.qml'
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
    item = component.create()
    assert item is not None, '\n'.join(error.toString() for error in component.errors())
    window = QQuickWindow()
    window.setColor('#202024')
    window.resize(720, 820)
    item.setParentItem(window.contentItem())
    item.setWidth(688)
    item.setHeight(788)
    item.setX(16)
    item.setY(16)
    window.show()
    loop = QEventLoop()
    QTimer.singleShot(180, loop.quit)
    loop.exec()
    # Every cfg_ key is declared once in SettingsPage.qml (Plasma passes all of them to each page).
    for kind, key, default in re.findall(r'property (bool|int) cfg_(\w+): (\w+)', (ui / 'SettingsPage.qml').read_text()):
        assert key in entries, key
        expected = default == 'true' if kind == 'bool' else int(default)
        assert item.property('cfg_' + key) == expected, key
        schema_default = entries[key].find('k:default', ns).text
        assert schema_default == default, (key, schema_default, default)
        changed = not expected if kind == 'bool' else expected + 1
        assert QMetaObject.invokeMethod(item, 'setValue', Q_ARG('QVariant', key), Q_ARG('QVariant', changed))
        assert item.property('cfg_' + key) == changed, key
        item.setProperty('cfg_' + key, expected)
        count += 1
    window.grabWindow().save(str(Path(tempfile.gettempdir()) / f'preview-settings-{page.lower()}.png'))
    window.hide()
    item.setParentItem(None)
    item.deleteLater()
    print(f'{page}: schema defaults and cfg bindings passed')
errors = [message for message in messages if any(term in message for term in ['TypeError', 'ReferenceError', 'Cannot assign', 'Binding loop', 'is not a type', 'Unable to assign'])]
assert not errors, '\n'.join(errors)
print(f'PASS: {count} settings across four pages; no QML errors.')
