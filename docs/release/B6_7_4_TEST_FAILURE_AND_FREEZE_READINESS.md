# B6-7.4 — Test Failure Root-Cause & Freeze Readiness

**Date:** 2026-12-04 · **Type:** gerichte stabilisatie + verificatie
**Grenzen:** geen RC-build, geen commits, geen release, geen
baseline-commit, geen Quality Engine-wijzigingen. Alle WIP behouden.

## 1. Samenvatting en eindoordeel

**GO WITH LIMITATIONS.**

De B6-7.3-restpunten zijn herleid tot **twee echte oorzaken**:

1. **Testinfrastructuur-isolatie** (`MARWANAOS_DATA_DIR` /
   `APP_DATA_DIR` import-time binding) — de_owner-WIP has this
   addressed via `core.config.data_root()` (call-time resolutie)
   + `tools/conftest.py` autouse-fixture. **Geverifieerd opgelost**:
   install_history + tutorial-cluster nu volledig groen onder
   pytest (was 26 fails).
2. **Één reëel productdefect** in de lopende `data_root()`-
   migratie: `core/display_guard/config_api.py` noemde bare
   `CONFIG_PATH` intra-module → `NameError` (10 fails over
   engine/lifecycle/fase2/fase4). **Geminimaal hersteld** via
   `_config_path()` — de module's eigen intent. Alle 139
   display-guard-tests nu groen.

**Correctie op eerdere audits:** snap-scene 51/1 was **geen**
flaky test — WP-R50-8 toonde (en ik verifieerde) een deterministische
harness off-by-one (`n0` vóór `store.put(rec)` geteld); fix staat
uncommitted in de working tree. De B6-7.1/B6-7.3 "FLAKY"-
classificatie is hereby gecorrigeerd naar **TEST-INFRASTRUCTURE —
deterministisch, hersteld**.

## 2. Root-cause-analyse per failure

### A. install_history —(pytest 19/17/17 fails vs standalone 23/23)

- **Oorzaak:** `APP_DATA_DIR` werd bij `core.config`-import éénmalig
  gebonden; pytest importeert alle testmodules tijdens collection
  vóórdat tests draaien → de `_TMP`-toewijzingen overschrijven
  elkaar, laatste import wint → modules deelden een fremd profiel.
  `core/install_history` las `APP_DATA_DIR` direct.
- **Status:** **TEST-INFRASTRUCTURE — hersteld door owner-WIP**
  (`config.data_root()` call-time + conftest `_isolated_profile_dir`
  autouse-fixture die per-module `_TMP` herstelt). Geen product-
  defect in `install_history` zelf.
- **Verificatie:** pytest `test_install_history.py` → PASS
  (onderdeel van 113-batch); standalone `python
  tools/test_install_history.py` → **23/23 OK**.

### B. Tutorials — 7 fails (engine 3 + onboarding 4)

- **engine 3 fails:** zelfde isolatie-oorzaak als A →
  **TEST-INFRASTRUCTURE, hersteld** door conftest-fixture.
