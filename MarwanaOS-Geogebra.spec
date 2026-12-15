# PyInstaller build definition voor het GeoGebra Studio hostproces.
# Aparte exe omdat pywebview z'n GUI-loop op de main thread eist; de
# tkinter-hoofdapp kan die niet hosten (zelfde reden als
# MarwanaOS-Whiteboard.spec). Produceert
# dist\MarwanaOS-Geogebra\MarwanaOS-Geogebra.exe — die wordt next to de
# hoofdbuild (($internal) in dezelfde map) gezet.
#
# Let op: deze exe bundelt GEEN GeoGebra-code. De engine wordt bij
# runtime van geogebra.org geladen (deployggb.js). Commercieel
# distributie van GeoGebra vereist een License & Collaboration
# Agreement — zie docs/geogebra/LICENSING.md.

extra_datas = [
    ('geogebra', 'geogebra'),
]
extra_hiddenimports = [
    'webview',
]

a = Analysis(
    ['apps/geogebra_window.py'],
    pathex=[],
    binaries=[],
    datas=extra_datas,
    hiddenimports=extra_hiddenimports,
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
    name='MarwanaOS-Geogebra',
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
    name='MarwanaOS-Geogebra',
)
