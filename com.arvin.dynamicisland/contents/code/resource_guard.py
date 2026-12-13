#!/usr/bin/env python3
"""Proactive memory-runaway and thermal guardian for Efon Dynamic Island.

Samples /proc and /sys/class/hwmon every 1.5s. If a non-protected user process leaks
RAM rapidly, pushes MemAvailable into danger, or sustains critical CPU overheat, the
daemon freezes it cleanly with SIGSTOP (instead of letting the laptop lock up or
immediately killing work) and publishes state to ~/.local/state/efon-island/resource-guard.json
for the Dynamic Island alert & quick-kill menu.
"""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import signal
import sys
import time
from typing import Any

STATE_DIR = Path.home() / '.local/state/efon-island'
STATE_PATH = STATE_DIR / 'resource-guard.json'
SNOOZE_PATH = STATE_DIR / 'resource-guard-snooze.json'
CONFIG_PATH = STATE_DIR / 'resource-guard-config.json'

POLL_SEC = 1.5
HISTORY_SEC = 12.0
MEM_WARN_AVAIL_MB = 2500.0
MEM_WARN_PCT = 92.0
MEM_AVAIL_DROP_6S_MB = 80.0
MEM_AVAIL_CRIT_MB = 1024.0
MEM_USED_CRIT_PCT = 96.7
SWAP_CRIT_MB = 4096.0
RAM_FREEZE_COOLDOWN_SEC = 25.0
RAM_FREEZE_FURTHER_DROP_MB = 250.0
FREEZE_COOLDOWN_SEC = 15.0
MAX_AUTO_PAUSED_RAM = 2
MAX_AUTO_PAUSED_PER_KIND = 2
TEMP_WARN_C = 97.0
TEMP_FREEZE_C = 99.0
TEMP_EMERGENCY_C = 101.0
VRAM_CRIT_PCT = 96.0
VRAM_HARD_PCT = 98.5
GTT_CRIT_PCT = 85.0
GPU_BUSY_CRIT_PCT = 98.0
LOAD_WARN_RATIO = 2.5
LOAD_SAT_RATIO = 3.5
HOLD_WARN_SAMPLES = 5    # ~7.5s sustained overheat for warning
HOLD_FREEZE_SAMPLES = 5  # ~7.5s sustained critical overheat before auto-SIGSTOP
HOLD_VRAM_SAMPLES = 5    # ~7.5s sustained VRAM+GTT exhaustion
HOLD_LOAD_SAMPLES = 8    # ~12s sustained extreme CPU thrashing
CHECKPOINT_COOLDOWN_SEC = 20.0
SNOOZE_DEFAULT_SEC = 300.0
CPU_CORES = max(1, os.cpu_count() or 8)

PROTECTED_COMMS = {
    'systemd', 'sd-pam', 'init', 'dbus-daemon', 'dbus-broker', 'dbus-broker-lau',
    'kwin_wayland', 'kwin_x11', 'kwin_wayland_wr', 'plasmashell', 'Xwayland',
    'pipewire', 'pipewire-pulse', 'wireplumber', 'kded6', 'ksmserver',
    'xdg-desktop-por', 'polkit-kde-auth', 'polkitd', 'sddm', 'sddm-helper',
    'gnome-keyring-d', 'kscreenlocker_g', 'sshd', 'NetworkManager', 'bluetoothd',
    'resource_guard.', 'earlyoom', 'systemd-oomd',
}

# Processes to warn about on moderate heat (95.5..101C) rather than auto-freezing mid-call.
SOFT_MEETING_HINTS = ('buzz_meeting_helper.py', 'app.zen_browser.zen', 'zen-bin', 'google-chrome', 'discord', 'vesktop', 'zoom')

try:
    CLK_TCK = float(os.sysconf('SC_CLK_TCK'))
except (ValueError, OSError):
    CLK_TCK = 100.0
try:
    PAGE_SIZE = int(os.sysconf('SC_PAGE_SIZE'))
except (ValueError, OSError):
    PAGE_SIZE = 4096


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.tmp-{os.getpid()}')
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def read_json(path: Path) -> dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding='utf-8'))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def read_config() -> dict[str, Any]:
    raw = read_json(CONFIG_PATH)
    enabled = bool(raw.get('enabled', True))
    auto_freeze = bool(raw.get('autoFreeze', True))
    try:
        warn_avail = max(1024.0, min(8192.0, float(raw.get('warnAvailMb') or MEM_WARN_AVAIL_MB)))
    except (TypeError, ValueError):
        warn_avail = MEM_WARN_AVAIL_MB
    try:
        crit_avail = max(512.0, min(min(4096.0, warn_avail - 256.0), float(raw.get('critAvailMb') or MEM_AVAIL_CRIT_MB)))
    except (TypeError, ValueError):
        crit_avail = MEM_AVAIL_CRIT_MB
    try:
        max_temp = max(80.0, min(105.0, float(raw.get('maxTempC') or TEMP_FREEZE_C)))
    except (TypeError, ValueError):
        max_temp = TEMP_FREEZE_C
    return {
        'enabled': enabled,
        'autoFreeze': auto_freeze,
        'warnAvailMb': warn_avail,
        'critAvailMb': crit_avail,
        'maxTempC': max_temp,
        'warnTempC': max(75.0, min(max_temp - 1.5, max(TEMP_WARN_C, max_temp - 2.0))),
        'emergencyTempC': min(106.0, max_temp + 2.5),
    }


