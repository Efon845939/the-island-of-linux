#!/usr/bin/env python3
"""Parse and execute freedesktop [Desktop Action ...] entries for Dynamic Dock icons."""
import base64
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

APP_DIRS = [
    Path.home() / ".local/share/applications",
    Path.home() / ".local/share/flatpak/exports/share/applications",
    Path("/var/lib/flatpak/exports/share/applications"),
    Path("/usr/local/share/applications"),
    Path("/usr/share/applications"),
]

FIELD_CODES = {"%u", "%U", "%f", "%F", "%i", "%c", "%k", "@@u", "@@"}


def resolve_desktop_file(launcher_url: str) -> Path | None:
    raw = (launcher_url or "").strip()
    if not raw:
        return None
    if raw.startswith("applications:"):
        name = raw[len("applications:") :].strip()
    elif raw.startswith("file://"):
        p = Path(unquote(urlparse(raw).path))
        if p.is_file() and p.suffix == ".desktop" and any(p.resolve().is_relative_to(d.resolve()) for d in APP_DIRS if d.exists()):
            return p
        name = p.name
    else:
        name = raw
    name = os.path.basename(name)
    if not name:
        return None
    if not name.endswith(".desktop"):
        name += ".desktop"
    for d in APP_DIRS:
        cand = d / name
        if cand.is_file():
            return cand
    return None


def parse_actions(desktop_path: Path) -> list[dict]:
    actions: list[dict] = []
    cur_id: str | None = None
    cur_data: dict[str, str] = {}

    def flush():
        if not cur_id or "Exec" not in cur_data:
            return
        if cur_id.lower() == "profilemanager":
            return
        label = cur_data.get("Name[tr]") or cur_data.get("Name") or cur_id
        actions.append({"id": cur_id, "label": label, "exec": cur_data["Exec"]})

    for line in desktop_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("[") and s.endswith("]"):
            flush()
            cur_data = {}
            header = s[1:-1].strip()
            if header.startswith("Desktop Action "):
                cur_id = header[len("Desktop Action ") :].strip()
            else:
                cur_id = None
            continue
        if cur_id is None or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k in ("Name", "Name[tr]", "Exec"):
            cur_data[k] = v.strip()
    flush()

    if desktop_path.name == "app.zen_browser.zen.desktop":
        actions.insert(
            0,
            {
                "id": "__mini_zen__",
                "label": "Mini Zen Aç",
                "exec": "/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=launch-script.sh app.zen_browser.zen https://www.google.com",
            },
        )
    return actions


def clean_exec(cmd_str: str, desktop_name: str, action_id: str) -> list[str]:
    parts = [p for p in shlex.split(cmd_str) if p not in FIELD_CODES]
    if "--file-forwarding" in parts:
        parts = [p for p in parts if p != "--file-forwarding"]
    if desktop_name == "app.zen_browser.zen.desktop" and action_id == "new-window":
        if "--new-window" not in parts:
            parts.append("--new-window")
    return parts


def _decode_arg(val: str, is_b64: bool) -> str:
    if not is_b64:
        return val
    return base64.b64decode(val.encode("ascii")).decode("utf-8", errors="replace")


def main() -> int:
    args = sys.argv[1:]
    is_b64 = False
    if args and args[0] == "--b64":
        is_b64 = True
        args = args[1:]
    if len(args) < 2:
        return 1
    mode = args[0]
    launcher_url = _decode_arg(args[1], is_b64)
    desktop = resolve_desktop_file(launcher_url)
    if not desktop:
        if mode == "list":
            print("[]")
        return 0 if mode == "list" else 1

    actions = parse_actions(desktop)
    if mode == "list":
        print(json.dumps([{"id": a["id"], "label": a["label"]} for a in actions], ensure_ascii=False))
        return 0

    if mode == "run" and len(args) >= 3:
        action_id = _decode_arg(args[2], is_b64)
        for a in actions:
            if a["id"] == action_id:
                argv = clean_exec(a["exec"], desktop.name, action_id)
                if not argv:
                    return 1
                subprocess.Popen(
                    argv,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
