#!/usr/bin/env bash
set -euo pipefail

PLASMOID_ID="com.arvin.dynamicisland"
TARGET_DIR="${HOME}/.local/share/plasma/plasmoids/${PLASMOID_ID}"
SERVICE_NAME="island-resource-guard.service"
SERVICE_PATH="${HOME}/.config/systemd/user/${SERVICE_NAME}"

if systemctl --user list-unit-files "${SERVICE_NAME}" >/dev/null 2>&1; then
    systemctl --user disable --now "${SERVICE_NAME}" || true
fi
rm -f "${SERVICE_PATH}"
systemctl --user daemon-reload || true

if [[ -d "${TARGET_DIR}" ]]; then
    rm -rf "${TARGET_DIR}"
    echo "Removed plasmoid: ${TARGET_DIR}"
fi

rm -f "${HOME}/.local/share/applications/org.efon.ControlCenter.desktop" \
      "${HOME}/.local/share/applications/org.efon.MediaCenter.desktop"

echo "Done. Restart Plasma shell if needed: systemctl --user restart plasma-plasmashell.service"
