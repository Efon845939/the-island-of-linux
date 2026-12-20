<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.svg">
    <img src="docs/assets/readme/logo.svg" width="220" alt="The Island of Linux logo">
  </picture>
</p>

<h1 align="center">The Island of Linux</h1>

<p align="center">
  One top-panel Dynamic Island and floating Dynamic Dock doing the job of a dozen Linux desktop tools.<br>
  Native KDE Plasma 6 glass, hardware Safelock, local AI &amp; modular controls.
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#everything-it-does">Features</a> ·
  <a href="#dynamic-dock">Dock</a> ·
  <a href="#private-by-default">Privacy</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="docs/TROUBLESHOOTING.md">Troubleshooting</a> ·
  <a href="SUPPORT.md">Support</a> ·
  <a href="SECURITY.md">Security</a>
</p>

<p align="center">
  <a href="https://github.com/Efon845939/the-island-of-linux/releases"><img src="https://img.shields.io/github/v/release/Efon845939/the-island-of-linux?label=release&color=4c8dff" alt="Latest release"></a>
  <a href="https://github.com/Efon845939/the-island-of-linux/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Efon845939/the-island-of-linux/ci.yml?branch=main&label=ci" alt="CI status"></a>
  <a href="#what-you-need"><img src="https://img.shields.io/badge/KDE_Plasma-6.0%2B_Wayland-black" alt="KDE Plasma 6.0+ on Wayland"></a>
  <a href="#install"><img src="https://img.shields.io/badge/Distros-Fedora_%7C_Arch_%7C_NixOS-51a2da" alt="Fedora, Arch Linux, and NixOS"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue" alt="License GPL 3.0 or later"></a>
</p>

<p align="center">
  <img src="docs/assets/readme/panel-home.png" width="214" alt="Control Center Home with icon toggles (DND, Game, Keep Awake, Mic Mute, Record, Screenshot) and compact media bar">
  <img src="docs/assets/readme/panel-cc-network.png" width="214" alt="Control Center Network and Power group with Wi-Fi, Bluetooth, segmented Power Profile, telemetry, and Speedtest">
  <img src="docs/assets/readme/panel-weather.png" width="214" alt="Interactive 5-day Weather view opened inside the unified sidebar frame">
  <img src="docs/assets/readme/panel-calendar.png" width="206" alt="Expanded two-pane Calendar Island with interactive monthly grid and upcoming agenda">
</p>

<p align="center">
  <img src="docs/assets/readme/panel-sound.png" width="268" alt="Per-app PipeWire volume mixer with 200 percent boost and output routing">
  <img src="docs/assets/readme/panel-tools.png" width="268" alt="System Tools grid with Updates, Cache Cleaner, Processes, Ports, and System Monitor">
  <img src="docs/assets/readme/panel-game.png" width="268" alt="Game Mode panel showing FPS, CPU and GPU thermals, VRAM, and masked server region">
</p>

Per-app PipeWire volume mixing, a floating glass Dock with right-click per-app mute, a hardware-level system Safelock, Gaming HUD telemetry, interactive voice &amp; chat controls, clipboard history, an instant XDG launcher, location-aware weather, and a local AI workspace with an inline browser — behind one Wayland glass pill with **zero account, zero analytics, and zero telemetry**.

## Customize and toggle everything

Start with the full toolkit or turn individual modules on and off without touching config files. Pull down with a **3-finger touchpad swipe** for the Control Center and fit-to-content Home with quick icon toggles (**DND**, **Game Mode**, **Keep Awake**, **Mic Mute**, **Screen Record**, **Screenshot**), swipe **left or right with 3 fingers** seamlessly between Controls, Network &amp; Power (with one-click **Lock** and **Display Off** session controls), Display &amp; Lighting (**Dark/Light Mode**, **Night Shift**, and live **Open-Window Brightness** with one-click **Reset 100%**), Media (with live waveform indicator plus **Lyrics** &amp; **Up Next**), Mixer, Weather, Calendar, AI, and Quick Tools, hover over the Calendar pill for a two-pane **Calendar Island**, or switch live between **English** (default), **Auto (System)**, and **10 languages** (`EN`, `TR`, `ES`, `FR`, `DE`, `PT`, `RU`, `ZH`, `JA`, `KO`).

