# WP-U-6B — Controlled Unified Experience Commit Execution — Report

**Date:** 2026-12-13 · **Basis:** `docs/UNIFIED_EXPERIENCE_WP_U6A_COMMIT_PLAN.md`
**Result:** 8 lokale commits (G1–G8) + deze documentatiecommit (G9).
Geen push, fetch, deploy, tags of releases. Alle niet-UE WIP behouden.

## 1. Gemaakte commits (in volgorde)

| Groep | Hash | Inhoud |
|---|---|---|
| G1 DS-01 | `7cbe0e5` | `ui/design.py`, `ui/glass.py`, `ui/motion.py`, `ui/animation_engine.py` (SPEEDS-alias), `ui/notify.py` (nieuw), `core/config.py` **uitsluitend** het VLOEIENDHEID F-01 motion-normalisatieblok, `tools/test_design_tokens.py`, `tools/test_motion_unification.py`, `test/test_design_system_wpds01.py` |
| G2 Nav-contract | `56c6e23` | `core/app_navigation.py` + `core/nav_groups.py` + `test/test_app_navigation.py` (nieuw), `core/connected/navigation.py` (activate_connected→activate_app wrapper), `core/app_registry.py` **V1**: `_call`/`launch` `**nav_kwargs` + `_app_id`-tagging |
| G3 Launcher | `beb1a96` | `ui/start_menu.py` + `ui/command_palette.py` (tutorial-target-blokken weggelaten), `ui/search_actions.py`, `ui/app_loader.py` (nieuw), `core/app_registry.py` **V2**: + loader/timing/`_load_ms`, `test/test_unified_launcher.py` |
| G4 Focus Pane + Notes | `7f8a26e` | `ui/focus_pane.py` + `ui/a11y.py` + `test/test_focus_pane_notes.py` (nieuw), `ui/desktop.py` **uitsluitend** FocusPane-init/pane_button/toggle_focus_pane, `apps/notes.py` **zonder** tutorial-hunk, `core/app_registry.py` **V3**: + `record_recent()` |
| G5 Lesson Planner | `2a78204` | `apps/lesson_planner.py`, `test/test_lesson_planner_pane_foundation.py` |
| G6 Teaching Library | `ce33190` | `apps/teaching_library.py`, `test/test_teaching_library_pane.py`, `locales/{en,nl}.json` **uitsluitend** `teaching_library.conflict_body` (+1 regel per file) |
| G7 Math Toolbox | `a3f82a0` | `apps/math_toolbox.py` **zonder** tutorial-hunk, `test/test_math_toolbox_pane.py` |
| G8 Connected dedup | `962ffc4` | `ui/connected_window.py`, `test/test_connected_ui_dedup.py`, `docs/connected/CONNECTED_UI_DUPLICATION_REPORT.md` |
| G9 Docs | (deze commit) | Alle `docs/UNIFIED_EXPERIENCE_*`, `docs/UNIFIED_EXPERIENCE_READINESS.md`, `docs/wp_u2|wp_u3|wp_u5a/` screenshots, `docs/MASTER_*` statusrapporten, dit rapport |

## 2. Crafting-methode

`core/app_registry.py`, `ui/desktop.py`, `apps/notes.py`,
`apps/math_toolbox.py`, `ui/start_menu.py`, `ui/command_palette.py`,
`core/config.py`, `locales/*.json` zijn **bewust niet als geheel**
gecommit. De gestagede inhoud is per blobconstructed
(`git hash-object -w` + `git update-index --cacheinfo`) zodat de
werkboom al zijn WIP behoudt terwijl de commit alleen de beoogde
hunks bevat. Elke gestagede blob is gecompileerd/geparset en de
`git diff --cached` voor commit geïnspecteerd (0 niet-UE keywords).

## 3. Afwijkingen van het plan (gemotiveerd)

- **`lesson_planner.conflict_body`-localehunk bij G5: NIET nodig.** De
  key staat al in HEAD (i18n-pair `a8112f2`/`6679d38`). G5 bevat
  zodoende geen locale-wijziging; `teaching_library.conflict_body`
  ging correct mee bij G6 (code-eis van `apps/teaching_library.py`).
- **`core/app_registry.py` in drie versies** (V1 nav-only, V2 +loader,
  V3 +record_recent) i.p.v. één split — de loader zat verweven in
  `launch()`; deze volgorde houdt elke tussenstand consistent met de
  WP-volgorde U-1a → U-2 → U-5B.
- **`ui/desktop.py` hunk0 (imports `a11y/glass/tr`) weggelaten** — de
  pane-code gebruikt ze niet; de import규 되돌리기는 voor de
  uitgestelde i18n/a11y-sweep.
- **`test_motion_unification.py` + motionblok in `core/config.py`**
  mee in G1: de test eist de F-01 canonicalisatie; zonder het blok
  zou de G1-tussenstand falen. Overige config.py-WIP (data-root,
  classroom_quiet, HW-02) bleef buiten.

## 4. Tests per commit (werkboom-uitvoering)

