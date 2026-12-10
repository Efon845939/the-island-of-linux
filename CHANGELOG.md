# Changelog

All notable changes to **The Island of Linux** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases adhere to semantic versioning where practical alongside upstream KDE Plasma 6 releases.

## [1.1.1] — 2026-12-10

### Fixed
- **NixOS Non-FHS Runtime Portability (`python_bin.h`, `linux_tools.py`, `touchpad_gestures.py`, `nix/package.nix`):** Replaced hardcoded `/usr/bin/python3` execution in `LinuxTools` and `WebPreviewBridge` with `resolveIslandPython()` (using compile-time `-DISLAND_PYTHON_BIN` inside Nix derivations and `QStandardPaths::findExecutable("python3")` fallback), added `resolve_bin()` `PATH` fallback across non-FHS tools while retaining exact `/usr/bin/*` paths on Fedora/Arch, and included `iproute2`, `xdg-utils`, and `wl-clipboard` in `nixosModules.default`.

## [1.1.0] — 2026-12-09

### Added
- **NixOS Flake & `NixOS/nixpkgs` Recipe (`nix/package.nix`, `flake.nix`, `packaging/nixos/`):** Shared Nix derivation building `libislandglass.so` + plasmoid + `island-resource-guard`, `nixosModules.default` (`pathsToLink = [ "/share/plasma" ]`), `homeManagerModules.default`, `devShells.default`, an RFC 140 `pkgs/by-name/th/the-island-of-linux/package.nix` upstream template, and `install.sh` NixOS detection.
- **Always-Visible Noctalia-Inspired Concentric Glass Sidebar (`ControlCenterSideRail.qml`):** Floating icon-only Control Center rail with hairline divider, concentric capsule radius, hover tooltip pill inside scene, Customize/Settings triggers, and zero visible scrollbars or active tick bars.
- **Fit-to-Content Home, Session Controls & Live Media Wave (`HomeView.qml`, `ControlCenterGroups.qml`):** 3-finger swipe opens compact Home without bottom void; Connectivity & Power adds **Lock** (`loginctl lock-session`) and **Display Off/On** (`DPMS`) session pills; Media Control Center pane gains a live animated waveform indicator plus direct **Lyrics** and **Up Next** quick pills; Display pane adds **Night Shift**, **Dark/Light Mode**, live **Open-Window Brightness**, and **Reset 100%** while decoupling global brightness from per-window restoration.
- **Expanded Two-Pane Calendar Island (`CalendarHoverCard.qml`):** Larger borderless obsidian satellite popup pairing an interactive Monthly Grid & day selector with live status/countdown cards and direct full Calendar navigation.
- **Multi-language UI catalog (`I18n.js`):** Reactive live switching across **English** (default), **Auto (System)**, and **10 languages** (`en`, `tr`, `es`, `fr`, `de`, `pt`, `ru`, `zh`, `ja`, `ko`).
- **Stream-safe Game Server IP privacy:** `showGameServerIp` defaults to `false`, masking raw IP addresses across Game Mode cards while retaining datacenter / session labels.
- **Location-aware interactive 5-day Weather:** Auto IP location lookup (`ipwho.is` → `get.geojs.io` → timezone geocoding) or custom city override in **Content** settings, plus clickable forecast cards to inspect daily temperature, feels-like, min/max, humidity, wind, and precipitation probability directly from the sidebar.
- **CI & transparent documentation:** GitHub Actions test workflow (`ci.yml`), issue/PR templates, privacy breakdown ([`docs/PRIVACY.md`](docs/PRIVACY.md)), subsystem permissions guide ([`docs/PERMISSIONS.md`](docs/PERMISSIONS.md)), and troubleshooting notes ([`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md)).

### Fixed
- **Borderless Home cards & stationary filled Sun icon:** Removed harsh box borders from screen-recording card (`HomeView.qml`), applied subtle `0.75px` glass rims across Control Center / Home cards, fixed leftover hardcoded Turkish strings, and replaced the hollow rotating sun icon with a stationary warm golden filled solar core (`WeatherGlyph.qml`).
- **Non-live VOD timeline handling:** Browser streaming players omitting `mpris:length` (such as Disney+, Netflix, and Prime Video) no longer falsely show a `● LIVE` badge or query unrelated YouTube trailer durations.
- **Global display brightness stability:** Closing or switching away from an app window with a per-app rule (including Claude/browsers) restores the user's global screen brightness cleanly instead of leaking or re-dimming.
- **Settings test hygiene:** `verify_settings.py` writes window grab previews to the system temp directory instead of the repository root and supports offscreen stubs in CI.

## [1.0.0] — 2026-12-07

### Highlights
- **Native KDE Plasma 6 Wayland Dynamic Island:** Custom Qt6/KF6 blur and pointer input mask compositing (`libislandglass.so`).
- **Two first-class distro installers (`install.sh`):** Automatic dependency resolution and build steps for Fedora 41+ (`dnf5`) and Arch Linux / CachyOS / EndeavourOS (`pacman`).
- **Proactive System Safelock (`island-resource-guard.service`):** Background RAM/VRAM (`amdgpu`)/CPU/thermal watcher with early warnings, critical `SIGSTOP` auto-freeze, `os.sync()` buffer flush, and one-tap **Resume / Kill / Processes** alerts.
- **Calls, Messaging & Live Previews:** Discord/Meet/Zoom/Teams call integration, WhatsApp Web inline quoted replies, floating screen-share preview, window MP4 recording, and local **Buzz** meeting notes.
- **Media, Mixer, Launcher & Gaming HUD:** MPRIS controls with localhost WebNowPlaying browser timeline sync (`127.0.0.1:8974`), PipeWire per-app volume/output routing, XDG app launcher, clipboard manager, quick tools (`dnf5` / `pacman` / `flatpak`, port inspector, cache cleaner), local AI chat, and split top-edge Gaming HUD satellites.
- **Security Hardening:** `shell=False` command execution, CSWSH `Origin` validation on localhost WebSockets, strict `http://`/`https://` URL checks, and `O_NOFOLLOW` AI file tool containment (`SECURITY.md`).
