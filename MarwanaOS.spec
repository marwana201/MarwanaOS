# PyInstaller build definition for MarwanaOS Public Beta.
# Configured for complete standalone deployment including Pygame, CustomTkinter, and PyAV.

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

# Collect PyAV binaries from av.libs if present
extra_binaries = []
try:
    import av
    av_dir = os.path.dirname(av.__file__)
    site_packages = os.path.dirname(av_dir)
    av_libs = os.path.join(site_packages, 'av.libs')
    if os.path.isdir(av_libs):
        for f in os.listdir(av_libs):
            if f.endswith('.dll'):
                extra_binaries.append((os.path.join(av_libs, f), '.'))
except Exception as e:
    pass

extra_datas = [
    ('assets', 'assets'),
    ('version.json', '.'),
    ('locales', 'locales'),
]
extra_hiddenimports = [
    'pygame',
    'av',
    'customtkinter',
    'PIL',
    'psutil',
    'cryptography',
    'cryptography.hazmat.primitives.asymmetric.ed25519',
] + collect_submodules('av') \
  + collect_submodules('apps') \
  + collect_submodules('ui')

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=extra_binaries,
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
    name='MarwanaOS',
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
    name='MarwanaOS',
)
