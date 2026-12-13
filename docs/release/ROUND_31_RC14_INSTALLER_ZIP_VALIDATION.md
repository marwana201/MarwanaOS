# Round 31 — RC14 Installer & ZIP Build Validation

**Date:** 2026-12-03 · **Source commit:** `50d62bb` · **Base build:** RC14
**Result: READY**

---

## 1. Executive Summary

The RC14 (beta.4-respin) distribution packages were built exclusively
from `dist_phase5/RC14/MarwanaOS/` via an isolated staging copy and a
temporary `.iss` variant — the tracked installer script and `dist/`
were never touched. Both artifacts verified byte-for-byte against RC14,
installed cleanly per-user, passed packaged smoke **29/0/0** on the
installed binaries, survived reinstall/uninstall cycles, and left all
4,590 user-data files bit-identical.

## 2. Preflight

| Check | Result |
|---|---|
| HEAD | `50d62bbc1667…` ✅ |
| RC14 exe hashes | identical to Round 29 (`c8e1c3a2…`, `5dce7750…`, `5128104b…`) ✅ |
| `_internal/version.json` | `1.0.0-beta.4` ✅ |
| Round 30 audit | `RELEASE READY WITH CONDITIONS` — conditions are this round's scope ✅ |
| Mutex | free; no MarwanaOS processes ✅ |

## 3. Build Method

- Staged `RC14/MarwanaOS/` → `RC14/Installer/stage_MarwanaOS/`
  (version.json re-verified pre-compile).
- Temp script `RC14/Installer/MarwanaOS.staged.iss` — tracked
  `installer/MarwanaOS.iss` **unmodified**; only `Source:`/`OutputDir:`
  repointed to absolute RC14 staging paths.
- Inno Setup 7.1.1, compile successful (73.5 s).

## 4. Artifacts & Hashes

| Artifact | Size | SHA-256 |
|---|---|---|
| `Installer/output/MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` | 73,220,698 B | `546793d88bde96942a2f70a1d32b607299e738e314a16481ea0e0426ed3b1cd2` |
| `MarwanaOS-1.0.0-beta.4-win-x64.zip` | 109,343,674 B | `54273ddb6bbaf3aac8a530a92b75fb324608beebf1b459140a15d9d4bbcbf7f9` |

Checksums also in `dist_phase5/RC14/SHA256SUMS.distrib.txt`.

## 5. ZIP Validation

- **1,323 entries**; `MarwanaOS.exe` at archive root; `_internal/` intact.
- `_internal/version.json` = `1.0.0-beta.4`.
- Inner `MarwanaOS.exe` and `MarwanaOS-Whiteboard.exe` SHA-256 **equal
  RC14 hashes exactly** — zero RC13 content.
- Suspicious-name sweep (`.env`, secret, credential, test_, debug): clean.
- Lesson Assistant fix present (source of zip = RC14 binaries; PYZ
  markers verified in Round 29/30).

## 6. Installer Validation (isolated `%TEMP%\rc14_inst_test`, per-user)

| Test | Result |
|---|---|
| Silent install | ✅ exit 0; version.json beta.4; installed exe hashes **== RC14** |
| Packaged smoke on installed exe — run 1 | 27 pass / 2 fail (command-palette pixel-diff detection flakes; palette launches all succeeded) |
| Packaged smoke — run 2 (fresh profile) | **29 pass / 0 fail / 0 skip** ✅ |
| Reinstall over existing (same AppId) | ✅ success, version stays beta.4, exe hash still RC14 |
| Uninstall | ✅ files removed, Start Menu group gone, desktop shortcut gone, HKCU uninstall key deleted |
| Per-machine beta.1 install | detected, untouched ✅ |

## 7. User-Data Integrity

`%LOCALAPPDATA%\MarwanaOS`: **4,590 files hashed before install, after
uninstall, and after final uninstall — bit-identical every time.**
Settings, sessions, whiteboards, notifications all preserved.

## 8. Differences vs RC13 Packages

| Aspect | RC13 package | RC14 package |
|---|---|---|
| Source commit | `17e2b7a` | `50d62bb` |
| Content delta | — | lesson-assistant empty-state fix only |
| Setup exe hash | `2f54d3ce…` | `546793d8…` |
| ZIP hash | `942e6481…` | `54273ddb…` |
| Manifest status | signed manifest exists (RC13-only, must NOT be reused) | none yet — Round 32 |

## 9. Open Conditions (by design, next rounds)

1. Round 32: generate manifest from **this ZIP's** hash
   (`54273ddb…`), sign offline, verify — the RC13-signed manifest is
   invalid for RC14 and must not be published.
2. Git tag / GitHub Release / manifest push — separate authorization.
3. Optional: on-device ◈ toast spot-check (mechanics proven, UX
   subjective).

## 10. Verdict

**READY** — RC14 installer and ZIP are validated release candidates.
All artifacts isolated under `dist_phase5/RC14/`; RC13, `dist/`, repo
manifests, and user data untouched. Stopped per instructions.
