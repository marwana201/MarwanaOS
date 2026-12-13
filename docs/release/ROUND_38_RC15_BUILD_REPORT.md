# ROUND 38 — BETA.5 RELEASE PREPARATION & RC15 BUILD

**Date:** 2026-12-03 · **Eindstatus: BUILD SUCCESSFUL**
**Bron:** `main` @ `50d62bb` + uncommitted beta.5-wijzigingen (GEEN commit)

---

## 1. Source baseline

- HEAD: `50d62bb` (parent `17e2b7a`), branch `main`
- Bevat: Round-27/28 Lesassistent-fix + Round-36/37 updater-hardening-port (R37: PASS)
- Git-status vóór build: alleen de bedoelde release-wijzigingen + bekende screenshot-docs

## 2. Gewijzigde bestanden (versiebump + metadata)

| Bestand | Wijziging |
|---|---|
| `version.json` | `1.0.0-beta.4` → `1.0.0-beta.5` |
| `installer/MarwanaOS.iss` | `AppVersion`/`AppVersionNumeric` → beta.5 |
| `README.md` | Current Release + ZIP-naam → beta.5 |
| `INSTALL.md` | ZIP- en Setup-bestandsnamen → beta.5 |
| `RELEASE_NOTES.md` | herschreven voor beta.5 (updater-hardening + Lesassistent-fix + upgrade-instructies) |
| `RELEASE_NOTES_NL.md` | **nieuw** — Nederlandse notes |
| `CHANGELOG.md` | `[1.0.0-beta.5] — 2026-12-03` sectie toegevoegd |

`manifest.json` (legacy beta.1-file-integrity manifest) en repo `updater_manifest.json` (stale beta.2.1) bewust onaangeroerd — publicatiefase.

## 3. Build

- Commando: `powershell -ExecutionPolicy Bypass -File tools/build_release.ps1 -DistPath dist_phase5/RC15`
- Output: `dist_phase5/RC15/MarwanaOS/` — `dist/`, RC10–RC14 onaangeroerd
- Inno Setup 7.1.1 via tijdelijke `MarwanaOS.staged.iss` (Source→`stage_MarwanaOS`, OutputDir→`RC15/Installer/output`); originële `.iss` alleen voor versie-bump

## 4. RC15 artefacten & hashes

| Bestand | SHA-256 |
|---|---|
| `MarwanaOS.exe` | `90b32c31c15a6016a39264f2bcaa6b28918c401ac59762b6db24237810d1c276` |
| `MarwanaOS-Updater.exe` | `aad8bc9167e749081880527c7f715b047df7e10aebd400bac2744152fd938edd2` |
| `MarwanaOS-Whiteboard.exe` | `00cba4a8304dd21e3e03d0ccf4d52571239810617e30b407bf5fc7965fcb311a` |
| **Setup** `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` (73 MB) | `61544b3a23c0212bc0689c700a45e8d2cb0b9ee07ee23f526bc900ebda39e171` |
| **ZIP** `MarwanaOS-1.0.0-beta.5-win-x64.zip` (109,3 MB) | `5eadacd1148d30644c3c0a3b982783e541ce435fd92ca65c69807e8685fcdd7b` |

Locaties: `dist_phase5/RC15/MarwanaOS/`, `dist_phase5/RC15/Installer/output/`, `dist_phase5/RC15/*.zip` · `SHA256SUMS.distrib.txt` + `MarwanaOS/SHA256SUMS.txt`

## 5. Verificatie

- **Versie**: `_internal/version.json` = `1.0.0-beta.5` ✅
- **Architectuur**: alle 3 exes PE `0x8664` (x64, ARM64 via Prism) ✅
- **PYZ**: 1.296 modules; `_stage_updater_runtime`, `cleanup_updater_runtimes`, `_probe_remove_dir`, `_dir_signature`, `MARWANAOS_UPDATER_RUNTIME_DIR` **aanwezig**; `has_open_items`, `_lesson_assistant_toast`, "Er zijn nu geen suggesties." **aanwezig** ✅
- **ZIP**: 1.304 items, exe op root, exe-hash = build, geen suspicious files, geen RC14-content ✅
- **Installer**: silent per-user install OK; geïnstalleerde exe-hashes **exact = RC15-build**; versie beta.5 ✅
- **Packaged smoke** (geïnstalleerde exe, isolated profile): run 1: 14/7 (palette GUI-flakes) → **run 2: 29/0/0** ✅
- **Tests**: `test_auto_update_runtime` 23/23, `test_taskbar_lesson_assistant` 8/8, update+signing suites — **142 passed** ✅
- **Uninstall**: app-bestanden + HKCU-key verwijderd; `%LOCALAPPDATA%\MarwanaOS` user-data **2.310 bestanden intact** ✅
- Bestaande beta.4-installatie/artefacten onaangeroerd

## 6. Updater-validatie (source + tests)

External-runtime staging, SHA-256 + tree-signature-validatie, launch-failure cleanup, startup-cleanup met rename-probe, single-flight guard, manifestvalidatie — alle gedekt door de 23 runtime-tests + 111+ updater-tests (R36/R37 PASS, herhaald: 142 groen). Live end-to-end update pas testbaar na publicatie (zelfde code als publieke beta.4).

## 7. Manifest-voorbereiding (GEEN signing)

| Item | Hash |
|---|---|
| Installer | `61544b3a…e171` |
| ZIP (→ asset-sha256 in manifest) | `5eadacd1…dd7b` |

**Open voor manifest-fase:** `minimum_version` — advies `1.0.0-beta.4` (beta.3's updater heeft de staging-hardening niet; beta.4→beta.5 is een normale update). Te bevestigen bij manifest-generatie.

## 8. Openstaande risico's

- RC15 is uncommitted work-tree — identiek aan RC14-procedure (build == worktree); commit-awaited voor tagging later
- `main`↔`origin/main` divergentie (ahead 4/behind 2) — reconciliatie vóór push
- Live-update-flow pas operationeel na publicatie
- Geen RC15-ReleasePackage gematerialiseerd (manifest/notes/checksums komen in aparte rondes)

## Eindstatus: **BUILD SUCCESSFUL**

RC15 = geverifieerde beta.5-kandidaat met updater-hardening + Lesassistent-fix, installer + ZIP klaar, tests groen.

**GESTOPT** — wacht op Round 39: onafhankelijke RC15-release-audit.
