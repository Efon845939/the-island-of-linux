## Summary

Describe the change cleanly and link any related issue.

## Scope & Hygiene Checklist

- [ ] Focused on one independently useful change
- [ ] All visible strings wired through `I18n.t(...)` with English defaults
- [ ] Zero external `http://` calls, `shell=True`, raw server IPs, or personal paths committed
- [ ] Verification passed locally (`for t in tests/verify_*.py; do python3 "$t"; done`)
