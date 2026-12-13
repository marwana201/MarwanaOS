# WP-U-5H — Focus Pane Consolidation & Cross-App Regression Audit

**Date:** 2026-12-13 · **Status:** audit complete · **Result: PASS —
no regressions found; one test strengthened; docs updated**

Scope: prove Notes + Lesson Planner + Teaching Library work reliably
together in the shared Focus Pane (WP-U-5A→U-5G). No new pane apps.

## 1. Git & bronstatus

- HEAD `6679d38` (`fix(i18n): complete localization key coverage`),
  preceded by `a8112f2` (catalog restoration). `origin/main` `7eedca7`.
- ~717 WIP-items in working tree — all preserved; nothing staged,
  committed, pushed or reverted during this audit.
- Sources used: current working-tree files only (no snapshots).

## 2. Integrale pane-controle (real-Tk, cross-app)

Smoke `u5h_smoke.py` — **24/24 PASS** (NL/dark):

| Contole | Resultaat |
|---|---|
| Sequentiële activatie Notes→LP→TL→Notes | PASS — elke activatie switcht `active_app_id` |
| Overschakelen voorgaande content | PASS — vorige host `winfo_exists()==0` voor elke wissel; exact één app actief |
| Pane sluiten/heropenen | PASS — `close()` + heractivatie rebuilt vers |
| `_pane_flush` contract | PASS — Notes+LP hebben `_pane_flush` én `_surface_reload`; TL correct géén `_pane_flush` (geen dirty-state) |
| Pane→window (alle 3) | PASS — `NOTES`, `LESPLANNER`, `LES MATERIAAL` via `window_key`-fallback＋`_app_id`-tag |
| Window→pane ⧉ | PASS — code-verified in alle drie (`desktop.focus_pane`-gate); TL runtime-verified |
| Geen pane-host | PASS — `surface="pane"` degrades naar window-pad zonder crash |
| Builder-failure | PASS — `pane.show()` exception → pane `close()` + window-fallback via registry (injectie-test met raise) |
| Cross-surface storage (TL) | PASS — window-add + pane-toggle op zelfde disk-load: beide records blijven |
| App-wissel flush (Notes autosave) | PASS — `_pane_flush` join persist-thread, geen crash |

Deep-links: Notes (`kind="note"`) en LP (`kind="lesson"`) hebben
launch_kwargs + in-window navigate (bestaande tests); TL is
untargeted-only per route-contract — consistent met WP-U-4.

## 3. Opslagcontracten (bestaande dekking geverifieerd)

| App | Contract | Dekking |
|---|---|---|
| **Notes** | autosave + persist-thread, `_merge_notes` optimistic concurrency, conflict-copies (`__conflict_<stamp>`), delete-beats-update, metadata-only merges | `test_focus_pane_notes.py` MergeNotesCase **11 tests** + autosave-stress (WP-U-5B) — alle PASS |
| **Lesson Planner** | reload-before-write, index-fingerprint met drift/out-of-range abort, duplicate-conflict, `_pane_flush` on close | `test_lesson_planner_pane_foundation.py` **18 tests** — alle PASS |
| **Teaching Library** | reload-before-write, `path`-fingerprint (+namecat legacy fallback), `LibraryConflict`→resync+warn, append-only add | `test_teaching_library_pane.py` **26 tests** — alle PASS |

De drie contracten zijn **bewust verschillend** (merge vs index-reconcile
vs path-reconcile) maar elk correct voor zijn datamodel — geen
gedeelde opslagarchitectuur geïntroduceerd, conform WP.

## 4. Aangepaste assertions — herbeoordeling

`test/test_focus_pane_notes.py` (door WP-U-5G aangepast):

- `test_other_apps_do_not_support_pane` — "Teaching Library" uit de
  negatief-lijst gehaald; Settings/Calculator/Connected/Chat bleven
  negatief. **Verzwakking?** Neen — TL's eigen
  `test_pane_route_registered` dekt de positiewe kant;
  scratch-dekking is igual.