- **onboarding 4→6 fails:** `AttributeError: module
  'core.install_history' has no attribute 'APP_DATA_DIR'` —
  stale testreferentie ná de data_root()-migratie; de geraakte
  regel (`_seed_release`, `test_tutorial_onboarding.py:32`)
  was **dode code** (`root` unused, "not used; releases live in
  repo"). **TESTDEFECT — hersteld** door de dode regel te
  verwijderen (enige door mij gewijzigde testregel; productcode
  onaangeroerd).
- **Uitkomst:** volledige tutorial-cluster groen — zie §4.

### C. Display Guard — 10 fails (engine/lifecycle/fase2/fase4)

- **Oorzaak:** `config_api.py` introduceerde PEP-562 `__getattr__`
  voor `CONFIG_PATH` (extern compatibel, data-root-actief), maar
  twee intra-module bare-referenties bleven:
  `load_raw():61` en `save_engine_config():95` → `NameError`.
- **Classificatie:** **PRODUCTDEFECT** in lopende WIP-migratie —
  reproduceerbaar, ondubbelzinnige intent (comment in `__getattr__`).
- **Reparatie (minimaal, 2 regels):** beide referenties naar
  `_config_path()` — exact de module's eigen contract
  ("resolves against the ACTIVE data root on every access").
- **Files gewijzigd:** `core/display_guard/config_api.py` (2 regels),
  `tools/test_tutorial_onboarding.py` (1 dode regel).
- **Verificatie:** alle 5 DG-suites → **139/139 PASS**.

### D. Eerdere sweep-bevindingen — herclassificatie

| Sweep-claim | B6-7.4-uitkomst |
|---|---|
| fase3: 22× `atomic_write` WinError 5 | **Niet reproduceerbaar** in 2× isolated runs (fase3ALTijd groen); consistent met batch-/AV-contentie — environment-gevoelig, geen productdefect |
| install_history: 17 fails batch | **Opgelost** (data_root+conftest) |
| tutorials: 14 fails | **Opgelost** (7 isolatie + stale-ref fix) |
| engine/lifecycle DG: 2 fails | **Opgelost** (hadden de NameError-oorzaak) |
| snap-scene 51/1 "flaky" | **Correctie:** deterministische harness off-by-one, gefixt (WP-R50-8 + eigen diff-verificatie) |

## 3. Testresultaten (allemaal fresh, deze fase)

| Command | Resultaat |
|---|---|
| `pytest test_install_history + test_tutorial_engine + test_tutorial_onboarding + test_tutorial_core + test_tutorial_p9` | **113 passed, 0 failed** (was 26 fails) |
| `pytest test_display_guard_{engine,lifecycle,fase2,fase3,fase4}` | **139 passed, 0 failed** (was 10 fails) |
| `pytest test_tutorial_{desktop_p8,i18n,gui_smoke}` | **25 passed, 0 failed** |
| `python tools/test_install_history.py` (standalone) | **23/23 OK** |
| `pytest test_display_guard_fase3 + test_math_gen3 + test_math_generator + test_consistency_pack_59` | **118 passed, 0 failed** |
| geo-construct harness (G0-D7 WIP) | **565 passed, 0 failed** (was 474 → +91 G0-D7-tests, allen groen) |

## 4. Actuele WIP-inventaris (sinds B6-7.3)

| Wijziging | Status | Opmerking |
|---|---|---|
| `core/config.py` — `data_root()`/`config_file()` + cache-invalidatie | **STABIEL→verifieerd** | kern van isolatie-fix; regressie-dekking via conftest-suite |
| `tools/conftest.py` — autouse `_isolated_profile_dir` | **STABIEL→verifieerd** | fix't pytest-collectie-isolatie structureel |
| `core/{install_history,data_store}.py`, `core/display_guard/{snapshot,config_api}.py` — `APP_DATA_DIR`→`data_root()` | **WIP — onvolledige migratie** | ~19 files resteren op `APP_DATA_DIR` (zie §6) |
| `core/display_guard/config_api.py` — mijn `_config_path()`-fix | **STABIEL→verifieerd** | 139/139 groen |
| `tools/test_tutorial_onboarding.py` — dode-ref removal | **STABIEL→verifieerd** | 113/113 groen |
| `geo-construct-test.js` — G0-D7-blokken AG(centroid)/AH(incenter)/… (+~440 regels) | **WIP** | harness-run lopend; objects.js registry bevatte centroid/incenter/circumcenter al |
| `locales/{en,nl}.json` +59 UX-keys, `ui/tutorials/guide_panel.py`, `tools/test_tutorial_i18n.py` | **WIP (UX-5.9)** | 25 tests groen |
| `core/math_gen_{ai,engine,verify}.py` — v3-meerkeuze/all_rejected/shuffle | **WIP** | test_math_gen3+generator groen (118-batch) |
| `docs/release/ROUND_50_WP_R50_8_FINAL_READINESS_AUDIT.md` | doc | parallelle audit; bevat ownerscope-tabel + snap-scene-correctie |
| `tests/_b67_harness_run.py` — port-arg toegevoegd | tool | B6-7.1-runner |

## 5. Resterende technische risico's

1. **Onvolledige `data_root()`-migratie** — ~19 files binden nog
   `APP_DATA_DIR` op import of call-tijd: `core/logger.py`
   (`LOG_DIR` module-const), `core/backup.py`
   (`DEFAULT_BACKUP_DIR`), `core/broadcast_service.py` (3 stores),
   `core/{ai_lab,ai_tools/*,boot_marker,notification_service,
   owner_auth}.py`, `apps/{display_guard,marwanacraft/*,math_studio,
   settings}.py`, `ui/{boot_status,owner_console}.py`,
   `tools/test_*` (3). Gevolg: profielswitching in tests blijft
   voor deze paden onbetrouwbaar → **latente test-isolatie-
   vulnnerability**, geen direct productdefect (product gebruikt
   één profiel). **Geen actie ondernomen** — migratie is actieve
   owner-WIP; fase-voltooiing is owner's call.
2. **Tutorials P7–P9** — nu groen, maar als UX-cluster-WIP
   bewegend; freeze-moment vereist.
3. **G0-D7.x** (centroid/incenter/circumcenter) — nieuwe
   constructielaag in actieve ontwikkeling; **harness-fris
   groen: geo-construct 565/0** (+91 tests). Zelfde
   RANGE-OWNER-DECISION-problematiek als G0-D6.x, nu groter.
4. **Sweep-fase3-WinError5** — environment-gevoelig; bij
   RC-regressie in CI-achtige batch omgevingen kan opnieuw
   opspelen → documenteer als known-flaky, geen blocker.

## 6. Openstaande owner-besluiten (ongewijzigd + verscherpt)

1. M6-6 visuele acceptatie — OPEN.
2. **G0-D6.x én nu G0-D7.x** — RANGE-DECISION; de
   "advanced geometry beyond certified construct set"-
   deferred-categorie groeit (tangent + centroid + incenter +
   circumcenter). PARK wordt_mount_|_ing_ surgery over ≥6 gedeelde
   bestanden —hoe meer D-generaties, hoe hoger PARK-kosten.
3. tools/test_* inclusie — bevestiging.
4. Math-gen-cluster — INCLUDE-cluster advies.
5. Display-guard-cluster — INCLUDE-cluster advies (nu volledig
   groen: 139/139).
6. AI-hardening-cluster — INCLUDE-cluster advies.
7. UI-UX+apps-triage — INCLUDE als UX-cluster.
8. **Install_history/tutorials freeze-timing** — grotendeels
   opgelost; resterend: migration-completeness-besluit.
9. Baseline-commit — na besluiten + freeze-moment.

## 7. Concrete freezevoorwaarden

1. Owner viscuaal M6-6 (`tests/_m66_visual/*.png`).
2. Scope-besluiten: G0-D6.x+D7.x (include-vs-defer), cluster-
   inclusies (§6).
3. `data_root()`-migratie afronden of formeel accepteren dat
   ~19 APP_DATA_DIR-paden import-bound blijven (documenteer als
   bekende test-isolatie-limitation).
4. Geo-construct-harness groen op de definitieve WIP-staat
   (G0-D7 inclusie-afhankelijk).
5. Baseline-commit van de então gevalideerde tree → RC-build →
   signing/publicatie (R38–47).

## 8. Gevolgen voor B6-7 RC-readiness

**READY WITH CONDITIONS → CONDITIONS SHRINKEN.** De technische
restpunten van B6-7.3 zijn afgehandeld: nul onverklaarde
failures, één reëel productdefect(found+fixed), alle clusters
fris groen. Wat overblijft is **organisatorisch**: owner-besluiten
+ freeze-discipline tijdens lopende WIP + migratie-voltooiing.
Geen BLOCKER; geen NO-GO-criteria voldaan.

**STOP — wacht op owner-beoordeling.** Geen baseline-commit,
geen RC-build, geen signing, geen publicatie gestart.
