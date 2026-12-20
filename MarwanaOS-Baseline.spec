# MS-06ae DIAGNOSTIC-ONLY PyInstaller spec — minimal startup baseline.
#
# Builds tools/minimal_baseline.py into dist-baseline/MarwanaOS-Baseline.exe
# so the packaged-startup floor (bootloader + Python + Tk, no MarwanaOS
# imports) can be measured against the full MarwanaOS.exe on the same
# runner. NEVER used for production packaging or MSIX; MarwanaOS.spec is
# the only production spec.

block_cipher = None

a = Analysis(
    ['tools/minimal_baseline.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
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
    name='MarwanaOS-Baseline',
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
    name='MarwanaOS-Baseline',
)
