# Build Methodology

## Command

```
.venv/Scripts/python.exe -m PyInstaller MarwanaOS.spec \
    --distpath dist-diag57 --workpath build-diag57 --noconfirm \
    --log-level WARN
```

- Existing supported spec (`MarwanaOS.spec`, EXE+COLLECT onedir).
- Custom distpath/workpath → fully isolated from `dist/` and
  `build/`; existing `dist-diag/` (Nov 25 artifact) untouched.
- No spec/source/release-config modifications.
- Build ran ~5-6 min; exit 0.

## Build warnings (all benign, same class as normal builds)

- Hidden imports `pycparser.lextab/yacctab` not found —
  standard cffi noise.
- AppKit.framework ignore (darkdetect mac-only path).
- "Library not found" DLL-resolution warnings for av/pygame/
  python313/tcl/tk system DLLs — PyInstaller's static analysis
  can't resolve OS delay-load imports; they resolve at runtime
  (exe ran successfully 3×, proving sufficiency).
- pygame banner printed during hook execution — normal.

## Verification

- `dist-diag57/MarwanaOS/MarwanaOS.exe` exists, 10,972,514 B.
- PE machine = 0x8664 x64 (test-enforced).
- Boot marker self-reports `1.0.0-beta.5` on all runs.
- `version.json` bundled = beta.5.
- `dist/MarwanaOS/MarwanaOS.exe` mtime unchanged (Dec 2).
