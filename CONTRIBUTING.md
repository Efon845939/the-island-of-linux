# Contributing to The Island of Linux

Contributions are welcome under **GPL-3.0-or-later** unless stated otherwise. This guide covers the layout, local development cycle, and automated verification suite.

## Getting Started

You need **KDE Plasma 6 (Wayland)** with Qt 6, Python 3, `PySide6`, `psutil`, and KDE Frameworks development headers (`KWindowSystem`, `libkscreen`, `KCMUtils`).

```bash
git clone https://github.com/Efon845939/the-island-of-linux.git
cd the-island-of-linux
./install.sh
```

To rebuild only the native C++ Qt6/KF6 plugin (`libislandglass.so`) and sync the plasmoid after making edits:

```bash
python3 build_native.py && python3 install.py
systemctl --user restart plasma-plasmashell.service
```

To install without modifying systemd services or skipping distro package installation:

```bash
./install.sh --no-deps --no-service
```

On NixOS, enter the reproducible dev shell with `nix develop` (or validate the package via `nix build`).

## Running Tests

Every pull request must pass the full verification suite cleanly with zero QML warnings or errors:

```bash
for t in tests/verify_*.py; do
  echo "=== $t ==="
  python3 "$t" || exit 1
done
```

What each check covers:
- `tests/verify_security_hardening.py` — Privacy leak scan, CSWSH/DoS WebSocket hardening, subprocess guards, Safelock schema constraints
- `tests/verify_settings.py` — Settings schema defaults, ranges, and KCM UI bindings
- `tests/verify_config_props.py` — Plasma `AppletConfiguration` property parity across every configuration page
- `tests/verify_resource_guard.py` — Resource Safelock `SIGSTOP`/resume logic and Island quick-kill popup
- `tests/verify_i18n_and_privacy.py` — `Auto` + 10-language translation coverage, English default, and Game Mode IP masking
- `tests/verify_weather_and_media.py` — Location-aware 5-day interactive weather UI and non-live VOD stream detection
- `tests/verify_assistant_security.py` — Local AI model detection and file tool sandboxing
- `tests/verify_file_tools.py` — Path traversal, symlink `O_NOFOLLOW`, and diff safeguards (`unittest`)
- `tests/verify_alert_updates.py` — Alert stacking, inline reply identity, and avatar updates
- `tests/verify_control_center_and_ui.py` — Control Center swipe-down state machine, side rail customization, borderless cards, Calendar Island, and stationary filled sun icon

## Repository Layout

- `com.arvin.dynamicisland/contents/ui/` — QML views, animations, liquid glass compositing (`IslandScene.qml`), and [`I18n.js`](com.arvin.dynamicisland/contents/ui/I18n.js)
- `com.arvin.dynamicisland/contents/ui/native/` — C++ Qt6/KF6 blur, pointer tracker, archive, indicator, and web preview plugin (`plugin.cpp`, `*.h`)
- `com.arvin.dynamicisland/contents/config/` — KDE KConfigXT schema ([`main.xml`](com.arvin.dynamicisland/contents/config/main.xml)) and settings page index ([`config.qml`](com.arvin.dynamicisland/contents/config/config.qml))
- `com.arvin.dynamicisland/contents/code/` — Python helpers ([`linux_tools.py`](com.arvin.dynamicisland/contents/code/linux_tools.py), [`resource_guard.py`](com.arvin.dynamicisland/contents/code/resource_guard.py), `wa_bridge.py`, `web_preview.py`, `touchpad_gestures.py`)
- `control-center/` — Optional standalone Control & Media Center desktop launcher
- `systemd/` & `system-integration/` — `island-resource-guard.service.in` and optional laptop toggle utilities
- `tests/` — Headless Qt6/PySide6 harnesses, KDE stubs, and Python unit/security suites

## Scope & Implementation Guidelines

1. **Keep changes focused:** Prefer extending existing QML/Python helpers instead of adding redundant daemons or third-party runtime dependencies.
2. **Localization (`I18n.js`):** New visible UI copy should go through [`I18n.t(rootItem, key)`](com.arvin.dynamicisland/contents/ui/I18n.js) with English defaults so all supported languages fall back cleanly.
3. **Privacy & security:** Never add external `http://` endpoints (`https://` only), avoid `shell=True`, never commit local paths (`/home/...`), tokens, or raw server IP addresses in source or screenshots.
4. **Upstream review first for big changes:** For new subsystems or background helpers, open an issue describing user need, required desktop APIs, and maintenance cost first.
