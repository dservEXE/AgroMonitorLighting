# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: AgroMonitorLighting (GUI демо-стенд адаптивной подсветки)
import os
import sys

block_cipher = None

a = Analysis(
    ['code/agrolight/gui.py'],
    pathex=['code'],
    binaries=[],
    datas=[(os.path.join('code', 'agrolight', 'config.yaml'), '.')],
    hiddenimports=['matplotlib.backends.backend_agg'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter.test', 'matplotlib.tests', 'pandas.tests', 'scipy.tests'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='AgroMonitorLighting',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
if sys.platform == 'darwin':
    app = BUNDLE(
        exe,
        name='AgroMonitorLighting.app',
        icon=None,
        bundle_identifier='ru.agromonitor.lighting',
        info_plist={
            'NSHighResolutionCapable': True,
            'CFBundleShortVersionString': '0.1.0',
        },
    )