<p align="center">
  <img src="docs/assets/readme/pills-strip.png" width="760" alt="Compact dynamic pills for idle clock, active media, Discord call controls, and live game telemetry">
</p>

## Everything it does

### Dynamic Dock

- **Floating OLED glass dock (`com.arvin.dynamicdock`).** Matches the Dynamic Island surface with native Wayland blur, hairline divider between pinned and running apps, spring hover motion, dodge-windows, and auto-hide.
- **Right-click per-app mute toggle.** Right-click any app playing audio and toggle **Mute App / Unmute App** directly in its popover menu via `PA.SinkInputModel` — zero extra mixer window needed.
- **Live window previews &amp; grouped switcher.** Hover over running apps for live thumbnails, switch across grouped windows, toggle **Always on Top**, open a new window, pin/unpin, or close cleanly.

<p align="center">
  <img src="docs/assets/readme/dock-preview.png" width="660" alt="Floating glass Dynamic Dock with right-click popover menu showing Always on Top, Mute App toggle, New Window, and Remove from Dock">
</p>

### Sound

- **Per-app PipeWire mixer.** Adjust volume per running app cleanly, boost quiet streams up to 200%, mute individually, or switch default sinks without extra audio drivers.
- **Per-stream output routing.** Route Spotify through studio speakers while Discord stays on your headphones.
- **Inline media player &amp; lyrics.** Control Spotify, Firefox/Zen, or any MPRIS player with album artwork, lyrics, Up Next queues, and optional localhost browser timeline sync (`127.0.0.1:8974`). Non-live streaming VODs display clean elapsed time or `—` instead of bogus live badges.

### Network &amp; Wi-Fi diagnostics

- **Real reachability verification.** Combines NetworkManager state with a fast TCP + DNS probe (`1.1.1.1:443` and DNS lookup) so slow/blocked connectivity check servers do not trigger false "no internet" alerts when internet actually works.
- **Per-network status &amp; expandable details.** Shows real connection status and failure reasons (DNS, gateway, DHCP/IP, captive portal, weak signal) directly under each network row. Click any connected row to expand interface, security, signal, IP/gateway/DNS details and a theme-matched **Disconnect** button.

### Know what your Linux PC is doing

- **Proactive System Safelock (`island-resource-guard.service`).** Polls RAM, `amdgpu` VRAM/GTT via DRM sysfs + `/proc/<pid>/fdinfo`, CPU load saturation, and hardware temperatures. Raises non-destructive Stage-1 warnings (`2500 MB` free default) before issuing a recoverable Stage-2 `SIGSTOP` freeze + `os.sync()` on runaway leaks at critical pressure (`1024 MB` free), leaving `kwin_wayland`, `plasmashell`, and audio pipelines untouched.
- **Quick Recovery &amp; Process Kill.** One-click **Resume (`SIGCONT`)**, **Kill (`SIGKILL`)**, or **Processes** menu grouped by app (`Zen Browser`, `Discord`, `WhatsApp`) sorted by live memory footprint.
- **System Tools (`dnf5` / `pacman` / `flatpak`).** Check and trigger native package upgrades, inspect cache reclaim sizes, search/uninstall apps, and list listening TCP/UDP ports with owning PIDs.

### Calls, notifications &amp; messaging

- **Unified voice &amp; meeting controls.** Detects Discord, Google Meet, Zoom, Teams, and WhatsApp calls with speaker rosters, mic/cam toggles, floating **Screen Share Preview**, local MP4 window recording, and **Buzz** meeting notes.
- **Smart alert stacking &amp; quoted replies.** Groups consecutive sender messages (WhatsApp Web &amp; Plasma alerts), displays link previews inside an isolated Chromium viewer, and lets you reply inline without switching windows.

<p align="center">
  <img src="docs/assets/readme/panel-calls.png" width="385" alt="Control Center during a Discord voice call with window recording and camera toggles">
  <img src="docs/assets/readme/panel-reply.png" width="385" alt="Quoted WhatsApp notification card with inline reply field">
