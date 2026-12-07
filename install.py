#!/usr/bin/env python3
"""Atomic plasmoid installer for The Island of Linux."""
from datetime import datetime
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

repo = Path(__file__).resolve().parent
source = repo / 'com.arvin.dynamicisland'
target = Path.home() / '.local/share/plasma/plasmoids/com.arvin.dynamicisland'
native_so = source / 'contents/ui/native/libislandglass.so'

if not native_so.is_file():
    print('Native plugin not built yet; running build_native.py...')
    subprocess.run([sys.executable, str(repo / 'build_native.py')], check=True)

backup_root = Path.home() / '.local/share/plasma/island-backups'
if target.exists():
    backup_root.mkdir(parents=True, exist_ok=True)
    backup = backup_root / ('backup-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    shutil.copytree(target, backup, symlinks=True)
    print(f'Backup: {backup}')

for entry in source.rglob('*'):
    if entry.name == '__pycache__' or '__pycache__' in entry.parts or entry.suffix in {'.pyc', '.pyo', '.moc'}:
        continue
    destination = target / entry.relative_to(source)
    if entry.is_dir():
        destination.mkdir(parents=True, exist_ok=True)
    elif entry.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix='.island-install-', dir=destination.parent)
        os.close(descriptor)
        try:
            shutil.copy2(entry, temporary)
            if entry.suffix == '.so':
                os.chmod(temporary, 0o755)
            os.replace(temporary, destination)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

print(f'Installed: {target}')
