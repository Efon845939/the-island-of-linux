#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Touchpad 3-finger vertical swipe helper for Efon Dynamic Island.

Watches libinput debug-events on the touchpad (or all input devices if none is explicitly selected)
and translates 3-finger vertical swipes (up / down) into Dynamic Island state transitions by writing
a timestamped request ("<ms>:up" or "<ms>:down") to the plasmoid's `gestureRequest` config key.
Two-finger scrolling and 4-finger gestures are untouched; horizontal 3-finger swipes are sent as left/right
(the island only acts on them while its menu is open).
"""
from __future__ import annotations
import os
from pathlib import Path
import pty
import re
import select
import shutil
import subprocess
import sys
import time

def resolve_bin(program: str) -> str:
    if os.path.isabs(program) and os.access(program, os.X_OK):
        return program
    return shutil.which(os.path.basename(program)) or program

SWIPE_UPDATE_RE = re.compile(
    r'GESTURE_SWIPE_UPDATE\s+(?:\+\S+\s+)?(\d+)\s+([+-]?\d+(?:\.\d+)?)/([+-]?\d+(?:\.\d+)?)'
)
SWIPE_BEGIN_RE = re.compile(r'GESTURE_SWIPE_BEGIN\s+(?:\+\S+\s+)?(\d+)')
SWIPE_END_RE = re.compile(r'GESTURE_SWIPE_END')

THRESHOLD_DY = 18.0
MIN_VERTICAL_RATIO = 1.20
COOLDOWN_SEC = 0.24


def find_touchpad_devices() -> list[str]:
    """Return /dev/input/eventN paths for touchpad devices from /proc/bus/input/devices."""
    devices: list[str] = []
    try:
        raw = Path('/proc/bus/input/devices').read_text(encoding='utf-8', errors='replace')
    except OSError:
        return devices
    for block in raw.split('\n\n'):
        if 'Touchpad' not in block and 'touchpad' not in block:
            continue
        match = re.search(r'Handlers=.*?\b(event\d+)\b', block)
        if match:
            dev = f'/dev/input/{match.group(1)}'
            if os.access(dev, os.R_OK):
                devices.append(dev)
    return devices


def dispatch_gesture(direction: str) -> None:
    if direction not in ('up', 'down', 'left', 'right'):
        return
    stamp = f'{int(time.time() * 1000)}:{direction}'
    script = (
        'panels().concat(desktops()).forEach(function (c) {'
        '  c.widgets("com.arvin.dynamicisland").forEach(function (w) {'
        '    w.currentConfigGroup = ["General"];'
        f'    w.writeConfig("gestureRequest", "{stamp}");'
        '  });'
        '});'
    )
    subprocess.run(
        [
            resolve_bin('/usr/bin/gdbus'), 'call', '--session',
            '--dest', 'org.kde.plasmashell',
            '--object-path', '/PlasmaShell',
            '--method', 'org.kde.PlasmaShell.evaluateScript',
            script,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=3,
        check=False,
    )


class SwipeTracker:
    def __init__(self) -> None:
        self.active = False
        self.fingers = 0
        self.dx = 0.0
        self.dy = 0.0
        self.fired = False
        self.last_fire_at = 0.0

    def feed_line(self, line: str, now: float | None = None) -> str | None:
        """Process one libinput debug-events line; return 'up', 'down', or None."""
        now_ts = time.monotonic() if now is None else now
        if 'GESTURE_SWIPE_BEGIN' in line:
            m = SWIPE_BEGIN_RE.search(line)
            self.active = True
            self.fingers = int(m.group(1)) if m else 0
            self.dx = 0.0
            self.dy = 0.0
            self.fired = False
            return None
        if 'GESTURE_SWIPE_UPDATE' in line and self.active:
            m = SWIPE_UPDATE_RE.search(line)
            if not m:
                return None
            fingers = int(m.group(1))
            if fingers != 3:
                self.fingers = fingers
                return None
            self.fingers = 3
            self.dx += float(m.group(2))
            self.dy += float(m.group(3))
            # Horizontal 3-finger swipe: the island uses it only while its menu is open (switching pages).
            if not self.fired and abs(self.dx) >= THRESHOLD_DY * 1.2 and abs(self.dx) >= abs(self.dy) * MIN_VERTICAL_RATIO:
                self.fired = True
                if now_ts - self.last_fire_at >= COOLDOWN_SEC:
                    self.last_fire_at = now_ts
                    return 'right' if self.dx > 0 else 'left'
                return None
            if not self.fired and abs(self.dy) >= THRESHOLD_DY and abs(self.dy) >= abs(self.dx) * MIN_VERTICAL_RATIO:
                self.fired = True
                if now_ts - self.last_fire_at >= COOLDOWN_SEC:
                    self.last_fire_at = now_ts
                    # libinput dy < 0 is physical fingers moving UP; dy > 0 is fingers moving DOWN.
                    return 'up' if self.dy < 0 else 'down'
            return None
        if 'GESTURE_SWIPE_END' in line and self.active:
            result = None
            if not self.fired and self.fingers == 3:
                if abs(self.dx) >= THRESHOLD_DY * 0.9 and abs(self.dx) >= abs(self.dy) * MIN_VERTICAL_RATIO:
                    if now_ts - self.last_fire_at >= COOLDOWN_SEC:
                        self.last_fire_at = now_ts
                        result = 'right' if self.dx > 0 else 'left'
                elif abs(self.dy) >= THRESHOLD_DY * 0.75 and abs(self.dy) >= abs(self.dx) * MIN_VERTICAL_RATIO:
                    if now_ts - self.last_fire_at >= COOLDOWN_SEC:
                        self.last_fire_at = now_ts
                        result = 'up' if self.dy < 0 else 'down'
            self.active = False
            self.fingers = 0
            self.dx = 0.0
            self.dy = 0.0
            self.fired = False
            return result
        return None


def main() -> int:
    tracker = SwipeTracker()
    while True:
        devices = find_touchpad_devices()
        cmd = [resolve_bin('/usr/bin/libinput'), 'debug-events']
        for dev in devices[:1]:
            cmd.extend(['--device', dev])
        master_fd = -1
        slave_fd = -1
        proc = None
        try:
            master_fd, slave_fd = pty.openpty()
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=slave_fd,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                env={**os.environ, 'LC_ALL': 'C.UTF-8'},
            )
            os.close(slave_fd)
            slave_fd = -1
            buf = ''
            while proc.poll() is None:
                rlist, _, _ = select.select([master_fd], [], [], 1.0)
                if not rlist:
                    continue
                chunk = os.read(master_fd, 4096)
                if not chunk:
                    break
                buf += chunk.decode('utf-8', errors='replace')
                while '\n' in buf:
                    line, buf = buf.split('\n', 1)
                    direction = tracker.feed_line(line)
                    if direction:
                        dispatch_gesture(direction)
        except KeyboardInterrupt:
            return 0
        except Exception:
            pass
        finally:
            if slave_fd >= 0:
                try:
                    os.close(slave_fd)
                except OSError:
                    pass
            if master_fd >= 0:
                try:
                    os.close(master_fd)
                except OSError:
                    pass
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    pass
        time.sleep(2.0)


if __name__ == '__main__':
    raise SystemExit(main())
