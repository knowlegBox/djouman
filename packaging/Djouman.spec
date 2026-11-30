# -*- mode: python ; coding: utf-8 -*-
"""Configuration Windows de référence, utilisable depuis tout dossier courant."""
from pathlib import Path
import sys

project_root = Path(SPECPATH).parent
a = Analysis(
    [str(project_root / 'main.py')],
    pathex=[],
    binaries=[],
    datas=[(str(project_root / 'assets'), 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

if sys.platform == 'win32':
    # Qt utilise l'API ICU fournie par Windows. Une DLL ICU trouvée dans le
    # PATH d'un autre logiciel peut avoir une ABI incompatible et empêcher
    # Qt6Core de se charger. Ne pas masquer les DLL système avec cette copie.
    # https://learn.microsoft.com/windows/win32/intl/international-components-for-unicode--icu-
    a.binaries = [entry for entry in a.binaries
                  if Path(entry[0]).name.lower() not in {'icuuc.dll', 'icuin.dll'}]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Djouman',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(project_root / 'assets' / 'icons' / 'app_icon.ico')],
)