def read_meminfo() -> dict[str, float]:
    vals: dict[str, int] = {}
    try:
        for line in Path('/proc/meminfo').read_text(encoding='utf-8', errors='replace').splitlines():
            parts = line.split(':', 1)
            if len(parts) != 2:
                continue
            num_tok = parts[1].strip().split()[0]
            vals[parts[0]] = int(num_tok)
    except Exception:
        pass
    total_kb = float(vals.get('MemTotal', 0))
    avail_kb = float(vals.get('MemAvailable', vals.get('MemFree', 0)))
    swap_total_kb = float(vals.get('SwapTotal', 0))
    swap_free_kb = float(vals.get('SwapFree', 0))
    total_mb = round(total_kb / 1024.0, 1)
    avail_mb = round(avail_kb / 1024.0, 1)
    used_pct = round(((total_kb - avail_kb) / total_kb) * 100.0, 1) if total_kb > 0 else 0.0
    swap_used_mb = round(max(0.0, swap_total_kb - swap_free_kb) / 1024.0, 1)
    return {
        'memTotalMb': total_mb,
        'memAvailMb': avail_mb,
        'memUsedPct': used_pct,
        'swapUsedMb': swap_used_mb,
    }


def read_temps() -> tuple[float, float]:
    cpu_temps: list[float] = []
    gpu_temps: list[float] = []
    fallback_temps: list[float] = []
    hwmon_root = Path('/sys/class/hwmon')
    try:
        for hdir in hwmon_root.iterdir():
            name_p = hdir / 'name'
            name = name_p.read_text(encoding='utf-8', errors='replace').strip().lower() if name_p.exists() else ''
            for inp in hdir.glob('temp*_input'):
                try:
                    raw = int(inp.read_text(encoding='utf-8').strip())
                    c = raw / 1000.0
                except Exception:
                    continue
                if not (5.0 <= c <= 130.0):
                    continue
                lbl_p = inp.with_name(inp.name.replace('_input', '_label'))
                lbl = lbl_p.read_text(encoding='utf-8', errors='replace').strip().lower() if lbl_p.exists() else ''
                if name in ('k10temp', 'coretemp', 'zenpower', 'acpitz'):
                    if name == 'k10temp' and lbl and 'tctl' not in lbl and 'tdie' not in lbl:
                        fallback_temps.append(c)
                    else:
                        cpu_temps.append(c)
                elif name == 'amdgpu':
                    gpu_temps.append(c)
                else:
                    fallback_temps.append(c)
    except Exception:
        pass
    cpu_c = round(max(cpu_temps) if cpu_temps else (max(fallback_temps) if fallback_temps else 0.0), 1)
    gpu_c = round(max(gpu_temps) if gpu_temps else 0.0, 1)
    return cpu_c, gpu_c


def read_vram_and_gpu() -> dict[str, float]:
    best = {
        'vramUsedMb': 0.0,
        'vramTotalMb': 0.0,
        'vramPct': 0.0,
        'gttUsedMb': 0.0,
        'gttTotalMb': 0.0,
        'gttPct': 0.0,
        'gpuBusyPct': 0.0,
    }
    try:
        for dev in sorted(Path('/sys/class/drm').glob('card*/device')):
            vt_p = dev / 'mem_info_vram_total'
            vu_p = dev / 'mem_info_vram_used'
            if not (vt_p.exists() and vu_p.exists()):
                continue
            v_total = int(vt_p.read_text(encoding='utf-8').strip())
            v_used = int(vu_p.read_text(encoding='utf-8').strip())
            if v_total <= 0:
                continue
            gt_p = dev / 'mem_info_gtt_total'
            gu_p = dev / 'mem_info_gtt_used'
            gb_p = dev / 'gpu_busy_percent'
            g_total = int(gt_p.read_text(encoding='utf-8').strip()) if gt_p.exists() else 0
            g_used = int(gu_p.read_text(encoding='utf-8').strip()) if gu_p.exists() else 0
            gpu_busy = float(gb_p.read_text(encoding='utf-8').strip()) if gb_p.exists() else 0.0
            cand = {
                'vramUsedMb': round(v_used / (1024.0 * 1024.0), 1),
                'vramTotalMb': round(v_total / (1024.0 * 1024.0), 1),
                'vramPct': round((v_used / v_total) * 100.0, 1),
                'gttUsedMb': round(g_used / (1024.0 * 1024.0), 1),
                'gttTotalMb': round(g_total / (1024.0 * 1024.0), 1),
                'gttPct': round((g_used / g_total) * 100.0, 1) if g_total > 0 else 0.0,
                'gpuBusyPct': round(gpu_busy, 1),
            }
            if cand['vramTotalMb'] >= best['vramTotalMb']:
                best = cand
    except Exception:
        pass
    return best


