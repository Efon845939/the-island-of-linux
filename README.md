<div align="center">

# The Island of Linux

**A native KDE Plasma 6 Dynamic Island for Wayland — built with Qt 6, KF6 Glass Compositing, and hardened local daemons.**

[![KDE Plasma 6](https://img.shields.io/badge/KDE_Plasma-6.0%2B-1d99f3?style=for-the-badge&logo=kde&logoColor=white)](https://kde.org/plasma-desktop/)
[![Wayland](https://img.shields.io/badge/Wayland-Native-yellow?style=for-the-badge&logo=wayland&logoColor=black)](https://wayland.freedesktop.org/)
[![Fedora](https://img.shields.io/badge/Fedora-41%2B-51a2da?style=for-the-badge&logo=fedora&logoColor=white)](#fedora-41--kde-plasma)
[![Arch Linux](https://img.shields.io/badge/Arch_Linux-Supported-1793d1?style=for-the-badge&logo=archlinux&logoColor=white)](#arch-linux--cachyos--endeavouros)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue?style=for-the-badge)](LICENSE)

[Showcase](#visual-showcase) · [Quick Install](#quick-install) · [Features](#feature-highlights) · [Customization](#full-customization--toggles) · [Safelock](#proactive-system-safelock) · [Security](SECURITY.md) · [Roadmap](#roadmap)

<br />

<img src="docs/images/hero-showcase.png" alt="The Island of Linux Overview" width="100%" />

</div>

---

## Why Another Widget?

**The Island of Linux** replaces scattered trays, bulky OSDs, and separate utilities with a single hardware-accelerated Wayland pill anchored around your top panel edge:

| Capability | What It Does |
| :--- | :--- |
| **Native Wayland Glass** | Custom C++ QML plugin (`libislandglass.so` via `KF6WindowSystem`) controls exact KWin blur regions and pointer input masks with spring animations. |
| **Proactive Safelock** | Monitors **RAM, VRAM/GTT (`amdgpu`), GPU %, CPU load & thermals** every `1.5s`. Warns early (~29 GB / 32 GB) before freezing (`SIGSTOP`) runaway hogs at critical threshold and flushes disk buffers (`os.sync()`). |
| **Calls & Live Notes** | Detects Zoom, Google Meet, Teams, Discord, and WhatsApp calls; includes floating **Screen Share Preview**, window MP4 recording, and headless **Buzz** live meeting notes. |
| **Gaming Telemetry & HUD** | Auto-detects games via GameMode/Wine/Proton/native launchers and splits top-edge FPS, ping, fan RPM, GPU/CPU temp, and VRAM satellites. |
| **Multi-Language UI** | Ships in **English** by default with **Auto (System) + 10 built-in languages** (`EN`, `TR`, `ES`, `FR`, `DE`, `PT`, `RU`, `ZH`, `JA`, `KO`) switchable live in Settings. |
| **Everything Toggleable** | Modular toggles, custom city/auto-location weather, interactive 5-day forecasts, stream-safe Game Mode IP masking, and 100+ settings across 6 tabs. |

---

## Visual Showcase

### Dynamic Pills & Gaming Edge HUD
> Compact idle clock, active WhatsApp/Discord voice participant pills with speaker waveform rings, and left/right Gaming HUD telemetry strips.

<p align="center">
  <img src="docs/images/showcase-pills.png" alt="Dynamic Pills and Game HUD" width="100%" />
</p>

### Active Calls, Voice Rosters & Recording
> Unified call card with live speaker avatars, mic/cam toggles, floating screen-share preview button, and one-click window recording.

<p align="center">
  <img src="docs/images/showcase-calls.png" alt="Discord and WhatsApp Active Call Cards" width="100%" />
</p>

### Media Player, Per-App Audio Routing, Calendar & Weather
> MPRIS + browser timeline sync (`127.0.0.1:8974`), per-stream PipeWire device routing, Google Calendar agenda + hover card, and Open-Meteo forecasts.

<p align="center">
  <img src="docs/images/showcase-media-apps.png" alt="Media, Audio Mixer, Calendar, Weather" width="100%" />
</p>

### System Safelock, RAM Process Manager & Quick Tools
> Distro-native updates (`dnf5` / `pacman` / `flatpak`), cache cleaner, TCP/UDP port owner inspector, live hardware telemetry, and RAM-sorted Quick-Kill menu.

<p align="center">
  <img src="docs/images/showcase-system-tools.png" alt="Quick Tools, RAM Process Manager, System Telemetry" width="100%" />
</p>

---

## Quick Install

> **Supported Platforms:** KDE Plasma `6.0+` on **Wayland** for **Fedora (41+)** and **Arch Linux** (vanilla Arch, CachyOS, EndeavourOS).

```bash
git clone https://github.com/Efon845939/the-island-of-linux.git
cd the-island-of-linux
./install.sh
```

Then restart Plasma (or log out/in) and add **Dynamic Island** to your top panel:

```bash
systemctl --user restart plasma-plasmashell.service
```

<details>
<summary><b>Installer Options & Distro-Specific Commands</b></summary>

### Installer Flags
```bash
./install.sh -y                      # Non-interactive dependency install + native build + plasmoid setup
./install.sh --no-deps               # Skip dnf/pacman package installation
./install.sh --no-service            # Skip installing systemd user Safelock daemon
./install.sh --with-control-center   # Also install standalone Control & Media Center desktop entries
```

### Fedora (41+ KDE Plasma)
```bash
sudo dnf install -y \
  gcc-c++ python3 python3-psutil python3-pyside6 \
  qt6-qtbase-devel qt6-qtdeclarative-devel \
  kf6-kwindowsystem-devel libkscreen-devel \
  kf6-kcmutils qt6-qtmultimedia pipewire-utils

python3 build_native.py && python3 install.py
```

### Arch Linux / CachyOS / EndeavourOS
```bash
sudo pacman -S --needed --noconfirm \
  base-devel python python-psutil pyside6 \
  qt6-base qt6-declarative qt6-multimedia \
  kwindowsystem libkscreen pacman-contrib pipewire

python3 build_native.py && python3 install.py
```

</details>

---

## Feature Highlights

### Proactive System Safelock
[`resource_guard.py`](com.arvin.dynamicisland/contents/code/resource_guard.py) runs as a lightweight `systemd --user` daemon (`island-resource-guard.service`) so rendering, compiling, or memory leaks never freeze your laptop hard:
- **No False Positives on App Launch**: Opening heavy IDEs/apps with large initial allocations never triggers a freeze while free RAM headroom exists.
- **Stage 1 — Early Warning** *(default `<= 2500 MB` free & climbing)*: Raises a non-destructive island warning showing top RAM consumers.
- **Stage 2 — Critical Auto-Freeze** *(default `<= 1024 MB` free)*: Cleanly pauses (`SIGSTOP`) the single heaviest non-protected user process while leaving `kwin_wayland`, `plasmashell`, `pipewire`, and audio services untouched.
- **VRAM / GTT / GPU & CPU Load Protection**: Scans `amdgpu` DRM sysfs + `/proc/<pid>/fdinfo` client allocations and sustained CPU load saturation (`load1 >= cpuCores * 1.4`).
- **Pre-Freeze Flush (`os.sync()`)**: Flushes dirty page-cache buffers on critical pressure so atomic live meeting transcripts and app states survive emergencies.
- **One-Tap Recovery Popup**: **Unfreeze** (`SIGCONT` + snooze), **Kill** (`SIGKILL`), or **Menu** (jumps directly to the RAM-sorted **Processes** list with unified app names like `WhatsApp`, `Discord`, `Zen Browser`).

### Full Customization & Toggles
Open **Configure Dynamic Island** to customize everything without editing files:

| Settings Tab | Controls & Toggles |
| :--- | :--- |
| **General** | Language selector (`Auto (System)` + `English`, `Türkçe`, `Español`, `Français`, `Deutsch`, `Português`, `Русский`, `中文`, `日本語`, `한국어`). |
| **Layout** | Expanded/compact widths & heights, scale (`80–120%`), corner radius, blur opacity & coverage, horizontal offset, idle auto-shrink delay, shortcut order, custom background image. |
| **Content** | **Weather** (Auto IP Location or Custom City), clock, date, unread notification counter, CPU/RAM badge, camera/mic privacy dots, volume & screen/keyboard brightness sliders, media thumbnails & marquee speed. |
| **Activity** | Replace Plasma OSDs cleanly or show compact glass OSDs, per-indicator toggles (volume, brightness, keyboard, fan, Aura, Caps Lock, mic), app/sender notification stacking, WhatsApp hover preview & custom chime. |
| **Behavior** | **Safelock** master toggle, Auto-Freeze toggle, RAM Warn/Crit MB & Max Temp °C sliders · **Contexts** (Media, Game, Meeting, Study), **Game Server IP Privacy** (masks server IPs for streamers), Auto Buzz Notes, Auto Window Recording, **Game HUD**, **Screen Share Preview**, **Calendar Hover Card**, **Inline Web Preview** · Per-App Brightness, Low Power Mode, Touchpad Gestures. |
| **Assistant** | Localhost LLM endpoint (`Ollama :11434`, `llama.cpp :8080`, `LM Studio :1234`, `Jan :1337`), model switcher, opt-in autonomous tool mode, XDG folder access controls (`Desktop`, `Documents`, `Downloads`). |

---

## Security Architecture

Security design and threat mitigations are documented in **[SECURITY.md](SECURITY.md)**. Core guarantees:
- **Zero `shell=True`** in Python process wrappers; package updates/removals use strict regex allowlists, protected package guards, and `pkexec`.
- **CSWSH & DoS-hardened Localhost WebSocket (`127.0.0.1:8974`)**: Rejects browser web-page `Origin` headers with `403 Forbidden`, caps frame/header/client limits, and handles malformed frames safely.
- **Markup & URL Safety**: Notification, calendar, clipboard, and call UIs use `Text.PlainText` or HTML-escaped `LinkText.toStyledHtml()`; all external opens enforce strict `http://` / `https://` scheme validation.
- **Local AI File Isolation**: Directory traversal (`O_NOFOLLOW`), secret filename blocks (`*key*`, `*token*`, `*.env`, `id_rsa*`), diff approval cards, and dangerous bash command guardrails.

---

## Verification & Maintenance

Run the test suite locally inside the repository:

```bash
python3 tests/verify_security_hardening.py   # Privacy leak scan, CSWSH/DoS, exec guardrails, dynamic Safelock config
python3 tests/verify_settings.py             # Schema defaults & 400+ settings bindings
python3 tests/verify_config_props.py         # Plasma KCM property parity across all 6 tabs
python3 tests/verify_resource_guard.py       # RAM/VRAM/CPU/Thermal Safelock + Island alert popup
python3 tests/verify_i18n_and_privacy.py     # 10+1 I18n languages, English default & Game IP masking
python3 tests/verify_weather_and_media.py    # Location-aware 5-day interactive weather & VOD handling
python3 tests/verify_assistant_security.py   # Local AI model/tool sandboxing
python3 tests/verify_file_tools.py           # Traversal, symlink, and diff verification (36 tests)
```

Live service check & clean uninstall:

```bash
systemctl --user status island-resource-guard.service plasma-plasmashell.service
./uninstall.sh
```

---

## Roadmap

Upcoming features and improvements planned next:
- [ ] Optional standalone **Dynamic Dock** companion integration (`com.arvin.dynamicdock`)
- [x] Multi-language UI switcher (`Auto` + 10 languages: `EN`, `TR`, `ES`, `FR`, `DE`, `PT`, `RU`, `ZH`, `JA`, `KO`)
- [x] Location-aware & interactive 5-day Open-Meteo Weather Card + Game Server IP stream-privacy masking
- [ ] NVIDIA & Intel `fdinfo` VRAM attribution parity alongside `amdgpu`
- [ ] One-click Wayland compositor & KWin effect diagnostics inside Quick Tools
- [ ] Dedicated Settings UI for custom theme accents & animation presets

Contributions, bug reports, and feature ideas are welcome!

---

## License

Licensed under the **GNU General Public License v3.0 or later (`GPL-3.0-or-later`)** — see [LICENSE](LICENSE) and [THIRD_PARTY.md](com.arvin.dynamicisland/THIRD_PARTY.md).
