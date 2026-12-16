# PyInstaller build definition voor het MarwanaOS-Whiteboard-hostproces.
# Aparte exe omdat pywebview z'n GUI-loop op de main thread eist; de
# tkinter-hoofdapp kan die niethosting niet zelf draaien.
# Produceert dist\MarwanaOS-Whiteboard\MarwanaOS-Whiteboard.exe — die
# wordt next to de hoofdbuild (($internal) in dezelfde map) gezet.

from PyInstaller.utils.hooks import collect_submodules

extra_datas = [
    ('whiteboard', 'whiteboard'),
    # core.i18n leest PROJECT_ROOT/locales/<lang>.json — zonder deze
    # datas mist de frozen build de NL/EN-catalogi (alleen fallback).
    ('locales', 'locales'),
]
extra_hiddenimports = [
    'webview',
    'bottle',
    'proxy_tools',
    'clr_loader',
    'pythonnet',
    # WP-SHARE-02: /__wb_share publiceert via core.connected.share —
    # het frozen exe moet de account/JWT-laag zelf meehebben.
    'core',
    *collect_submodules('core.connected'),
    # STABLE-01: /__wb_animlib importeert deze modules lazy in de
    # request-handler; expliciet meebundelen voor de frozen build.
    'core.animation_library',
    'core.ai_lab',
    'core.math_animation',
]

a = Analysis(
    ['apps/whiteboard_window.py'],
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
    name='MarwanaOS-Whiteboard',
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
    name='MarwanaOS-Whiteboard',
)
