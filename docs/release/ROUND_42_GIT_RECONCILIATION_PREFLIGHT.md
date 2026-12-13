# ROUND 42 — GIT RECONCILIATION & PUBLICATION PREFLIGHT

**Date:** 2026-12-03 · **Type:** onderzoek + plan — **GEEN Git-mutaties uitgevoerd**
**Eindstatus: READY WITH CONDITIONS**

---

## 1. Git-status (volledig vastgelegd)

| Item | Waarde |
|---|---|
| Branch | `main` |
| HEAD | `50d62bbc16679ac4b978705c3b5d320519e8583c` |
| `origin/main` | `48d52e9e6f0cd493227339edfca556926bb94d4b` |
| Divergentie | **ahead 4 / behind 2** |
| Merge-base | `210b90ccf0ac1c4a84e2293ee6127f662fcf33d4` |
| Fetch | executed (read-only, geen refs overschreven) |

## 2. De 6 divergentie-commits

### Lokaal voorop (4)

| Commit | Inhoud | Beta.5-relevantie |
|---|---|---|
| `e6c491a` | `broadcasts.json` +12 regels ('HELLO WORLD!') |.laag — broadcast-content |
| `aceafc2` | **Productbaseline** — 1.041 files vs merge-base (hele HvA-tree: apps, core, ui, backend, whiteboard, tools) | **Kritiek** — de productlijn zelf |
| `17e2b7a` | beta.4 release-prep (version/metadata/docs, 15 files) | Historisch — superseded door beta.5-bump |
| `50d62bb` | Lesassistant-fix (3 files, +239/−5) | **Kritiek** — RC15 bevat hem |

### Remote voorop (2)

| Commit | Inhoud | Beta.5-relevantie |
|---|---|---|
| `a2bc42e` | `updater_manifest.json` → beta.3-manifest | Publiek manifest (historie) |
| `48d52e9` | `updater_manifest.json` → **beta.4-manifest** (asset `-c281d98.zip`, min beta.3) | **Kritiek** — dit is wat de live updater nú serveert |

### Kerninzicht
De remote-commits raken **uitsluitend `updater_manifest.json`**. Lokale `main` heeft dat bestand sinds merge-base **niet aangeraakt** (diff = 0 matches) — de lokale versie is stale `1.0.0-beta.2.1`.

## 3. Lokale wijzigingen-inventaris (uncommitted)

### Noodzakelijk voor beta.5 (commit-kandidaten)

| Bestand | Status | Inhoud |
|---|---|---|
| `core/auto_update.py` | M | R36 updater-hardening-port (+156/−1) |
| `tools/test_auto_update_runtime.py` | ?? | 23 regressietests |
| `version.json` | M | → beta.5 |
| `installer/MarwanaOS.iss` | M | → beta.5 |
| `README.md` | M | → beta.5 |
| `INSTALL.md` | M | → beta.5 |
| `RELEASE_NOTES.md` | M | beta.5-notes |
| `RELEASE_NOTES_NL.md` | ?? | NL-notes (nieuw) |
| `CHANGELOG.md` | M | beta.5-sectie |

### Documentatie (optioneel committen — consistent met vorige rondes: reports bleven untracked)

`docs/release/ROUND_22…ROUND_41_*.md` — 20 untracked rapporten.

### Bestaand WIP — NIET voor commit (behouden zoals is)

- `docs/phase_v/shots/*.png` — modified screenshots (worden bij elke smoke-run herschreven; test-artifacts)
- `backend/*.log`, `backend/*.db-shm/wal`, `experiments/`, `tools/_accept_*/`, diverse `tools/*.py` probes — pre-existing user WIP

## 4. Reconciliatiestrategie

### Optie A: `git merge origin/main` in `main` — **AANBEVOLEN**

- Remote-brengt alleen `updater_manifest.json` (beta.3+beta.4-manifesten)
- Lokaal heeft dat bestand niet aangeraakt → **0 verwachte conflicten**
- Behoudt alle 4 lokale commit-hashes (`50d62bb` blijft RC15-bronreferentie)
- Resultaat: main = volledige productlijn + publique manifest-geschiedenis
- Push = regulier (geen force)

### Optie B: rebase van 4 lokale commits op `origin/main`

- Ook conflictvrij (zelfde reden), maar herschrijft `aceafc2`/`17e2b7a`/`50d62bb` hashes
- Verliest traceerbaarheid met RC14/RC15-documentatie die `50d62bb` noemt
- **Afgeraden** — geen voordeel

### Optie C: cherry-pick van de 2 remote-commits

- Dupliceert manifest-commits; merge is netschoner
- **Afgeraden**

**Aanbeveling: Optie A (merge)** — niet-destructief, hash-behoudend, conflictvrij.

## 5. Publicatievolgorde (voorstel, Round 43+)

1. **Commit** van de 9 NECESSARY beta.5-bestanden (één commit, bijv. `chore(release): prepare v1.0.0-beta.5`) — screenshots en overig WIP buiten de commit
2. **Merge** `origin/main` → `main` (merge-commit; verwacht clean)
3. **Test**: updater-suite + taskbar-tests herhalen post-merge
4. **Push** `main` → `origin/main`
5. **Tag** `v1.0.0-beta.5` op de release-commit (lightweight of annotated — zelfde conventie als eerdere tags)
6. **GitHub Release** `v1.0.0-beta.5` aanmaken + `MarwanaOS-Setup-…exe` + `…-win-x64.zip` uploaden
7. **Repo-manifest**: `updater_manifest.json` vervangen door ondertekend RC15-manifest (`1a4d1ea7…4693`) → commit + push (de updater fetcht via raw.githubusercontent.com/main)
8. **Verificatie**: assets her-downloaden + SHA-256-check; manifest live fetchen + signatuur valideren; optioneel beta.4→beta.5 update-flow testen

### Gebodencontrole
- Beta.4-release/tag/manifest ongewijzigd ✅ (merge voegt alleen toe)
- RC13/RC14-artifacts onaangeroerd ✅
- Beta.5-manifest `minimum_version=1.0.0-beta.4` behouden ✅
- Asset-URL's vereisen tag `v1.0.0-beta.5` — tag vóór of tegelijk met release ✅

## 6. Risico's & voorzorgsmaatregelen

| Risico | Ernst | Maatregel |
|---|---|---|
| Onbedoelde bestanden in release-commit | Middel | Expliciete bestandslijst stagen; `git diff --cached` review |
| Merge toch conflicteert (onverwacht) | Laag | Stoppen en rapporteren; niet forceren |
| Tag op verkeerde commit | Middel | Tag pas ná geverifieerde push; `git rev-parse` check |
| Manifest publiceert naar verkeerde URL | Hoog | URL's hard-gelinkt aan tag-naam; post-upload download-test |
| `updater_manifest.json` per ongeluk RC13/RC14-manifest | Hoog | SHA-256 `1a4d1ea7…4693` als enige geldige bron |
| Beta.5-wijzigingen reeds gedeeld met PUBLIC beta.4-line | Informatief | Verscheidene productbomen — publicatie communicates via notes |

## Eindstatus: **READY WITH CONDITIONS**

De divergentie is klein en goed begrepen (2 manifest-only remote-commits), merge is conflictvrij, beta.5-wijzigset is exact geïdentificeerd. Voorwaarden: merge-strategie (Optie A) en publicatievolgorde exact opvolgen; geen force-push; tag/manifest pas na geverifieerde push.

**Geen Git-mutaties of publicatiestappen uitgevoerd.** Wacht op Round-43-autorisatie.
