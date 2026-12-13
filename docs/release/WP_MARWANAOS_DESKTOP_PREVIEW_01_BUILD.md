# WP-MARWANAOS-DESKTOP-PREVIEW-01 · Build

## Executed
- `version.json` → `1.0.0-preview.1` (SemVer-valid pre-release; sorts below `1.0.0` per SemVer rule 9 — will not be mistaken for stable).
- Started: `powershell -ExecutionPolicy Bypass -File tools/build_release.ps1 -DistPath dist_preview` (background, log `/tmp/build_preview.log`).
- Observed: `.venv` dependency install phase (pip installing `pycaw` etc.) — build in progress at report time.

## Status: **IN PROGRESS / NOT VERIFIED**
- `dist_preview/` not yet populated at last check.
- No installer/portable artifact confirmed.
- beta.5 `release/` zips and `dist/` untouched (script validated `-DistPath` ≠ `dist`).

## To verify when build finishes
- `dist_preview/MarwanaOS.exe` launches.
- About/version shows `1.0.0-preview.1`.
- User data dir (`~/AppData/Local/MarwanaOS`) preserved — preview uses same config path (no separate namespace; acceptable for local test, note for distribution).
- Installer script (`tools/build_installer.ps1`) not yet run — evaluate after core build.
