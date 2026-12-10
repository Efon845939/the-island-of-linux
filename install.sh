#!/usr/bin/env bash
# Installer for The Island of Linux (KDE Plasma 6)
# Supported distros: Fedora (41+), Arch Linux (CachyOS / EndeavourOS), and NixOS (flake)
set -euo pipefail

REPO_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || pwd)"
if [[ ! -f "${REPO_DIR}/build_native.py" || ! -f "${REPO_DIR}/install.py" ]]; then
    TMP_CLONE="$(mktemp -d)"
    trap 'rm -rf "$TMP_CLONE"' EXIT
    echo "==> Downloading The Island of Linux..."
    git clone --depth 1 https://github.com/Efon845939/the-island-of-linux.git "$TMP_CLONE/repo"
    exec bash "$TMP_CLONE/repo/install.sh" "$@"
fi
PLASMOID_ID="com.arvin.dynamicisland"
TARGET_DIR="${HOME}/.local/share/plasma/plasmoids/${PLASMOID_ID}"
SERVICE_NAME="island-resource-guard.service"
SERVICE_DIR="${HOME}/.config/systemd/user"

INSTALL_DEPS=1
INSTALL_SERVICE=1
INSTALL_CONTROL_CENTER=0
ASSUME_YES=0

usage() {
    cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Supported Linux distributions:
  - Fedora KDE Plasma 6 (dnf / dnf5)
  - Arch Linux KDE Plasma 6 (pacman)
  - NixOS KDE Plasma 6 (flake.nix / nix develop + --no-deps)

Options:
  --no-deps               Skip installing system packages
  --no-service            Skip installing systemd user resource-guard service
  --with-control-center   Also register desktop entries for Island Control & Media Center
  -y, --yes               Run package installation without confirmation prompt
  -h, --help              Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-deps) INSTALL_DEPS=0 ;;
        --no-service) INSTALL_SERVICE=0 ;;
        --with-control-center) INSTALL_CONTROL_CENTER=1 ;;
        -y|--yes) ASSUME_YES=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
    esac
    shift
done

detect_distro() {
    if [[ -r /etc/os-release ]]; then
        # shellcheck disable=SC1091
        source /etc/os-release
        case "${ID:-}" in
            fedora) echo "fedora"; return ;;
            arch|cachyos|endeavouros|manjaro) echo "arch"; return ;;
            nixos) echo "nixos"; return ;;
        esac
        case " ${ID_LIKE:-} " in
            *" fedora "*) echo "fedora"; return ;;
            *" arch "*) echo "arch"; return ;;
        esac
    fi
    if command -v dnf5 >/dev/null 2>&1 || command -v dnf >/dev/null 2>&1; then
        echo "fedora"; return
    fi
    if command -v pacman >/dev/null 2>&1; then
        echo "arch"; return
    fi
    echo "unsupported"
}

DISTRO="$(detect_distro)"
if [[ "$DISTRO" == "nixos" && "$INSTALL_DEPS" -eq 1 ]]; then
    cat <<'EOF'
==> NixOS detected!
NixOS uses immutable /nix/store packages and cannot install dependencies imperatively.
Install declaratively with the included flake.nix, or build inside `nix develop`:

  # Option A: Install directly to your profile / run flake
  nix build github:Efon845939/the-island-of-linux

  # Option B: Add to NixOS or Home Manager flake.nix:
  inputs.the-island-of-linux.url = "github:Efon845939/the-island-of-linux";
  # Then enable services.the-island-of-linux.enable = true;
  # or programs.the-island-of-linux.enable = true;

  # Option C: Build into ~/.local/share/plasma/plasmoids inside devShell:
  nix develop github:Efon845939/the-island-of-linux -c ./install.sh --no-deps
EOF
    exit 0
fi
if [[ "$DISTRO" == "unsupported" ]]; then
    echo "Error: Only Fedora (dnf), Arch Linux (pacman), and NixOS (flake) with KDE Plasma 6 are supported." >&2
    exit 1
fi
echo "==> Detected distribution: ${DISTRO}"

if [[ "$INSTALL_DEPS" -eq 1 ]]; then
    echo "==> Installing system dependencies for ${DISTRO}..."
    if [[ "$DISTRO" == "fedora" ]]; then
        DNF_BIN="$(command -v dnf5 || command -v dnf)"
        PKGS=(
            gcc-c++ python3 python3-psutil python3-pyside6
            qt6-qtbase-devel qt6-qtdeclarative-devel
            kf6-kwindowsystem-devel libkscreen-devel
            kf6-kcmutils qt6-qtmultimedia pipewire-utils
        )
        FLAGS=()
        [[ "$ASSUME_YES" -eq 1 ]] && FLAGS+=(-y)
        sudo "$DNF_BIN" install "${FLAGS[@]}" "${PKGS[@]}"
    elif [[ "$DISTRO" == "arch" ]]; then
        PKGS=(
            base-devel python python-psutil pyside6
            qt6-base qt6-declarative qt6-multimedia
            kwindowsystem libkscreen pacman-contrib pipewire
        )
        FLAGS=(--needed)
        [[ "$ASSUME_YES" -eq 1 ]] && FLAGS+=(--noconfirm)
        sudo pacman -S "${FLAGS[@]}" "${PKGS[@]}"
    fi
fi

echo "==> Building native Qt6/KF6 glass & system bridge plugin (libislandglass.so)..."
python3 "${REPO_DIR}/build_native.py"

echo "==> Installing Plasmoid to ${TARGET_DIR}..."
python3 "${REPO_DIR}/install.py"

if [[ "$INSTALL_SERVICE" -eq 1 ]]; then
    echo "==> Setting up systemd user service (${SERVICE_NAME})..."
    mkdir -p "$SERVICE_DIR"
    RG_BIN="${TARGET_DIR}/contents/code/resource_guard.py"
    sed "s|@ISLAND_RESOURCE_GUARD_CMD@|/usr/bin/python3 ${RG_BIN}|g" \
        "${REPO_DIR}/systemd/island-resource-guard.service.in" > "${SERVICE_DIR}/${SERVICE_NAME}"
    systemctl --user daemon-reload
    systemctl --user enable --now "${SERVICE_NAME}" || true
fi

if [[ "$INSTALL_CONTROL_CENTER" -eq 1 ]]; then
    echo "==> Installing Island Control & Media Center desktop launchers..."
    python3 "${REPO_DIR}/control-center/install.py"
fi

cat <<EOF

✓ Installation complete!

Next steps:
  1. Right-click your top KDE Plasma panel -> "Add Widgets..." -> add "Dynamic Island" (or restart Plasma shell):
       systemctl --user restart plasma-plasmashell.service
  2. Configure toggles, sizes, Safelock thresholds, AI folders, and shortcuts via Widget Settings.
  3. Optional integrations:
       - Local AI: Ollama (127.0.0.1:11434) / llama.cpp / LM Studio / Jan
       - Meeting live notes: Buzz speech-to-text helper
       - Browser media timeline: WebNowPlaying browser extension (port 8974)
EOF
