# WP-U-6A — Unified Experience Commit Readiness & Workstream Separation Audit

**Date:** 2026-12-13 · **Status:** audit only — geen staging/commits ·
**Basis:** HEAD `6679d38` (`origin/main` `7eedca7`), 723 statusregels
(188 M, 534 ??, 1 D) — statusregels ≠ werkpakketten; de repo bevat
mindestens 8 parallelle workstreams.

## 1. Git-inventarisatie

- **Lokale commits sinds `origin/main`:** 16, waarvan de twee
  i18n-commits `a8112f2`+`6679d38` (paar, onafscheidelijk — zie
  I18N_COMMIT_01 rapport: `a8112f2` alleen is een bewuste
  tussenstand waar 8 tests falen).
- **Deleted:** `apps/marwana_ai.py` (MarwanAI-migratie WIP).
- **Grootste clusters (untracked):** `core/release_*` (~30 bestanden
  — release-management workstream), `docs/release` (68),
  `docs/connected` (26), `backend/app` (34), `whiteboard/app` (25),
  `apps/marwanai_web/` + `apps/marwana_chat_parts/` (MarwanAI),
  `core/tutorials/` + `tools/test_tutorial_*` (~20 — Tutorials),
  `apps/geogebra_*` + `whiteboard/app/src/geogebra.js` +
  `whiteboard.geo.*`-locales (GeoGebra, actief gebruiker-WIP),
  `core/math_gen*`/`math_animation*`/`math_document_gen` (Math
  Animations), `ui/owner_*` (Owner Console), `ui/tutorials/`.
- **Unified Experience clusters:** `core/app_navigation.py`,
  `core/nav_groups.py`, `ui/focus_pane.py`, `ui/a11y.py` (allemaal
  untracked-nieuw), `test/test_{app_navigation,focus_pane_notes,
  lesson_planner_pane_foundation,teaching_library_pane,
  math_toolbox_pane,settings_center}.py`, `docs/UNIFIED_EXPERIENCE_*`
  + `docs/wp_u3/` + `docs/wp_u5a/`.

## 2. Commitgroepen (voorgestelde volgorde)

Volgordeprincipe: fundamenten → host → app-modules → addrons.
Elke tussenstand is logisch en testbaar (zie §5).

| # | Groep | Inhoud | Status |
|---|---|---|---|
| **G1** | **WP-DS-01 design tokens** | `ui/design.py` (M, +228/−61 — diff is ~volledig `resolve()`/surface-tokens), `ui/glass.py`, `ui/motion.py` (M — theme/motion-laag), `tools/test_design_tokens.py`, `tools/test_motion_unification.py` | Code+tests, matige confidence op glass/motion (zie §4) |
| **G2** | **WP-U-1a navigatiecontract** | `core/app_navigation.py` (nieuw), `core/nav_groups.py` (nieuw), `test/test_app_navigation.py` | Nieuw = schoon te committen |
| **G3** | **WP-U-2 launcher** | `ui/start_menu.py` (+333/−104), `ui/command_palette.py`, `ui/search_actions.py` — nav_groups/activate_app-consumenten | matig — diffs largish, Unite-relevant but check for riders |
| **G4** | **WP-U-5A/B Focus Pane-host + Notes** | `ui/focus_pane.py` (nieuw), `ui/a11y.py` (nieuw), `ui/desktop.py` (**gemengd**, zie §4), `apps/notes.py` (+273/−23, i18n-tr() riders), `test/test_focus_pane_notes.py` | mixt |
| **G5** | **WP-U-5D/E Lesson Planner pane** | `apps/lesson_planner.py` (+309/−66), `test/test_lesson_planner_pane_foundation.py` | mixt (i18n riders) |
| **G6** | **WP-U-5G Teaching Library pane** | `apps/teaching_library.py` (+284/−97), `test/test_teaching_library_pane.py`, + `locales/*` `teaching_library.conflict_body`-hunk | mixt (i18n riders) |
| **G7** | **WP-U-5I Math Toolbox pane** | `apps/math_toolbox.py` (+95/−32), `test/test_math_toolbox_pane.py` | mixt (i18n riders) |
| **G8** | **WP-U-3 Central Settings** | `apps/settings.py` (**zwaar gemengd**, zie §4), `test/test_settings_center.py` | **hunk-split vereist of defer** |
| **G9** | **Connected UI-deduplicatie** | `ui/connected_window.py` (+75/−61, bevat doc_fallback-fix), gerelateerde connected-diff-hunks in `core/connected/*`, `tools/connected_e2e/*` | apart tracken — eigen goedkeuring |
| **G10** | **UE-documentatie** | `docs/UNIFIED_EXPERIENCE_*`, `docs/wp_u3/`, `docs/wp_u5a/`, `docs/MASTER_*`, `docs/UNIFIED_EXPERIENCE_READINESS.md` | cumulatief — bijClosure commit |
| **G11** | **i18n-delta locales** | `locales/{en,nl}.json` — +15 keys vs HEAD: `teaching_library.conflict_body` (G6) + 14 `whiteboard.geo.*` (**gebruiker-WIP, NIET UE**) | **crafted patch of defer** |

