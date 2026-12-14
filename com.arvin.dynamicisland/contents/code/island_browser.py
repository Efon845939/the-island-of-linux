#!/usr/bin/env python3
"""Built-in QtWebEngine browser for Dynamic Island, controllable by both user and AI."""
from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import socket
import sys
import threading
import urllib.parse

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QColor
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

SOCK_PATH = Path.home() / ".cache" / "efon-island-browser.sock"
PROFILE_DIR = Path.home() / ".cache" / "efon-island-browser"

EXTRACT_JS = r"""
(() => {
  const title = document.title || '';
  const url = location.href || '';
  const text = (document.body ? (document.body.innerText || '') : '').replace(/\n{3,}/g, '\n\n').trim().slice(0, 4500);
  const items = [];
  const seen = new Set();
  const els = document.querySelectorAll('a[href], button, input, textarea, select, [role="button"]');
  for (let i = 0; i < els.length && items.length < 28; i++) {
    const el = els[i];
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const tag = el.tagName.toLowerCase();
    const label = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.getAttribute('value') || el.getAttribute('name') || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    if (!label && tag !== 'input' && tag !== 'textarea') continue;
    const id = el.id ? '#' + CSS.escape(el.id) : '';
    const name = el.getAttribute('name') ? `[name="${el.getAttribute('name').replace(/"/g, '\\"')}"]` : '';
    const sel = id || (tag + name);
    const key = tag + '|' + label + '|' + sel;
    if (seen.has(key)) continue;
    seen.add(key);
    items.push({
      tag,
      type: el.getAttribute('type') || '',
      label,
      selector: sel,
      href: tag === 'a' ? (el.href || '').slice(0, 180) : ''
    });
  }
  return { url, title, text, elements: items };
})()
"""


