#!/usr/bin/env python3
"""Verify ResourceGuardian prediction/SIGSTOP/thermal/actions + IslandScene resource alert UI."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock as py_mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')

BASE = Path(__file__).resolve().parents[1] / 'com.arvin.dynamicisland'
UI = BASE / 'contents/ui'
sys.path.insert(0, str(BASE / 'contents/code'))

import resource_guard as rg  # noqa: E402
import linux_tools  # noqa: E402

# 1. Test runaway RAM prediction triggers SIGSTOP cleanly & resume/kill clears alert
with tempfile.TemporaryDirectory(prefix='rg-test-') as tmp:
    tdir = Path(tmp)
    state_p = tdir / 'rg.json'
    snooze_p = tdir / 'rg-snooze.json'
    with py_mock.patch.object(rg, 'STATE_PATH', state_p), \
         py_mock.patch.object(rg, 'SNOOZE_PATH', snooze_p):
        guardian = rg.ResourceGuardian()

        # Spawn a harmless sleeper subprocess that we can safely SIGSTOP/SIGCONT/SIGKILL!
        victim = subprocess.Popen(['sleep', '30'])
        try:
            stat_txt = Path(f'/proc/{victim.pid}/stat').read_text(encoding='utf-8')
            ticks = int(stat_txt.rsplit(')', 1)[1].split()[19])

            mem_ok = {'memTotalMb': 31331.0, 'memAvailMb': 16000.0, 'memUsedPct': 48.0, 'swapUsedMb': 0.0}
            # 1a. App startup spike (1.5 GB while 16 GB free) MUST NOT freeze!
            for step_i, rss_val in enumerate([1300.0, 1500.0, 1750.0]):
                fake_procs = [
                    {'pid': victim.pid, 'ppid': os.getpid(), 'startTicks': ticks, 'comm': 'Antigravity',
                     'cmd': '/opt/antigravity/antigravity', 'rssMb': rss_val, 'cpuTicks': 100 + step_i * 80,
                     'stopped': False, 'protected': False},
                ]
                with py_mock.patch.object(rg, 'read_meminfo', return_value=mem_ok), \
                     py_mock.patch.object(rg, 'read_temps', return_value=(72.0, 60.0)), \
                     py_mock.patch.object(rg, 'scan_user_processes', return_value=fake_procs):
                    startup_out = guardian.step(now_ts=100.0 + step_i * 1.5, write_state=True)
            assert startup_out['alert'] is False and startup_out['pausedPids'] == [], startup_out

            # 1b. Stage 1 (~29 GB used and climbing): warns ONLY, does NOT freeze!
            for step_i, avail_val in enumerate([2450.0, 2250.0]):
                mem_warn = {'memTotalMb': 31331.0, 'memAvailMb': avail_val, 'memUsedPct': 92.8, 'swapUsedMb': 500.0}
                fake_procs = [
                    {'pid': victim.pid, 'ppid': os.getpid(), 'startTicks': ticks, 'comm': 'WhatsApp',
                     'cmd': 'chromium --app=https://web.whatsapp.com', 'rssMb': 3400.0, 'cpuTicks': 300,
                     'stopped': False, 'protected': False},
                ]
                with py_mock.patch.object(rg, 'read_meminfo', return_value=mem_warn), \
                     py_mock.patch.object(rg, 'read_temps', return_value=(72.0, 60.0)), \
                     py_mock.patch.object(rg, 'scan_user_processes', return_value=fake_procs):
                    warn_out = guardian.step(now_ts=110.0 + step_i * 1.5, write_state=True)
            assert warn_out['alert'] is True and warn_out['level'] == 'ram' and warn_out['pausedPids'] == [], warn_out
            assert rg._friendly_proc_name('chromium', 'chromium --app=https://web.whatsapp.com') == 'WhatsApp'

            # 1c. Stage 2 (~31 GB used / <=1 GB free): freezes highest-RAM non-protected process
            stopped_signals = []
            orig_sig = rg.signal_process

            def spy_sig(pid, st, sig):
                ok = orig_sig(pid, st, sig)
                stopped_signals.append((pid, sig, ok))
                return ok

            mem_crit = {'memTotalMb': 31331.0, 'memAvailMb': 800.0, 'memUsedPct': 97.4, 'swapUsedMb': 1200.0}
            fake_crit = [
                {'pid': 999991, 'ppid': 1, 'startTicks': 100, 'comm': 'kwin_wayland', 'cmd': 'kwin_wayland',
                 'rssMb': 9000.0, 'cpuTicks': 1000, 'stopped': False, 'protected': True},
                {'pid': victim.pid, 'ppid': os.getpid(), 'startTicks': ticks, 'comm': 'WhatsApp',
                 'cmd': 'chromium --app=https://web.whatsapp.com', 'rssMb': 4200.0, 'cpuTicks': 400,
                 'stopped': False, 'protected': False},
            ]
            with py_mock.patch.object(rg, 'read_meminfo', return_value=mem_crit), \
                 py_mock.patch.object(rg, 'read_temps', return_value=(72.0, 60.0)), \
                 py_mock.patch.object(rg, 'emergency_checkpoint'), \
                 py_mock.patch.object(rg, 'scan_user_processes', return_value=fake_crit), \
                 py_mock.patch.object(rg, 'signal_process', side_effect=spy_sig):
                out = guardian.step(now_ts=120.0, write_state=True)

            assert out['alert'] is True and out['level'] == 'ram', out
            assert len(out['pausedPids']) == 1 and out['pausedPids'][0]['pid'] == victim.pid, out
            assert any(pid == victim.pid and sig == signal.SIGSTOP and ok for pid, sig, ok in stopped_signals), stopped_signals
            p_state = Path(f'/proc/{victim.pid}/stat').read_text().rsplit(')', 1)[1].split()[0]
            assert p_state == 'T', f'Victim must be stopped (T), got {p_state}'

            # Resume via linux_tools.resource_guard_action -> sends SIGCONT & snoozes!
            res_res = linux_tools.resource_guard_action(json.dumps({'action': 'resume', 'id': f'{victim.pid}:{ticks}'}))
            assert res_res['ok'] is True
            time.sleep(0.05)
            p_state_after = Path(f'/proc/{victim.pid}/stat').read_text().rsplit(')', 1)[1].split()[0]
            assert p_state_after != 'T', f'Victim must resume after SIGCONT, got {p_state_after}'

            # Thermal overheat test: 5 consecutive ticks >= 97C triggers warning (95-96C stays normal), >=99C + high CPU triggers SIGSTOP
            guardian2 = rg.ResourceGuardian()
            for tick in range(5):
                with py_mock.patch.object(rg, 'read_meminfo', return_value=mem_ok), \
                     py_mock.patch.object(rg, 'read_temps', return_value=(96.0, 80.0)), \
                     py_mock.patch.object(rg, 'scan_user_processes', return_value=[]):
                    cool_therm = guardian2.step(now_ts=190.0 + tick * 1.5, write_state=True)
            assert cool_therm['alert'] is False, f'96C must stay normal, got {cool_therm}'
            for tick in range(5):
                fake_hot = [
                    {'pid': victim.pid, 'ppid': os.getpid(), 'startTicks': ticks, 'comm': 'spinner.py',
                     'cmd': 'python3 spinner.py', 'rssMb': 300.0, 'cpuTicks': 100 + tick * 200,
                     'stopped': False, 'protected': False},
                ]
                with py_mock.patch.object(rg, 'read_meminfo', return_value=mem_ok), \
                     py_mock.patch.object(rg, 'read_temps', return_value=(97.5, 80.0)), \
                     py_mock.patch.object(rg, 'scan_user_processes', return_value=fake_hot):
                    therm = guardian2.step(now_ts=200.0 + tick * 1.5, write_state=True)
            assert therm['alert'] is True and therm['level'] == 'thermal', therm

            # Healthy ffmpeg render test: 57% RAM, 80C temp, load1=25.4, 87% iGPU VRAM (7.5% GTT) MUST NOT freeze!
            snooze_p.unlink(missing_ok=True)
            guardian_render = rg.ResourceGuardian()
            mem_57 = {'memTotalMb': 31331.0, 'memAvailMb': 13461.0, 'memUsedPct': 57.0, 'swapUsedMb': 680.0}
            gpu_render = {'vramUsedMb': 446.0, 'vramTotalMb': 512.0, 'vramPct': 87.1, 'gttUsedMb': 1180.0, 'gttTotalMb': 15666.0, 'gttPct': 7.5, 'gpuBusyPct': 95.0}
            for tick in range(10):
                fake_render = [
                    {'pid': victim.pid, 'ppid': os.getpid(), 'startTicks': ticks, 'comm': 'ffmpeg',
                     'cmd': 'ffmpeg -i frames/%04d.png out.mp4', 'rssMb': 1200.0, 'cpuTicks': 100 + tick * 1200,
                     'stopped': False, 'protected': False},
                ]
                with py_mock.patch.object(rg, 'CPU_CORES', 16), \
                     py_mock.patch.object(rg, 'read_meminfo', return_value=mem_57), \
                     py_mock.patch.object(rg, 'read_temps', return_value=(80.2, 63.0)), \
                     py_mock.patch.object(rg, 'read_vram_and_gpu', return_value=gpu_render), \
                     py_mock.patch.object(rg, 'read_loadavg', return_value=25.4), \
                     py_mock.patch.object(rg, 'scan_user_processes', return_value=fake_render):
                    rnd_out = guardian_render.step(now_ts=250.0 + tick * 1.5, write_state=True)
            assert rnd_out['alert'] is False and rnd_out['pausedPids'] == [], rnd_out

            # VRAM/GTT exhaustion test: sustained >=85% GTT triggers SIGSTOP on top GPU hog + emergency_checkpoint
            snooze_p.unlink(missing_ok=True)
            guardian3 = rg.ResourceGuardian()
            gpu_crit = {'vramUsedMb': 495.0, 'vramTotalMb': 512.0, 'vramPct': 96.7, 'gttUsedMb': 13800.0, 'gttTotalMb': 15666.0, 'gttPct': 88.1, 'gpuBusyPct': 99.0}
            for tick in range(5):
                fake_gpu_hog = [
                    {'pid': victim.pid, 'ppid': os.getpid(), 'startTicks': ticks, 'comm': 'ffmpeg',
                     'cmd': 'ffmpeg -i in.mp4 out.mp4', 'rssMb': 900.0, 'cpuTicks': 100 + tick * 150,
                     'stopped': False, 'protected': False},
                ]
                with py_mock.patch.object(rg, 'read_meminfo', return_value=mem_ok), \
                     py_mock.patch.object(rg, 'read_temps', return_value=(78.0, 82.0)), \
                     py_mock.patch.object(rg, 'read_vram_and_gpu', return_value=gpu_crit), \
                     py_mock.patch.object(rg, 'read_loadavg', return_value=4.0), \
                     py_mock.patch.object(rg, 'proc_drm_mem_mb', return_value=(280.0, 9200.0)), \
                     py_mock.patch.object(rg, 'emergency_checkpoint') as chk_mock, \
                     py_mock.patch.object(rg, 'scan_user_processes', return_value=fake_gpu_hog):
                    vram_out = guardian3.step(now_ts=300.0 + tick * 1.5, write_state=True)
            assert vram_out['alert'] is True and vram_out['level'] == 'vram', vram_out
            assert len(vram_out['pausedPids']) == 1 and vram_out['pausedPids'][0]['pid'] == victim.pid, vram_out
            assert vram_out['lastCheckpointMs'] > 0 and chk_mock.called, vram_out
            linux_tools.resource_guard_action(json.dumps({'action': 'resume', 'id': f'{victim.pid}:{ticks}'}))
            time.sleep(0.05)

            # CPU thrashing test: sustained extreme load1 (>= 3.5x cores) freezes top CPU hog
            snooze_p.unlink(missing_ok=True)
            guardian4 = rg.ResourceGuardian()
            gpu_ok = {'vramUsedMb': 200.0, 'vramTotalMb': 512.0, 'vramPct': 39.0, 'gttUsedMb': 500.0, 'gttTotalMb': 16000.0, 'gttPct': 3.1, 'gpuBusyPct': 20.0}
            for tick in range(8):
                fake_cpu_hog = [
                    {'pid': victim.pid, 'ppid': os.getpid(), 'startTicks': ticks, 'comm': 'blender',
                     'cmd': 'blender -b scene.blend', 'rssMb': 700.0, 'cpuTicks': 100 + tick * 450,
                     'stopped': False, 'protected': False},
                ]
                with py_mock.patch.object(rg, 'read_meminfo', return_value=mem_ok), \
                     py_mock.patch.object(rg, 'read_temps', return_value=(78.0, 70.0)), \
                     py_mock.patch.object(rg, 'read_vram_and_gpu', return_value=gpu_ok), \
                     py_mock.patch.object(rg, 'read_loadavg', return_value=rg.CPU_CORES * 3.8), \
                     py_mock.patch.object(rg, 'emergency_checkpoint'), \
                     py_mock.patch.object(rg, 'scan_user_processes', return_value=fake_cpu_hog):
                    cpu_out = guardian4.step(now_ts=400.0 + tick * 1.5, write_state=True)
            assert cpu_out['alert'] is True and cpu_out['level'] == 'cpu', cpu_out
            assert len(cpu_out['pausedPids']) == 1 and cpu_out['pausedPids'][0]['pid'] == victim.pid, cpu_out

            # Kill via resource_guard_action
            kill_res = linux_tools.resource_guard_action(json.dumps({'action': 'kill', 'id': f'{victim.pid}:{ticks}'}))
            assert kill_res['ok'] is True
            victim.wait(timeout=3)
        finally:
            if victim.poll() is None:
                victim.kill()
                victim.wait()

# 2. Verify IslandScene resource alert UI renders actions + quick process list without QML warnings
from PySide6.QtCore import QEventLoop, QObject, QTimer, QUrl, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402
from shiboken6 import delete  # noqa: E402

os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
app = QGuiApplication([])
messages = []
qInstallMessageHandler(lambda k, c, m: messages.append(m))
engine = QQmlEngine()
engine.addImportPath(str(BASE.parent / 'tests/offscreen/stubs'))
_ui_dir = UI
_tmp_ui_ctx = None
if not (UI / 'native/libislandglass.so').exists():
    _tmp_ui_ctx = tempfile.TemporaryDirectory()
    _sb = Path(_tmp_ui_ctx.name) / 'ui'
    shutil.copytree(UI, _sb, ignore=shutil.ignore_patterns('native'))
    shutil.copytree(BASE.parent / 'tests/offscreen/native_stub', _sb / 'native')
    _ui_dir = _sb
comp = QQmlComponent(engine)
qml = '''import QtQuick
import "file://UI"
Window {
    width: 600; height: 600; visible: true
    QtObject {
        id: mock
        objectName: "mock"
        property var preferences: ({})
        property bool reduceMotion: true
        property bool islandVisible: true
        property bool alertExpanded: true
        property bool hasAlert: true
        property bool alertOnly: true
        property bool indicatorOnly: false
        property bool compactGameAlert: false
        property bool gameContextActive: false
        property bool gameAlertMode: false
        property bool hasMedia: false
        property bool hasPlayback: false
        property bool dnd: false
        property int activeTab: 1
        property real islandScale: 1
        property real compactHeight: 34
        property real compactWidth: 180
        property real expandedWidth: 480
        property int gestureStage: 0
        property string alertSenderKey: ""
        property var alertMedia: ({})
        property bool mediaOverlayVisible: false
        property var notificationArchive: ({entries: [], unreadCount: 0, markRead: function(){}})
        property string shortDateString: "7 Ara"
        property string shortTimeString: "18:52"
        property string timeString: "18:52:00"
        property string secondString: "00"
        property string dateString: "7 Aralık 2026"
        property string weatherIcon: ""
        property string weatherTemp: ""
        property string weatherCity: ""
        property string alertAvatar: ""
        property var activeAiAgents: []
        property var pillDots: []
        property bool isPlaying: false
        property bool powerSaver: false
        property bool compactSuppressed: false
        property bool indicatorActive: false
        property var assistant: ({busy: false})
        property string closedFaceIcon: ""
        property string closedFaceText: ""
        property color closedFaceTint: "#ffffff"
        property bool hasUrgentNotif: false
        property int unreadCount: 0
        property int notifCount: 0
        property real screenWidth: 1920
        property real screenHeight: 1080
        property var contextState: ({fullscreen: false, game: false})
        property string alertTitle: "İşlem Donduruldu · verify_leak.py"
        property string alertMessage: "Ani bellek artışı nedeniyle donduruldu."
        property string alertIcon: "utilities-system-monitor"
        property string alertId: "rg:1"
        property string alertCustomReplyKind: "resource_guard"
        property var alertActionNames: ["rg_resume:123:1", "rg_kill:123:1", "rg_menu", "rg_dismiss"]
        property var alertActionLabels: ["Devam Et", "Kill", "Hızlı Kill Menüsü", "Gizle"]
        property var resourceGuardProcesses: [
            {id: "123:1", pid: 123, name: "verify_leak.py", rssMb: 2800, cpuPct: 165, stopped: true},
            {id: "456:2", pid: 456, name: "zen", rssMb: 900, cpuPct: 24, stopped: false}
        ]
        property bool alertIsPrivate: false
        property var alertStackEntries: []
        property int alertStackCount: 1
        property string alertStackedText: ""
        property string alertPicture: ""
        property bool alertHasMediaPreview: false
        property bool alertCanReply: false
        property string alertReplyUnsupportedText: ""
        property string alertQuoteSnippet: ""
        property string alertReplyPlaceholder: ""
        property string notifWebPreviewUrl: ""
        property var lastAction: ""
        property var lastRg: ""
        function setting(k, f) { return preferences[k] === undefined ? f : preferences[k]; }
        function invokeAlertAction(a) { lastAction = a; return true; }
        function runResourceGuardAction(act, ident) { lastRg = act + ":" + ident; return true; }
        function dismissAlert() {}
    }
    IslandScene {
        id: scene
        objectName: "scene"
        rootItem: mock
        opened: false
        alertOnly: true
        alertExpanded: true
    }
}
'''.replace('file://UI', _ui_dir.as_uri())

comp.setData(qml.encode(), QUrl.fromLocalFile(str(_ui_dir / 'VerifyRgHarness.qml')))
win = comp.create()
assert win, [e.toString() for e in comp.errors()]
loop = QEventLoop(); QTimer.singleShot(60, loop.quit); loop.exec()
scene = win.findChild(QQuickItem, 'scene')
assert scene.property('isResourceAlert') is True
assert scene.property('showAlertActions') is True
rg_list = win.findChild(QQuickItem, 'alertResourceList')
act_row = win.findChild(QQuickItem, 'alertActionRow')
assert rg_list is not None and rg_list.isVisible()
assert act_row is not None and act_row.isVisible()
bad = [m for m in messages if any(s in m for s in ('ReferenceError', 'TypeError', 'Binding loop', 'Unable to assign', 'Cannot assign'))]
assert not bad, bad
win.close()
delete(comp); delete(win); engine.collectGarbage(); app.processEvents(); delete(engine); app.processEvents()
if _tmp_ui_ctx is not None:
    _tmp_ui_ctx.cleanup()


def _run_no_cascade_or_false_swap_regressions() -> None:
    def _proc(pid: int, name: str, rss_mb: float, stopped: bool = False) -> dict:
        return {
            'pid': pid,
            'ppid': 1,
            'startTicks': 100 + pid,
            'comm': name,
            'rawComm': name,
            'cmd': name,
            'rssMb': rss_mb,
            'cpuTicks': 100,
            'stopped': stopped,
            'protected': False,
        }

    with tempfile.TemporaryDirectory() as reg_dir:
        reg_path = Path(reg_dir)
        cfg = {
            'enabled': True,
            'autoFreeze': True,
            'warnAvailMb': 2500.0,
            'critAvailMb': 1024.0,
            'maxTempC': 98.0,
            'warnTempC': 95.0,
            'emergencyTempC': 100.5,
        }
        cur_mem = {'memTotalMb': 32000.0, 'memAvailMb': 8900.0, 'memUsedPct': 72.2, 'swapUsedMb': 5200.0}
        stopped_pids: set[int] = set()
        sigstop_calls: list[int] = []
        base_procs = [
            _proc(201, 'WebEngine', 2000.0),
            _proc(202, 'ChatGPT', 1200.0),
            _proc(203, 'codex', 700.0),
        ]

        def _fake_procs(_uid: int, _self_pid: int) -> list[dict]:
            return [{**p, 'stopped': p['pid'] in stopped_pids} for p in base_procs]

        def _fake_sig(pid: int, _ticks: int, sig: int) -> bool:
            if sig == signal.SIGSTOP:
                sigstop_calls.append(pid)
                stopped_pids.add(pid)
            elif sig == signal.SIGCONT:
                stopped_pids.discard(pid)
            return True

        with py_mock.patch.multiple(
            rg,
            STATE_PATH=reg_path / 'rg.json',
            SNOOZE_PATH=reg_path / 'snooze.json',
            CONFIG_PATH=reg_path / 'cfg.json',
            read_config=lambda: cfg,
            read_meminfo=lambda: dict(cur_mem),
            read_temps=lambda: (55.0, 58.0),
            read_vram_and_gpu=lambda: {
                'vramUsedMb': 1600.0,
                'vramTotalMb': 8192.0,
                'vramPct': 20.0,
                'gttUsedMb': 200.0,
                'gttTotalMb': 8192.0,
                'gttPct': 2.5,
                'gpuBusyPct': 15.0,
            },
            read_loadavg=lambda: 1.5,
            scan_user_processes=_fake_procs,
            signal_process=_fake_sig,
            emergency_checkpoint=lambda: None,
        ):
            guardian = rg.ResourceGuardian()

            # 1. 8.7 GB RAM free + 5.2 GB zram swap must NEVER warn, treat as critical, or SIGSTOP anything.
            for idx in range(5):
                res = guardian.step(now_ts=1000.0 + idx * 1.5, write_state=False)
                assert res['level'] == 'ok', res
                assert res['alert'] is False, res
                assert sigstop_calls == [], sigstop_calls

            # 2. Genuine critical RAM (~800 MB free): freezes TOP offender ONLY, no SIGSTOP cascade over 30s.
            cur_mem = {'memTotalMb': 32000.0, 'memAvailMb': 800.0, 'memUsedPct': 97.5, 'swapUsedMb': 5200.0}
            res1 = guardian.step(now_ts=2000.0, write_state=False)
            assert res1['level'] == 'ram', res1
            assert sigstop_calls == [201], sigstop_calls

            cur_mem = {'memTotalMb': 32000.0, 'memAvailMb': 760.0, 'memUsedPct': 97.6, 'swapUsedMb': 5200.0}
            for tick in (2001.5, 2003.0, 2004.5, 2015.0, 2030.0):
                res_k = guardian.step(now_ts=tick, write_state=False)
                assert res_k['level'] == 'ram', res_k
                assert sigstop_calls == [201], f'Unexpected cascade SIGSTOP at t={tick}: {sigstop_calls}'

            # 3. Only if RAM drops >= 250 MB more after 25s cooldown can a 2nd offender freeze, capped at 2 total.
            cur_mem = {'memTotalMb': 32000.0, 'memAvailMb': 500.0, 'memUsedPct': 98.4, 'swapUsedMb': 5200.0}
            res2 = guardian.step(now_ts=2036.0, write_state=False)
            assert res2['level'] == 'ram', res2
            assert sigstop_calls == [201, 202], sigstop_calls

            cur_mem = {'memTotalMb': 32000.0, 'memAvailMb': 200.0, 'memUsedPct': 99.4, 'swapUsedMb': 5200.0}
            res3 = guardian.step(now_ts=2070.0, write_state=False)
            assert res3['level'] == 'ram', res3
            assert sigstop_calls == [201, 202], f'Exceeded max RAM auto-pause cap: {sigstop_calls}'


_run_no_cascade_or_false_swap_regressions()
print('PASS: ResourceGuardian prediction/SIGSTOP/resume/thermal/kill + no-cascade/swap regression + IslandScene Quick-Kill popup (0 errors)')