**Bewust buiten scope (eigen commits/owners):** MarwanAI
(`apps/marwanai_web/`, `apps/marwana_chat_parts/`, `apps/marwana_ai.py`-deletie,
`tools/test_marwanai_*`, `docs/marwanai*/`), AI Math Animations
(`core/math_animation*`, `core/math_gen*`, `whiteboard/app/src/math/*`,
`tools/js_harness.py`, `tools/animation_preview_qa.py`, anime-gerelateerde
tests), GeoGebra (`apps/geogebra_*`, `whiteboard/app/src/geogebra.js`,
`whiteboard.geo.*`), Tutorials (`core/tutorials/`, `ui/tutorials/`,
`tools/test_tutorial_*`), Release-management (`core/release_*`,
`tools/release_*`, `tools/test_release_*`, `docs/release/`),
Owner Console (`ui/owner_*`, `core/release_*`), backend share
(`backend/*`, `shareapp/*`), Display Guard, lesson_controller,
ai_providers, whiteboard-overig, alle overige `tools/test_*`/`docs/*`,
`main.py` (tutorial/geogebra/owner/release-diff — géén UE-noodzaak
geïdentificeerd), stray files (`_selftest_*.txt`, `"X`,
`%TEMP%ggb-host.log`, `math_studio_documents.json`).

## 3. Afhankelijkheden

```
G1 (DS-01 tokens) ──► G4/G5/G6/G7 (pane apps gebruiken resolve())
G2 (activate_app) ──► G4 (pane.show()), G3 (launcher gebruikt activate_app)
G4 (focus_pane host) ──► G5/G6/G7 (builders)
G11 conflict_body ──► G6 (test LocaleParityCase eist de key)
G8 (settings) ──► G2 (Settings-route met kind="page" zit in
                   app_navigation.py — G2 moet G8 bevatten of de
                   route-dekking in test_app_navigation afzwakken)
```

Let op: `core/app_navigation.py` bevat de **Settings-route** (WP-U-3)
én de pane-routes — het bestand is één unit; G2 en G8 zijn dus
technisch verwikkeld via deze route-tabel. Opties: (a) G2 bevat de
volledige route-tabel (incl. Settings/pane-routes) en G8 commit
alleen `apps/settings.py`+test — routing staat dan "voor" de app;
(b) hunk-split app_navigation (Settings-route-hunk naar G8).
Optie (a) is veiliger: routes zonder app zijn harmles (activate_app
degradeert), app zonder route is ook harmles.

## 4. Gemengde bestanden — analyse

| Bestand | Streams | Hunk-split? | Advies |
|---|---|---|---|
| `apps/settings.py` (+635/−35, 24 hunks) | U-3 (build_general/account/connected, `page=`, `_settings_select_page`, tr()-fix) **+ Tutorials** (`build_tutorials`, `tutorials_*` keys) **+ MarwanAI** (`ui_engine_*` keys) | Technisch ja (hunksidentifybaar per builder), maar Tutorials/engine-hunks zijn functioneel vervlochten met CATEGORIES-tabel | **Owner-besluit:** ofwel hunk-split met gerichte test, ofwel defer tot Tutorials/MarwanAI-streams committen. Recommendatie: defer — de CATEGORIES-tabel is één comprehensievelijst |
| `core/app_registry.py` (+92/−9, 6 hunks) | UE (`_app_id`-tag, pane/owner-entries) **+ owner_*, geogebra, release** | Ja — kleine diff | Hunk-split haalbaar; of heel bestand deferen |
| `ui/desktop.py` (+479/−11, 22 hunks) | UE (focus_pane host-mount, ~22 pane-hunks) **+ owner/tutorial mentions** | Waarschijnlijk — pane-hunks identificeerbaar | Medium risk;controleer of owner/tutorial-hunks functioneel apart zijn |
| `apps/notes.py`/`lesson_planner.py`/`teaching_library.py`/`math_toolbox.py` | UE-pane **+ i18n-tr()-migratie** (interleaved) | Nee (trailend door hele diff) | **Accepteer tr()-riders** — catalogs zijn al gecommit (`6679d38`); zelfde thematische restoration. Documenteer in commit-msg |
| `locales/{en,nl}.json` | UE (`conflict_body`) **+ GeoGebra-user-WIP** (14 keys) | Ja — exacte +15-regel diff, gescheiden keys | Crafted patch (2 hunks per file) of defer; geo-keys horen bij whiteboard-stream |
| `ui/connected_window.py` | Connected-dedup **+ doc_fallback-fix** (mijn) | Beide Connected | Eén Connected-commit, geen split nodig |
| `main.py` | tutorial/geogebra/owner/release | — | **Buiten UE-scope** — geen pane-nexus gevonden |