def normalize_url(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return "https://duckduckgo.com"
    if "://" in s:
        return s
    if " " not in s and "." in s:
        return "https://" + s
    return "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(s)


class IslandBrowserWindow(QMainWindow):
    def __init__(self, initial_url: str = "https://duckduckgo.com") -> None:
        super().__init__()
        self.setWindowTitle("Dynamic Island Browser")
        self.resize(980, 680)
        self.setStyleSheet(
            "QMainWindow { background: #121216; color: #f2f2f5; }"
            "QLineEdit { background: #1c1c22; color: #f2f2f5; border: 1px solid #30303a; border-radius: 8px; padding: 6px 10px; font-size: 13px; }"
            "QLineEdit:focus { border-color: #d6b15e; }"
            "QPushButton { background: #1c1c22; color: #d7d7df; border: 1px solid #30303a; border-radius: 8px; padding: 5px 10px; font-size: 13px; }"
            "QPushButton:hover { background: #282832; border-color: #d6b15e; }"
        )

        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        self.profile = QWebEngineProfile("IslandBrowser", self)
        self.profile.setPersistentStoragePath(str(PROFILE_DIR))
        self.profile.setCachePath(str(PROFILE_DIR / "cache"))

        self.view = QWebEngineView(self)
        self.view.page().setBackgroundColor(QColor("#121216"))
        s = self.view.settings()
        s.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
        s.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)

        self.back_btn = QPushButton("◀")
        self.fwd_btn = QPushButton("▶")
        self.reload_btn = QPushButton("↻")
        self.url_bar = QLineEdit()
        self.url_bar.setPlaceholderText("URL yaz veya ara…")

        self.back_btn.clicked.connect(self.view.back)
        self.fwd_btn.clicked.connect(self.view.forward)
        self.reload_btn.clicked.connect(self.view.reload)
        self.url_bar.returnPressed.connect(lambda: self.navigate(self.url_bar.text()))

        self.view.urlChanged.connect(lambda u: self.url_bar.setText(u.toString()))
        self.view.titleChanged.connect(
            lambda t: self.setWindowTitle((t + " — Island Browser") if t else "Dynamic Island Browser")
        )

        bar = QHBoxLayout()
        bar.setContentsMargins(8, 8, 8, 4)
        bar.setSpacing(6)
        bar.addWidget(self.back_btn)
        bar.addWidget(self.fwd_btn)
        bar.addWidget(self.reload_btn)
        bar.addWidget(self.url_bar, 1)

        root = QWidget(self)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addLayout(bar)
        lay.addWidget(self.view, 1)
        self.setCentralWidget(root)

        self._load_waiters: list[tuple[threading.Event, dict]] = []
        self.view.loadFinished.connect(self._on_load_finished)
        self.navigate(initial_url)

    def _on_load_finished(self, ok: bool) -> None:
        waiters = self._load_waiters[:]
        self._load_waiters.clear()
        for ev, res in waiters:
            res["loaded"] = bool(ok)
            res["url"] = self.view.url().toString()
            res["title"] = self.view.title()
            ev.set()

    def navigate(self, raw_url: str) -> None:
        url = normalize_url(raw_url)
        self.url_bar.setText(url)
        self.view.setUrl(QUrl(url))

    def handle_command(self, req: dict, done_cb) -> None:
        cmd = str(req.get("cmd") or "").strip().lower()
        if cmd == "ping" or cmd == "status":
            done_cb({"running": True, "url": self.view.url().toString(), "title": self.view.title()})
            return
        if cmd == "show":
            self.show()
            self.raise_()
            self.activateWindow()
            done_cb({"ok": True, "url": self.view.url().toString(), "title": self.view.title()})
            return
        if cmd == "close":
            done_cb({"ok": True, "closed": True})
            QTimer.singleShot(50, QApplication.quit)
            return
        if cmd == "back":
            self.view.back()
            done_cb({"ok": True, "url": self.view.url().toString(), "title": self.view.title()})
            return
        if cmd == "forward":
            self.view.forward()
            done_cb({"ok": True, "url": self.view.url().toString(), "title": self.view.title()})
            return
        if cmd == "reload":
            self.view.reload()
            done_cb({"ok": True, "url": self.view.url().toString(), "title": self.view.title()})
            return
        if cmd == "open":
            url = normalize_url(str(req.get("url") or ""))
            self.show()
            self.raise_()
            self.navigate(url)
            # Wait briefly for loadFinished so AI immediately gets title/url, max 3.5s.
            ev = threading.Event()
            res: dict = {}
            self._load_waiters.append((ev, res))

            def finish_open():
                if not ev.is_set():
                    ev.set()
                    done_cb({"ok": True, "url": self.view.url().toString(), "title": self.view.title(), "loading": True})
                else:
                    done_cb({"ok": True, **res})

            QTimer.singleShot(3500, finish_open)
            return
        if cmd == "read":
            self.view.page().runJavaScript(EXTRACT_JS, lambda data: done_cb(data or {"url": self.view.url().toString(), "title": self.view.title(), "text": "", "elements": []}))
            return
        if cmd == "click":
            target = json.dumps(str(req.get("target") or ""))
            js = f"""
            (() => {{
              const q = {target}.trim();
              if (!q) return {{ok: false, error: 'Empty target'}};
              let el = null;
              try {{ el = document.querySelector(q); }} catch (e) {{}}
              if (!el) {{
                const ql = q.toLowerCase();
                const els = document.querySelectorAll('a, button, input[type="submit"], input[type="button"], [role="button"]');
                for (const c of els) {{
                  const t = (c.innerText || c.getAttribute('aria-label') || c.value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                  if (t === ql || t.includes(ql)) {{ el = c; break; }}
                }}
              }}
              if (!el) return {{ok: false, error: 'Element not found: ' + q}};
              el.scrollIntoView({{block: 'center'}});
              el.click();
              return {{ok: true, clicked: (el.innerText || el.getAttribute('aria-label') || q).trim().slice(0, 80)}};
            }})()
            """
            self.view.page().runJavaScript(js, lambda data: done_cb(data or {"ok": False, "error": "JS failed"}))
            return
        if cmd == "type":
            sel = json.dumps(str(req.get("selector") or ""))
            txt = json.dumps(str(req.get("text") or ""))
            submit = "true" if req.get("submit") else "false"
            js = f"""
            (() => {{
              const q = {sel}.trim();
              const val = {txt};
              let el = null;
              if (q) {{
                try {{ el = document.querySelector(q); }} catch (e) {{}}
              }}
              if (!el) {{
                const ql = q.toLowerCase();
                const els = document.querySelectorAll('input:not([type="hidden"]), textarea, [contenteditable="true"]');
                for (const c of els) {{
                  const meta = ((c.getAttribute('placeholder') || '') + ' ' + (c.getAttribute('name') || '') + ' ' + (c.getAttribute('aria-label') || '')).toLowerCase();
                  if (!ql || meta.includes(ql)) {{ el = c; break; }}
                }}
              }}
              if (!el) return {{ok: false, error: 'Input not found: ' + q}};
              el.focus();
              if (el.isContentEditable) {{
                el.innerText = val;
              }} else {{
                const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                const desc = Object.getOwnPropertyDescriptor(proto, 'value');
                if (desc && desc.set) desc.set.call(el, val);
                else el.value = val;
              }}
              el.dispatchEvent(new Event('input', {{bubbles: true}}));
              el.dispatchEvent(new Event('change', {{bubbles: true}}));
              if ({submit}) {{
                if (el.form && typeof el.form.requestSubmit === 'function') el.form.requestSubmit();
                else if (el.form) el.form.submit();
                else el.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}}));
              }}
              return {{ok: true, typed: val.length, submitted: {submit}}};
            }})()
            """
            self.view.page().runJavaScript(js, lambda data: done_cb(data or {"ok": False, "error": "JS failed"}))
            return
        if cmd == "scroll":
            d = str(req.get("direction") or "down").lower()
            if d == "top":
                js = "window.scrollTo(0, 0); ({ok: true, y: window.scrollY})"
            elif d == "bottom":
                js = "window.scrollTo(0, document.body.scrollHeight); ({ok: true, y: window.scrollY})"
            elif d == "up":
                js = "window.scrollBy(0, -Math.round(window.innerHeight * 0.75)); ({ok: true, y: window.scrollY})"
            else:
                js = "window.scrollBy(0, Math.round(window.innerHeight * 0.75)); ({ok: true, y: window.scrollY})"
            self.view.page().runJavaScript(js, lambda data: done_cb(data or {"ok": True}))
            return
        done_cb({"ok": False, "error": f"Unknown command: {cmd}"})


