# Security Architecture & Hardening

**The Island of Linux** interacts with privileged desktop subsystems (notifications, PipeWire, D-Bus, local AI models, package updates, and web links). Every boundary treats external data as untrusted:

## Defense-in-Depth Protections

1. **No Shell Interpolation (`shell=False`)**
   - All subprocess invocations across Python backends use explicit argument arrays (`subprocess.run([...])` / `subprocess.Popen([...])`) rather than shell string interpolation.
   - Destructive package operations (`dnf5`, `pacman`, `flatpak`) validate strict package identifier regexes, refuse protected core system packages (`PROTECTED_PACKAGES`), and delegate elevation exclusively to PolicyKit (`pkexec`).

2. **XSS / Markup & URI Injection Defense**
   - Notification, media, calendar, clipboard, and WhatsApp strings are rendered via `Text.PlainText` or sanitized exclusively through `LinkText.toStyledHtml()` (escaping HTML entities and wrapping only validated URLs).
   - Every `Qt.openUrlExternally(...)` call and inline preview loader enforces strict `http://` / `https://` scheme allowlists (`LinkText.isValidWebUrl` / `validate_web_url`), rejecting `file://`, `javascript:`, or arbitrary custom URI handlers.
   - Embedded web previews run isolated in offscreen Chromium (`web_preview.py`) with cookies disabled, downloads canceled, plugins off, and popups redirected into the validated single-tab view.

3. **Localhost Socket & CSWSH Protection**
   - The optional WebNowPlaying WebSocket listener (`127.0.0.1:8974`) enforces `Origin` validation during the HTTP upgrade handshake, rejecting arbitrary `http://` / `https://` web origins (`403 Forbidden`) to prevent Cross-Site WebSocket Hijacking (CSWSH).
   - Malformed WebSocket frames are caught safely without crashing the bridge; client counts, HTTP headers, and frame payloads are strictly bounded.

4. **Local AI Tool Sandboxing**
   - File tools require explicit user-selected folders in settings, enforce canonical path containment (`O_NOFOLLOW` directory-by-directory traversal), block hidden dotfiles and secret patterns (`*key*`, `*token*`, `*.env`, `id_rsa*`, etc.), detect spoofed invisible/bidi Unicode characters, create backups before applying user-approved diffs, and reject remote cloud models for file tools.
   - Autonomous bash execution (`assistant_exec`) is strictly opt-in, disabled by default, and enforces guardrails blocking filesystem-wipe patterns and credential exfiltration.

5. **Network DoS Caps**
   - All HTTP calls (Ollama API, Aladhan prayer calendar, ESPN public scoreboard, media cover art) specify short explicit timeouts and bounded byte-read limits.

## Reporting a Vulnerability

Please open a private security advisory on GitHub or report details without publishing exploit payloads targeting personal tokens or configs. Never commit `~/.config/plasma-org.kde.plasma.desktop-appletsrc`, OAuth `token.json` files, or `.local/state/efon-island/` files.
