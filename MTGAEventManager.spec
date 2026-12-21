# -*- mode: python ; coding: utf-8 -*-
# Build: pyinstaller MTGAEventManager.spec  ->  dist/MTGA Event Manager(.exe)


a = Analysis(
    ['MTGAEventApp.py'],
    pathex=[],
    binaries=[],
    datas=[('icone', 'icone')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='MTGA Event Manager',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # gli eseguibili compressi con UPX fanno scattare più spesso gli antivirus
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icone/icon.ico'],
)
