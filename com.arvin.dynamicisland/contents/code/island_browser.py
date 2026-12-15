#!/usr/bin/env python3
"""Offscreen QtWebEngine browser for Dynamic Island: renders frames in RAM tmpfs & accepts user+AI input."""
from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import socket
import sys
import threading
import time
import urllib.parse
import zlib

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--disable-gpu --disable-gpu-compositing --disable-vulkan",
)

from PySide6.QtCore import QBuffer, QByteArray, QEvent, QIODevice, QPointF, QTimer, QUrl, Qt
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or (Path.home() / ".cache"))
SOCK_PATH = Path.home() / ".cache" / "efon-island-browser.sock"
FRAME_PATH = RUNTIME_DIR / "efon-island-browser-frame.jpg"
FRAME_TMP = RUNTIME_DIR / "efon-island-browser-frame.tmp.jpg"
PROFILE_DIR = Path.home() / ".cache" / "efon-island-browser"
DEFAULT_HOME = "https://www.google.com"

EXTRACT_JS = r"""
JSON.stringify((() => {
  const title = document.title || '';
  const url = location.href || '';
  const mainRoot = document.querySelector('#rso, #search, #contents, main, article') || document.body;
  const rawText = mainRoot ? (mainRoot.innerText || mainRoot.textContent || '') : '';
  const text = rawText.replace(/\n{3,}/g, '\n\n').trim().slice(0, 3000);
  const items = [];
  for (const old of document.querySelectorAll('[data-island-id]')) old.removeAttribute('data-island-id');
  const seen = new Set();
  const seenEls = new WeakSet();
  const targets = {};
  window.__islandTargets = targets;
  const isNavBoilerplate = (el, label) => {
    const h = (el.href || '').toLowerCase();
    if (h && (h.includes('support.google.') || h.includes('accounts.google.') || h.includes('policies.google.') || h.includes('/intl/') || h.includes('preferences'))) return true;
    const low = label.toLowerCase();
    return low === 'erişilebilirlik yardımı' || low === 'oturum açın' || low === 'google uygulamaları' || low === 'temizle' || low === 'harf çevirme aracı' || low === 'sesle arama yapın' || low === 'görselle arama';
  };
  let nextId = 1;
  const addEl = (el, customLabel, customSite) => {
    if (!el || seenEls.has(el) || items.length >= 22) return;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return;
    const tag = el.tagName.toLowerCase();
    const label = (customLabel || el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.getAttribute('value') || el.getAttribute('title') || el.getAttribute('name') || '').replace(/\s+/g, ' ').trim().slice(0, 90);
    if (!label && tag !== 'input' && tag !== 'textarea') return;
    if (isNavBoilerplate(el, label)) return;
    const fullHref = tag === 'a' ? (el.href || '') : '';
    const rawHref = fullHref.slice(0, 140);
    const site = (customSite || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    const key = tag + '|' + label + '|' + (site || fullHref);
    if (seen.has(key)) return;
    seen.add(key);
    seenEls.add(el);
    const idVal = String(nextId++);
    el.setAttribute('data-island-id', idVal);
    targets[idVal] = { el, href: fullHref, label, site };
    const entry = {
      tag,
      label,
      selector: '[data-island-id="' + idVal + '"]',
      href: rawHref
    };
    if (site) entry.site = site;
    items.push(entry);
  };
  // 1) Primary inputs first
  for (const inp of document.querySelectorAll('textarea[name="q"], input[name="q"], input[name="search_query"], input[type="search"], input[type="text"], textarea')) {
    if (items.length >= 2) break;
    addEl(inp);
  }
  // 2) Google / YouTube / article result links (prioritize real links with headings + visible <cite> domain)
  for (const h3 of document.querySelectorAll('#rso h3, #search h3, main h3')) {
    const a = h3.closest('a[href]');
    if (!a) continue;
    const box = a.closest('.MjjYud, .g, [data-hveid]') || a.parentElement;
    const cite = box ? box.querySelector('cite') : null;
    addEl(a, h3.innerText, cite ? cite.innerText : '');
  }
  for (const a of document.querySelectorAll('#contents a#video-title, #rso a[href], #search a[href], main a[href], article a[href]')) {
    if (a.closest('[role="navigation"]')) continue;
    const h = (a.getAttribute('href') || '');
    if (!h || h.startsWith('#') || h.startsWith('/search?')) continue;
    addEl(a);
  }
  // 3) Fallback buttons and remaining visible links
  if (items.length < 14) {
    for (const el of document.querySelectorAll('a[href], button, input[type="submit"], [role="button"]')) {
      if (items.length >= 20) break;
      addEl(el);
    }
  }
  return { url, title, text, elements: items };
})())
"""

