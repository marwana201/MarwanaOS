# Source Provenance

| Property | Value |
|---|---|
| Git HEAD | `6372ac0485fa0b1f2b8379c560f56a248dfa0957` (beta.5 manifest publish) |
| Working tree | **DIRTY — 461 modified/untracked entries** incl. active user WIP (math_studio B6-MS9, marwana_chat_parts M6-6, calendar parser, math_render, math_gen*) |
| version.json | `1.0.0-beta.5` |
| Marker-reported version | `1.0.0-beta.5` (all 3 runs) |
| PE architecture | **x64 (0x8664)** — NOT ARM64 |
| Python | 3.13.14, win-amd64 (Store), `.venv` |
| PyInstaller | 6.22.3 |
| Build time | 2026-12-04 ~19:01 (+0100) |
| Exe size | 10,972,514 bytes |
| Output | `dist-diag57/MarwanaOS/MarwanaOS.exe` |

## Architecture correction (important)

Increment 5.6 and project docs referred to "native ARM64".
PE-header inspection proves `dist/MarwanaOS/MarwanaOS.exe`
AND the diag build are both **x64** — they run under Windows
Prism emulation on the Snapdragon X Plus. No ARM64 Python
exists on this machine (only Store x64 3.13.14; the
`build_arm64_release.py` guard correctly refuses this env).
Performance numbers therefore include emulation overhead —
consistent across both builds, so the COMPARISON is valid.

## Dirty-tree decision

PyInstaller packages the working tree, not git HEAD. With 461
uncommitted entries (mostly user WIP), the exe represents
"current development state", not a clean commit. This is the
honest interpretation of "current source" for a diagnostic;
a clean-HEAD build was impossible without stashing user WIP
(forbidden). Documented, not hidden.
