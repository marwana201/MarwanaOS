# ROUND 34 — BETA.5 VERSION STRATEGY & BRANCH RECONCILIATION AUDIT

**Date:** 2026-12-02 · **Type:** analyse/planning only — geen wijzigingen uitgevoerd

---

## 1. Bevestigde release- en Git-status

### Publiek (remote, read-only geverifieerd)

| Item | Waarde |
|---|---|
| Tag `v1.0.0-beta.4` | → `c281d98` op `release/beta-4` |
| GitHub Release `v1.0.0-beta.4` | gepubliceerd 2026-11-28, prerelease, 1 asset |
| Publieke ZIP | `MarwanaOS-1.0.0-beta.4-win-x64-c281d98.zip` — SHA-256 `17acca4d…4767` (93 MB) |
| Manifest op `origin/main` | `48d52e9` — ondertekend, wijst naar `-c281d98`-ZIP |
| Publieke beta.3 | intact (tag + release aanwezig) |

### Lokaal

| Item | Waarde |
|---|---|
| `main` HEAD | `50d62bb` (RC14-bron) |
| RC14 signed manifest | `d3753200…66ad` — bundelt ZIP `54273ddb…f7f9` |
| RC13/RC14 artefacten | intact, onaangeroerd |
| Rounds 28 t/m 33 rapporten | aanwezig |

**Conclusie:** beta.4 is volt تمامement intact en publicado. RC14 kan nooit als beta.4 shippen.

## 2. Branchdiagram en commitverschillen

```
210b90c (merge-base) ── fix/rollback-restore-retry
 ├── main:  e6c491a → aceafc2 → 17e2b7a → 50d62bb   (RC14-lijn, 1094 files)
 ├── origin/main: + a2bc42e (beta.3 manifest) → 48d52e9 (beta.4 manifest)
 └── release/beta-4 (= origin): f6347d7 → e854278 → 2fb0135 → 8e89785
      → c6a6869 → abb7fde → c281d98                  (publieke beta.4, 276 files)
```

- `main` ↔ `origin/main`: ahead 4 / behind 2 (merge-base `210b90c`)
- `release/beta-4` ↔ `main`: 7 unique commits, wholly divergent tree

### Unieke release/beta-4 commits

| Commit | Inhoud |
|---|---|
| `f6347d7` | bump → beta.3 (CHANGELOG/NOTES/version.json) |
| `e854278` | **updater: stage updater-runtime buiten installatiedir** (+280 testregels) |
| `2fb0135` | **updater: harden external runtime staging & cleanup** (+153 testregels) |
| `8e89785` | merge van fix/external-updater-runtime-hardening |
| `c6a6869` | beta.3 release-documentatie |
| `abb7fde` | "integrate local WIP" — grote productsnapshot |
| `c281d98` | bump → beta.4 |

### Boomverschillen (belangrijkste bevindingen)

- **1.025 files verschillen**; `main` = 1.094 files, `release/beta-4` = 276 files
- **Alleen op beta-4** (31 productfiles): `core/whiteboard/` engine (document, renderer, math_parser, geometry_solver, persistence — 18 files), `apps/whiteboard_shell_v2.py` (2.654 regels), `core/math_whiteboard_bridge.py`, quickdraw-experiment JS
- **Alleen op main**: `backend/` (Complete Connected API), `whiteboard/quickdraw/` volledige JS-stack, `apps/whiteboard_window.py`, `apps/lesson_assistant.py`, `ui/chat_window.py`, `core/lesson_content.py`, enz.
- **`updater/` package: identiek** op beide branches
- **KRITIEK**: `core/auto_update.py` op `main` bevat **NIET** de external-runtime staging-hardening (`_stage_updater_runtime`, boot-marker) die `e854278`+`2fb0135` op beta-4 brachten; `tools/test_auto_update_runtime.py` ontbreekt op main. Shippen van main als beta.5 zou de updater-launch registreren die de publieke beta.4 Users nodig hebben.

## 3. Integratiestrategie — opties

### Optie A: `release/beta-4` mergen in `main`

- Feitelijk een samenvoeging van twee verschillende productbomen (276 vs 1094 files)
- Honderden conflicten; importeert verouderde `core/auto_update.py`-structuur bovenop main's versie
- Verliesrisico op main's Connected/quickdraw/lesson-assistant-functionaliteit
- **Afkeuring: onacceptabel risico, oncontroleerbaar**

### Optie B: relevante commits uit `release/beta-4` naar `main` porten

- De updater-hardening is **geïsoleerd**: `core/auto_update.py` + `tools/test_auto_update_runtime.py` — cherry-pick of handport is klein en testbaar
- Overig beta-4-only product (whiteboard-engine, shell_v2) is een **productbeslissing**, geen mechanische merge
- Behoudt main's gevalideerde RC14-functionaliteit volledig
- **Aanbevolen — mits_whiteboard-beslissing expliciet wordt genomen**

### Optie C: nieuwe beta.5-branch vanuit "gezamenlijke baseline"