def read_loadavg() -> float:
    try:
        toks = Path('/proc/loadavg').read_text(encoding='utf-8').split()
        return round(float(toks[0]), 2) if toks else 0.0
    except Exception:
        return 0.0


def proc_drm_mem_mb(pid: int) -> tuple[float, float]:
    """Sum unique DRM client VRAM and GTT usage (in MB) from /proc/<pid>/fdinfo/*."""
    clients: dict[str, tuple[float, float]] = {}
    fdinfo_dir = Path(f'/proc/{pid}/fdinfo')
    try:
        for f in fdinfo_dir.iterdir():
            try:
                txt = f.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            if 'drm-driver:' not in txt:
                continue
            cid = ''
            vram_kib = 0.0
            gtt_kib = 0.0
            for line in txt.splitlines():
                if line.startswith('drm-client-id:'):
                    cid = line.split(':', 1)[1].strip()
                elif line.startswith('drm-memory-vram:'):
                    vram_kib = float(line.split(':', 1)[1].strip().split()[0])
                elif line.startswith('drm-memory-gtt:'):
                    gtt_kib = float(line.split(':', 1)[1].strip().split()[0])
            key = cid or f.name
            prev = clients.get(key, (0.0, 0.0))
            clients[key] = (max(prev[0], vram_kib), max(prev[1], gtt_kib))
    except OSError:
        return 0.0, 0.0
    vram_mb = round(sum(v for v, _ in clients.values()) / 1024.0, 1)
    gtt_mb = round(sum(g for _, g in clients.values()) / 1024.0, 1)
    return vram_mb, gtt_mb


def emergency_checkpoint() -> None:
    """Flush dirty filesystem buffers to disk when a freeze/crash risk is detected."""
    with contextlib.suppress(Exception):
        os.sync()


def _read_snooze(now_ts: float) -> dict[str, Any]:
    data = read_json(SNOOZE_PATH)
    pids = data.get('pids') if isinstance(data.get('pids'), dict) else {}
    cleaned = {k: float(v) for k, v in pids.items() if float(v or 0) > now_ts}
    return {
        'pids': cleaned,
        'dismissAlertUntil': float(data.get('dismissAlertUntil') or 0.0),
    }


def record_snooze(ident: str = '', duration_sec: float = SNOOZE_DEFAULT_SEC, dismiss_alert_sec: float = 0.0) -> None:
    now_ts = time.time()
    cur = _read_snooze(now_ts)
    if ident:
        cur['pids'][ident] = now_ts + max(30.0, duration_sec)
    if dismiss_alert_sec > 0:
        cur['dismissAlertUntil'] = max(cur.get('dismissAlertUntil', 0.0), now_ts + dismiss_alert_sec)
    atomic_write_json(SNOOZE_PATH, cur)


def _is_protected(pid: int, ppid: int, comm: str, cmd: str, self_pid: int) -> bool:
    if pid <= 2 or ppid == 2 or pid in (self_pid, os.getppid()):
        return True
    if comm in PROTECTED_COMMS:
        return True
    low_cmd = cmd.lower()
    if 'resource_guard.py' in low_cmd:
        return True
    return False


def _pid_identity_ok(pid: int, expected_ticks: int) -> bool:
    try:
        stat_txt = Path(f'/proc/{pid}/stat').read_text(encoding='utf-8', errors='replace')
        after = stat_txt.rsplit(')', 1)[1].split()
        ticks = int(after[19])
        return ticks == expected_ticks
    except Exception:
        return False


def signal_process(pid: int, start_ticks: int, sig: int) -> bool:
    if pid <= 2 or not _pid_identity_ok(pid, start_ticks):
        return False
    try:
        st_uid = Path(f'/proc/{pid}').stat().st_uid
        if st_uid != os.getuid():
            return False
    except OSError:
        return False
    try:
        fd = os.pidfd_open(pid)
        try:
            if not _pid_identity_ok(pid, start_ticks):
                return False
            signal.pidfd_send_signal(fd, sig)
            return True
        finally:
            os.close(fd)
    except Exception:
        try:
            os.kill(pid, sig)
            return True
        except Exception:
            return False


