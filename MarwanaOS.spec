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
    # STABLE-01: --marwanai-web draait in deze exe en serveert de
    # webassets + mathlive-vendor uit _MEIPASS — zonder deze datas
    # krijgt de frozen MarwanAI 404 op index.html/app.js.
    ('apps/marwanai_web/static', 'apps/marwanai_web/static'),
    ('whiteboard/app/vendor/mathlive',
     'whiteboard/app/vendor/mathlive'),
]

# --- Executable icon + Windows version resource (WP-INSTALLER-PREMIUM-01)
# De icon zit in assets/icons; het .ver-bestand genereren we uit
# version.json zodat FileVersion/ProductVersion nooit uit de pas lopen
# met de canonieke release-versie.
import json as _json
from pathlib import Path as _P

_proj = _P(SPECPATH)
_ver = _json.loads((_proj / 'version.json').read_text(encoding='utf-8'))['version']
_vparts = _ver.split('-', 1)[0].split('.')
while len(_vparts) < 4:
    _vparts.append('0')
_filevers = tuple(int(p) for p in _vparts[:4])
_pre = _ver.split('-', 1)[1] if '-' in _ver else ''
_pre_nums = [p for p in _pre.split('.') if p.isdigit()]
if _pre_nums:
    _filevers = _filevers[:3] + (int(_pre_nums[-1]),)
_ver_txt = f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={_filevers},
    prodvers={_filevers},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [StringStruct('CompanyName', 'Marwana'),
           StringStruct('FileDescription', 'MarwanaOS'),
           StringStruct('FileVersion', '{_ver}'),
           StringStruct('InternalName', 'MarwanaOS'),
           StringStruct('LegalCopyright', 'Marwana'),
           StringStruct('OriginalFilename', 'MarwanaOS.exe'),
           StringStruct('ProductName', 'MarwanaOS'),
           StringStruct('ProductVersion', '{_ver}')]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
_ver_path = _proj / 'build' / 'marwanaos_version_info.txt'
_ver_path.parent.mkdir(parents=True, exist_ok=True)
_ver_path.write_text(_ver_txt, encoding='utf-8')
_exe_icon = str(_proj / 'assets' / 'icons' / 'marwanaos.ico')
_exe_version = str(_ver_path)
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
    icon=_exe_icon,
    version=_exe_version,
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
