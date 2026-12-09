#!/usr/bin/env python3
"""WhatsApp Web Chrome CDP bridge & notification/quote-reply service.

Runs Google Chrome `--app=https://web.whatsapp.com` with an isolated
`--user-data-dir` and private `--remote-debugging-pipe` (no TCP ports).
Extracts rich decrypted events/polls/contacts/media, mutes built-in WA UI
chimes on request without muting voice notes/calls, emits XDG/KDE
notifications with `inline-reply`, and dispatches quote-replies back to
the exact incoming message inside WhatsApp Web.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

import gi

gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gio', '2.0')
gi.require_version('GLib', '2.0')
from gi.repository import GdkPixbuf, Gio, GLib

DATA_DIR = Path.home() / '.local/share/efon-island'
WA_CHROME_DIR = DATA_DIR / 'whatsapp-chrome'
DEFAULT_CHROME_DIR = Path.home() / '.config/google-chrome'
RUNTIME_DIR = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
RUNTIME_MEDIA_DIR = RUNTIME_DIR / 'efon-island-wa-media'
CALL_STATE_PATH = RUNTIME_DIR / 'efon-island-wa-call.json'
SOCK_PATH = DATA_DIR / 'wa-bridge.sock'
PID_PATH = DATA_DIR / 'wa-bridge.pid'
CONFIG_PATH = DATA_DIR / 'wa-config.json'
MESSAGES_PATH = DATA_DIR / 'wa-messages.json'
HOOK_JS_PATH = Path(__file__).resolve().with_name('wa_page_hook.js')

CHROME_BIN = shutil.which('google-chrome-stable') or '/opt/google/chrome/chrome'
ZEN_DESKTOP_PATHS = (
    Path.home() / '.local/share/flatpak/exports/share/applications/app.zen_browser.zen.desktop',
    Path('/var/lib/flatpak/exports/share/applications/app.zen_browser.zen.desktop'),
)
ZEN_FLATPAK_DIRS = (
    Path.home() / '.local/share/flatpak/app/app.zen_browser.zen',
    Path('/var/lib/flatpak/app/app.zen_browser.zen'),
)
_INTERNAL_WA_HOSTS = frozenset({'web.whatsapp.com', 'wa.me', 'api.whatsapp.com', 'chat.whatsapp.com'})
_ZEN_RECENT_LOCK = threading.Lock()
_ZEN_RECENT_URLS: dict[str, float] = {}


def is_external_http_url(raw_url: str, *, allow_wa_subhosts: bool = True, _depth: int = 0) -> str:
    """Validate and unwrap an external http(s) URL destined for Zen Browser."""
    if _depth > 2:
        return ''
    s = str(raw_url or '').strip()
    if not s or len(s) > 4096 or any(ch in s for ch in '\r\n\x00'):
        return ''
    try:
        parsed = urllib.parse.urlsplit(s)
    except Exception:
        return ''
    if parsed.scheme.lower() not in ('http', 'https') or not parsed.netloc:
        return ''
    host = (parsed.hostname or '').lower()
    if not host or host == 'web.whatsapp.com':
        return ''
    if host in ('l.wl.co', 'l.whatsapp.net'):
        u_vals = urllib.parse.parse_qs(parsed.query).get('u')
        if u_vals:
            deeper = is_external_http_url(u_vals[0], allow_wa_subhosts=allow_wa_subhosts, _depth=_depth + 1)
            if deeper:
                return deeper
    if not allow_wa_subhosts and host in _INTERNAL_WA_HOSTS:
        return ''
    return parsed.geturl()


def resolve_zen_open_command(clean_url: str) -> list[str]:
    """Build the command argv that opens a URL in Zen Browser (never Chrome)."""
    gio_bin = shutil.which('gio')
    if gio_bin:
        for desktop in ZEN_DESKTOP_PATHS:
            if desktop.is_file():
                return [gio_bin, 'launch', str(desktop), clean_url]
    flatpak_bin = shutil.which('flatpak')
    if flatpak_bin and any(p.exists() for p in ZEN_FLATPAK_DIRS):
        return [
            flatpak_bin,
            'run',
            '--branch=stable',
            '--arch=x86_64',
            '--command=launch-script.sh',
            '--file-forwarding',
            'app.zen_browser.zen',
            '@@u',
            clean_url,
            '@@',
        ]
    for cand in ('zen-browser', 'zen'):
        zen_bin = shutil.which(cand)
        if zen_bin:
            return [zen_bin, clean_url]
    kde_open = shutil.which('kde-open')
    if kde_open:
        return [kde_open, clean_url]
    xdg_open = shutil.which('xdg-open') or 'xdg-open'
    return [xdg_open, clean_url]


def open_url_in_zen(raw_url: str, *, dedupe_sec: float = 1.25) -> bool:
    """Open an external http(s) URL in Zen Browser with short-window deduplication."""
    clean_url = is_external_http_url(raw_url, allow_wa_subhosts=True)
    if not clean_url:
        return False
    now = time.monotonic()
    with _ZEN_RECENT_LOCK:
        stale = [u for u, ts in _ZEN_RECENT_URLS.items() if now - ts > 10.0]
        for u in stale:
            _ZEN_RECENT_URLS.pop(u, None)
        last = _ZEN_RECENT_URLS.get(clean_url, -999.0)
        if now - last < dedupe_sec:
            return True
        _ZEN_RECENT_URLS[clean_url] = now
    cmd = resolve_zen_open_command(clean_url)
    try:
        subprocess.Popen(
            cmd,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as exc:
        print(f'wa_bridge zen launch err: {exc}', file=sys.stderr)
        return False


def ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(path, 0o700)


def write_json_atomic(path: Path, payload: Any) -> None:
    ensure_private_dir(path.parent)
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def load_wa_config() -> dict[str, Any]:
    cfg = {'muteDefaultSound': True, 'bridgeEnabled': True}
    if CONFIG_PATH.exists():
        with contextlib.suppress(Exception):
            raw = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                if 'muteDefaultSound' in raw:
                    cfg['muteDefaultSound'] = bool(raw['muteDefaultSound'])
                if 'bridgeEnabled' in raw:
                    cfg['bridgeEnabled'] = bool(raw['bridgeEnabled'])
    return cfg


def socket_request(payload: dict[str, Any], timeout: float = 4.0) -> dict[str, Any]:
    if not SOCK_PATH.exists():
        return {'ok': False, 'error': 'bridge_not_running'}
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(str(SOCK_PATH))
        sock.sendall((json.dumps(payload, ensure_ascii=False) + '\n').encode('utf-8'))
        buf = bytearray()
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf.extend(chunk)
            if b'\n' in chunk:
                break
        line = bytes(buf).split(b'\n', 1)[0].decode('utf-8', 'replace').strip()
        return json.loads(line) if line else {'ok': False, 'error': 'empty_response'}
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}
    finally:
        sock.close()


def _find_default_wa_pids() -> tuple[list[int], list[int]]:
    """Return (wa_only_pids, other_chrome_pids) using default ~/.config/google-chrome."""
    wa_pids: list[int] = []
    other_pids: list[int] = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            exe_name = os.path.basename(os.readlink(entry / 'exe'))
            if 'chrome' not in exe_name or 'crashpad' in exe_name:
                continue
            cmd_raw = (entry / 'cmdline').read_bytes()
        except OSError:
            continue
        if b'--type=' in cmd_raw or b'crashpad' in cmd_raw:
            continue
        cmd = cmd_raw.replace(b'\x00', b' ').decode('utf-8', 'ignore')
        if str(WA_CHROME_DIR) in cmd:
            continue
        if '--user-data-dir=' in cmd and str(DEFAULT_CHROME_DIR) not in cmd:
            continue
        pid = int(entry.name)
        if 'web.whatsapp.com' in cmd:
            wa_pids.append(pid)
        else:
            other_pids.append(pid)
    return wa_pids, other_pids


def migrate_chrome_profile_if_needed() -> tuple[bool, str]:
    """Copy logged-in WhatsApp Web origin data from ~/.config/google-chrome if not yet seeded."""
    ensure_private_dir(WA_CHROME_DIR)
    dest_idb = WA_CHROME_DIR / 'Default/IndexedDB/https_web.whatsapp.com_0.indexeddb.leveldb'
    src_idb = DEFAULT_CHROME_DIR / 'Default/IndexedDB/https_web.whatsapp.com_0.indexeddb.leveldb'
    if dest_idb.exists():
        return True, 'already_seeded'
    if not src_idb.exists():
        return True, 'fresh_profile'

    wa_pids, other_pids = _find_default_wa_pids()
    if other_pids:
        return False, 'default_chrome_busy_with_other_windows'

    # Gracefully stop standalone WhatsApp Chrome before copying LevelDB/SQLite files.
    for pid in wa_pids:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)
    if wa_pids:
        deadline = time.time() + 5.0
        while time.time() < deadline:
            cur_wa, _ = _find_default_wa_pids()
            if not cur_wa and not (DEFAULT_CHROME_DIR / 'SingletonLock').exists():
                break
            time.sleep(0.15)

    def _copy_entry(src: Path, dst: Path) -> None:
        if not src.exists():
            return
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    ensure_private_dir(WA_CHROME_DIR / 'Default')
    _copy_entry(DEFAULT_CHROME_DIR / 'Local State', WA_CHROME_DIR / 'Local State')
    src_def = DEFAULT_CHROME_DIR / 'Default'
    dst_def = WA_CHROME_DIR / 'Default'
    for rel in [
        'Preferences',
        'Secure Preferences',
        'Cookies',
        'Cookies-journal',
        'Local Storage',
        'Session Storage',
        'Service Worker',
        'WebStorage',
        'Platform Notifications',
        'blob_storage',
        'Network',
        'IndexedDB/https_web.whatsapp.com_0.indexeddb.leveldb',
        'IndexedDB/https_web.whatsapp.com_0.indexeddb.blob',
    ]:
        _copy_entry(src_def / rel, dst_def / rel)

    for stale in ['SingletonLock', 'SingletonCookie', 'SingletonSocket']:
        p = WA_CHROME_DIR / stale
        if p.exists() or p.is_symlink():
            with contextlib.suppress(OSError):
                p.unlink()
    return True, 'migrated_from_default_chrome'


class CdpPipeSession:
    """Thread-safe Chromium CDP client over anonymous --remote-debugging-pipe (FDs 3 & 4)."""

    def __init__(self, on_event, on_exit) -> None:
        self.on_event = on_event
        self.on_exit = on_exit
        self._proc: subprocess.Popen | None = None
        self._pw_fd: int = -1
        self._pr_fd: int = -1
        self._send_lock = threading.Lock()
        self._next_id = 1
        self._pending: dict[int, tuple[threading.Event, dict[str, Any]]] = {}
        self._pending_lock = threading.Lock()
        self._stop = False

    def start(self, chrome_cmd: list[str]) -> None:
        # Child reads commands from fd 3 (c_r) and writes responses on fd 4 (c_w).
        # Duplicate both pipe ends to >=10 in parent before exec shell redirect `exec 3<&... 4>&...`.
        c_r, p_w = os.pipe()
        p_r, c_w = os.pipe()
        hi_fds: list[int] = []
        while c_r < 10 or c_w < 10:
            if c_r < 10:
                hi_fds.append(c_r)
                c_r = os.dup(c_r)
            if c_w < 10:
                hi_fds.append(c_w)
                c_w = os.dup(c_w)
        for f in hi_fds:
            os.close(f)
        os.set_inheritable(c_r, True)
        os.set_inheritable(c_w, True)

        self._pw_fd = p_w
        self._pr_fd = p_r
        launcher_sh = (
            'exec 3<&"$1" 4>&"$2"; '
            'eval "exec $1<&- $2>&-"; '
            'shift 2; '
            'exec "$@"'
        )
        self._proc = subprocess.Popen(
            ['sh', '-c', launcher_sh, 'wa-cdp', str(c_r), str(c_w), *chrome_cmd],
            pass_fds=(c_r, c_w),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        os.close(c_r)
        os.close(c_w)

        threading.Thread(target=self._reader_loop, daemon=True).start()
        threading.Thread(target=self._wait_proc, daemon=True).start()

    def stop(self) -> None:
        self._stop = True
        proc = self._proc
        if proc and proc.poll() is None:
            with contextlib.suppress(OSError):
                proc.terminate()
            with contextlib.suppress(Exception):
                proc.wait(timeout=3.0)
            if proc.poll() is None:
                with contextlib.suppress(OSError):
                    proc.kill()
        with contextlib.suppress(OSError):
            if self._pw_fd >= 0:
                os.close(self._pw_fd)
        with contextlib.suppress(OSError):
            if self._pr_fd >= 0:
                os.close(self._pr_fd)

    def _wait_proc(self) -> None:
        if self._proc:
            self._proc.wait()
        self._stop = True
        with contextlib.suppress(OSError):
            if self._pw_fd >= 0:
                os.close(self._pw_fd)
        with contextlib.suppress(OSError):
            if self._pr_fd >= 0:
                os.close(self._pr_fd)
        self.on_exit()

    def _reader_loop(self) -> None:
        buf = bytearray()
        while not self._stop:
            try:
                chunk = os.read(self._pr_fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            buf.extend(chunk)
            while True:
                idx = buf.find(0)
                if idx < 0:
                    break
                raw = bytes(buf[:idx])
                del buf[:idx + 1]
                if not raw:
                    continue
                try:
                    msg = json.loads(raw.decode('utf-8', 'replace'))
                except Exception:
                    continue
                if 'id' in msg:
                    cid = msg['id']
                    with self._pending_lock:
                        item = self._pending.pop(cid, None)
                    if item:
                        ev, holder = item
                        holder['msg'] = msg
                        ev.set()
                else:
                    with contextlib.suppress(Exception):
                        self.on_event(msg)

    def call(self, method: str, params: dict[str, Any] | None = None,
             session_id: str | None = None, timeout: float = 8.0) -> dict[str, Any]:
        if self._stop or self._pw_fd < 0:
            return {'error': {'message': 'cdp_closed'}}
        ev = threading.Event()
        holder: dict[str, Any] = {}
        with self._pending_lock:
            cid = self._next_id
            self._next_id += 1
            self._pending[cid] = (ev, holder)
        pkt: dict[str, Any] = {'id': cid, 'method': method}
        if params:
            pkt['params'] = params
        if session_id:
            pkt['sessionId'] = session_id
        raw = json.dumps(pkt, ensure_ascii=False).encode('utf-8') + b'\x00'
        with self._send_lock:
            try:
                view = memoryview(raw)
                sent = 0
                while sent < len(raw):
                    sent += os.write(self._pw_fd, view[sent:])
            except OSError as exc:
                with self._pending_lock:
                    self._pending.pop(cid, None)
                return {'error': {'message': str(exc)}}
        if not ev.wait(timeout):
            with self._pending_lock:
                self._pending.pop(cid, None)
            return {'error': {'message': f'timeout:{method}'}}
        return holder.get('msg', {'error': {'message': 'empty'}})


def save_data_url_image(data_url: str, prefix: str, key: str) -> Path | None:
    if not data_url or not data_url.startswith('data:image/'):
        return None
    m = re.match(r'^data:image/([a-z0-9+.-]+);base64,(.+)$', data_url, re.I | re.S)
    if not m:
        return None
    sub = m.group(1).lower()
    ext = {'jpeg': '.jpg', 'jpg': '.jpg', 'png': '.png', 'webp': '.webp', 'gif': '.gif'}.get(sub, '.png')
    try:
        raw = base64.b64decode(m.group(2), validate=False)
    except Exception:
        return None
    if len(raw) < 64 or len(raw) > 12 * 1024 * 1024:
        return None
    ensure_private_dir(RUNTIME_MEDIA_DIR)
    digest = hashlib.sha256(key.encode('utf-8', 'ignore')).hexdigest()[:20]
    out_path = RUNTIME_MEDIA_DIR / f'{prefix}-{digest}{ext}'
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', dir=RUNTIME_MEDIA_DIR)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
        os.chmod(tmp, 0o600)
        os.replace(tmp, out_path)
    finally:
        if os.path.exists(tmp):
            with contextlib.suppress(OSError):
                os.unlink(tmp)
    return out_path


def pixbuf_hint_from_file(path: Path | None) -> GLib.Variant | None:
    if not path or not path.is_file():
        return None
    try:
        loader = GdkPixbuf.PixbufLoader()
        loader.write(path.read_bytes())
        loader.close()
        pb = loader.get_pixbuf()
        if not pb:
            return None
        w, h = pb.get_width(), pb.get_height()
        if w > 96 or h > 96:
            scale = min(96.0 / max(1, w), 96.0 / max(1, h))
            pb = pb.scale_simple(max(1, int(w * scale)), max(1, int(h * scale)), GdkPixbuf.InterpType.BILINEAR)
        return GLib.Variant(
            '(iiibiiay)',
            (
                pb.get_width(),
                pb.get_height(),
                pb.get_rowstride(),
                pb.get_has_alpha(),
                pb.get_bits_per_sample(),
                pb.get_n_channels(),
                pb.get_pixels(),
            ),
        )
    except Exception:
        return None


class WhatsAppBridgeDaemon:
    """Coordinates CDP connection, XDG notifications, and local Unix RPC server."""

    def __init__(self) -> None:
        self.cfg = load_wa_config()
        self.lock = threading.Lock()
        self.page_session_id: str | None = None
        self.page_target_id: str | None = None
        self.popup_targets: set[str] = set()
        self.closed_popup_targets: set[str] = set()
        self.open_url_fn = open_url_in_zen
        self.hook_stats: dict[str, Any] = {}
        self.messages: list[dict[str, Any]] = self._load_messages()
        self.dbus_notif_targets: dict[int, dict[str, Any]] = {}
        self.recent_native_tags: list[tuple[float, str, str]] = []
        self.bus: Gio.DBusConnection | None = None
        self.mainloop = GLib.MainLoop()
        self.cdp = CdpPipeSession(self._on_cdp_event, self._on_chrome_exit)

    def _load_messages(self) -> list[dict[str, Any]]:
        if MESSAGES_PATH.exists():
            with contextlib.suppress(Exception):
                data = json.loads(MESSAGES_PATH.read_text(encoding='utf-8'))
                if isinstance(data, list):
                    return data[-120:]
        return []

    def _save_messages(self) -> None:
        write_json_atomic(MESSAGES_PATH, self.messages[-120:])

    def start(self) -> int:
        ensure_private_dir(DATA_DIR)
        ensure_private_dir(RUNTIME_MEDIA_DIR)
        ok, status = migrate_chrome_profile_if_needed()
        if not ok:
            print(f'wa_bridge: profile busy ({status}), launching standalone fallback', file=sys.stderr)
        ensure_private_dir(WA_CHROME_DIR)
        (WA_CHROME_DIR / 'First Run').touch(exist_ok=True)

        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.bus.signal_subscribe(
                'org.freedesktop.Notifications',
                'org.freedesktop.Notifications',
                None,
                '/org/freedesktop/Notifications',
                None,
                Gio.DBusSignalFlags.NONE,
                self._on_dbus_signal,
            )
        except Exception as exc:
            print(f'wa_bridge: dbus init failed: {exc}', file=sys.stderr)

        if SOCK_PATH.exists():
            with contextlib.suppress(OSError):
                SOCK_PATH.unlink()
        PID_PATH.write_text(str(os.getpid()), encoding='utf-8')
        with contextlib.suppress(OSError):
            os.chmod(PID_PATH, 0o600)

        threading.Thread(target=self._ipc_server_loop, daemon=True).start()

        chrome_cmd = [
            CHROME_BIN,
            f'--user-data-dir={WA_CHROME_DIR}',
            '--no-first-run',
            '--no-default-browser-check',
            '--class=chrome-web.whatsapp.com__-Default',
            '--app=https://web.whatsapp.com',
            '--disable-extensions',
            '--renderer-process-limit=1',
            '--disable-features=SpareRendererForSitePerProcess',
            '--enable-features=NativeNotifications',
            '--disable-background-timer-throttling',
            '--disable-renderer-backgrounding',
            '--js-flags=--max-old-space-size=256',
            '--remote-debugging-pipe',
        ]
        self.cdp.start(chrome_cmd)
        self.cdp.call('Target.setDiscoverTargets', {'discover': True})
        self.cdp.call('Target.setAutoAttach', {'autoAttach': True, 'waitForDebuggerOnStart': False, 'flatten': True})
        self._refresh_targets()

        def _handle_sig(_signum, _frame):
            GLib.idle_add(self.mainloop.quit)

        signal.signal(signal.SIGTERM, _handle_sig)
        signal.signal(signal.SIGINT, _handle_sig)

        try:
            self.mainloop.run()
        except KeyboardInterrupt:
            pass
        finally:
            self.cdp.stop()
        return 0

    def _refresh_targets(self) -> list[dict[str, Any]]:
        res = self.cdp.call('Target.getTargets')
        infos = res.get('result', {}).get('targetInfos', [])
        for ti in infos:
            self._maybe_attach_target(ti)
        return infos

    def _on_chrome_exit(self) -> None:
        if CALL_STATE_PATH.exists():
            with contextlib.suppress(OSError):
                CALL_STATE_PATH.unlink()
        if SOCK_PATH.exists():
            with contextlib.suppress(OSError):
                SOCK_PATH.unlink()
        if PID_PATH.exists():
            with contextlib.suppress(OSError):
                PID_PATH.unlink()
        GLib.idle_add(self.mainloop.quit)

    def _handle_popup_target(self, info: dict[str, Any]) -> bool:
        """Close secondary Chrome popup/tab targets opened from WhatsApp and route external URLs to Zen."""
        if info.get('type') != 'page':
            return False
        tid = str(info.get('targetId') or '')
        opener = str(info.get('openerId') or '')
        url = str(info.get('url') or '')
        if not tid or url.startswith('chrome://') or url.startswith('devtools://'):
            return False
        ext_url = is_external_http_url(url, allow_wa_subhosts=True)
        close_now = False
        with self.lock:
            main_tid = self.page_target_id
            if not main_tid or tid == main_tid:
                return False
            if tid in self.closed_popup_targets:
                return True
            is_popup = (tid in self.popup_targets) or (opener == main_tid) or bool(ext_url)
            if not is_popup:
                return False
            if ext_url:
                self.closed_popup_targets.add(tid)
                self.popup_targets.discard(tid)
                close_now = True
            else:
                self.popup_targets.add(tid)
        if close_now:
            self.cdp.call('Target.closeTarget', {'targetId': tid}, timeout=3.0)
            fn = getattr(self, 'open_url_fn', open_url_in_zen)
            fn(ext_url)
        return True

    def _maybe_attach_target(self, info: dict[str, Any]) -> None:
        if info.get('type') != 'page':
            return
        if self._handle_popup_target(info):
            return
        url = str(info.get('url') or '')
        tid = str(info.get('targetId') or '')
        if not tid or url.startswith('chrome://') or url.startswith('devtools://'):
            return
        with self.lock:
            if not ('web.whatsapp.com' in url or not self.page_target_id):
                return
            if self.page_target_id == tid and self.page_session_id:
                return
            self.page_target_id = tid
        res = self.cdp.call('Target.attachToTarget', {'targetId': tid, 'flatten': True})
        sid = res.get('result', {}).get('sessionId')
        if sid:
            self._setup_session(sid)

    def _setup_session(self, sid: str) -> None:
        with self.lock:
            self.page_session_id = sid
        self.cdp.call('Runtime.enable', {}, session_id=sid)
        self.cdp.call('Page.enable', {}, session_id=sid)
        self.cdp.call('Runtime.addBinding', {'name': '__efonWaEmit'}, session_id=sid)
        hook_js = HOOK_JS_PATH.read_text(encoding='utf-8')
        cfg_prefix = f'window.__efonWaConfig = {json.dumps(self.cfg)};\n'
        self.cdp.call('Page.addScriptToEvaluateOnNewDocument', {'source': cfg_prefix + hook_js}, session_id=sid)
        self.cdp.call('Runtime.evaluate', {'expression': cfg_prefix + hook_js}, session_id=sid)

    def _on_cdp_event(self, msg: dict[str, Any]) -> None:
        # Dispatch off the CDP reader thread so synchronous CDP calls never deadlock _reader_loop.
        method = msg.get('method', '')
        params = msg.get('params', {})
        if method in ('Target.targetCreated', 'Target.targetInfoChanged'):
            threading.Thread(target=self._maybe_attach_target, args=(params.get('targetInfo', {}),), daemon=True).start()
        elif method == 'Target.targetDestroyed':
            tid = str(params.get('targetId') or '')
            if tid:
                with self.lock:
                    self.popup_targets.discard(tid)
                    self.closed_popup_targets.discard(tid)
                    if tid == self.page_target_id:
                        self.page_target_id = None
                        self.page_session_id = None
        elif method == 'Target.attachedToTarget':
            info = params.get('targetInfo', {})
            sid = params.get('sessionId')
            if info.get('type') == 'page':
                threading.Thread(target=self._on_attached_page_target, args=(info, sid), daemon=True).start()
        elif method == 'Page.windowOpen':
            ext = is_external_http_url(str(params.get('url') or ''), allow_wa_subhosts=True)
            if ext:
                fn = getattr(self, 'open_url_fn', open_url_in_zen)
                threading.Thread(target=fn, args=(ext,), daemon=True).start()
        elif method == 'Runtime.bindingCalled' and params.get('name') == '__efonWaEmit':
            threading.Thread(target=self._handle_page_emit, args=(params.get('payload', ''),), daemon=True).start()

    def _on_attached_page_target(self, info: dict[str, Any], sid: str | None) -> None:
        if self._handle_popup_target(info):
            return
        if ('web.whatsapp.com' in str(info.get('url', '')) or not self.page_session_id) and sid:
            with self.lock:
                self.page_target_id = info.get('targetId')
            self._setup_session(sid)

    def _handle_page_emit(self, raw_payload: str) -> None:
        try:
            pkt = json.loads(raw_payload)
        except Exception:
            return
        kind = pkt.get('kind', '')
        payload = pkt.get('payload') or {}
        if kind == 'store_ready':
            with self.lock:
                self.hook_stats['store_ready'] = payload
        elif kind == 'incoming_msg':
            self._record_and_notify(payload)
        elif kind == 'call_state':
            self._update_call_state(payload)
        elif kind == 'open_external_url':
            ext = is_external_http_url(str(payload.get('url') or ''), allow_wa_subhosts=True)
            if ext:
                fn = getattr(self, 'open_url_fn', open_url_in_zen)
                fn(ext)

    def _compute_call_peer_weights(self, rx_peers: list[dict[str, Any]]) -> list[float]:
        if not rx_peers:
            return []
        if len(rx_peers) == 1:
            return [1.0]
        if any('speech_frac' in p for p in rx_peers):
            active = [p for p in rx_peers if p.get('aud_active')]
            if not active:
                return [0.0] * len(rx_peers)
            max_frac = max(float(p.get('speech_frac') or 0.0) for p in active)
            out: list[float] = []
            for p in rx_peers:
                if p.get('aud_active'):
                    frac = float(p.get('speech_frac') or 0.0)
                    out.append(1.0 if frac >= max(0.70, max_frac * 0.85) else round(max(0.55, min(1.0, frac)), 2))
                else:
                    out.append(0.0)
            return out
        bps_list = [int(p.get('aud_bps') or 0) for p in rx_peers]
        max_bps = max(bps_list)
        if max_bps >= 6200:
            out = []
            for bps in bps_list:
                if bps >= 6200 and bps >= max_bps * 0.42:
                    out.append(1.0 if bps >= max_bps * 0.80 else round(max(0.55, min(1.0, bps / max_bps)), 2))
                else:
                    out.append(0.0)
            return out
        if any(p.get('speaking') for p in rx_peers):
            return [1.0 if p.get('speaking') else 0.0 for p in rx_peers]
        return [0.0] * len(rx_peers)

    def _update_call_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        active = bool(payload.get('active'))
        out_path = Path(getattr(self, 'call_state_path', CALL_STATE_PATH))
        if not active:
            state = {'active': False, 'ts': round(time.time(), 2), 'participants': [], 'numParticipants': 0, 'peerWeights': []}
            with self.lock:
                self.call_state = state
            with contextlib.suppress(OSError):
                write_json_atomic(out_path, state)
            return state

        raw_parts = payload.get('participants') if isinstance(payload.get('participants'), list) else []
        rx_peers = [p for p in (payload.get('rxPeers') or []) if isinstance(p, dict)]
        weights = self._compute_call_peer_weights(rx_peers)
        clean_parts: list[dict[str, Any]] = []
        peer_idx = 0
        for p in raw_parts:
            if not isinstance(p, dict):
                continue
            is_self = bool(p.get('self'))
            jid = str(p.get('jid') or '')
            name = str(p.get('name') or ('Sen' if is_self else f'Katılımcı {peer_idx + 1}')).strip()
            av_du = str(p.get('avatarDataUrl') or '')
            av_uri = ''
            if av_du.startswith('data:image/'):
                av_key = 'wa-self' if is_self else (jid or name or f'peer-{peer_idx}')
                av_file = save_data_url_image(av_du, 'wa-call-av', av_key)
                if av_file is not None:
                    av_uri = av_file.as_uri()
            if not av_uri:
                av_uri = str(p.get('avatar') or '')
            if is_self:
                clean_parts.append({
                    'id': 'wa-self',
                    'jid': jid,
                    'name': name or 'Sen',
                    'self': True,
                    'muted': bool(p.get('muted')),
                    'deafened': False,
                    'weight': 0.0 if p.get('muted') else 1.0,
                    'avatar': av_uri,
                })
            else:
                w = float(weights[peer_idx]) if peer_idx < len(weights) else (1.0 if len(rx_peers) <= 1 else 0.0)
                if p.get('muted'):
                    w = 0.0
                clean_parts.append({
                    'id': 'wa-peer' if peer_idx == 0 else f'wa-peer-{peer_idx}',
                    'jid': jid,
                    'peerIndex': peer_idx,
                    'name': name or f'Katılımcı {peer_idx + 1}',
                    'self': False,
                    'muted': bool(p.get('muted')),
                    'deafened': False,
                    'weight': w,
                    'avatar': av_uri,
                })
                peer_idx += 1

        num_p = max(
            len(clean_parts),
            int(payload.get('numParticipants') or 0),
            (1 + len(rx_peers)) if rx_peers else 0,
        )
        state = {
            'active': True,
            'ts': round(time.time(), 2),
            'callId': str(payload.get('callId') or ''),
            'isGroup': bool(payload.get('isGroup')),
            'isVideo': bool(payload.get('isVideo')),
            'detail': str(payload.get('detail') or '')[:48],
            'selfMicMuted': bool(payload.get('selfMicMuted')),
            'numParticipants': num_p,
            'participants': clean_parts,
            'rxPeers': rx_peers,
            'peerWeights': weights,
        }
        with self.lock:
            self.call_state = state
        with contextlib.suppress(OSError):
            write_json_atomic(out_path, state)
        return state

    def _record_and_notify(self, payload: dict[str, Any]) -> None:
        msg_id = str(payload.get('msgId') or '')
        chat_id = str(payload.get('chatId') or '')
        sender = str(payload.get('senderTitle') or 'WhatsApp')
        body_text = str(payload.get('bodyText') or '')
        msg_type = str(payload.get('msgType') or 'chat')
        quote_snippet = str(payload.get('quoteSnippet') or body_text[:80])
        ts_ms = float(payload.get('tsMs') or (time.time() * 1000))

        av_path = save_data_url_image(str(payload.get('avatarDataUrl') or ''), 'av', chat_id or sender)
        med_path = save_data_url_image(str(payload.get('mediaDataUrl') or ''), 'wa-bridge', msg_id or f'{chat_id}-{ts_ms}')

        entry = {
            'msgId': msg_id,
            'chatId': chat_id,
            'sender': sender,
            'body': body_text,
            'msgType': msg_type,
            'quoteSnippet': quote_snippet,
            'tsMs': ts_ms,
            'avatarUri': av_path.as_uri() if av_path else '',
            'mediaUri': med_path.as_uri() if med_path else '',
            'hasMediaPreview': bool(med_path),
            'extra': payload.get('extra') or {},
        }
        with self.lock:
            self.messages = [m for m in self.messages if m.get('msgId') != msg_id]
            self.messages.append(entry)
            self.messages = self.messages[-120:]
            self._save_messages()

        if payload.get('shouldNotify'):
            self._emit_dbus_notification(entry, av_path, med_path)

    def _emit_dbus_notification(self, entry: dict[str, Any], av_path: Path | None, med_path: Path | None) -> None:
        if not self.bus:
            return
        hints: dict[str, GLib.Variant] = {
            'desktop-entry': GLib.Variant('s', 'chrome-web.whatsapp.com__-Default'),
            'x-kde-origin-name': GLib.Variant('s', 'web.whatsapp.com'),
            'x-kde-reply-placeholder-text': GLib.Variant('s', f"{entry['sender']} — yanıtla…"),
        }
        if med_path and med_path.is_file():
            hints['x-kde-urls'] = GLib.Variant('as', [med_path.as_uri()])
        pb_var = pixbuf_hint_from_file(av_path)
        if pb_var is not None:
            hints['image-data'] = pb_var
        elif av_path and av_path.is_file():
            hints['image-path'] = GLib.Variant('s', av_path.as_uri())

        actions = ['default', 'Sohbete aç', 'inline-reply', 'Yanıtla']
        args = GLib.Variant(
            '(susssasa{sv}i)',
            (
                'WhatsApp',
                0,
                'whatsapp',
                entry['sender'],
                entry['body'],
                actions,
                hints,
                5000,
            ),
        )
        try:
            res = self.bus.call_sync(
                'org.freedesktop.Notifications',
                '/org/freedesktop/Notifications',
                'org.freedesktop.Notifications',
                'Notify',
                args,
                GLib.VariantType('(u)'),
                Gio.DBusCallFlags.NONE,
                3000,
                None,
            )
            nid = int(res.unpack()[0])
            with self.lock:
                self.dbus_notif_targets[nid] = {
                    'chatId': entry['chatId'],
                    'msgId': entry['msgId'],
                    'sender': entry['sender'],
                    'quoteSnippet': entry['quoteSnippet'],
                    'tsMs': entry['tsMs'],
                }
                if len(self.dbus_notif_targets) > 200:
                    oldest = sorted(self.dbus_notif_targets.keys())[0]
                    self.dbus_notif_targets.pop(oldest, None)
        except Exception as exc:
            print(f'wa_bridge dbus Notify err: {exc}', file=sys.stderr)

    def _on_dbus_signal(self, _conn, _sender, _obj, _iface, signal_name: str, parameters: GLib.Variant) -> None:
        if signal_name == 'NotificationReplied':
            nid, text = parameters.unpack()
            with self.lock:
                target = self.dbus_notif_targets.get(int(nid))
            if target:
                threading.Thread(
                    target=self.reply_message,
                    args=(target['chatId'], target['msgId'], text),
                    daemon=True,
                ).start()
        elif signal_name == 'ActionInvoked':
            nid, action_key = parameters.unpack()
            with self.lock:
                target = self.dbus_notif_targets.get(int(nid))
            if target and action_key == 'default':
                threading.Thread(target=self.open_chat, args=(target['chatId'],), daemon=True).start()
        elif signal_name == 'NotificationClosed':
            nid, _reason = parameters.unpack()
            with self.lock:
                self.dbus_notif_targets.pop(int(nid), None)

    def _eval_page(self, expr: str, await_promise: bool = True, timeout: float = 8.0) -> Any:
        with self.lock:
            sid = self.page_session_id
        if not sid:
            return {'ok': False, 'error': 'page_not_attached'}
        res = self.cdp.call(
            'Runtime.evaluate',
            {'expression': expr, 'returnByValue': True, 'awaitPromise': await_promise},
            session_id=sid,
            timeout=timeout,
        )
        if 'error' in res:
            return {'ok': False, 'error': res['error'].get('message', 'cdp_error')}
        r = res.get('result', {}).get('result', {})
        if 'exceptionDetails' in res.get('result', {}):
            return {'ok': False, 'error': str(res['result']['exceptionDetails'].get('text', 'js_exception'))}
        return r.get('value')

    def focus_window(self) -> dict[str, Any]:
        with self.lock:
            tid = self.page_target_id
        if not tid:
            return {'ok': False, 'error': 'no_target'}
        res = self.cdp.call('Target.activateTarget', {'targetId': tid})
        return {'ok': 'error' not in res}

    def open_chat(self, chat_id: str, sender: str = '') -> dict[str, Any]:
        self.focus_window()
        if not chat_id and not sender:
            return {'ok': True}
        out = self._eval_page(
            f'window.__efonWaOpenChat && window.__efonWaOpenChat({json.dumps(chat_id)}, {json.dumps(sender)})'
        )
        return out if isinstance(out, dict) else {'ok': False, 'error': 'invalid_result'}

    def reply_message(self, chat_id: str, msg_id: str, text: str, sender: str = '') -> dict[str, Any]:
        clean = str(text or '').strip()
        if not clean:
            return {'ok': False, 'error': 'empty_reply'}
        if not chat_id and not msg_id and not sender:
            return {'ok': False, 'error': 'missing_target'}
        out = self._eval_page(
            f'window.__efonWaReply && window.__efonWaReply({json.dumps(chat_id)}, {json.dumps(msg_id)}, {json.dumps(clean)}, {json.dumps(sender)})',
            await_promise=True,
            timeout=10.0,
        )
        return out if isinstance(out, dict) else {'ok': False, 'error': 'reply_failed'}

    def _resolve_target(self, req: dict[str, Any]) -> dict[str, Any]:
        sender = str(req.get('sender') or req.get('summary') or '').strip().lower()
        body = str(req.get('body') or '').strip().lower()
        created_ms = float(req.get('createdMs') or 0)
        with self.lock:
            msgs = list(self.messages)
        best: dict[str, Any] | None = None
        best_score = -1.0
        for m in reversed(msgs):
            score = 0.0
            m_sender = str(m.get('sender') or '').strip().lower()
            m_body = str(m.get('body') or '').strip().lower()
            if sender and m_sender:
                if sender == m_sender:
                    score += 4.0
                elif sender in m_sender or m_sender in sender:
                    score += 2.0
            if body and m_body:
                if body == m_body or body in m_body or m_body in body:
                    score += 3.0
            if created_ms > 0 and float(m.get('tsMs') or 0) > 0:
                dt_s = abs(created_ms - float(m['tsMs'])) / 1000.0
                if dt_s <= 15.0:
                    score += max(0.0, 3.0 - dt_s * 0.15)
                elif dt_s > 600.0 and score < 4.0:
                    continue
            if score > best_score and score >= 2.5:
                best_score = score
                best = m
        if not best:
            return {'ok': True, 'bridgeRunning': True, 'matched': False}
        return {'ok': True, 'bridgeRunning': True, 'matched': True, **best}

    def _handle_ipc_request(self, req: dict[str, Any]) -> dict[str, Any]:
        op = str(req.get('op') or 'status')
        if op == 'status':
            diag = self._eval_page('window.__efonWaDiag && window.__efonWaDiag()', await_promise=False, timeout=2.0)
            has_store = bool(isinstance(diag, dict) and diag.get('stats', {}).get('hasStore'))
            return {'ok': True, 'running': True, 'hasStore': has_store, 'cfg': self.cfg}
        if op == 'diag':
            if not self.page_session_id:
                self._refresh_targets()
            targets = self.cdp.call('Target.getTargets').get('result', {}).get('targetInfos', [])
            diag = self._eval_page('window.__efonWaDiag && window.__efonWaDiag()', await_promise=False, timeout=3.0)
            return {'ok': True, 'diag': diag, 'targets': targets, 'recentCount': len(self.messages)}
        if op == 'focus':
            return self.focus_window()
        if op == 'open_chat':
            chat_id = str(req.get('chatId') or '')
            sender = str(req.get('sender') or req.get('summary') or '')
            if not chat_id:
                res = self._resolve_target(req)
                chat_id = str(res.get('chatId') or '')
            return self.open_chat(chat_id, sender)
        if op == 'resolve_meta':
            return self._resolve_target(req)
        if op == 'call_state':
            live = self._eval_page('window.__efonWaCallState && window.__efonWaCallState()', await_promise=False, timeout=2.5)
            if isinstance(live, dict) and 'active' in live:
                return {'ok': True, **self._update_call_state(live)}
            with self.lock:
                st = dict(getattr(self, 'call_state', None) or {'active': False})
            return {'ok': True, **st}
        if op == 'reply':
            chat_id = str(req.get('chatId') or '')
            msg_id = str(req.get('msgId') or '')
            sender = str(req.get('sender') or req.get('summary') or '')
            if not chat_id:
                res = self._resolve_target(req)
                chat_id = str(res.get('chatId') or '')
                msg_id = str(res.get('msgId') or '')
            return self.reply_message(chat_id, msg_id, str(req.get('text') or ''), sender)
        if op == 'config':
            with self.lock:
                if 'muteDefaultSound' in req:
                    self.cfg['muteDefaultSound'] = bool(req['muteDefaultSound'])
                if 'bridgeEnabled' in req:
                    self.cfg['bridgeEnabled'] = bool(req['bridgeEnabled'])
                write_json_atomic(CONFIG_PATH, self.cfg)
            self._eval_page(f'window.__efonWaSetConfig && window.__efonWaSetConfig({json.dumps(self.cfg)})', await_promise=False)
            return {'ok': True, 'cfg': self.cfg}
        if op == 'eval':
            val = self._eval_page(str(req.get('expr') or 'null'), await_promise=bool(req.get('await', True)))
            return {'ok': True, 'value': val}
        return {'ok': False, 'error': f'unknown_op:{op}'}

    def _ipc_server_loop(self) -> None:
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(SOCK_PATH))
        os.chmod(SOCK_PATH, 0o600)
        srv.listen(16)
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            threading.Thread(target=self._serve_client, args=(conn,), daemon=True).start()

    def _serve_client(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(12.0)
            buf = bytearray()
            while True:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                buf.extend(chunk)
                if b'\n' in chunk:
                    break
            raw = bytes(buf).split(b'\n', 1)[0].decode('utf-8', 'replace').strip()
            req = json.loads(raw) if raw else {}
            resp = self._handle_ipc_request(req)
        except Exception as exc:
            resp = {'ok': False, 'error': str(exc)}
        with contextlib.suppress(OSError):
            conn.sendall((json.dumps(resp, ensure_ascii=False) + '\n').encode('utf-8'))
            conn.close()


def launch_or_focus() -> int:
    res = socket_request({'op': 'focus'}, timeout=1.5)
    if res.get('ok'):
        return 0
    return WhatsAppBridgeDaemon().start()


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'launch'
    if cmd == 'launch':
        return launch_or_focus()
    if cmd == 'daemon':
        return WhatsAppBridgeDaemon().start()
    if cmd == 'status':
        print(json.dumps(socket_request({'op': 'status'}), ensure_ascii=False))
        return 0
    if cmd == 'diag':
        print(json.dumps(socket_request({'op': 'diag'}), ensure_ascii=False, indent=2))
        return 0
    if cmd == 'eval':
        expr = sys.argv[2] if len(sys.argv) > 2 else 'null'
        print(json.dumps(socket_request({'op': 'eval', 'expr': expr}, timeout=10.0), ensure_ascii=False, indent=2))
        return 0
    if cmd == 'focus':
        print(json.dumps(socket_request({'op': 'focus'}), ensure_ascii=False))
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
