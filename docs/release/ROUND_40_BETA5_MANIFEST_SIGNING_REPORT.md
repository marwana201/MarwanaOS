# ROUND 40 — BETA.5 MANIFEST GENERATION & OFFLINE SIGNING

**Date:** 2026-12-03 · **Eindstatus: PASS**
**Bron:** RC15 (R38-build, R39-PASS) → `dist_phase5/RC15/ReleasePackage/`

---

## 1. Bron-verificatie (herhaald)

- ZIP: `5eadacd1148d30644c3c0a3b982783e541ce435fd92ca65c69807e8685fcdd7b` ✅
- Setup: `61544b3a23c0212bc0689c700a45e8d2cb0b9ee07ee23f526bc900ebda39e171` ✅
- Versie `1.0.0-beta.5`, tag-target `v1.0.0-beta.5`, minimum_version `1.0.0-beta.4` (R39-aanbeveling) ✅

## 2. Manifest-generatie

`tools/release_manifest.py` (officiële tooling, asset-sha256 uit echte ZIP):

| Veld | Waarde |
|---|---|
| version / channel | `1.0.0-beta.5` / `beta` |
| minimum_version | `1.0.0-beta.4` |
| assets | x64 + arm64 (alias, zelfde ZIP — public-beta.4-conventie) |
| filename | `MarwanaOS-1.0.0-beta.5-win-x64.zip` |
| asset sha256 | `5eadacd1…dd7b` (verifieerd tegen bestand) |
| URL | `https://github.com/marwana20/MarwanaOS/releases/download/v1.0.0-beta.5/MarwanaOS-1.0.0-beta.5-win-x64.zip` |

## 3. Offline signing

- `tools/sign_manifest.py` + `%LOCALAPPDATA%\MarwanaOS-Keys\marwanaos_release_private.pem` (bestaande secure locatie, nooit gekopieerd/getoond)
- Afgeleide public key = `OFFICIAL_RELEASE_PUBLIC_KEY` (`df6e24e5…7092f`) ✅
- Getekend manifest SHA-256: **`1a4d1ea7af5510770e2a210c78369f930ca0ecdf839a0aadacae8d0cdce04693`**
- Signature (hex, eerste 16): `e9f62f01fd6a36dc…`

## 4. Cryptografische verificatie (updater-codepad, UTF-8)

| Test | Resultaat |
|---|---|
| `ReleaseManifest.from_dict(require_signature=True)` | **geaccepteerd** — version/min/assets correct ✅ |
| Tampered `version` → beta.6 | **afgewezen** ✅ |
| Tampered asset `sha256` | **afgewezen** ✅ |
| Ontbrekende signature | **afgewezen** ✅ |
| Verkeerde public key (00…00) | **afgewezen** ✅ |
| `verify_sha256` op echte ZIP | **True** ✅ |

## 5. Update-semantiek (`UpdateChecker`, channel=beta)

| Huidige versie | Resultaat |
|---|---|
| `1.0.0-beta.3` | `available=False` — "too old for this update path" (minimum_version-gate) ✅ |
| `1.0.0-beta.4` | **`available=True`** — asset + version + notes correct ✅ |
| `1.0.0-beta.5` | up-to-date ✅ |
| `1.0.0-beta.6` | up-to-date (geen onterechte downgrade) ✅ |

## 6. ReleasePackage — `dist_phase5/RC15/ReleasePackage/`

| Bestand | SHA-256 |
|---|---|
| `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` (73,2 MB) | `61544b3a…e171` |
| `MarwanaOS-1.0.0-beta.5-win-x64.zip` (109,3 MB) | `5eadacd1…dd7b` |
| `updater_manifest.json` (**ondertekend**) | `1a4d1ea7…4693` |
| `RELEASE_NOTES.md` (EN) | `16cab00d…70aa` |
| `RELEASE_NOTES_NL.md` (NL) | `826d5f92…1fa5` |
| `SHA256SUMS.txt` | compleet |

## 7. Resterende risico's / open items

- Tag `v1.0.0-beta.5` bestaat nog niet — URL's in manifest veronderstellen die tag bij publicatie (Round 41+)
- `main`↔`origin/main` divergeren (ahead 4/behind 2) — reconciliatie vóór push
- Beta.5-wijzigingen uncommitted — commit vereist vóór tagging
- Repo `updater_manifest.json` (stale beta.2.1) bewust niet vervangen — publicatiefase
- RC13-manifest blijft geldig voor RC13 maar mag **nooit** voor beta.5 worden gebruikt (asset-hash-bound)

## Eindstatus: **PASS**

Ondertekend beta.5-manifest gegenereerd, onafhankelijk geverifieerd (acceptatie + tamper-rejects + update-semantiek), releasebundel compleet.

**GESTOPT** — wacht op Round 41: definitieve release-audit / publicatie-autoriteit.