**Niet te splitsen zonder risico:** de app-bestanden (i18n-riders),
`apps/settings.py` (CATEGORIES-vervlechting).

## 5. Tussenstand-testbaarheid

- Na G1+G2: `activate_app`+tokens zonder panes — test/app_navigation
  groen; suite-onafhankelijk.
- Na G4: Notes-pane E2E (24/24 smoke-patroon) — vereist G1+G2.
- G5/G6/G7 elk independent testbaar (eigen testfile + smoke).
- G8: test_settings_center eist Settings-route (in G2's
  app_navigation.py) — compatible als G2 eerst gaat.
- G11: conflict_body vereist voor G6's LocaleParityCase — commit
  locale-hunk vóór of samen met G6.
- **Gevaarlijke tussenstand:** G6 zonder G11 → 1 test faalt;
  G8 zonder G2-route → settings-route-test faalt. Beiden opgelost
  door volgorde.

## 6. Verificatie-bewijs (actueel)

- `test/` suite: **380/381** — enige failure = flaky
  `test_connected_notif_sse::test_realtime_active_gates_polling`
  (SSE timing; 13/13 in isolatie — pre-existing, unrelated).
- Focus Pane suites: focus_pane_notes 30, lesson_planner 18,
  teaching_library 26, math_toolbox 13, app_navigation+settings 33 —
  **alle groen**.
- i18n: 2895 keys EN/NL exacte pariteit, 0 missing code-refs;
  i18n-commits `a8112f2`+`6679d38` intact (paar behouden).
- Settings-fix (`tr()` i18n) geverifieerd in smoke 21/21.

## 7. Risico's & onzekerheden

1. **Herkomst van riders in gemengde app-bestanden** — tr()-migratie
   is unscheduled but coherent met i18n-restoration; alternate
   view: die migratie is deel van de "parallelle i18n-workstream" die
   de catalogs produceerde — committing ze in UE-apps is verdedigbaar
   maar moet owner-bekend zijn.
2. **`ui/desktop.py`/`core/app_registry.py` hunk-splits** — namen
   suggestie maar niet tot in detail geverifieerd; split vereist
   `git add -p` + gerichte test.
3. **`apps/settings.py`** — defer is het veilige pad; een
   premature file-commit sleept Tutorials+MarwanAI-strings mee.
4. **`docs/`-bulk** — Hundreds of unrelated docs; alleen
   UE-specifieke docs in G10.
5. **Stray/untracked junk** (`_selftest_*.txt`, `"X`, `math_studio_
   documents.json`, `%TEMP%ggb-host.log`) — nooit committen; overwogen
   om te verwijderen (owner-besluit).
6. **`tools/`-suite is grotendeels andere workstreams** — alleen de
   UE-specifieke tests meencoden; de ~100 andere test_*/tools-* files
   blijven WIP.

## 8. Owner-besluiten vereist

1. **Commit-volgorde + scope per groep** (deze tabel) — goedkeuring.
2. **`apps/settings.py`:** hunk-split-and-commit vs defer (recommend:
   defer tot Tutorials/MarwanAI-gerelateerde WIP is gecommit).
3. **`locales` delta:** conflict_body-only patch vs defer (geo-keys
   zijn user's whiteboard WIP).
4. **i18n-tr()-riders in app-bestanden:** accepteren als deel van
   UE-commits (recommend) of apart i18n-app-migratie committen.
5. **MarwanAI/Animations/GeoGebra/Tutorials/Release/backend:** eigen
   commit-WPs met eigen approvals — NIET in deze UE-run.
6. **Of cumulative `docs/` mee in G10 of apart.

## 9. Stopcriterium

Audit-only opgeleverd. **Geen staging, geen commits.** Wacht op
expliciete owner-goedkeuring per groep (§8) voordat de eerstvolgende
commit-WP start.
