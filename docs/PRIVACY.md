# Privacy Notes

**The Island of Linux** is **local-first** by default: no user account, no analytics SDKs, no crash uploaders, and no background telemetry.

## What Stays Strictly on Your Machine

Everything needed for desktop integration stays locally on your system or in memory:

- **Plasma widget preferences:** Stored by KDE Plasma in your standard local KDE configuration (`~/.config/plasma-org.kde.plasma.desktop-appletsrc`).
- **System Safelock (`resource_guard.py`):** Samples `/proc`, DRM VRAM sysfs, and temperature sensors locally in memory; never phones home.
- **Notifications & clipboard history:** Held locally in memory / SQLite state (`~/.local/state/efon-island/` when enabled).
- **Screenshots, window MP4 recordings & Buzz meeting notes:** Written locally under your user `Videos` / state directories and never uploaded anywhere.
- **Local AI conversations & tool access:** Communicates exclusively with loopback endpoints you configure on localhost (`Ollama :11434`, `llama.cpp :8080`, `LM Studio :1234`, `Jan :1337`). Files inside allowed folders never leave the machine unless you manually point an endpoint at an external host.
- **Stream-safe Game Server IP privacy:** Game server IP detection reads local socket metadata (`/proc/net/udp`) purely to compute datacenter/region info locally; `showGameServerIp` is **off (`false`) by default**, hiding raw IP addresses from both the pill and Game View HUD.

## Explicit Network Activity You Can Control

Network requests only occur over `https://` for visible user features you enable:

| Feature | Destination | When It Runs & How to Disable |
| :--- | :--- | :--- |
| **Auto IP Location (Weather)** | `https://ipwho.is/` (fallback `https://get.geojs.io/v1/ip/geo.json`) | Runs only when **Auto detect location** is enabled in **Content** settings (no personal identifiers sent beyond normal HTTPS IP request). Disable **Auto detect location** and enter any custom city, or disable the Weather shortcut. |
| **Weather Forecasts & Geocoding** | `https://api.open-meteo.com/v1/forecast`, `https://geocoding-api.open-meteo.com/v1/search` | Fetches current weather and 5-day forecast every 15 minutes over HTTPS using coarse city coordinates. |
| **Album Artwork / Lyrics / Browser Sync** | Media artwork URLs / YouTube video ID metadata / localhost `127.0.0.1:8974` | Active only while playing media whose MPRIS player advertises HTTP artwork/URL or uses the local WebNowPlaying extension. Non-VOD metadata lookups skip Disney+/Netflix/Prime/Twitch contexts cleanly. |
| **Google Calendar Sync (Optional)** | Google Calendar API (your own OAuth token) | Inactive unless you manually configure local Calendar OAuth sync. |
| **Package Updates Tool** | Native `dnf5`, `pacman`, `flatpak` | Runs only when manually opened/triggered inside **System Tools**. |

> [!NOTE]
> Inline web previews run inside an isolated offscreen Chromium wrapper ([`web_preview.py`](com.arvin.dynamicisland/contents/code/web_preview.py)) with cookies disabled, downloads blocked, plugins disabled, and `http://`/`https://`-only URL validation.
