"""Focused offscreen check of the home power popup; never installs or restarts Plasma."""
import os
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
from PySide6.QtCore import Q_ARG, QEventLoop, QMetaObject, QPointF, QTimer, QUrl, QObject, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem

here = Path(__file__).resolve().parent
source = here.parents[1] / 'com.arvin.dynamicisland' / 'contents'
run = Path(tempfile.mkdtemp(prefix='dynamic-island-power-'))
shutil.copytree(source / 'ui', run / 'ui', ignore=shutil.ignore_patterns('native'))
shutil.copytree(source / 'code', run / 'code')
shutil.copytree(here / 'native_stub', run / 'ui' / 'native')
shutil.copytree(source / 'images', run / 'images')
shutil.copy(here / 'Harness.qml', run)
messages = []
qInstallMessageHandler(lambda kind, context, message: messages.append(message))
app = QGuiApplication([])
engine = QQmlEngine()
engine.addImportPath(str(here / 'stubs'))
engine.setOfflineStoragePath(str(run / 'storage'))
component = QQmlComponent(engine, QUrl.fromLocalFile(str(run / 'Harness.qml')))
window = component.create()
assert window, '\n'.join(e.toString() for e in component.errors())

def wait():
    loop = QEventLoop()
    QTimer.singleShot(100, loop.quit)
    loop.exec()

def call(name, *args):
    assert QMetaObject.invokeMethod(window, name, *[Q_ARG('QVariant', a) for a in args])
    wait()

def item(name):
    found = window.findChild(QQuickItem, name)
    assert found is not None, name
    return found

def bounds(obj):
    pos = obj.mapToScene(QPointF(0, 0))
    return pos.x(), pos.y(), pos.x() + obj.width(), pos.y() + obj.height()

call('setOpen', True)
call('setTab', -1)
power = item('powerTile')
home = power.parentItem()
while home.property('openMenu') is None:
    home = home.parentItem()
root = window.property('root')
assert 'SystemMeter.qml' not in (source / 'ui' / 'HomeView.qml').read_text()
assert not window.findChildren(QQuickItem, 'powerSystemMeter')
for mode, width in ((0, 480), (1, 540)):
    for scale in (100, 115, 125, 135):
        call('setPrefs', {'sizeMode': mode, 'fontScale': scale, 'outlineEnabled': False})
        assert abs(power.width() - home.property('tileSize')) < 0.5
        assert abs(power.height() - home.property('tileSize')) < 0.5
        header, left, right = (item(n) for n in ('homeHeader', 'headerLeft', 'headerRight'))
        assert bounds(left)[2] <= bounds(right)[0], (width, scale, 'clock overlap')
        assert bounds(right)[2] <= bounds(header)[2] + 0.5, (width, scale, 'header overflow')
        home.setProperty('openMenu', 'power')
        wait()
        meter = item('powerSystemMeter')
        loader = item('powerMenuMeterLoader')
        assert len(window.findChildren(QQuickItem, 'powerSystemMeter')) == 1
        assert meter.property('live')
        assert meter.property('implicitWidth') <= loader.width(), (width, scale, 'meter overflow')
        cpu = meter.findChild(QObject, 'powerCpuSensor')
        ram = meter.findChild(QObject, 'powerRamSensor')
        for value, expected in ((0, '0%'), (100, '100%'), (-3, '0%'), (130, '100%'), (None, '—'), ('bad', '—')):
            cpu.setProperty('value', value)
            ram.setProperty('value', value)
            wait()
            assert meter.property('cpuText') == 'CPU ' + expected
            assert meter.property('ramText') == 'RAM ' + expected
        for name in ('powerCpuText', 'powerRamText'):
            text = item(name)
            assert text.property('font').pixelSize() >= 10
            assert bounds(text)[2] <= bounds(loader)[2]
        cpu.setProperty('value', 12)
        ram.setProperty('value', 44)
        wait()
        window.grabWindow().save(str(run / f'power-{width}-{scale}.png'))
        home.setProperty('openMenu', '')
        wait()
        assert not meter.property('live')
        assert not cpu.property('enabled')
        print(f'PASS {width}px / {scale}%: original tile, popup values, one meter, sensors paused on close')
for charge, icon in (('charging', 'battery-charging'), ('plugged', 'battery-plug'), ('battery', 'battery')):
    call('setPower', 'balanced', charge, 57, 80, 'balanced', 2400, 2100)
    QMetaObject.invokeMethod(home, 'refreshPowerState')
    wait()
    assert power.property('iconOn') == icon
    QMetaObject.invokeMethod(power, 'clicked')
    wait()
    assert home.property('activeProfile') == 'power-saver'
    QMetaObject.invokeMethod(power, 'clicked')
    wait()
    assert home.property('activeProfile') == 'balanced'
home.setProperty('openMenu', 'power')
wait()
call('setPrefs', {'showSystemMeter': False})
assert not item('powerMenuMeterLoader').isVisible()
assert not window.findChildren(QQuickItem, 'powerSystemMeter')
call('setPrefs', {'showSystemMeter': True})
meter = item('powerSystemMeter')
assert meter.property('live')
root.setProperty('islandVisible', False)
wait()
assert not meter.property('live')
errors = [m for m in messages if any(s in m for s in ('ReferenceError', 'TypeError', 'Binding loop', 'Cannot assign', 'is not a type'))]
assert not errors, '\n'.join(errors)
print('PASS power activation, charging states, setting, visibility; no QML binding errors')
print('Screenshots and isolated fixture:', run)
