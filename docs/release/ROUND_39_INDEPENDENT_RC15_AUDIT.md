# ROUND 39 — INDEPENDENT RC15 RELEASE AUDIT

**Date:** 2026-12-03 · **Eindstatus: PASS**
**Scope:** onafhankelijke audit van RC15 (`dist_phase5/RC15/`) bestemd voor `v1.0.0-beta.5`

---

## 1. Source-integriteit

| Check | Resultaat |
|---|---|
| HEAD / branch | `50d62bb` op `main` ✅ |
| Gewijzigde tracked bestanden | exact de R38-set: `version.json`, `installer/MarwanaOS.iss`, `README.md`, `INSTALL.md`, `RELEASE_NOTES.md`, `CHANGELOG.md`, `core/auto_update.py` (R36-port) + screenshot-docs |
| Untracked | `RELEASE_NOTES_NL.md`, `tools/test_auto_update_runtime.py` + pre-existing user files (onaangeroerd) |
| Versieconsistentie | `1.0.0-beta.5` in version.json, .iss (incl. AppVersionNumeric 1.0.0.5), README, INSTALL, CHANGELOG, notes ✅ |
| Updater-hardening | aanwezig in bron én binary (zie §2) ✅ |
| Lesassistent-fix | aanwezig in bron én binary ✅ |
| Onbedoelde wijzigingen / overschrijving | **Geen** ✅ |

## 2. Binary-audit (onafhankelijk herhaald)

| Bestand | SHA-256 (herhaald = R38) | PE |
|---|---|---|
| `MarwanaOS.exe` | `90b32c31…c276` | `0x8664` x64 ✅ |
| `MarwanaOS-Updater.exe` | `aad8bc91…edd2` | `0x8664` ✅ |
| `MarwanaOS-Whiteboard.exe` | `00cba4a8…311a` | `0x8664` ✅ |

- `_internal/version.json` = `1.0.0-beta.5` ✅
- PYZ (1.296 modules): `_stage_updater_runtime`, `cleanup_updater_runtimes`, `_probe_remove_dir`, `_dir_signature`, `MARWANAOS_UPDATER_RUNTIME_DIR`, `has_open_items`, `_lesson_assistant_toast`, "Er zijn nu geen suggesties." — **allemaal aanwezig** ✅
- Geen secrets/dev-bestanden in `_internal` ✅

## 3. Installer- en ZIP-audit

| Artefact | SHA-256 (herhaald = R38) |
|---|---|
| Setup `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` | `61544b3a…e171` |
| ZIP `MarwanaOS-1.0.0-beta.5-win-x64.zip` | `5eadacd1…dd7b` |

- ZIP: **1.304 items**, exe op root, alle 3 exe-hashes in ZIP **bit-identiek** aan build (`90b32c31…`, `aad8bc91…`, `00cba4a8…`), nul suspicious files, nul RC13/RC14-content ✅
- ** Onafhankelijke her-installatie** (fresh dir): exe-hash = `90b32c31…c276`, version.json = beta.5 ✅
- **Onafhankelijke uninstall**: app-bestanden + uninstaller verwijderd; `%LOCALAPPDATA%\MarwanaOS` user-data **2.310 bestanden intact** ✅
- RC13/RC14 ReleasePackage-manifesten her-verifieerd: `d3753200…66ad` (RC14), `7d65c79f…33f7` (RC13) — onaangeroerd ✅

## 4. Updater-audit

- Code her-reviewed: staging (exe+`_internal`→`%LOCALAPPDATA%\MarwanaOS\updater-runtime`), SHA-256 exe-check, deterministische tree-signature, launch-failure `_probe_remove_dir`, startup `cleanup_updater_runtimes` (>300s, rename-probe), `_installing` single-flight + 120s cooldown — identiek aan R37-PASS-state ✅
- Tests herhaald: **142 passed** (`test_auto_update_runtime` 23, `test_taskbar_lesson_assistant` 8, update_engine/foundation/status, release_signing) ✅

## 5. Minimum-version-beslissing

Semantiek geverifieerd in `updater/update_checker.py:91`:
`newer_than(manifest.minimum_version, current)` → "too old for this update path" → **geen update-aanbod**.

| Install | Gedrag bij minimum_version=beta.4 |
|---|---|
| beta.4 | `newer_than(beta.4, beta.4)`=False → gate passed → **update aangeboden** ✅ |
| beta.5+ | up-to-date ✅ |
| beta.3 en ouder | `newer_than(beta.4, beta.3)`=True → **geblokkeerd** → handmatige install vereist ✅ |

**Onderbouwing:** public beta.4's updater bevat de staging-hardening (code = RC15's port). Public beta.3's updater heeft de external-runtime-base maar NIET de staging-hardening (`e854278`/`2fb0135` kwamen ná de beta.3-bump) — een beta.3→beta.5-upgrade zou via de gepinde in-install-dir-runtime lopen met het gekende "gutted installation"-risico. `minimum_version = "1.0.0-beta.4"` is correct en dwingt beta.3-gebruikers naar de veilige handmatige route — consistent met de release notes ("From beta.3 or older: install manually").

**Aanbeveling: `minimum_version = "1.0.0-beta.4"`** — manifest NIET gewijzigd (Round 40).

## 6. Manifest-voorbereiding (conceptueel, geen signing)

| Manifest-veld | Waarde |
|---|---|
| version | `1.0.0-beta.5` |
| channel | `beta` |
| asset filename | `MarwanaOS-1.0.0-beta.5-win-x64.zip` |
| asset sha256 | `5eadacd1…dd7b` |
| asset size | 109.346.078 bytes |
| minimum_version | `1.0.0-beta.4` (aanbevolen) |
| URLs | `…/releases/download/v1.0.0-beta.5/…` (tag moet bij publicatie bestaan) |

Te genereren via `tools/release_manifest.py` + `tools/sign_manifest.py` in Round 40 — private key NIET gebruikt.

## 7. Bevindingen

- Alle R38-hashes exact gereproduceerd; ZIP-inhoud bit-identiek aan build
- Install/uninstall/user-data onafhankelijk herhaald en correct
- Geen RC13/RC14/beta.4-contaminatie; alle historische artefacten intact
- Enigste open items (by design): manifest-generatie+signing (R40), `main`↔`origin/main`-reconciliatie vóór push, commit van de uncommitted beta.5-wijzigingen

## Eindstatus: **PASS**

RC15 is onafhankelijk gevalideerd als release-klaar voor `v1.0.0-beta.5`. Rest：admin signing + publicatie in aparte rondes met explicieke autorisatie.

**Geen wijzigingen doorgevoerd.** Wacht op Round-40-autorisatie.
