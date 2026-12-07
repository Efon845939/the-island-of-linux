#!/usr/bin/env python3
"""Open each settings page the way Plasma's AppletConfiguration.open() does: initial properties "title" plus
cfg_<key> and cfg_<key>Default for every key of main.xml. No page may warn about a missing or overriding property."""
import os
import shutil
import tempfile
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
from pathlib import Path
import xml.etree.ElementTree as ET
from PySide6.QtCore import QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent
app = QGuiApplication([])
messages: list[str] = []
qInstallMessageHandler(lambda _kind, _context, message: messages.append(message))
repo = Path(__file__).resolve().parents[1]
base = repo / 'com.arvin.dynamicisland/contents'
ui_dir = base / 'ui'
_tmp_ui_ctx = None
if not (ui_dir / 'native/libislandglass.so').exists():
    _tmp_ui_ctx = tempfile.TemporaryDirectory()
    _sb = Path(_tmp_ui_ctx.name) / 'ui'
    shutil.copytree(ui_dir, _sb, ignore=shutil.ignore_patterns('native'))
    shutil.copytree(repo / 'tests/offscreen/native_stub', _sb / 'native')
    ui_dir = _sb
ns = {'k': 'http://www.kde.org/standards/kcfg/1.0'}
props: dict = {}
for entry in ET.parse(base / 'config/main.xml').findall('.//k:entry', ns):
    node = entry.find('k:default', ns); kind = entry.attrib['type']; text = node.text if node is not None else None
    value = (text == 'true') if kind == 'Bool' else int(text) if kind == 'Int' else (text or '')
    props['cfg_' + entry.attrib['name']] = value
    props['cfg_' + entry.attrib['name'] + 'Default'] = value
engine = QQmlEngine()
engine.addImportPath(str(Path(__file__).resolve().parents[1] / 'tests/offscreen/stubs'))
bad = ['does not have a property', 'overrides a member', 'Cannot assign', 'Could not set initial property']
for page in ['Layout', 'Content', 'Activity', 'Assistant', 'Behavior']:
    messages.clear()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(ui_dir / f'config{page}.qml')))
    item = component.createWithInitialProperties({'title': page, **props})
    assert item is not None, '\n'.join(error.toString() for error in component.errors())
    found = [message for message in messages if any(term in message for term in bad)]
    assert not found, page + ':\n' + '\n'.join(found[:10])
    assert item.property('title') == page, page
    item.deleteLater()
    print(f'{page}: {len(props) + 1} initial properties accepted')
print('PASS: every settings page takes all Plasma config properties without warnings.')
# Plasma's Apply logic (AppletConfiguration.qml): isConfigurationChanged() skips keys the page does not have as
# own properties, saveConfig() writes keys found with "in". Both must see the cfg_ keys declared in SettingsPage.
probe = QQmlComponent(engine)
probe.setData(b'''import QtQuick
Loader {
    source: "file://%s"
    function check() {
        const page = item, before = page.cfg_sizeMode;
        const seen = [page.hasOwnProperty("cfg_sizeMode"), "cfg_sizeMode" in page, page.hasOwnProperty("cfg_showMedia")];
        page.cfg_sizeMode = before === 2 ? 1 : 2;
        const changed = page.hasOwnProperty("cfg_sizeMode") && before != page.cfg_sizeMode && before.toString() != page.cfg_sizeMode.toString();
        return seen.concat([changed]).join(",");
    }
}''' % str(ui_dir / 'configLayout.qml').encode(), QUrl.fromLocalFile(str(ui_dir / 'ApplyProbe.qml')))
loader = probe.create()
assert loader is not None, '\n'.join(error.toString() for error in probe.errors())
from PySide6.QtCore import QMetaObject, Q_RETURN_ARG, Q_ARG
result = QMetaObject.invokeMethod(loader, 'check', Q_RETURN_ARG('QVariant'))
assert result == 'true,true,true,true', result
print('PASS: Plasma Apply sees the inherited cfg_ keys (hasOwnProperty, in, change detection).')
