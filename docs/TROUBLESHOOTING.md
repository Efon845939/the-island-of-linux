# Troubleshooting

Solutions to common setup, KDE Plasma 6 Wayland, Safelock, and media sync issues.

## Quick Verification Checks

Check whether Plasma and the optional Safelock service are healthy:

```bash
systemctl --user status plasma-plasmashell.service --no-pager
systemctl --user status island-resource-guard.service --no-pager
```

Restart the Plasma shell cleanly after rebuilding or changing QML files:

```bash
systemctl --user restart plasma-plasmashell.service
```

---

## Keeping Settings in Your Dotfiles

**The Island of Linux** stores all widget settings inside KDE Plasma's standard applet configuration (`~/.config/plasma-org.kde.plasma.desktop-appletsrc`).

You can inspect or back up the widget section cleanly (never commit private tokens if you manually store API/OAuth data elsewhere):

```bash
awk '/plugin=com\.arvin\.dynamicisland/,/^\[/' ~/.config/plasma-org.kde.plasma.desktop-appletsrc
```

> [!WARNING]
> Do not commit raw OAuth `token.json` files, personal `~/.local/state/efon-island/` SQLite databases, or full `appletsrc` dumps into public dotfiles repositories.

---

## `libislandglass.so` Failed to Load After a Qt6 or KDE Plasma Update

When your distro upgrades Qt 6 (`6.8` → `6.9` → `6.10` / `6.11`) or KDE Frameworks 6, compiled C++ QML plugins must match the new ABI:

```bash
cd ~/the-island-of-linux
python3 build_native.py && python3 install.py
systemctl --user restart plasma-plasmashell.service
```

On **NixOS**, rebuild your flake (`sudo nixos-rebuild switch` or `home-manager switch`) so `libislandglass.so` is compiled against the active nixpkgs Qt6/KF6 revision.

---

## Weather Shows Wrong City or Doesn't Update

- Open **Configure Dynamic Island → Content → Weather Location**:
  - Enable **Auto detect location** to resolve your city via HTTPS GeoIP (`ipwho.is` / fallback `get.geojs.io`), **or**
  - Disable **Auto detect location** and enter a city name (e.g. `London`, `Berlin`, `Ankara`) in **Custom city**.
- You can click any of the **5 daily forecast cards** inside the Weather panel to inspect that day's temperature, feels-like, min/max, humidity, wind, and precipitation chance, or click **Open-Meteo · Live 15 min sync** at the bottom to force an immediate refresh.

---

## Browser Video Shows `—` or No Seek Progress (Disney+, Netflix, Firefox)

Browsers frequently omit `mpris:length` and accurate timestamps on DRM streams.
- Non-live streaming movies (Disney+, Netflix, Prime Video) intentionally avoid displaying a false `● LIVE` badge and instead show elapsed playback time (or `—` when unknown).
- For sub-second timeline scrubbing & duration sync across YouTube/web players, pair the island with the WebNowPlaying companion browser extension connecting to `127.0.0.1:8974`.

---

## System Safelock Triggers Too Early or Too Late

Open **Configure Dynamic Island → Behavior → System Safelock**:
- Tune **Early warning (MB free)** (default `2500 MB`) and **Auto-freeze (MB free)** (default `1024 MB`) to match your machine's RAM size and swap configuration.
- Adjust **Thermal warning (°C)** or temporarily disable **Auto-freeze** if running heavy local LLM / shader compilation benchmarks cleanly.
- If a process was paused cleanly via `SIGSTOP`, click **Resume** right on the Island banner (or open **System Tools → Processes**).

---

## Clean Uninstall

```bash
cd ~/the-island-of-linux
./uninstall.sh
systemctl --user restart plasma-plasmashell.service
```