</p>

### Everyday tools, weather &amp; Game Mode

- **Location-aware interactive 5-day weather.** Automatically resolves your city via HTTPS GeoIP (`ipwho.is` → `get.geojs.io` → timezone fallback) or custom city override in settings; click any forecast day card to inspect detailed conditions.
- **Gaming HUD &amp; stream-safe IP privacy.** Auto-detects Steam, Proton, Wine, Lutris, and GameMode sessions with split FPS, frame times, CPU/GPU thermals, VRAM bars, quick power profile switches, and **masked server IPs by default** (`showGameServerIp = false`).
- **Instant XDG launcher &amp; clipboard history.** Search apps with keyboard navigation and filter clipboard text/images locally.

<p align="center">
  <img src="docs/assets/readme/panel-media.png" width="268" alt="Expanded Media card with artwork, timeline scrubbing, lyrics and Up Next queue">
  <img src="docs/assets/readme/panel-wifi.png" width="268" alt="Wi-Fi menu with expandable active network details, theme-matched Disconnect button, and per-row DNS diagnostic">
  <img src="docs/assets/readme/panel-apps.png" width="268" alt="Instant XDG application launcher grid with live search filter">
</p>

### Local AI assistant &amp; inline browser

- **Runs against your local LLM servers.** Connects to Ollama (`11434`), `llama.cpp` (`8080`), LM Studio (`1234`), or Jan (`1337`) on `localhost` with **Thinking**, **Web**, and **Autonomous** toggles, screen capture attachments, and chat history.
- **Inline browser &amp; adaptive side panel.** Open tabbed web previews right next to chat with Google search, zoom controls, DPI proxy support, smooth mouse-wheel scrolling, and a slim side panel menu for switching between browser, terminal, side chat, and file explorer.
- **Sandboxed local file &amp; tool guardrails.** File reads/diffs work only inside explicitly approved folders with `O_NOFOLLOW` traversal checks, secret pattern exclusions (`*.env`, `*key*`, `*token*`), visual diff approval cards, and cloud-model tool blocks (`verify_assistant_security.py`).

<p align="center">
  <img src="docs/assets/readme/panel-safelock.png" width="385" alt="Proactive System Safelock alert pausing a memory-heavy task with Resume and Kill controls">
  <img src="docs/assets/readme/panel-ai.png" width="385" alt="Local AI Assistant running Qwen locally via Ollama with autonomous guardrail toggle">
</p>

## Install

> **Supported Platforms:** KDE Plasma `6.0+` on **Wayland** for **Fedora (41+)**, **Arch Linux** (vanilla Arch, CachyOS, EndeavourOS), and **NixOS** (`flake.nix`).

One-line install (Fedora &amp; Arch — clones, builds `libislandglass.so`, installs the plasmoid and Safelock service):

```bash
curl -fsSL https://raw.githubusercontent.com/Efon845939/the-island-of-linux/main/install.sh | bash
```

**Optional Dynamic Dock (`com.arvin.dynamicdock`):**

```bash
kpackagetool6 -t Plasma/Applet -i com.arvin.dynamicdock
```

**NixOS / Home Manager (`flake.nix` &amp; `nixpkgs` RFC 140 recipe):**

```nix
# Install directly into your Nix profile:
nix profile install github:Efon845939/the-island-of-linux

# Or declare in flake.nix inputs:
inputs.the-island-of-linux.url = "github:Efon845939/the-island-of-linux";

# NixOS configuration.nix:
services.the-island-of-linux.enable = true;

# Or Home Manager:
programs.the-island-of-linux.enable = true;
```

An official `NixOS/nixpkgs` (`pkgs/by-name/th/the-island-of-linux/package.nix`) submission recipe is prepared in [`packaging/nixos/README.md`](packaging/nixos/README.md).

Or clone and run manually:

```bash
git clone https://github.com/Efon845939/the-island-of-linux.git
cd the-island-of-linux
./install.sh
```

