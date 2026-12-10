# NixOS & Official `NixOS/nixpkgs` Packaging

This repository ships two NixOS installation paths:

1. **Immediate Flake Install (ready right now — zero hash wait):**
   Uses [`nix/package.nix`](../../nix/package.nix) via [`flake.nix`](../../flake.nix), exposing:
   - `packages.<system>.default` / `packages.<system>.the-island-of-linux`
   - `nixosModules.default` (`services.the-island-of-linux.enable = true;`)
   - `homeManagerModules.default` (`programs.the-island-of-linux.enable = true;`)

2. **Official `NixOS/nixpkgs` PR Template ([`pkgs/by-name/th/the-island-of-linux/package.nix`](pkgs/by-name/th/the-island-of-linux/package.nix)):**
   Structured according to **Nixpkgs RFC 140** (`pkgs/by-name/<two-letter-prefix>/<pname>/package.nix`) for submission to `search.nixos.org` via a PR to `NixOS/nixpkgs`.

## Submitting to `NixOS/nixpkgs` (run on a NixOS / Nix machine)

1. Compute the exact SRI NAR hash for tag `v1.1.3`:
   ```bash
   nix store prefetch-file --unpack --json \
     https://github.com/Efon845939/the-island-of-linux/archive/refs/tags/v1.1.3.tar.gz
   ```
2. Fork & clone `NixOS/nixpkgs`, copy the derivation:
   ```bash
   mkdir -p pkgs/by-name/th/the-island-of-linux
   cp packaging/nixos/pkgs/by-name/th/the-island-of-linux/package.nix \
     /path/to/nixpkgs/pkgs/by-name/th/the-island-of-linux/package.nix
   ```
3. Replace `hash = lib.fakeHash;` with the computed `sha256-...` hash, and register your handle in `maintainers/maintainer-list.nix` if needed.
4. Build and run Nixpkgs checks:
   ```bash
   nix-build -A the-island-of-linux
   nix-shell -p nixpkgs-review --run "nixpkgs-review rev HEAD"
   ```
5. Commit with `the-island-of-linux: init at 1.1.3` and open the PR against `NixOS/nixpkgs`.
