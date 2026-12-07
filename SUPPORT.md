# Support

Need help configuring **The Island of Linux**, troubleshooting KDE Plasma 6 Wayland compositing, or reporting a bug?

## Before Opening an Issue

1. Check [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) for common Wayland panel, Safelock threshold, native plugin rebuild, and media sync fixes.
2. Review open and closed [GitHub Issues](https://github.com/Efon845939/the-island-of-linux/issues) to see if someone already hit the same Plasma version or distro quirk.

## Useful Diagnostic Information

Include the following details when reporting a bug so we can reproduce it quickly:

- **Distribution & Plasma version:** output of `cat /etc/os-release` and `plasmashell --version`
- **Plasmoid & Plasma logs:**

```bash
journalctl --user -u plasma-plasmashell.service --since "10 minutes ago" --no-pager
```

- **Safelock daemon logs (if reporting RAM/VRAM/freeze behavior):**

```bash
systemctl --user status island-resource-guard.service --no-pager
journalctl --user -u island-resource-guard.service --since "10 minutes ago" --no-pager
```

> [!IMPORTANT]
> Redact personal usernames, OAuth tokens, server IP addresses, and home directory paths before posting logs publicly.

## Security Issues

If you discover a security vulnerability (for example around local AI file access, PolicyKit package actions, localhost WebSockets, or URI handling), please follow [`SECURITY.md`](SECURITY.md) rather than opening a public bug report.
