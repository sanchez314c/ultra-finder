# -*- mode: python ; coding: utf-8 -*-
"""UltraFinder — PyInstaller build spec for Linux."""

import os
import sys

block_cipher = None
project_dir = os.path.abspath('.')

a = Analysis(
    ['src/main.py'],
    pathex=[os.path.join(project_dir, 'src')],
    binaries=[],
    datas=[
        ('src/icon-titlebar.png', '.'),
        ('resources/icons', 'resources/icons'),
        ('resources/themes', 'resources/themes'),
        ('resources/screenshots', 'resources/screenshots'),
    ],
    hiddenimports=[
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PIL',
        'PIL.Image',
        'PIL.ImageOps',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'scipy',
        'pandas',
        'pytest',
        'unittest',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='ultrafinder',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='resources/icons/icon.png',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=True,
    upx=True,
    upx_exclude=[],
    name='ultrafinder',
)