def main() -> int:
    initial_url = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else "https://duckduckgo.com"
    app = QApplication(sys.argv)
    app.setApplicationName("DynamicIslandBrowser")
    win = IslandBrowserWindow(initial_url)
    win.show()

    cmd_queue: queue.Queue[tuple[dict, threading.Event, dict]] = queue.Queue()

    def pump_queue() -> None:
        while not cmd_queue.empty():
            req, ev, holder = cmd_queue.get_nowait()

            def _done(res: dict, _ev=ev, _h=holder) -> None:
                _h["res"] = res
                _ev.set()

            win.handle_command(req, _done)

    timer = QTimer()
    timer.timeout.connect(pump_queue)
    timer.start(25)

    if SOCK_PATH.exists():
        try:
            SOCK_PATH.unlink()
        except OSError:
            pass
    SOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(SOCK_PATH))
    os.chmod(SOCK_PATH, 0o600)
    srv.listen(8)

    def serve() -> None:
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                break
            try:
                raw = conn.recv(65536).decode("utf-8", errors="replace").strip()
                req = json.loads(raw) if raw else {}
                ev = threading.Event()
                holder: dict = {}
                cmd_queue.put((req, ev, holder))
                ev.wait(timeout=12.0)
                out = holder.get("res", {"ok": False, "error": "Browser timeout"})
                conn.sendall((json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))
            except Exception as exc:
                try:
                    conn.sendall((json.dumps({"ok": False, "error": str(exc)}) + "\n").encode("utf-8"))
                except OSError:
                    pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    t = threading.Thread(target=serve, daemon=True)
    t.start()

    try:
        return app.exec()
    finally:
        try:
            srv.close()
        except OSError:
            pass
        try:
            if SOCK_PATH.exists():
                SOCK_PATH.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
