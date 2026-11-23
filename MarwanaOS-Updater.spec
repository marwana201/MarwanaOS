# PyInstaller spec for the standalone MarwanaOS-Updater executable.
# Produces dist\MarwanaOS-Updater\MarwanaOS-Updater.exe; the exe is then
# copied into dist\MarwanaOS\ so it shares the main bundle's _internal.

from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    ['updater_app.py'],
    pathex=[],
    binaries=[],
    datas=[('version.json', '.')],
    hiddenimports=[
        'cryptography',
        'cryptography.hazmat.primitives.asymmetric.ed25519',
    ] + collect_submodules('updater'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MarwanaOS-Updater',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='MarwanaOS-Updater',
)
