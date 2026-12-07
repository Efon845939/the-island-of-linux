"""Focused offscreen check of the Wi-Fi popup footer; never installs or restarts Plasma."""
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
run = Path(tempfile.mkdtemp(prefix='dynamic-island-wifi-'))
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

def network_rows():
    def walk(parent):
        result = []
        for child in parent.childItems():
            if child.objectName() == 'wifiNetworkRow':
                result.append(child)
            result.extend(walk(child))
        return result
    return walk(window.contentItem())

call('setOpen', True)
call('setTab', -1)
menu = item('homeQuickMenu')
# This is the copied fake LinuxTools object; no real network helper is loaded.
tools = menu.property('netTools')
bt_tools = menu.property('btTools')
networks = [
    dict(
        ssid=f'Test network {i:02d}',
        active=(i == 0),
        saved=(i < 2),
        secure=True,
        signal=80 - i,
        speed={'downloadMbps': 92.4, 'uploadMbps': 31.2, 'pingMs': 18, 'timestamp': 9999999999} if i < 2 else None,
    )
    for i in range(18)
]
tools.setProperty('data', {'networks': networks, 'wired': {'connected': True, 'name': 'Fake Ethernet'}})
bt_tools.setProperty('data', {'enabled': True, 'devices': [
    {'address': '11:22:33:44:55:66', 'name': 'Sony XM5', 'connected': False},
    {'address': 'AA:BB:CC:DD:EE:FF', 'name': 'DualSense', 'connected': False},
]})
home = item('powerTile').parentItem()
while home.property('openMenu') is None:
    home = home.parentItem()
home.setProperty('openMenu', 'bluetooth')
wait(); wait()
def find_obj(name):
    def walk(parent):
        out = [parent] if parent.objectName() == name else []
        for c in parent.childItems():
            out.extend(walk(c))
        return out
    return walk(window.contentItem())
bt_rows = [r for r in find_obj('btDeviceRow') if r.isVisible()]
assert len(bt_rows) == 2, f'Known paired BT devices must show immediately without Daha fazla, got {len(bt_rows)} (total={len(find_obj("btDeviceRow"))}, content={menu.property("content")}, enabled={menu.property("radios")})'
home.setProperty('openMenu', '')
wait()
for mode, width in ((0, 480), (1, 540)):
    for scale in (100, 115, 135):
        call('setPrefs', {'sizeMode': mode, 'fontScale': scale, 'outlineEnabled': False})
        home.setProperty('openMenu', 'wifi')
        wait()
        more = item('wifiMoreButton')
        speed_btn = item('wifiSpeedtestButton')
        speed_lbl = item('wifiSpeedtestLabel')
        wifi_sw = item('wifiSwitch')
        scroller = item('quickMenuScroller')
        assert more.isVisible() and more.isEnabled()
        assert speed_btn.isVisible() and speed_btn.isEnabled()
        assert speed_lbl.isVisible() and wifi_sw.isVisible()
        bx, by, br, bb = bounds(speed_btn)
        lx, ly, lr, lb = bounds(speed_lbl)
        sx, sy, sr, sb = bounds(wifi_sw)
        assert abs((lx - bx) - (br - lr)) <= 1.0, (width, scale, 'speedtest horizontal drift', (bx, br, lx, lr))
        assert abs((ly - by) - (bb - lb)) <= 1.0, (width, scale, 'speedtest vertical drift', (by, bb, ly, lb))
        assert lx >= bx + 6 and br - lr >= 6 and ly >= by + 2 and bb - lb >= 2, (width, scale, 'speedtest padding too tight', (bx, by, br, bb, lx, ly, lr, lb))
        assert abs(((by + bb) / 2.0) - ((sy + sb) / 2.0)) <= 1.0, (width, scale, 'speedtest vs switch vertical misalignment', (by, bb, sy, sb))
        assert sx >= br + 4, (width, scale, 'speedtest overlaps switch', (br, sx))
        menu.setProperty('speedTesting', True)
        wait()
        assert speed_lbl.property('text') == 'Ölçülüyor…'
        bx2, by2, br2, bb2 = bounds(speed_btn)
        lx2, ly2, lr2, lb2 = bounds(speed_lbl)
        sx2, sy2, sr2, sb2 = bounds(wifi_sw)
        assert abs((lx2 - bx2) - (br2 - lr2)) <= 1.0, (width, scale, 'measuring horizontal drift', (bx2, br2, lx2, lr2))
        assert abs((ly2 - by2) - (bb2 - lb2)) <= 1.0, (width, scale, 'measuring vertical drift', (by2, bb2, ly2, lb2))
        assert sx2 >= br2 + 4, (width, scale, 'measuring overlaps switch', (br2, sx2))
        menu.setProperty('speedTesting', False)
        wait()
        hl = item('headerLeft')
        meter = item('homeCpuRamOverlay')
        gpu_txt = item('homeHeaderGpuText')
        vram_txt = item('homeHeaderVramText')
        assert gpu_txt.isVisible() and '27%' in str(gpu_txt.property('text')), gpu_txt.property('text')
        assert vram_txt.isVisible() and '68%' in str(vram_txt.property('text')), vram_txt.property('text')
        assert bounds(meter)[0] >= bounds(hl)[2] + 4.0, (width, scale, 'sys meter collides with clock', bounds(meter), bounds(hl))
        window.grabWindow().save(str(run / f'wifi-top-{width}-{scale}.png'))
        assert more.property('text') == 'Daha fazla'
        assert len(network_rows()) == 2, f'Expected active + saved networks immediately, got {len(network_rows())}'
        assert '92.4' in str(network_rows()[0].property('note')), network_rows()[0].property('note')
        for expanded in (True, False):
            QMetaObject.invokeMethod(more, 'clicked')
            wait()
            assert menu.property('showAll') == expanded
            assert more.property('text') == ('Daha az' if expanded else 'Daha fazla')
            rows = network_rows()
            assert len(rows) == (18 if expanded else 2)
            mx, my, mr, mb = bounds(more)
            px, py, pr, pb = bounds(menu)
            assert px <= mx and mr <= pr and py <= my and mb <= pb
            assert 0 <= my and mb <= window.height(), (width, scale, 'offscreen footer')
            assert bounds(scroller)[3] <= my, (width, scale, 'footer overlaps list')
            if expanded:
                assert scroller.property('contentHeight') > scroller.height()
                scroller.setProperty('contentY', scroller.property('contentHeight') - scroller.height())
                wait()
                last = next(r for r in rows if r.property('title') == 'Test network 17')
                assert bounds(last)[1] >= bounds(scroller)[1] - 0.5
                assert bounds(last)[3] <= bounds(scroller)[3] + 0.5
                window.grabWindow().save(str(run / f'wifi-{width}-{scale}.png'))
        home.setProperty('openMenu', '')
        wait()
        print(f'PASS {width}px / {scale}%: More visible, 2 -> 18 -> 2 rows (saved+speed immediate), last network reachable, footer inside popup')
errors = [m for m in messages if any(s in m for s in ('ReferenceError', 'TypeError', 'Binding loop', 'Cannot assign', 'is not a type'))]
assert not errors, '\n'.join(errors)
assert not any(m.startswith('ACT netmenu') for m in messages)
print('PASS no QML binding errors; no network actions; screenshots:', run)