- `test_pane_builder_registry_has_supported_apps` — **versterkt**
  (deze audit): `assertIn`-trio vervangen door exact-set
  `assertEqual(set(_BUILDERS), {Notes, Lesson Planner, Teaching
  Library})` + `_TITLES`-dekking per builder. Vangt nu BOTH removals
  EN onbedoelde toevoegingen af — exakt wat §2 vereist ("één app
  openen laat geen andere achter" + geen scope-creep). Faalt als
  functionaliteit breekt: ja — elke wijziging in de builder-set
  breekt de assert.

## 5. Teaching Library-aandachtspunten — documentatiestatus

Alle vier correct gedocumenteerd in
`docs/UNIFIED_EXPERIENCE_WP_U5G_REPORT.md` §4 + READINESS §6:
hardcoded NL-literals, non-persistente custom categories,
geen add-dedupe, `CTkInputDialog` root-transient. **Geen davon is
een pane-blokkade** — alle cosmetic/pre-existing; geen fixes gedaan
(geen scope-expansie).

## 6. Testresultaten

| Suite | Resultaat |
|---|---|
| `test/test_focus_pane_notes.py` | 30/30 (incl. strengthened set-assertion) |
| `test/test_lesson_planner_pane_foundation.py` | 18/18 |
| `test/test_teaching_library_pane.py` | 26/26 |
| `test/test_app_navigation.py` + `test_settings_center.py` | 33/33 |
| `test/` volledige suite | **368/368 PASS** |
| Cross-app real-Tk smoke | **24/24 PASS** |
| i18n parity | 2895 keys EN/NL, exacte pariteit, 0 missing code-references |

## 7. Bevindingen & reparaties

- **Geen regressies gevonden** in de drie integraties.
- **1 testversterking** (§4) — geen production-code gewijzigd.
- **1 i18n-defect hersteld (WP-U-3 scope, کنار deze audit):**
  `apps/settings.py:2515` `T(f"tutorials_status_{status}")` zocht
  `settings.tutorials_status_*` (ontbrekend) terwijl de.catalogs de
  onprefixed `tutorials_status_*`ー bevat — badge toonde
  title-case fallback. Gefixt naar `tr(...)` — bestaande vertalingen
  hergebruikt, geen nieuwe keys.

## 8. Resterende pane-kandidaten (WP-U-4-classificatie)

| Kandidaat | Classificatie | Advies |
|---|---|---|
| **Math Toolbox** | PANE (phase B) | **Eerstvolgende WP-U-5I-kandidaat** — 122 ln, stateless, nul opslagrisico; perdido het pane-contract net als TL. Let op Calculator-overlap (toolbox=expression bar, Calculator=numpad blijft). |
| **Classroom Timer** | HYBRID | **Defer** — in-memory state: pane-sluiting doodt timer. Vereist shared-state-hook (pane=remote van window) — eigen WP, niet als "simpel" pane behandelen. |
| **Calendar** | HYBRID (phase C) | **Defer tot phase C** — 1098 ln, month grid wil window; agenda-pane pas na A/B-acceptatie. `event`-deep-link bestaat al. |
| Marwana Chat | DEFER | R4H-WIP — niet aanraken. |

Aanbeveling: **WP-U-5I = Math Toolbox** na owner-review van deze audit;
daarna commit-WPs (grootste debt: U-1a→U-5G + connected fix + i18n +
marwanai/animations clusters allemaal uncommitted).

## 9. Git & WIP

HEAD `6679d38`; ~717 WIP-items intact (whiteboard geo, marwanai,
animations, backend-share — alles onaangeroerd). Geen commits,
staging, push. Gewijzigd in deze audit: alleen
`test/test_focus_pane_notes.py` (assertion) + `apps/settings.py`
(1-regel i18n-fix) + deze doc + READINESS.
