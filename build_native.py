#!/usr/bin/env python3
"""Build the local Qt/KWindowEffects plugin without changing installed system packages."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--sdk', type=Path, help='Optional root containing extracted Fedora Qt/KDE development RPMs')
args = parser.parse_args()
base = Path(__file__).resolve().parent
native = base / 'com.arvin.dynamicisland/contents/ui/native'
root = args.sdk.resolve() if args.sdk else Path('/')
qt = root / 'usr/include/qt6'
include = [qt, *(qt / module for module in ['QtCore', 'QtGui', 'QtQml', 'QtNetwork', 'QtWidgets', 'QtDBus']), root / 'usr/include/KF6/KWindowSystem', root / 'usr/include/KF6/KScreen']
compiler_args: list[str] = []
if args.sdk:
    cpp = sorted((root / 'usr/include/c++').glob('*'))[-1]
    include.extend([cpp, cpp / 'x86_64-redhat-linux'])
    frontend = next((root / 'usr/libexec/gcc').glob('*/16/cc1plus'))
    compiler_args.extend(['-B', str(frontend.parent) + '/'])
flags = [f'-I{path}' for path in include if path.is_dir()]
if not args.sdk and not qt.is_dir():
    pkg_cfg = shutil.which('pkg-config')
    if pkg_cfg:
        for mod in ['Qt6Core', 'Qt6Gui', 'Qt6Qml', 'Qt6Network', 'Qt6Widgets', 'Qt6DBus', 'KF6WindowSystem', 'KF6Screen']:
            res = subprocess.run([pkg_cfg, '--cflags', mod], capture_output=True, text=True, check=False)
            if res.returncode == 0 and res.stdout.strip():
                flags.extend(shlex.split(res.stdout))
    for var in ('NIX_CFLAGS_COMPILE', 'CXXFLAGS'):
        extra = os.environ.get(var, '').strip()
        if extra:
            flags.extend(shlex.split(extra))
moc_candidates = [
    root / 'usr/lib64/qt6/libexec/moc',
    root / 'usr/lib/qt6/moc',
    root / 'usr/lib/qt6/libexec/moc',
    Path(shutil.which('moc-qt6') or ''),
    Path(shutil.which('moc') or ''),
]
moc = next((p for p in moc_candidates if str(p) and p.is_file()), None)
if moc is None:
    raise SystemExit('Qt6 moc binary not found (install qt6-qtbase-devel on Fedora or qt6-base on Arch Linux).')
subprocess.run([str(moc), *flags, str(native / 'plugin.cpp'), '-o', str(native / 'plugin.moc')], check=True)
for header in ['archive','power','indicators','launcher','tools','webpreview']:
    subprocess.run([str(moc), *flags, str(native / (header+'.h')), '-o', str(native / (header+'.moc'))], check=True)
compiler = shutil.which('g++') or shutil.which('gcc')
if compiler is None:
    raise SystemExit('A C++ compiler is required.')
def resolve_lib(soname: str, fallback: str) -> str:
    for d in (root / 'usr/lib64', root / 'usr/lib', Path('/usr/lib64'), Path('/usr/lib'), Path('/usr/lib/x86_64-linux-gnu')):
        if d.is_dir() and (d / soname).exists():
            return f'-l:{soname}'
    return fallback


lib_flags = [
    resolve_lib('libstdc++.so.6', '-lstdc++'),
    resolve_lib('libQt6Qml.so.6', '-lQt6Qml'),
    resolve_lib('libQt6Gui.so.6', '-lQt6Gui'),
    resolve_lib('libQt6Core.so.6', '-lQt6Core'),
    resolve_lib('libKF6WindowSystem.so.6', '-lKF6WindowSystem'),
    resolve_lib('libQt6DBus.so.6', '-lQt6DBus'),
    resolve_lib('libKF6ScreenDpms.so.8', '-lKF6ScreenDpms'),
]
subprocess.run([compiler, *compiler_args, '-x', 'c++', '-std=c++20', '-fPIC', '-shared', '-O2', '-Wall', '-Wextra', '-Werror=return-type', *flags,
                str(native / 'plugin.cpp'), '-o', str(native / 'libislandglass.so'),
                *lib_flags, '-Wl,-z,relro,-z,now'], check=True)
print(native / 'libislandglass.so')