Then restart Plasma (or log out/in) and add **Dynamic Island** (and optionally **Dynamic Dock**) to your panel:

```bash
systemctl --user restart plasma-plasmashell.service
```

<details>
<summary><b>Installer options &amp; manual distro dependencies</b></summary>

```bash
./install.sh -y                      # Non-interactive dependency install + native build + plasmoid setup
./install.sh --no-deps               # Skip dnf/pacman package installation
./install.sh --no-service            # Skip installing systemd user Safelock daemon
./install.sh --with-control-center   # Also register standalone Control & Media Center desktop entries
```

**Fedora (41+ KDE Plasma):**
```bash
sudo dnf install -y \
  gcc-c++ python3 python3-psutil python3-pyside6 \
  qt6-qtbase-devel qt6-qtdeclarative-devel \
  kf6-kwindowsystem-devel libkscreen-devel \
  kf6-kcmutils qt6-qtmultimedia pipewire-utils
```

**Arch Linux / CachyOS / EndeavourOS:**
```bash
sudo pacman -S --needed --noconfirm \
  base-devel python python-psutil pyside6 \
  qt6-base qt6-declarative qt6-multimedia \
  kwindowsystem libkscreen pacman-contrib pipewire
```

</details>

## Uninstall

```bash
cd the-island-of-linux
./uninstall.sh
systemctl --user restart plasma-plasmashell.service
```

## Private by default

**The Island of Linux** is local-first: zero accounts, zero analytics, and zero background telemetry. Every external call uses `https://` solely for visible features you enable (Open-Meteo weather forecasts, GeoIP auto-location when turned on, optional online artwork/metadata, or user-configured Calendar sync). Game server IPs remain hidden by default (`showGameServerIp = false`). Read the full breakdown in [`docs/PRIVACY.md`](docs/PRIVACY.md).

Desktop integrations (PipeWire audio, D-Bus notifications, MPRIS timelines, Wayland blur compositing, optional Safelock `SIGSTOP`, and localhost AI folders) are optional and toggleable. See [`docs/PERMISSIONS.md`](docs/PERMISSIONS.md) for what each subsystem accesses and what continues working without it.

## What you need

- KDE Plasma `6.0+` running on **Wayland**
- **Fedora 41+**, **Arch Linux** (CachyOS / EndeavourOS), or **NixOS** (`flake.nix`)
- Qt 6, KDE Frameworks 6 headers (for building `libislandglass.so`), Python 3, `PySide6`, `psutil`

### Build and verify locally

```bash
python3 build_native.py && python3 install.py
for t in tests/verify_*.py; do python3 "$t" || exit 1; done
```

The [contributing guide](CONTRIBUTING.md) explains the QML/Python layout, localization (`I18n.js`), and verification suites (`verify_security_hardening.py`, `verify_settings.py`, `verify_config_props.py`, `verify_resource_guard.py`, `verify_i18n_and_privacy.py`, `verify_weather_and_media.py`, `verify_assistant_security.py`, `verify_file_tools.py`, `verify_alert_updates.py`).

## When something misbehaves

See [Troubleshooting](docs/TROUBLESHOOTING.md) for dotfiles backup hints, `libislandglass.so` rebuild steps after Qt6 upgrades, Safelock threshold tuning, and weather/browser timeline tips, or check [Support](SUPPORT.md).

## Documentation

- [Privacy](docs/PRIVACY.md) — what stays local vs what leaves your machine
- [Permissions](docs/PERMISSIONS.md) — Linux subsystems and optional permissions explained
- [Troubleshooting](docs/TROUBLESHOOTING.md) — common Plasma Wayland fixes & dotfiles guide
- [Contributing](CONTRIBUTING.md) — local build, testing, and layout conventions
- [Support](SUPPORT.md) — gathering diagnostic logs and filing issues
- [Security](SECURITY.md) — defense-in-depth protections and vulnerability reporting

## License

Licensed under the [GNU General Public License v3.0 or later](LICENSE). The source code is covered by GPL-3.0-or-later; the project name, logo assets, and upstream branding are covered by [TRADEMARKS.md](TRADEMARKS.md).
