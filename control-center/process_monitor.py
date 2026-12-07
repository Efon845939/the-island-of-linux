#!/usr/bin/python3
"""Fast live process and per-application memory profiler for Island Control Center."""
from __future__ import annotations

import configparser
import os
from pathlib import Path
import re
import signal
import threading
import time
from typing import Any

import psutil

PROTECTED_PROCESSES = {
    'plasmashell',
    'kwin_wayland',
    'kwin_x11',
    'systemd',
    'dbus-daemon',
    'dbus-broker',
    'pipewire',
    'pipewire-pulse',
    'wireplumber',
    'Xwayland',
    'sddm',
    'startplasma-wayland',
    'kded6',
    'xdg-desktop-portal',
    'xdg-desktop-portal-kde',
    'polkitd',
}

# Daemons / tray helpers / background bridges that belong in Background Processes, not interactive Apps.
BACKGROUND_ONLY_NAMES = {
    'kdeconnectd',
    'org.kde.kdeconnect.daemon',
    'sealertauto',
    'per-app-brightness',
    'brightness',
    'xwaylandvideobridge',
    'org.kde.xwaylandvideobridge',
    'ollama',
    'qtwebengineprocess',
    'gmenudbusmenuproxy',
    'xembedsniproxy',
    'kwalletd6',
    'ksecretd',
    'kactivitymanagerd',
    'kglobalacceld',
    'powerdevil',
    'org_kde_powerdevil',
    'plasma-browser-integration-host',
    'kalendarac',
    'baloo_file',
    'baloorunner',
    'discover',
    'DiscoverNotifier',
}

APP_SCOPE_RE = re.compile(
    r'app-(?:flatpak-([A-Za-z0-9_.-]+)-\d+\.scope|(?:gnome-|kde-)?([A-Za-z0-9_.@:-]+?)(?:-[0-9a-fA-F]+)?\.(?:scope|service))'
)

KNOWN_APP_META: dict[str, tuple[str, str]] = {
    'zen': ('Zen Browser', 'app.zen_browser.zen'),
    'zen-bin': ('Zen Browser', 'app.zen_browser.zen'),
    'app.zen_browser.zen': ('Zen Browser', 'app.zen_browser.zen'),
    'firefox': ('Firefox', 'firefox'),
    'chrome': ('Google Chrome', 'google-chrome'),
    'google-chrome': ('Google Chrome', 'google-chrome'),
    'chromium': ('Chromium', 'chromium'),
    'antigravity': ('Antigravity', 'antigravity'),
    'code': ('VS Code', 'visual-studio-code'),
    'discord': ('Discord', 'com.discordapp.Discord'),
    'com.discordapp.discord': ('Discord', 'com.discordapp.Discord'),
    'vesktop': ('Vesktop', 'vesktop'),
    'sober': ('Roblox (Sober)', 'org.vinegarhq.Sober'),
    'org.vinegarhq.sober': ('Roblox (Sober)', 'org.vinegarhq.Sober'),
    'steam': ('Steam', 'steam'),
    'steamwebhelper': ('Steam', 'steam'),
    'com.valvesoftware.steam': ('Steam', 'com.valvesoftware.Steam'),
    'blender': ('Blender', 'org.blender.Blender'),
    'org.blender.blender': ('Blender', 'org.blender.Blender'),
    'dolphin': ('Dolphin', 'system-file-manager'),
    'org.kde.dolphin': ('Dolphin', 'system-file-manager'),
    'konsole': ('Konsole', 'utilities-terminal'),
    'org.kde.konsole': ('Konsole', 'utilities-terminal'),
    'kate': ('Kate', 'kate'),
    'chatgpt': ('ChatGPT', 'chatgpt'),
    'claude': ('Claude Desktop', 'com.anthropic.Claude'),
    'com.anthropic.claude': ('Claude Desktop', 'com.anthropic.Claude'),
    'obsidian': ('Obsidian', 'obsidian'),
    'buzz': ('Buzz', 'io.github.chidiwilliams.Buzz'),
    'io.github.chidiwilliams.buzz': ('Buzz', 'io.github.chidiwilliams.Buzz'),
    'missioncenter': ('Görev Merkezi', 'io.missioncenter.MissionCenter'),
    'io.missioncenter.missioncenter': ('Görev Merkezi', 'io.missioncenter.MissionCenter'),
    'easyeffects': ('Easy Effects', 'com.github.wwmm.easyeffects'),
    'com.github.wwmm.easyeffects': ('Easy Effects', 'com.github.wwmm.easyeffects'),
    'gpu-screen-recorder': ('GPU Screen Recorder', 'com.dec05eba.gpu_screen_recorder'),
    'com.dec05eba.gpu_screen_recorder': ('GPU Screen Recorder', 'com.dec05eba.gpu_screen_recorder'),
    'pavucontrol': ('Ses Denetimi', 'multimedia-volume-control'),
    'spectacle': ('Spectacle', 'spectacle'),
    'plasmashell': ('Plasma Masaüstü', 'plasma'),
    'kwin_wayland': ('KWin Pencere Yöneticisi', 'preferences-system-windows'),
    'systemsettings': ('KDE Sistem Ayarları', 'preferences-system'),
    'org.efon.controlcenter': ('Island Kontrol Merkezi', 'preferences-system'),
}

