# Executable Provenance

| Property | Value |
|---|---|
| Path | `dist/MarwanaOS/MarwanaOS.exe` (+ `_internal/`, onedir PyInstaller) |
| mtime | 2026-12-02 14:33:35 +0100 |
| Size | 9,724,626 bytes |
| Reported version (boot marker) | **1.0.0-beta.2.1** |
| Spec | `MarwanaOS.spec` — EXE + COLLECT, console=False, upx=False |

## Staleness assessment

- HEAD at audit: `6372ac0 chore(release): publish 1.0.0-beta.5
  updater manifest` (2026-12-03).
- Exe predates beta.5 publish AND all Vloeiendheid increments
  5.1–5.5 (dialog contract, escape fixes, a11y labels) plus
  user WIP (math_gen, chat formatting, calendar parser).
- **The benchmark measures beta.2.1-era code, not current
  source.** Absolute numbers are a floor/reference for that
  build; current-source startup may differ (likely similar or
  slightly different — dialog/a11y changes are additive and
  small, but unverified).
- Per spec: exe NOT rebuilt or replaced. Rebuild requires a
  separate approved step (`tools/build_arm64_release.py`).

## Marker-version cross-check

All 3 runs reported `version=1.0.0-beta.2.1` in
`boot-ok-<pid>.json` — consistent provenance, no ambiguity
about which build was measured.
