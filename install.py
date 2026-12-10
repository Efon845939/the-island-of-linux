#!/usr/bin/env python3
"""Atomic plasmoid and package-prefix installer for The Island of Linux."""
import argparse
from datetime import datetime
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument('--prefix', type=Path, help='Install plasmoid, binary symlink, and systemd user unit into a package prefix (e.g. $out or /usr/local)')
parser.add_argument('--python-bin', help='Explicit Python 3 executable path for installed scripts when packaging into --prefix')
args = parser.parse_args()

repo = Path(__file__).resolve().parent
source = repo / 'com.arvin.dynamicisland'
native_so = source / 'contents/ui/native/libislandglass.so'

if not native_so.is_file():
    print('Native plugin not built yet; running build_native.py...')
    build_cmd = [sys.executable, str(repo / 'build_native.py')]
    if args.python_bin:
        build_cmd.extend(['--python-bin', args.python_bin])
    subprocess.run(build_cmd, check=True)

if args.prefix:
    prefix = args.prefix.resolve()
    target = prefix / 'share/plasma/plasmoids/com.arvin.dynamicisland'
else:
    prefix = None
    target = Path.home() / '.local/share/plasma/plasmoids/com.arvin.dynamicisland'
    backup_root = Path.home() / '.local/share/plasma/island-backups'
    if target.exists():
        backup_root.mkdir(parents=True, exist_ok=True)
        backup = backup_root / ('backup-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        shutil.copytree(target, backup, symlinks=True)
        print(f'Backup: {backup}')

exec_scripts = {'resource_guard.py', 'touchpad_gestures.py'}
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
            if args.python_bin and entry.name in exec_scripts:
                text = Path(temporary).read_text(encoding='utf-8')
                lines = text.splitlines(keepends=True)
                if lines and lines[0].startswith('#!'):
                    lines[0] = f'#!{args.python_bin}\n'
                    Path(temporary).write_text(''.join(lines), encoding='utf-8')
            if entry.suffix == '.so' or entry.name in exec_scripts:
                os.chmod(temporary, 0o755)
            os.replace(temporary, destination)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

if prefix is not None:
    bin_dir = prefix / 'bin'
    bin_dir.mkdir(parents=True, exist_ok=True)
    bin_link = bin_dir / 'island-resource-guard'
    if bin_link.exists() or bin_link.is_symlink():
        bin_link.unlink()
    bin_link.symlink_to('../share/plasma/plasmoids/com.arvin.dynamicisland/contents/code/resource_guard.py')

    unit_tpl = repo / 'systemd/island-resource-guard.service.in'
    if unit_tpl.is_file():
        unit_dir = prefix / 'lib/systemd/user'
        unit_dir.mkdir(parents=True, exist_ok=True)
        unit_text = unit_tpl.read_text(encoding='utf-8').replace('@ISLAND_RESOURCE_GUARD_CMD@', str(bin_link))
        (unit_dir / 'island-resource-guard.service').write_text(unit_text, encoding='utf-8')

print(f'Installed: {target}')