STATUS_TR = {
    'running': 'Çalışıyor',
    'sleeping': 'Uyuyor',
    'disk-sleep': 'Disk bekliyor',
    'idle': 'Boşta',
    'stopped': 'Durduruldu',
    'zombie': 'Zombi',
}


def format_bytes(value: float) -> str:
    val = float(max(0.0, value))
    for suffix in ('B', 'KB', 'MB', 'GB', 'TB'):
        if val < 1024.0:
            if suffix in ('B', 'KB'):
                return f'{val:.0f} {suffix}'
            if val >= 100:
                return f'{val:.0f} {suffix}'
            return f'{val:.1f} {suffix}'
        val /= 1024.0
    return f'{val:.1f} PB'


def _read_cgroup_scope(pid: int) -> str:
    try:
        raw = Path(f'/proc/{pid}/cgroup').read_text(encoding='utf-8', errors='ignore')
    except OSError:
        return ''
    match = APP_SCOPE_RE.search(raw)
    if not match:
        return ''
    return (match.group(1) or match.group(2) or '').strip()


def _normalize_scope_name(scope: str) -> str:
    clean = scope.strip().lower()
    if clean.endswith('.desktop'):
        clean = clean[:-8]
    clean = re.sub(r'\\x([0-9a-f]{2})', lambda m: bytes.fromhex(m.group(1)).decode('utf-8', 'ignore'), clean)
    if '@' in clean:
        clean = clean.split('@', 1)[0]
    return clean


def _background_category(name: str, uid: int, own_uid: int, scope: str, cmd_joined: str) -> str:
    low = name.lower()
    if uid != own_uid:
        return 'Sistem'
    if low in PROTECTED_PROCESSES or low.startswith(('plasma-', 'kwin', 'kde', 'xdg-', 'pipewire', 'wireplumber', 'pulse', 'org_kde_')):
        return 'Masaüstü servisi'
    if 'ollama' in low or 'ollama' in cmd_joined:
        return 'Yapay zekâ servisi'
    if 'qtwebengineprocess' in low:
        return 'Web motoru / Ada'
    if 'linux_tools.py' in cmd_joined or 'island' in cmd_joined:
        return 'Dynamic Island'
    if scope or 'service' in cmd_joined or 'daemon' in low:
        return 'Arka plan servisi'
    return 'Arka plan'