def _friendly_proc_name(comm: str, cmd: str) -> str:
    low_comm = comm.lower()
    low_cmd = (cmd or '').lower()
    app_hints = (
        (('web.whatsapp.com', 'whatsapp', 'hnpfjngllnobngcgfapefoaidbinmjnm'), 'WhatsApp'),
        (('discord.com', 'vesktop', 'discord'), 'Discord'),
        (('web.telegram.org', 'telegram'), 'Telegram'),
        (('teams.microsoft.com', 'teams.live.com'), 'Teams'),
        (('meet.google.com',), 'Google Meet'),
        (('zoom.us', 'zoom'), 'Zoom'),
        (('open.spotify.com', 'spotify'), 'Spotify'),
        (('youtube.com', 'youtu.be'), 'YouTube'),
        (('slack.com', 'slack'), 'Slack'),
        (('antigravity',), 'Antigravity'),
    )
    for needles, label in app_hints:
        if any(n in low_cmd or n in low_comm for n in needles):
            return label
    if low_comm in ('python3', 'python', 'node', 'bash', 'sh') and cmd:
        for tok in cmd.split():
            if tok.endswith(('.py', '.js', '.mjs', '.sh')) and not tok.startswith('-'):
                return Path(tok).name[:40]
    if low_comm.startswith('isolated web') and 'zen' in low_cmd:
        return 'Zen Sekme'
    if 'zen-bin' in low_comm or 'app.zen_browser.zen' in low_cmd:
        return 'Zen Browser'
    if 'qtwebengineproc' in low_comm:
        return 'WebEngine'
    if low_comm in ('chrome', 'google-chrome'):
        return 'Chrome'
    if low_comm in ('chromium', 'chromium-browser'):
        return 'Chromium'
    return comm[:40]