- Er is geen gedeelde baseline — de bomen divergaren structureel sinds `210b90c`
- Zou neerkomen op Optie A met extra stap
- **Afkeuring**

### Aanbeveling: **Optie B**

`main` is de claramente rijkere, actieve lijn (alle recente HvA-ontwikkeling + RC14-validatie). Beta.5-route:

1. **Productbeslissing**: is de `core/whiteboard/`-engine + `whiteboard_shell_v2.py` van publieke beta.4 nog desired? Zo ja → porten als aparte feature-ronde; zo nee → expliciet laten vallen (beta.5-notes vermelden dit)
2. **Updaten-port**: `e854278` + `2fb0135` (of equivalent) naar `main` — zonder deze is de updater-launch een regressie t.o.v. publieke beta.4
3. Eventueel `origin/main`'s manifest-publish commits (a2bc42e, 48d52e9) đềuzen — die betreffen repository-manifesten die bij publicatie sowieso vervangen worden
4. Daarna: verse baseline → beta.5-bump → RC15

## 4. Versie-migratie-inventaris (niet gewijzigd)

| Plek | Huidig | Te wijzigen naar |
|---|---|---|
| `version.json` | `1.0.0-beta.4` | `1.0.0-beta.5` |
| `installer/MarwanaOS.iss` | beta.4-verwijzingen | beta.5 |
| `README.md` | "Current Release: 1.0.0-beta.4" | beta.5 |
| `INSTALL.md` | updater-instructies | controleren op beta.5 |
| `CHANGELOG.md` | `[1.0.0-beta.4]` sectie | `[1.0.0-beta.5]` toevoegen |
| `RELEASE_NOTES.md` | beta.4-notes | beta.5-notes genereren |
| `tools/release_manifest.py` / signing | input: nieuwe ZIP | ongewijzigde tooling |
| `updater_manifest.json` (repo) | stale beta.2.1 lokaal | publicatiefase |
| RC14-ReleasePackage notes | beta.4 | historisch — niet wijzigen |

## 5. RC14-bescherming

RC13- en RC14-builds, installers, ZIPs, manifests en alle `dist_phase5/`-inhoud onaangeroakt. RC14 fungeert als historische referentie EN alsbruikbare basis voor beta.5 (code is goed; alleen versie + updater-port mist).

## 6. Voorgestelde RC15-roadmap

1. Productbeslissing whiteboard-engine (porten of droppen)
2. Updater-hardening port + `test_auto_update_runtime.py` naar main
3. `origin/main` reconciliëren (manifest-commitsdequezen of mergen — klein conflictoppervlak: alleen `updater_manifest.json`)
4. Versie-bump → `1.0.0-beta.5` (inventaris §4)
5. RC15-build → audit → installer/ZIP → manifest genereren + offline signeren
6. Final readiness review → **aparte expliciete publicatie-toestemming**
7. Publicatie: tag `v1.0.0-beta.5`, GitHub Release, assets, repo-manifest — beta.4-artifacts ongemoeid

## 7. Release Center-voorstel (Owner Console, geen implementatie)

Toekomstige functionaliteit — releases als owner-gecontroleerd proces:

```
[Release Center]
  1. BUILD       → selecteer commit, trigger build, toon hashes
  2. VERIFY      → automatische tests + SHA-256-controles
  3. PACKAGE     → installer/ZIP genereren, manifest uit ZIP-hash
  4. SIGN        → offline Ed25519 (key nooit in app-Geheugen/logs)
  5. PREPARE     → release notes EN/NL, concept GitHub-release
  6. REVIEW      → owner ziet volledige checklist + hashes
  7. LANCEREN    → expliciete klik → tag + release + assets + manifest-push
  8. ROLLBACK    → manifest-revert + release-verbergopties
```

Principe: **geen automatische publicatie** — alles tot stap 6 is reversibel; stap 7 is de enige onomkeerbare actie en vereist expliciete owner-confirmatie (eventueel met typed confirmation).

## 8. Risicoanalyse

| Risico | Ernst | Mitigatie |
|---|---|---|
| Updater-hardening forgotten → updater-regressie | **Hoog** | Expliciet port-item in roadmap; test `test_auto_update_runtime.py` |
| Whiteboard-engine divergentie verwart gebruikers | Middel | Productbeslissing vóór bump; consistente notes |
| `main`↔`origin/main` divergeren breekt push | Middel | Klein conflictoppervlak (manifest/json) |
| Publieke beta.4-manifest blijft „actief" | Laag |Updater semantics: beta.5 > beta.4 → update aangeboden; correct |
| Per ongeluk beta.4-hashes in beta.5-manifest | Hoog | Manifest ALTijd uit nieuwe ZIP-hash genereren (tooling afdwingt) |

## Eindstatus

**Strategie.ready voor besluit** — Optie B aanbevolen. Open beslissingen: (1) whiteboard-engine al dan niet porten, (2) formele goedkeuring van main als beta.5-lijn, (3) autorisatie voor port-commits + versie-bump.

**Geen enkele Git- of productwijziging uitgevoerd.** Wacht op instructie.