SITE_SHORTCUTS = {
    "web": "https://www.google.com",
    "webe": "https://www.google.com",
    "google": "https://www.google.com",
    "anasayfa": "https://www.google.com",
    "ana sayfa": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "mail": "https://mail.google.com",
    "github": "https://github.com",
    "reddit": "https://www.reddit.com",
    "twitch": "https://www.twitch.tv",
    "x": "https://x.com",
    "twitter": "https://x.com",
    "wikipedia": "https://tr.wikipedia.org",
    "vikipedi": "https://tr.wikipedia.org",
    "instagram": "https://www.instagram.com",
}


def normalize_url(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return DEFAULT_HOME
    low = s.lower()
    if low in SITE_SHORTCUTS:
        return SITE_SHORTCUTS[low]
    if "://" in s:
        return s
    if " " not in s and "." in s:
        return "https://" + s
    return "https://www.google.com/search?q=" + urllib.parse.quote_plus(s)


class IslandWebPage(QWebEnginePage):
    def createWindow(self, _type):
        tmp = QWebEnginePage(self.profile(), self)

        def _redirect(u):
            s = u.toString()
            if s and s != "about:blank":
                self.setUrl(u)
                QTimer.singleShot(0, tmp.deleteLater)

        tmp.urlChanged.connect(_redirect)
        QTimer.singleShot(3000, tmp.deleteLater)
        return tmp


class IslandBrowserEngine:
    def __init__(self, initial_url: str = DEFAULT_HOME) -> None:
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        self.profile = QWebEngineProfile("IslandBrowser")
        self.profile.setPersistentStoragePath(str(PROFILE_DIR))
        self.profile.setCachePath(str(PROFILE_DIR / "cache"))

        self.view = QWebEngineView()
        self.view.setPage(IslandWebPage(self.profile, self.view))
        self.view.resize(1024, 720)
        self.view.setZoomFactor(1.0)
        self.view.page().setBackgroundColor(QColor("#121216"))
        s = self.view.settings()
        s.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
        s.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
        s.setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, False)

        self._load_waiters: list[tuple[threading.Event, dict]] = []
        self._loading = False
        self._last_frame_at = 0.0
        self._dirty_until = time.monotonic() + 2.0
        self._last_crc = 0
        self.frame_seq = 0
        self.view.loadStarted.connect(self._on_load_started)
        self.view.loadProgress.connect(lambda _p: self.mark_dirty(0.6))
        self.view.loadFinished.connect(self._on_load_finished)
        self.view.show()
        self.navigate(initial_url)

    def mark_dirty(self, seconds: float = 1.0) -> None:
        deadline = time.monotonic() + max(0.2, seconds)
        if deadline > self._dirty_until:
            self._dirty_until = deadline

    def _on_load_started(self) -> None:
        self._loading = True
        self.mark_dirty(1.5)

    def grab_frame(self, force: bool = False) -> None:
        now = time.monotonic()
        active = self._loading or now < self._dirty_until
        min_gap = 0.055 if active else 0.55
        if not force and (now - self._last_frame_at) < min_gap:
            return
        self._last_frame_at = now
        try:
            pm = self.view.grab()
            if pm.isNull():
                return
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            pm.save(buf, "JPG", 80)
            buf.close()
            raw = bytes(ba)
            crc = zlib.crc32(raw)
            if not force and crc == self._last_crc and FRAME_PATH.exists():
                return
            self._last_crc = crc
            with open(FRAME_TMP, "wb") as fh:
                fh.write(raw)
            os.replace(FRAME_TMP, FRAME_PATH)
            self.frame_seq += 1
        except Exception:
            pass

    def _run_js(self, script: str, cb, fallback: dict | None = None) -> None:
        def _handle(raw):
            if isinstance(raw, dict):
                cb(raw)
                return
            if isinstance(raw, str):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        cb(parsed)
                        return
                except Exception:
                    pass
            cb(fallback if fallback is not None else {"ok": False, "error": "JS sonucu okunamadı."})

        self.view.page().runJavaScript(script, _handle)

    def _on_load_finished(self, ok: bool) -> None:
        self._loading = False
        self.mark_dirty(0.8)
        self.grab_frame(force=True)
        waiters = self._load_waiters[:]
        self._load_waiters.clear()
        for ev, res in waiters:
            res["loaded"] = bool(ok)
            res["url"] = self.view.url().toString()
            res["title"] = self.view.title()
            ev.set()

    def navigate(self, raw_url: str) -> None:
        url = normalize_url(raw_url)
        self.mark_dirty(1.5)
        self.view.setUrl(QUrl(url))
        QTimer.singleShot(80, lambda: self.grab_frame(force=True))

    def _target_widget(self):
        return self.view.focusProxy() or self.view

    def _state_payload(self, extra: dict | None = None) -> dict:
        out = {
            "ok": True,
            "running": True,
            "url": self.view.url().toString(),
            "title": self.view.title(),
            "zoom": round(float(self.view.zoomFactor()), 2),
            "loading": bool(self._loading),
            "frame": str(FRAME_PATH),
            "seq": self.frame_seq,
        }
        if extra:
            out.update(extra)
        return out

    def handle_command(self, req: dict, done_cb) -> None:
        cmd = str(req.get("cmd") or "").strip().lower()
        if cmd in ("ping", "status", "show"):
            self.grab_frame()
            done_cb(self._state_payload())
            return
        if cmd == "close":
            done_cb({"ok": True, "closed": True})
            QTimer.singleShot(40, QApplication.quit)
            return
        if cmd == "resize":
            w = max(260, min(1400, int(req.get("width") or 560)))
            h = max(220, min(1000, int(req.get("height") or 420)))
            # Keep desktop layout width (>=960) while matching exact pane aspect ratio so pages are never zoomed-in.
            rw = max(960, min(1440, int(round(w * 1.45))))
            rh = max(460, min(1150, int(round(rw * h / w))))
            self.view.resize(rw, rh)
            self.mark_dirty(0.6)
            QTimer.singleShot(40, lambda: self.grab_frame(force=True))
            done_cb({"ok": True, "width": rw, "height": rh})
            return
        if cmd == "zoom":
            z = max(0.5, min(2.0, float(req.get("factor") or 1.0)))
            self.view.setZoomFactor(z)
            self.mark_dirty(0.6)
            QTimer.singleShot(40, lambda: self.grab_frame(force=True))
            done_cb(self._state_payload({"zoom": round(z, 2)}))
            return
        if cmd == "back":
            self.mark_dirty(1.2)
            self.view.back()
            QTimer.singleShot(120, lambda: self.grab_frame(force=True))
            done_cb(self._state_payload())
            return
        if cmd == "forward":
            self.mark_dirty(1.2)
            self.view.forward()
            QTimer.singleShot(120, lambda: self.grab_frame(force=True))
            done_cb(self._state_payload())
            return
        if cmd == "reload":
            self.mark_dirty(1.5)
            self.view.reload()
            QTimer.singleShot(120, lambda: self.grab_frame(force=True))
            done_cb(self._state_payload())
            return
        if cmd == "mouse_click":
            nx = max(0.0, min(1.0, float(req.get("nx") or 0.5)))
            ny = max(0.0, min(1.0, float(req.get("ny") or 0.5)))
            px = nx * self.view.width()
            py = ny * self.view.height()
            w = self._target_widget()
            pos = QPointF(px, py)
            gpos = self.view.mapToGlobal(pos.toPoint())
            press = QMouseEvent(QEvent.MouseButtonPress, pos, QPointF(gpos), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
            rel = QMouseEvent(QEvent.MouseButtonRelease, pos, QPointF(gpos), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
            QApplication.sendEvent(w, press)
            QApplication.sendEvent(w, rel)
            self.mark_dirty(1.2)
            QTimer.singleShot(70, lambda: self.grab_frame(force=True))
            done_cb(self._state_payload())
            return
        if cmd == "wheel":
            dy = float(req.get("dy") or 0.0)
            step = -int(dy) if dy else 240
            self.mark_dirty(0.8)
            self.view.page().runJavaScript(f"window.scrollBy(0, {step});")
            QTimer.singleShot(45, lambda: self.grab_frame(force=True))
            done_cb({"ok": True, "seq": self.frame_seq})
            return
        if cmd == "key":
            text = str(req.get("text") or "")
            key = int(req.get("key") or 0)
            w = self._target_widget()
            ev_p = QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, text)
            ev_r = QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier, text)
            QApplication.sendEvent(w, ev_p)
            QApplication.sendEvent(w, ev_r)
            self.mark_dirty(0.8)
            QTimer.singleShot(55, lambda: self.grab_frame(force=True))
            done_cb(self._state_payload())
            return
        if cmd == "open":
            url = normalize_url(str(req.get("url") or DEFAULT_HOME))
            self.navigate(url)
            finished = [False]

            def finish_open(loaded: bool | None = None):
                if finished[0]:
                    return
                finished[0] = True
                self.grab_frame(force=True)
                extra = {"loaded": bool(loaded)} if loaded is not None else {"loading": True}
                done_cb(self._state_payload(extra))

            class _Waiter:
                def set(self):
                    finish_open(True)

            self._load_waiters.append((_Waiter(), {}))
            QTimer.singleShot(2200, lambda: finish_open(None))
            return
        if cmd == "read":
            def _do_read():
                def _on_read(data):
                    self.grab_frame()
                    done_cb(data)
                self._run_js(
                    EXTRACT_JS,
                    _on_read,
                    fallback={"url": self.view.url().toString(), "title": self.view.title(), "text": "", "elements": []},
                )
            if self._loading:
                QTimer.singleShot(900, _do_read)
            else:
                _do_read()
            return
        if cmd == "click":
            target = json.dumps(str(req.get("target") or ""))
            js = f"""
            JSON.stringify((() => {{
              const q = {target}.trim();
              if (!q) return {{ok: false, error: 'Empty target'}};
              let el = null;
              let fallbackHref = '';
              let fallbackLabel = '';
              const idMatch = q.match(/^\\[?data-island-id\\s*=\\s*["']?(\\d+)["']?\\]?$/i) || (/^\\d+$/.test(q) ? [q, q] : null);
              const cached = window.__islandTargets || {{}};
              if (idMatch && cached[idMatch[1]]) {{
                const rec = cached[idMatch[1]];
                if (rec.el && rec.el.isConnected) el = rec.el;
                if (rec.href) fallbackHref = rec.href;
                if (rec.label) fallbackLabel = rec.label;
              }}
              if (!el) {{
                try {{ el = document.querySelector(q); }} catch (e) {{}}
              }}
              if (!el && idMatch && fallbackHref) {{
                for (const a of document.querySelectorAll('a[href]')) {{
                  if (a.href === fallbackHref) {{ el = a; break; }}
                }}
              }}
              if (!el && !idMatch) {{
                const ql = q.toLowerCase();
                for (const rec of Object.values(cached)) {{
                  const t = ((rec.label || '') + ' ' + (rec.site || '') + ' ' + (rec.href || '')).toLowerCase();
                  if (t.includes(ql)) {{
                    if (rec.el && rec.el.isConnected) {{ el = rec.el; break; }}
                    if (rec.href && !fallbackHref) {{ fallbackHref = rec.href; fallbackLabel = rec.label || q; }}
                  }}
                }}
              }}
              if (!el && !fallbackHref) {{
                const ql = q.toLowerCase();
                // Prioritize real links with href and headings over Chrome headings like "Arama Sonuçları"
                const links = Array.from(document.querySelectorAll('#rso a[href], #search a[href], a[href]'));
                for (const c of links) {{
                  const h3 = c.querySelector('h3');
                  const box = c.closest('.MjjYud, .g, [data-hveid]') || c.parentElement;
                  const cite = box ? box.querySelector('cite') : null;
                  const t = ((h3 ? h3.innerText : '') + ' ' + (cite ? cite.innerText : '') + ' ' + (c.innerText || '') + ' ' + (c.href || '')).replace(/\\s+/g, ' ').trim().toLowerCase();
                  if (t.includes(ql)) {{ el = c; break; }}
                }}
                if (!el) {{
                  const els = document.querySelectorAll('button, input[type="submit"], input[type="button"], [role="button"]');
                  for (const c of els) {{
                    const t = (c.innerText || c.getAttribute('aria-label') || c.value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                    if (t === ql || t.includes(ql)) {{ el = c; break; }}
                  }}
                }}
              }}
              if (!el && fallbackHref) {{
                window.location.href = fallbackHref;
                return {{ok: true, clicked: (fallbackLabel || q).trim().slice(0, 90), href: fallbackHref.slice(0, 140)}};
              }}
              if (!el) return {{ok: false, error: 'Element not found: ' + q}};
              const anchor = el.closest ? (el.closest('a[href]') || el) : el;
              anchor.scrollIntoView({{block: 'center'}});
              const href = anchor.href || '';
              anchor.click();
              return {{ok: true, clicked: (anchor.innerText || anchor.getAttribute('aria-label') || q).trim().slice(0, 90), href: href.slice(0, 140)}};
            }})())
            """
            def _on_click(data):
                self.mark_dirty(1.5)
                if data.get("ok"):
                    finished = [False]
                    start_url = self.view.url().toString()

                    def _finish_click(_loaded=None):
                        if finished[0]:
                            return
                        finished[0] = True
                        self.grab_frame(force=True)
                        done_cb(self._state_payload(data))

                    if data.get("href"):
                        engine_ref = self

                        class _ClickWaiter:
                            def set(self):
                                if engine_ref.view.url().toString() != start_url or not engine_ref._loading:
                                    _finish_click(True)
                        self._load_waiters.append((_ClickWaiter(), {}))
                        QTimer.singleShot(2200, lambda: _finish_click(None))
                    else:
                        QTimer.singleShot(450, lambda: _finish_click(None))
                else:
                    done_cb(data)
            self._run_js(js, _on_click)
            return
        if cmd == "type":
            sel = json.dumps(str(req.get("selector") or ""))
            txt = json.dumps(str(req.get("text") or ""))
            submit = "true" if req.get("submit") else "false"
            js = f"""
            JSON.stringify((() => {{
              const q = {sel}.trim();
              const val = {txt};
              let el = null;
              if (q) {{
                try {{ el = document.querySelector(q); }} catch (e) {{}}
              }}
              if (!el) {{
                const ql = q.toLowerCase();
                const els = document.querySelectorAll('textarea, input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="checkbox"]):not([type="radio"]), [contenteditable="true"]');
                for (const c of els) {{
                  const r = c.getBoundingClientRect();
                  if (r.width <= 0 || r.height <= 0) continue;
                  const meta = ((c.getAttribute('placeholder') || '') + ' ' + (c.getAttribute('name') || '') + ' ' + (c.getAttribute('aria-label') || '') + ' ' + (c.getAttribute('title') || '')).toLowerCase();
                  if (!ql || meta.includes(ql)) {{ el = c; break; }}
                }}
                if (!el) {{
                  el = document.querySelector('textarea[name="q"], input[name="q"], input[name="search_query"], input[type="search"], textarea, input[type="text"]');
                  if (!el) {{
                    for (const c of els) {{
                      const r = c.getBoundingClientRect();
                      if (r.width > 0 && r.height > 0) {{ el = c; break; }}
                    }}
                  }}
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
            }})())
            """
            def _on_type(data):
                self.mark_dirty(1.5)
                if data.get("ok") and req.get("submit"):
                    def _finish_type():
                        self.grab_frame(force=True)
                        done_cb(self._state_payload(data))
                    QTimer.singleShot(950, _finish_type)
                else:
                    QTimer.singleShot(140, lambda: self.grab_frame(force=True))
                    done_cb(data)
            self._run_js(js, _on_type)
            return
        if cmd == "scroll":
            d = str(req.get("direction") or "down").lower()
            if d == "top":
                js = "window.scrollTo(0, 0); JSON.stringify({ok: true, y: window.scrollY})"
            elif d == "bottom":
                js = "window.scrollTo(0, document.body.scrollHeight); JSON.stringify({ok: true, y: window.scrollY})"
            elif d == "up":
                js = "window.scrollBy(0, -Math.round(window.innerHeight * 0.75)); JSON.stringify({ok: true, y: window.scrollY})"
            else:
                js = "window.scrollBy(0, Math.round(window.innerHeight * 0.75)); JSON.stringify({ok: true, y: window.scrollY})"
            def _on_scroll(data):
                self.mark_dirty(0.8)
                QTimer.singleShot(60, lambda: self.grab_frame(force=True))
                done_cb(data)
            self._run_js(js, _on_scroll, fallback={"ok": True})
            return
        done_cb({"ok": False, "error": f"Unknown command: {cmd}"})


def main() -> int:
    initial_url = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else DEFAULT_HOME
    app = QApplication(sys.argv)
    app.setApplicationName("DynamicIslandBrowser")
    engine = IslandBrowserEngine(initial_url)

    frame_timer = QTimer()
    frame_timer.timeout.connect(engine.grab_frame)
    frame_timer.start(60)

    cmd_queue: queue.Queue[tuple[dict, threading.Event, dict]] = queue.Queue()

    def pump_queue() -> None:
        while not cmd_queue.empty():
            req, ev, holder = cmd_queue.get_nowait()

            def _done(res: dict, _ev=ev, _h=holder) -> None:
                _h["res"] = res
                _ev.set()

            engine.handle_command(req, _done)

    timer = QTimer()
    timer.timeout.connect(pump_queue)
    timer.start(20)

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
        for p in (SOCK_PATH, FRAME_PATH, FRAME_TMP):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