def scan_user_processes(uid: int, self_pid: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    proc_root = Path('/proc')
    for entry in proc_root.iterdir():
        name = entry.name
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            if entry.stat().st_uid != uid:
                continue
            stat_txt = (entry / 'stat').read_text(encoding='utf-8', errors='replace')
            rp = stat_txt.rfind(')')
            lp = stat_txt.find('(')
            if lp < 0 or rp < lp:
                continue
            comm = stat_txt[lp + 1:rp]
            after = stat_txt[rp + 2:].split()
            if len(after) < 22:
                continue
            p_state = after[0]
            ppid = int(after[1])
            cpu_ticks = int(after[11]) + int(after[12])
            start_ticks = int(after[19])
            rss_pages = int(after[21])
            rss_mb = round((rss_pages * PAGE_SIZE) / (1024.0 * 1024.0), 1)
            raw_cmd = b''
            with contextlib.suppress(OSError):
                raw_cmd = (entry / 'cmdline').read_bytes()
            cmd = ' '.join(p.decode('utf-8', errors='replace') for p in raw_cmd.split(b'\x00') if p).strip()
            if not cmd:
                cmd = comm
            rows.append({
                'pid': pid,
                'ppid': ppid,
                'startTicks': start_ticks,
                'comm': _friendly_proc_name(comm, cmd),
                'rawComm': comm,
                'cmd': cmd[:220],
                'rssMb': rss_mb,
                'cpuTicks': cpu_ticks,
                'stopped': p_state == 'T',
                'protected': _is_protected(pid, ppid, comm, cmd, self_pid),
            })
        except (OSError, ValueError, IndexError):
            continue
    return rows


class ResourceGuardian:
    def __init__(self) -> None:
        self.uid = os.getuid()
        self.self_pid = os.getpid()
        self.history: dict[str, list[tuple[float, float, int]]] = {}
        self.mem_avail_history: list[tuple[float, float]] = []
        self.paused_by_guard: dict[str, dict[str, Any]] = {}
        self.warm_streak = 0
        self.hot_streak = 0
        self.vram_streak = 0
        self.load_streak = 0
        self.last_checkpoint_ts = 0.0
        self.seq = int(read_json(STATE_PATH).get('seq') or 0)
        self.last_alert_sig = ''
        self.last_alert_ts = 0.0
        self.last_freeze_ts: dict[str, float] = {}
        self.last_ram_freeze_avail = 0.0

    def step(self, now_ts: float | None = None, write_state: bool = True) -> dict[str, Any]:
        ts = float(time.monotonic() if now_ts is None else now_ts)
        wall = time.time()
        cfg = read_config()
        mem = read_meminfo()
        cpu_c, gpu_c = read_temps()
        gpu = read_vram_and_gpu()
        load1 = read_loadavg()
        if not cfg['enabled']:
            payload = {
                'updatedAtMs': int(wall * 1000),
                'seq': self.seq,
                'alert': False,
                'level': 'ok',
                'title': '',
                'message': '',
                'memTotalMb': mem['memTotalMb'],
                'memAvailMb': mem['memAvailMb'],
                'memUsedPct': mem['memUsedPct'],
                'swapUsedMb': mem['swapUsedMb'],
                'vramUsedMb': gpu['vramUsedMb'],
                'vramTotalMb': gpu['vramTotalMb'],
                'vramPct': gpu['vramPct'],
                'gttUsedMb': gpu['gttUsedMb'],
                'gttTotalMb': gpu['gttTotalMb'],
                'gttPct': gpu['gttPct'],
                'gpuBusyPct': gpu['gpuBusyPct'],
                'load1': load1,
                'cpuCores': CPU_CORES,
                'cpuTempC': cpu_c,
                'gpuTempC': gpu_c,
                'lastCheckpointMs': int(self.last_checkpoint_ts * 1000) if self.last_checkpoint_ts > 0 else 0,
                'pausedPids': [],
                'topProcesses': [],
            }
            if write_state:
                atomic_write_json(STATE_PATH, payload)
            return payload
        snooze = _read_snooze(wall)
        snoozed_pids = snooze['pids']
        alert_dismissed = wall < snooze['dismissAlertUntil']

        procs = scan_user_processes(self.uid, self.self_pid)
        live_idents: set[str] = set()
        enriched: list[dict[str, Any]] = []

        for p in procs:
            ident = f"{p['pid']}:{p['startTicks']}"
            live_idents.add(ident)
            hist = self.history.setdefault(ident, [])
            prev = hist[-1] if hist else None
            cpu_pct = 0.0
            if prev is not None and ts > prev[0]:
                dt_s = ts - prev[0]
                dt_ticks = max(0, p['cpuTicks'] - prev[2])
                cpu_pct = round((dt_ticks / CLK_TCK) / dt_s * 100.0, 1)
            hist.append((ts, p['rssMb'], p['cpuTicks']))
            cutoff = ts - HISTORY_SEC
            while len(hist) > 2 and hist[0][0] < cutoff:
                hist.pop(0)

            growth_4s = 0.0
            growth_10s = 0.0
            for h_ts, h_rss, _ in hist:
                age = ts - h_ts
                if age <= 5.5:
                    growth_4s = max(growth_4s, p['rssMb'] - h_rss)
                if age <= 12.5:
                    growth_10s = max(growth_10s, p['rssMb'] - h_rss)

            item = dict(p)
            item['id'] = ident
            item['cpuPct'] = cpu_pct
            item['vramMb'] = 0.0
            item['gttMb'] = 0.0
            item['growth4sMb'] = round(growth_4s, 1)
            item['growth10sMb'] = round(growth_10s, 1)
            item['pausedByGuard'] = ident in self.paused_by_guard or item['stopped']
            enriched.append(item)

        gpu_elevated = (
            gpu['vramPct'] >= 82.0
            or gpu['gttPct'] >= 65.0
            or gpu['gpuBusyPct'] >= 90.0
            or gpu_c >= 90.0
        )
        if gpu_elevated:
            for item in enriched:
                if not item['protected'] and (item['rssMb'] >= 80.0 or item['cpuPct'] >= 5.0):
                    v_mb, g_mb = proc_drm_mem_mb(item['pid'])
                    item['vramMb'] = v_mb
                    item['gttMb'] = g_mb

        for stale in list(self.history.keys()):
            if stale not in live_idents:
                del self.history[stale]
        for pident in list(self.paused_by_guard.keys()):
            if pident not in live_idents:
                del self.paused_by_guard[pident]
            else:
                match = next((x for x in enriched if x['id'] == pident), None)
                if match and not match['stopped']:
                    # User externally resumed process -> snooze briefly so we don't fight user.
                    del self.paused_by_guard[pident]

        max_temp_c = max(cpu_c, gpu_c)
        if max_temp_c >= cfg['warnTempC']:
            self.warm_streak += 1
        else:
            self.warm_streak = 0

        if max_temp_c >= cfg['maxTempC']:
            self.hot_streak += 1
        else:
            self.hot_streak = 0

        is_igpu = 0.0 < gpu['vramTotalMb'] <= 2048.0
        vram_crit = (
            gpu['gttPct'] >= GTT_CRIT_PCT
            or (not is_igpu and gpu['vramPct'] >= VRAM_CRIT_PCT)
        )
        if vram_crit:
            self.vram_streak += 1
        else:
            self.vram_streak = 0

        if load1 >= (CPU_CORES * LOAD_WARN_RATIO):
            self.load_streak += 1
        else:
            self.load_streak = 0

        self.mem_avail_history.append((ts, mem['memAvailMb']))
        while len(self.mem_avail_history) > 2 and (ts - self.mem_avail_history[0][0]) > 7.0:
            self.mem_avail_history.pop(0)
        max_recent_avail = max((v for _, v in self.mem_avail_history), default=mem['memAvailMb'])
        avail_drop_6s = max(0.0, max_recent_avail - mem['memAvailMb'])

        has_avail = mem['memAvailMb'] > 0
        crit_mem = (
            mem['memAvailMb'] <= cfg['critAvailMb']
            if has_avail
            else mem['memUsedPct'] >= MEM_USED_CRIT_PCT
        )
        warn_mem = (
            (
                mem['memAvailMb'] <= cfg['warnAvailMb']
                if has_avail
                else mem['memUsedPct'] >= MEM_WARN_PCT
            )
            and (
                avail_drop_6s >= MEM_AVAIL_DROP_6S_MB
                or (has_avail and mem['memAvailMb'] <= min(cfg['warnAvailMb'], cfg['critAvailMb'] * 1.5))
                or (not has_avail and mem['memUsedPct'] >= 94.0)
            )
        )

        trigger_level = 'ok'
        trigger_reason = ''
        culprit: dict[str, Any] | None = None

        live_stopped_ids = {x['id'] for x in enriched if x['stopped']}
        active_ram_paused = [
            p for pid, p in self.paused_by_guard.items()
            if pid in live_stopped_ids and p.get('reasonKind') == 'ram'
        ]

        candidates = [
            x for x in enriched
            if not x['protected'] and not x['stopped'] and x['id'] not in snoozed_pids
        ]

        # 1. Critical RAM pressure (<= critAvailMb free, ~1 GB): freeze at most one culprit unless RAM drops much further
        if crit_mem:
            heavy = [x for x in candidates if x['rssMb'] >= 400.0]
            can_freeze_ram = len(active_ram_paused) == 0
            if not can_freeze_ram and len(active_ram_paused) < MAX_AUTO_PAUSED_RAM:
                cooldown_ok = (ts - self.last_freeze_ts.get('ram', 0.0)) >= RAM_FREEZE_COOLDOWN_SEC
                worsened_significantly = (
                    has_avail
                    and self.last_ram_freeze_avail > 0
                    and mem['memAvailMb'] <= (self.last_ram_freeze_avail - RAM_FREEZE_FURTHER_DROP_MB)
                )
                can_freeze_ram = cooldown_ok and worsened_significantly

            if heavy and can_freeze_ram:
                heavy.sort(key=lambda x: x['rssMb'], reverse=True)
                culprit = heavy[0]
                trigger_level = 'ram'
                trigger_reason = (
                    f"RAM kritik ({mem['memAvailMb'] / 1024.0:.1f} GB boş) · "
                    f"en çok yiyen {culprit['comm']} ({culprit['rssMb'] / 1024.0:.1f} GB) donduruldu"
                )
            elif active_ram_paused:
                trigger_level = 'ram'
                names = ', '.join(p['name'] for p in active_ram_paused[:2])
                trigger_reason = (
                    f"RAM kritik ({mem['memAvailMb'] / 1024.0:.1f} GB boş) · "
                    f"{names} dondurulmuş (yeni dondurma durduruldu)"
                )
            else:
                trigger_level = 'ram'
                trigger_reason = f"Sistem belleği kritik ({mem['memAvailMb'] / 1024.0:.1f} GB boş, %{mem['memUsedPct']:.0f} dolu)"

        # 2. Early RAM warning (~29 GB used and climbing): warn only, do NOT freeze yet
        elif warn_mem:
            trigger_level = 'ram'
            used_gb = max(0.0, (mem['memTotalMb'] - mem['memAvailMb']) / 1024.0)
            total_gb = mem['memTotalMb'] / 1024.0
            trigger_reason = (
                f"RAM {used_gb:.1f} / {total_gb:.1f} GB ve artıyor · "
                f"dondurmadan önce buradan kontrol edebilirsin"
            )

        # 3. VRAM / GTT exhaustion safelock (only when GTT pool or dedicated VRAM truly saturates)
        vram_hard = (gpu['gttPct'] >= 92.0) or (not is_igpu and gpu['vramPct'] >= VRAM_HARD_PCT and gpu['gpuBusyPct'] >= GPU_BUSY_CRIT_PCT)
        if culprit is None and (vram_hard or self.vram_streak >= HOLD_VRAM_SAMPLES):
            gpu_hogs = [x for x in candidates if (x['vramMb'] + x['gttMb']) >= 64.0]
            if not gpu_hogs:
                gpu_hogs = [x for x in candidates if x['cpuPct'] >= 45.0 or x['rssMb'] >= 600.0]
            if gpu_hogs:
                gpu_hogs.sort(key=lambda x: (x['vramMb'] * 2.0 + x['gttMb'], x['cpuPct'], x['rssMb']), reverse=True)
                culprit = gpu_hogs[0]
                trigger_level = 'vram'
                trigger_reason = (
                    f"VRAM %{gpu['vramPct']:.0f} (GTT %{gpu['gttPct']:.0f}) · "
                    f"{culprit['comm']} donduruldu"
                )
            else:
                trigger_level = 'vram'
                trigger_reason = f"VRAM/GPU kritik (%{gpu['vramPct']:.0f} VRAM, %{gpu['gpuBusyPct']:.0f} GPU) · işlemi durdurabilirsin"

        # 4. Sustained overheat guardian (CPU or GPU)
        if culprit is None and (max_temp_c >= cfg['emergencyTempC'] or self.hot_streak >= HOLD_FREEZE_SAMPLES):
            hogs = [x for x in candidates if x['cpuPct'] >= 95.0 or x['vramMb'] >= 100.0]
            if max_temp_c < cfg['emergencyTempC']:
                hogs = [
                    x for x in hogs
                    if not any(h in x['cmd'].lower() for h in SOFT_MEETING_HINTS)
                ]
            if hogs:
                hogs.sort(key=lambda x: (x['cpuPct'] + x['vramMb'], x['rssMb']), reverse=True)
                culprit = hogs[0]
                trigger_level = 'thermal'
                hot_lbl = f"GPU {gpu_c:.0f}°C" if gpu_c > cpu_c else f"CPU {cpu_c:.0f}°C"
                trigger_reason = f"{hot_lbl} aşırı ısındı · {culprit['comm']} (%{culprit['cpuPct']:.0f} CPU) donduruldu"
            else:
                trigger_level = 'thermal'
                trigger_reason = f"Sıcaklık kritik ({max_temp_c:.0f}°C) · üstteki işlemlerden birini durdurabilirsin"
        elif trigger_level == 'ok' and self.warm_streak >= HOLD_WARN_SAMPLES:
            trigger_level = 'thermal'
            trigger_reason = f"Yüksek sıcaklık ({max_temp_c:.0f}°C) · çok güç tüketen bir işlemi durdurabilirsin"

        # 5. Sustained CPU thrashing safelock (never interrupt healthy renders when RAM & thermals are cool)
        system_stressed = mem['memUsedPct'] >= 85.0 or max_temp_c >= cfg['warnTempC'] or load1 >= (CPU_CORES * LOAD_SAT_RATIO)
        if culprit is None and self.load_streak >= HOLD_LOAD_SAMPLES and system_stressed:
            cpu_hogs = [x for x in candidates if x['cpuPct'] >= 180.0]
            if load1 < (CPU_CORES * LOAD_SAT_RATIO):
                cpu_hogs = [
                    x for x in cpu_hogs
                    if not any(h in x['cmd'].lower() for h in SOFT_MEETING_HINTS)
                ]
            if cpu_hogs:
                cpu_hogs.sort(key=lambda x: (x['cpuPct'], x['rssMb']), reverse=True)
                culprit = cpu_hogs[0]
                trigger_level = 'cpu'
                trigger_reason = f"CPU yükü kritik ({load1:.1f}/{CPU_CORES}) · {culprit['comm']} (%{culprit['cpuPct']:.0f}) donduruldu"
            else:
                trigger_level = 'cpu'
                trigger_reason = f"CPU yükü çok yüksek ({load1:.1f}) · ağır bir işlemi durdurabilirsin"

        if trigger_level != 'ok' and (wall - self.last_checkpoint_ts) >= CHECKPOINT_COOLDOWN_SEC:
            if write_state:
                emergency_checkpoint()
            self.last_checkpoint_ts = wall

        if culprit is not None and trigger_level != 'ram':
            active_kind_paused = [
                p for pid, p in self.paused_by_guard.items()
                if pid in live_stopped_ids and p.get('reasonKind') == trigger_level
            ]
            if active_kind_paused:
                kind_cooldown_ok = (
                    len(active_kind_paused) < MAX_AUTO_PAUSED_PER_KIND
                    and (ts - self.last_freeze_ts.get(trigger_level, 0.0)) >= FREEZE_COOLDOWN_SEC
                )
                if not kind_cooldown_ok:
                    culprit = None

        if culprit is not None and cfg['autoFreeze']:
            if signal_process(culprit['pid'], culprit['startTicks'], signal.SIGSTOP):
                culprit['stopped'] = True
                culprit['pausedByGuard'] = True
                self.last_freeze_ts[trigger_level] = ts
                if trigger_level == 'ram':
                    self.last_ram_freeze_avail = mem['memAvailMb']
                self.paused_by_guard[culprit['id']] = {
                    'id': culprit['id'],
                    'pid': culprit['pid'],
                    'startTicks': culprit['startTicks'],
                    'name': culprit['comm'],
                    'cmd': culprit['cmd'],
                    'rssMb': culprit['rssMb'],
                    'vramMb': culprit['vramMb'],
                    'cpuPct': culprit['cpuPct'],
                    'reasonKind': trigger_level,
                    'reason': trigger_reason,
                    'pausedAtMs': int(wall * 1000),
                }
                # New auto-pause overrides an older snoozed/dismissed warning banner.
                alert_dismissed = False

        paused_list = sorted(self.paused_by_guard.values(), key=lambda x: x.get('rssMb', 0), reverse=True)
        has_active_alert = (bool(paused_list) or trigger_level != 'ok') and not alert_dismissed

        # Top consumers sorted so stopped & high RAM / VRAM / CPU show at top of quick-kill menu
        menu_pool = [
            x for x in enriched
            if not x['protected'] and (x['rssMb'] >= 120.0 or x['cpuPct'] >= 15.0 or x['vramMb'] >= 32.0 or x['stopped'])
        ]
        if trigger_level == 'vram':
            menu_pool.sort(key=lambda x: (1 if x['pausedByGuard'] else 0, x['vramMb'] * 4.0 + x['gttMb'] + x['rssMb'] * 0.2), reverse=True)
        elif trigger_level in ('thermal', 'cpu') and not paused_list:
            menu_pool.sort(key=lambda x: (x['cpuPct'] * 12.0 + x['vramMb'] * 2.0 + x['rssMb']), reverse=True)
        else:
            menu_pool.sort(key=lambda x: (1 if x['pausedByGuard'] else 0, x['rssMb'] + x['vramMb'] * 2.0 + x['cpuPct'] * 5.0), reverse=True)
        top_procs = [
            {
                'id': x['id'],
                'pid': x['pid'],
                'name': x['comm'],
                'cmd': x['cmd'][:100],
                'rssMb': x['rssMb'],
                'vramMb': x['vramMb'],
                'cpuPct': x['cpuPct'],
                'stopped': x['stopped'],
                'pausedByGuard': x['pausedByGuard'],
            }
            for x in menu_pool[:6]
        ]

        title = ''
        if paused_list:
            lead = paused_list[0]
            title = f"İşlem Donduruldu · {lead['name']}"
            if not trigger_reason:
                trigger_reason = lead.get('reason') or f"{lead['name']} ({lead['rssMb'] / 1024.0:.1f} GB) donduruldu"
        elif trigger_level == 'vram':
            title = f"Yüksek VRAM · %{gpu['vramPct']:.0f}"
        elif trigger_level == 'cpu':
            title = f"Yüksek CPU Yükü · {load1:.1f}"
        elif trigger_level == 'thermal':
            title = f"Aşırı Isınma · {max_temp_c:.0f}°C"
        elif trigger_level == 'ram':
            title = f"Yüksek RAM · {mem['memAvailMb'] / 1024.0:.1f} GB Boş"

        alert_sig = f"{trigger_level}|{','.join(sorted(self.paused_by_guard.keys()))}"
        if has_active_alert and (alert_sig != self.last_alert_sig or (wall - self.last_alert_ts) >= 45.0):
            self.seq += 1
            self.last_alert_sig = alert_sig
            self.last_alert_ts = wall

        payload = {
            'updatedAtMs': int(wall * 1000),
            'seq': self.seq,
            'alert': has_active_alert,
            'level': trigger_level if has_active_alert else 'ok',
            'title': title,
            'message': trigger_reason,
            'memTotalMb': mem['memTotalMb'],
            'memAvailMb': mem['memAvailMb'],
            'memUsedPct': mem['memUsedPct'],
            'swapUsedMb': mem['swapUsedMb'],
            'vramUsedMb': gpu['vramUsedMb'],
            'vramTotalMb': gpu['vramTotalMb'],
            'vramPct': gpu['vramPct'],
            'gttUsedMb': gpu['gttUsedMb'],
            'gttTotalMb': gpu['gttTotalMb'],
            'gttPct': gpu['gttPct'],
            'gpuBusyPct': gpu['gpuBusyPct'],
            'load1': load1,
            'cpuCores': CPU_CORES,
            'cpuTempC': cpu_c,
            'gpuTempC': gpu_c,
            'lastCheckpointMs': int(self.last_checkpoint_ts * 1000) if self.last_checkpoint_ts > 0 else 0,
            'pausedPids': paused_list,
            'topProcesses': top_procs,
        }
        if write_state:
            atomic_write_json(STATE_PATH, payload)
        return payload


def run_daemon() -> int:
    guardian = ResourceGuardian()
    stop_flag = False

    def _on_sig(_signum: int, _frame: Any) -> None:
        nonlocal stop_flag
        stop_flag = True

    signal.signal(signal.SIGTERM, _on_sig)
    signal.signal(signal.SIGINT, _on_sig)
    while not stop_flag:
        with contextlib.suppress(Exception):
            guardian.step()
        time.sleep(POLL_SEC)
    return 0


if __name__ == '__main__':
    if '--version' in sys.argv or '-V' in sys.argv:
        _meta = Path(__file__).resolve().parents[2] / 'metadata.json'
        _ver = 'unknown'
        if _meta.is_file():
            with contextlib.suppress(Exception):
                _ver = str(json.loads(_meta.read_text(encoding='utf-8')).get('KPlugin', {}).get('Version', 'unknown'))
        print(f'island-resource-guard {_ver}')
        raise SystemExit(0)
    if '--once' in sys.argv:
        print(json.dumps(ResourceGuardian().step(), ensure_ascii=False, indent=2))
        raise SystemExit(0)
    raise SystemExit(run_daemon())
