#!/usr/bin/python3
"""Reviewed optional user-local Jellyfin setup. No OS packages or firewall changes."""
from pathlib import Path
import subprocess
import sys

IMAGE='docker.io/jellyfin/jellyfin:latest'
ROOT=Path.home()/'.local/share/efon-control-center/jellyfin'
UNIT=Path.home()/'.config/containers/systemd/efon-jellyfin.container'
TEXT=f'''[Unit]
Description=Island Jellyfin media server (local access)

[Container]
Image={{image}}
ContainerName=efon-jellyfin
PublishPort=127.0.0.1:8096:8096
Volume={ROOT}/config:/config:Z
Volume={ROOT}/cache:/cache:Z
Volume={ROOT}/media:/media:ro,Z
NoNewPrivileges=true

[Service]
Restart=on-failure
TimeoutStartSec=300

[Install]
WantedBy=default.target
'''
if '--apply' not in sys.argv:
 print('Image:',IMAGE,'\nPort: localhost:8096\nFolders:',ROOT,'\nUnit:',UNIT)
 print('No package installation, existing media mounts, GPU access or firewall changes. Use --apply only after approval.')
 raise SystemExit(0)
if UNIT.exists():raise SystemExit('Unit already exists; refusing to overwrite.')
subprocess.run(['podman','pull',IMAGE],check=True)
digest=subprocess.check_output(['podman','image','inspect',IMAGE,'--format','{{index .RepoDigests 0}}'],text=True).strip()
if not digest.startswith('docker.io/jellyfin/jellyfin@sha256:'):raise SystemExit('Unexpected image identity.')
for child in ['config','cache','media']:(ROOT/child).mkdir(parents=True,exist_ok=True,mode=0o700)
UNIT.parent.mkdir(parents=True,exist_ok=True)
UNIT.write_text(TEXT.format(image=digest))
subprocess.run(['systemctl','--user','daemon-reload'],check=True)
subprocess.run(['systemctl','--user','start','efon-jellyfin.service'],check=True)
print('Started localhost:8096. User creates the administrator account in the local setup page.')
