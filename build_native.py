#!/usr/bin/env python3
"""Build the local Qt/KWindowEffects plugin without changing installed system packages."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--sdk', type=Path, help='Optional root containing extracted Fedora Qt/KDE development RPMs')
parser.add_argument('--python-bin', help='Exact Python 3 executable path to embed via -DISLAND_PYTHON_BIN')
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
        for mod in ['Qt6Core', 'Qt6Gui', 'Qt6Qml', 'Qt6Network', 'Qt6Widgets', 'Qt6DBus', 'KF6WindowSystem', 'KF6Screen', 'KF6ScreenDpms']:
            res = subprocess.run([pkg_cfg, '--cflags', mod], capture_output=True, text=True, check=False)
            if res.returncode == 0 and res.stdout.strip():
                flags.extend(shlex.split(res.stdout))
nix_flags = shlex.split(os.environ.get('NIX_CFLAGS_COMPILE', '').strip())
cxx_extra = shlex.split(os.environ.get('CXXFLAGS', '').strip())
scan_flags = [*flags, *nix_flags, *cxx_extra]
# Ensure KF6 sub-include dirs (KWindowSystem / KScreen) are visible when supplied via -I / -isystem prefixes.
kf_extra: list[str] = []
for i, tok in enumerate(scan_flags):
    inc_dir = None
    if tok.startswith('-I') and len(tok) > 2:
        inc_dir = Path(tok[2:])
    elif tok in ('-I', '-isystem') and i + 1 < len(scan_flags):
        inc_dir = Path(scan_flags[i + 1])
    if inc_dir:
        for kf_sub in ('KF6/KWindowSystem', 'KF6/KScreen'):
            cand = inc_dir / kf_sub
            if cand.is_dir():
                opt = f'-I{cand}'
                if opt not in flags and opt not in kf_extra:
                    kf_extra.append(opt)
flags.extend(kf_extra)
flags.extend(cxx_extra)
moc_src = [*flags, *nix_flags]
moc_flags: list[str] = []
skip_next = False
for i, tok in enumerate(moc_src):
    if skip_next:
        skip_next = False
        continue
    if tok == '-isystem' and i + 1 < len(moc_src):
        opt = f'-I{moc_src[i + 1]}'
        if opt not in moc_flags:
            moc_flags.append(opt)
        skip_next = True
    elif tok.startswith('-isystem') and len(tok) > 8:
        opt = f'-I{tok[8:]}'
        if opt not in moc_flags:
            moc_flags.append(opt)
    elif tok in ('-I', '-D') and i + 1 < len(moc_src):
        moc_flags.extend([tok, moc_src[i + 1]])
        skip_next = True
    elif tok.startswith(('-I', '-D')) and tok not in moc_flags:
        moc_flags.append(tok)
moc_candidates = [
    Path(os.environ.get('MOC', '').strip()) if os.environ.get('MOC', '').strip() else Path(),
    root / 'usr/lib64/qt6/libexec/moc',
    root / 'usr/lib/qt6/moc',
    root / 'usr/lib/qt6/libexec/moc',
    Path(shutil.which('moc-qt6') or ''),
    Path(shutil.which('moc') or ''),
]
pkg_cfg_bin = shutil.which('pkg-config')
if not args.sdk and pkg_cfg_bin:
    for pc_var in ('libexecdir', 'host_bins', 'bindir'):
        pc_res = subprocess.run([pkg_cfg_bin, f'--variable={pc_var}', 'Qt6Core'], capture_output=True, text=True, check=False)
        pc_dir = pc_res.stdout.strip()
        if pc_res.returncode == 0 and pc_dir:
            moc_candidates.append(Path(pc_dir) / 'moc')
moc = next((p for p in moc_candidates if str(p) and p.is_file()), None)
if moc is None:
    raise SystemExit('Qt6 moc binary not found (install qt6-qtbase-devel on Fedora or qt6-base on Arch Linux).')
cxx_env = os.environ.get('CXX', '').strip()
compiler = (shutil.which(cxx_env) if cxx_env else None) or shutil.which('g++') or shutil.which('gcc')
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
python_bin = (args.python_bin or os.environ.get('ISLAND_PYTHON_BIN', '')).strip()
compile_defs = [f'-DISLAND_PYTHON_BIN={json.dumps(python_bin)}'] if python_bin else []
moc_outputs = [native / 'plugin.moc', *(native / f'{h}.moc' for h in ['archive', 'power', 'indicators', 'launcher', 'terminal', 'tools', 'webpreview'])]
try:
    subprocess.run([str(moc), *moc_flags, str(native / 'plugin.cpp'), '-o', str(native / 'plugin.moc')], check=True)
    for header in ['archive', 'power', 'indicators', 'launcher', 'terminal', 'tools', 'webpreview']:
        subprocess.run([str(moc), *moc_flags, str(native / f'{header}.h'), '-o', str(native / f'{header}.moc')], check=True)
    subprocess.run([compiler, *compiler_args, '-x', 'c++', '-std=c++20', '-fPIC', '-shared', '-O2', '-Wall', '-Wextra', '-Werror=return-type',
                    *compile_defs, *flags, str(native / 'plugin.cpp'), '-o', str(native / 'libislandglass.so'),
                    *lib_flags, '-Wl,-z,relro,-z,now'], check=True)
finally:
    for moc_out in moc_outputs:
        moc_out.unlink(missing_ok=True)
print(native / 'libislandglass.so')