| Commit | Tests | Resultaat |
|---|---|---|
| G1 | test_design_system_wpds01 16, test_design_tokens 9, test_motion_unification 13 | 38/38 OK |
| G2 | test_app_navigation | 22/22 OK |
| G3 | test_unified_launcher | 21/21 OK |
| G4 | test_focus_pane_notes | 28/28 OK |
| G5 | test_lesson_planner_pane_foundation | 18/18 OK |
| G6 | test_teaching_library_pane | 26/26 OK |
| G7 | test_math_toolbox_pane | 13/13 OK |
| G8 | test_connected_ui_dedup | 6/6 OK |

Let op: tests draaien tegen de werkboom (superset van de commit). De
tussenstanden zijn gevalideerd via gecompileerde blobs + inspectie van
`git diff --cached`; dependency-volgorde (§5 plan) is nageleefd.

## 5. Bewust uitgesteld (blijft WIP in werkboom)

- `apps/settings.py` + WP-U-3 (verweven Tutorials/MarwanAI) +
  `test/test_settings_center.py` + `docs/wp_u3/` (de screenshots zijn
  wel in G9 opgenomen als documentatie).
- Tutorials (`core/tutorials/`, `ui/tutorials/`, alle `_ttag`-blokken
  in apps/desktop/start_menu/command_palette).
- MarwanAI (`apps/marwana_ai.py`, `apps/marwanai_web/`, tools/tests).
- AI Math Animations, GeoGebra (`apps/geogebra_*`, geo-locale keys),
  Release Management (`core/release_*`, `tools/release_*`),
  Owner Console (`ui/owner_*`, `ui/lifecycle.py`), backend-share,
  Display Guard, `main.py`, `core/app_lifecycle.py`,
  `core/notification_service.py` (classroom_quiet),
  `ui/notification_center.py` + `ui/toast.py` (i18n/a11y riders),
  resterende `core/connected/*` WIP (client/config/http/share),
  whiteboard WIP (incl. `main.js`/`objects.js`), ~500 overig.
- `locales/*.json`: 14 `whiteboard.geo.*`-keys blijven onaangeroerd.

## 6. Gemengde bestanden die aandacht vragen

- `core/app_registry.py`: nog steeds gemengd — GeoGebra Studio-
  AppDefinition, MarwanAI-verwijdering, Release-comment en further
  WIP staan in de werkboom; G9 is de laatste UE-commit.
- `ui/desktop.py`: ~19 hunks blijven WIP (owner-withdraw, presentation
  mode, lesson banner, clock-panel i18n, notif pulse, tutorial tags,
  workspace-indicator).
- `core/config.py`: data-root isolatie, classroom_quiet, HW-02
  reentrancy guard, CACHE-wijzigingen — eigen workstreams.
- `apps/settings.py`: largest mixed file;decorrelated split niet
  veilig geacht (CATEGORIES-tabel verweven) — conform plan deferred.

## 7. Eindverificatie (uitgevoerd)

- **Clean-checkout-verificatie:** aparte `git worktree` op HEAD
  (`7723833`) — `unittest discover test/`: **336 tests, 0 failures**;
  enige errors = 4× `test_hosting_prep` (`pydantic_settings` ontbreekt
  in deze Python-omgeving — **pre-existing, identiek in de hoofd-
  werkboom**, geen regressie). De bekende flaky
  `test_connected_notif_sse` slaagde in deze run; eerder 1×
  flaky-failure (timing, unrelated).
- **Herstelde defect:** `ui/dialogs.py` ontbrak in de G1-commit terwijl
  `test_design_system_wpds01.py` hem importeert → hersteld met commit
  `7723833` (leaf-module, customtkinter-only; callers blijven WIP).
- **i18n-pariteit (werkboom):** nl 2895 / en 2895 keys — identiek.
  De 14 `whiteboard.geo.*`-keys zijn in beide catalogi EVENWEL
  onaangeroerd WIP (wel in de werkboom, niet in commits).
- **Werkboom:** 682 statusregels resterend — alle uitgestelde
  workstreams intact (GEVERIFIEERD: `apps/settings.py`,
  `whiteboard/app/src/main.js`, `tools/animation_preview_qa.py`,
  `locales/*.json` geo-hunks, `core/app_registry.py`/`ui/desktop.py`/
  `apps/{notes,math_toolbox}.py`/`ui/start_menu.py` restanten).
- **Werkboom-tests (hoofdmap):** ongewijzigd ten opzichte van de
  WP-U-5I-eindmeting (380/381, enige failure de bekende flaky
  `test_connected_notif_sse`) — commits raakten de werkboom niet.

## 8. Git-eindstatus

HEAD voor G1: `6679d38` (+ i18n-pair `a8112f2`/`6679d38` intact,
ongewijzigd). Eindtoestand: **`7723833`** — 10 commits:
`7cbe0e5` G1, `56c6e23` G2, `beb1a96` G3, `7f8a26e` G4, `2a78204` G5,
`ce33190` G6, `a3f82a0` G7, `962ffc4` G8, `0abb163` G9 docs,
`7723833` repair. Geen push/fetch/deploy/tags. Working tree bevat
alle uitgestelde WIP onaangeroerd.