class ProcessCollector:
    """Maintains persistent psutil.Process objects so CPU% is tracked accurately across refreshes."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._procs: dict[int, tuple[float, psutil.Process]] = {}
        self._catalog: dict[str, tuple[str, str]] | None = None
        self._catalog_at = 0.0
        self._primed = False

    def _resolve_icon_path(self, icon_name: str) -> str:
        if not icon_name:
            return ''
        if '/' in icon_name and Path(icon_name).is_file():
            return icon_name
        icon_dirs = (
            Path('/usr/share/icons/hicolor'),
            Path('/usr/share/icons/breeze/apps'),
            Path.home() / '.local/share/icons/hicolor',
            Path.home() / '.local/share/icons',
            Path('/var/lib/flatpak/exports/share/icons/hicolor'),
            Path.home() / '.local/share/flatpak/exports/share/icons/hicolor',
            Path('/usr/share/pixmaps'),
        )
        for root in icon_dirs:
            if not root.is_dir():
                continue
            for size in ('48x48/apps', '64x64/apps', 'scalable/apps', '128x128/apps', '32x32/apps', '48', '64', ''):
                cand_dir = root / size if size else root
                if not cand_dir.is_dir():
                    continue
                for ext in ('.svg', '.png', ''):
                    cand = cand_dir / (icon_name + ext)
                    if cand.is_file():
                        return str(cand)
        return ''

    def _load_desktop_catalog(self) -> dict[str, tuple[str, str]]:
        now = time.monotonic()
        if self._catalog is not None and (now - self._catalog_at) < 60.0:
            return self._catalog
        catalog: dict[str, tuple[str, str]] = {}
        search_dirs = (
            Path('/usr/share/applications'),
            Path.home() / '.local/share/applications',
            Path('/var/lib/flatpak/exports/share/applications'),
            Path.home() / '.local/share/flatpak/exports/share/applications',
        )
        for folder in search_dirs:
            if not folder.is_dir():
                continue
            for path in folder.glob('*.desktop'):
                parser = configparser.ConfigParser(interpolation=None, strict=False)
                try:
                    parser.read(path, encoding='utf-8')
                    if 'Desktop Entry' not in parser:
                        continue
                    entry = parser['Desktop Entry']
                    if entry.get('Type') != 'Application' or entry.get('NoDisplay', '').lower() == 'true':
                        continue
                    title = (entry.get('Name[tr]') or entry.get('Name') or path.stem).strip()
                    raw_icon = (entry.get('Icon') or 'application-x-executable').strip()
                    icon = self._resolve_icon_path(raw_icon) or raw_icon
                    stem_key = path.stem.lower()
                    catalog[stem_key] = (title, icon)
                    wm = entry.get('StartupWMClass', '').strip().lower()
                    if wm:
                        catalog.setdefault(wm, (title, icon))
                    exec_line = entry.get('Exec', '').strip()
                    if exec_line:
                        for tok in exec_line.split():
                            base = Path(tok.strip('"\'')).name
                            if base in ('env', 'flatpak', 'bwrap', 'kstart', 'python3', 'python', 'bash', 'sh') or '=' in base or base.startswith('-'):
                                continue
                            catalog.setdefault(base.lower(), (title, icon))
                            break
                except (OSError, configparser.Error):
                    continue
        self._catalog = catalog
        self._catalog_at = now
        return catalog

    @staticmethod
    def _classify_app(
        info: dict[str, Any],
        scope: str,
        catalog: dict[str, tuple[str, str]],
    ) -> tuple[str, str, str] | None:
        name = str(info.get('name') or '').strip()
        low_name = name.lower()
        exe_name = Path(str(info.get('exe') or '')).name.lower() if info.get('exe') else ''
        cmdline = info.get('cmdline') or []
        cmd_joined = ' '.join(str(x) for x in cmdline[:8]).lower()

        if low_name in BACKGROUND_ONLY_NAMES or exe_name in BACKGROUND_ONLY_NAMES:
            return None

        if 'control-center/app.py' in cmd_joined:
            return ('org.efon.controlcenter', 'Island Kontrol Merkezi', 'preferences-system')

        if ('--app=' in cmd_joined or 'chrome-web.' in scope.lower()) and (
            'whatsapp' in cmd_joined or 'whatsapp' in scope.lower()
        ):
            return ('whatsapp-web', 'WhatsApp Web', 'whatsapp')

        if scope:
            norm = _normalize_scope_name(scope)
            if norm in BACKGROUND_ONLY_NAMES:
                return None
            if norm in KNOWN_APP_META:
                title, icon = KNOWN_APP_META[norm]
                if norm in catalog and '/' in catalog[norm][1]:
                    icon = catalog[norm][1]
                return (norm, title, icon)
            if norm in catalog:
                title, icon = catalog[norm]
                return (norm, title, icon)
            if norm and not norm.startswith(('dbus', 'pipewire', 'wireplumber', 'xdg-', 'at-spi', 'gvfs', 'plasma-power', 'plasma-kwin', 'app-autostart')):
                pretty = norm.split('.')[-1].replace('-', ' ').replace('_', ' ').strip().title()
                return (norm, pretty or name, norm)

        for candidate in (low_name, exe_name):
            if not candidate or candidate in BACKGROUND_ONLY_NAMES:
                continue
            if candidate in KNOWN_APP_META:
                title, icon = KNOWN_APP_META[candidate]
                key = 'app.zen_browser.zen' if candidate in ('zen', 'zen-bin') else ('steam' if candidate == 'steamwebhelper' else candidate)
                if candidate in catalog and '/' in catalog[candidate][1]:
                    icon = catalog[candidate][1]
                elif key in catalog and '/' in catalog[key][1]:
                    icon = catalog[key][1]
                return (key, title, icon)
            if candidate in catalog and candidate not in ('python', 'python3', 'bash', 'sh', 'fish', 'zsh'):
                title, icon = catalog[candidate]
                return (candidate, title, icon)

        if any(tok in cmd_joined for tok in ('web content', 'isolated web co', '--type=renderer', '--type=gpu-process', '--type=utility', '--type=zygote')):
            if 'plasmashell' in cmd_joined or 'qtwebengineprocess' in low_name or 'qtwebengineprocess' in exe_name:
                return None
            if 'zen' in cmd_joined or low_name.startswith(('web content', 'isolated web', 'rdd process', 'socket process', 'utility process')):
                return ('app.zen_browser.zen', 'Zen Browser', 'app.zen_browser.zen')
            if 'antigravity' in cmd_joined:
                return ('antigravity', 'Antigravity', 'antigravity')
            if 'discord' in cmd_joined:
                return ('com.discordapp.discord', 'Discord', 'com.discordapp.Discord')
        return None

    def collect(self) -> dict[str, Any]:
        with self._lock:
            current_uid = os.getuid()
            own_pid = os.getpid()
            own_ppid = os.getppid()
            catalog = self._load_desktop_catalog()

            vm = psutil.virtual_memory()
            swap = psutil.swap_memory()
            total_ram = max(1, int(vm.total))
            sys_cpu = psutil.cpu_percent(interval=None if self._primed else 0.08)

            live_pids: dict[int, tuple[float, psutil.Process]] = {}
            raw_procs: dict[int, dict[str, Any]] = {}

            for pid in psutil.pids():
                try:
                    cached = self._procs.get(pid)
                    proc = cached[1] if cached is not None else psutil.Process(pid)
                    with proc.oneshot():
                        created = float(proc.create_time())
                        if cached is not None and abs(cached[0] - created) > 0.01:
                            proc = psutil.Process(pid)
                            created = float(proc.create_time())
                        cpu_val = float(proc.cpu_percent(interval=None))
                        uid = int(proc.uids().real)
                        rss = int(proc.memory_info().rss)
                        name = str(proc.name() or f'pid-{pid}')
                        status = str(proc.status() or '')
                        ppid = int(proc.ppid())
                        try:
                            exe = str(proc.exe() or '')
                        except (psutil.Error, OSError):
                            exe = ''
                        try:
                            cmdline = [str(x) for x in (proc.cmdline() or [])]
                        except (psutil.Error, OSError):
                            cmdline = []
                    live_pids[pid] = (created, proc)
                    scope = _read_cgroup_scope(pid) if uid == current_uid else ''
                    raw_procs[pid] = {
                        'pid': pid,
                        'ppid': ppid,
                        'uid': uid,
                        'name': name,
                        'exe': exe,
                        'cmdline': cmdline,
                        'rss': rss,
                        'cpu': cpu_val,
                        'status': status,
                        'created': created,
                        'scope': scope,
                    }
                except (psutil.Error, OSError, ValueError):
                    continue

            self._procs = live_pids
            self._primed = True

            app_assignment: dict[int, tuple[str, str, str]] = {}
            for pid, pinfo in raw_procs.items():
                if pinfo['uid'] != current_uid and pinfo['name'] not in ('plasmashell', 'kwin_wayland'):
                    continue
                cls = self._classify_app(pinfo, pinfo['scope'], catalog)
                if cls is not None:
                    app_assignment[pid] = cls

            for pid, pinfo in raw_procs.items():
                if pid in app_assignment or pinfo['uid'] != current_uid:
                    continue
                if pinfo['name'].lower() in BACKGROUND_ONLY_NAMES or pinfo['name'] in PROTECTED_PROCESSES:
                    continue
                ancestor = pinfo['ppid']
                for _ in range(5):
                    if ancestor <= 1 or ancestor not in raw_procs:
                        break
                    if ancestor in app_assignment:
                        akey, atitle, aicon = app_assignment[ancestor]
                        if akey not in ('plasmashell', 'kwin_wayland', 'kded6'):
                            app_assignment[pid] = (akey, atitle, aicon)
                        break
                    ancestor = raw_procs[ancestor]['ppid']

            app_groups: dict[str, dict[str, Any]] = {}
            background_items: list[dict[str, Any]] = []
            app_ram_total = 0

            for pid, pinfo in raw_procs.items():
                name = pinfo['name']
                rss = pinfo['rss']
                cpu_val = pinfo['cpu']
                uid = pinfo['uid']
                created = pinfo['created']
                cmd_preview = ' '.join(pinfo['cmdline'][:6]).strip() or name
                is_protected = (uid != current_uid) or (name in PROTECTED_PROCESSES) or (pid in (own_pid, own_ppid))
                can_kill = (uid == current_uid) and (not is_protected)

                if pid in app_assignment:
                    key, title, icon = app_assignment[pid]
                    app_ram_total += rss
                    grp = app_groups.get(key)
                    if grp is None:
                        grp = {
                            'key': key,
                            'title': title,
                            'icon': icon,
                            'rssBytes': 0,
                            'cpuPercent': 0.0,
                            'processCount': 0,
                            'primaryPid': pid,
                            'primaryCreated': created,
                            'protected': True,
                            'canClose': False,
                            'targets': [],
                            'children': [],
                        }
                        app_groups[key] = grp
                    grp['rssBytes'] += rss
                    grp['cpuPercent'] += cpu_val
                    grp['processCount'] += 1
                    if pid < grp['primaryPid']:
                        grp['primaryPid'] = pid
                        grp['primaryCreated'] = created
                    if can_kill:
                        grp['protected'] = False
                        grp['canClose'] = True
                        grp['targets'].append(f'{pid}:{created}')
                    grp['children'].append({
                        'id': f'{pid}:{created}',
                        'pid': pid,
                        'name': name,
                        'rssBytes': rss,
                        'rssText': format_bytes(rss),
                        'cpuText': f'{cpu_val:.1f}%',
                        'canKill': can_kill,
                    })
                else:
                    if rss <= 0 and uid == 0 and cpu_val < 0.1:
                        continue
                    status_label = STATUS_TR.get(pinfo['status'], pinfo['status'] or 'Etkin')
                    category = _background_category(name, uid, current_uid, pinfo['scope'], cmd_preview.lower())
                    background_items.append({
                        'id': f'{pid}:{created}',
                        'pid': pid,
                        'title': name,
                        'category': category,
                        'command': cmd_preview[:140],
                        'status': status_label,
                        'rssBytes': rss,
                        'rssText': format_bytes(rss),
                        'ramPercent': round(rss / total_ram * 100.0, 1),
                        'cpuPercent': round(cpu_val, 1),
                        'cpuText': f'{cpu_val:.1f}%',
                        'isUser': uid == current_uid,
                        'canKill': can_kill,
                    })

            app_list: list[dict[str, Any]] = []
            for grp in app_groups.values():
                grp['children'].sort(key=lambda c: c['rssBytes'], reverse=True)
                rss = grp['rssBytes']
                cpu_total = grp['cpuPercent']
                app_list.append({
                    'key': grp['key'],
                    'title': grp['title'],
                    'icon': grp['icon'],
                    'rssBytes': rss,
                    'rssText': format_bytes(rss),
                    'ramPercent': round(rss / total_ram * 100.0, 1),
                    'cpuPercent': round(cpu_total, 1),
                    'cpuText': f'{cpu_total:.1f}%',
                    'processCount': grp['processCount'],
                    'primaryPid': grp['primaryPid'],
                    'canClose': grp['canClose'],
                    'protected': grp['protected'],
                    'targets': grp['targets'],
                    'children': grp['children'][:10],
                })

            app_list.sort(key=lambda a: a['rssBytes'], reverse=True)
            background_items.sort(key=lambda b: b['rssBytes'], reverse=True)

            return {
                'summary': {
                    'cpuPercent': round(float(sys_cpu), 1),
                    'ramPercent': round(float(vm.percent), 1),
                    'ramUsedBytes': int(vm.used),
                    'ramTotalBytes': total_ram,
                    'ramUsedText': format_bytes(vm.used),
                    'ramTotalText': format_bytes(total_ram),
                    'ramAvailableText': format_bytes(vm.available),
                    'appRamBytes': app_ram_total,
                    'appRamText': format_bytes(app_ram_total),
                    'appRamPercent': round(app_ram_total / total_ram * 100.0, 1),
                    'swapUsedText': format_bytes(swap.used),
                    'swapTotalText': format_bytes(swap.total),
                    'swapPercent': round(float(swap.percent), 1),
                    'appCount': len(app_list),
                    'backgroundCount': len(background_items),
                    'processCount': len(raw_procs),
                    'timestamp': time.time(),
                },
                'apps': app_list,
                'background': background_items[:220],
            }


_DEFAULT_COLLECTOR = ProcessCollector()


def collect_process_snapshot() -> dict[str, Any]:
    return _DEFAULT_COLLECTOR.collect()


def terminate_targets(identifiers: list[str], force: bool = False) -> dict[str, Any]:
    """Safely signal one or more pid:created targets after verifying identity via pidfd."""
    current_uid = os.getuid()
    own_pid = os.getpid()
    own_ppid = os.getppid()
    sig = signal.SIGKILL if force else signal.SIGTERM
    sent = 0
    errors: list[str] = []
    for raw in identifiers:
        if ':' not in str(raw):
            continue
        pid_text, created_text = str(raw).split(':', 1)
        try:
            pid = int(pid_text)
            expected_created = float(created_text)
            proc = psutil.Process(pid)
            if proc.uids().real != current_uid or proc.name() in PROTECTED_PROCESSES or pid in (own_pid, own_ppid):
                errors.append(f'PID {pid} korumalı; sonlandırılamaz.')
                continue
            if abs(proc.create_time() - expected_created) > 0.002:
                continue
            fd = os.pidfd_open(pid)
            try:
                if abs(psutil.Process(pid).create_time() - expected_created) > 0.002:
                    continue
                signal.pidfd_send_signal(fd, sig)
                sent += 1
            finally:
                os.close(fd)
        except (psutil.Error, OSError, ValueError) as exc:
            errors.append(str(exc))
    if sent == 0 and errors:
        raise ValueError(errors[0])
    return {
        'sent': sent,
        'message': (
            f'{sent} işlem zorla kapatıldı.'
            if force and sent
            else f'{sent} işlem için kapatma sinyali gönderildi.'
            if sent
            else 'İşlem zaten kapanmış görünüyor.'
        ),
    }
