# WP-U-6D — Central Settings Controlled Commit Execution — Report

**Date:** 2026-12-13 · **Bron:** `docs/UNIFIED_EXPERIENCE_WP_U6C_SETTINGS_AUDIT.md`
**Eindstatus: COMPLETE**

## 1. Preflight (geverifieerd)

- Branch `main`, HEAD voor commit: `c03103c` — exact zoals verwacht.
- Alle 11 WP-U-6B-commits intact (`7cbe0e5`…`c03103c`); i18n-pair
  `a8112f2`/`6679d38` onaangeroerd.
- `apps/settings.py` diff unveranderd (+635/−35, 24 hunks);
  `test/test_settings_center.py` nog untracked; `core/i18n.py`
  onaangeroerd (M, andere workstream).
- Werkwijde van de WP-U-6C-kandidate herbouwd — identieke output
  (2759 regels, alle markers/residue-checks groen).

## 2. Commit

**`aff8f6e` — `feat(settings): WP-U-3 central settings categories + page deep-links`**

2 files, +596/−24:

- `apps/settings.py` — composed blob via `git hash-object -w` +
  `git update-index --cacheinfo` (blob `7cb7d59d`): exact de
  WP-U-6C-geclassificeerde U-3-selectie.
- `test/test_settings_center.py` — nieuw, 196 regels, 11 tests
  (volledig U-3, geen tutorials/marwanai-referenties — geverifieerd).

### Inhoud (U-3)
`page=None`-signatuur, `_ensure_page` lazy-page-refactor,
`_select_valid` + `window._settings_select_page` + `return window`,
`build_general`/`build_account`/`build_connected`, 3 CATEGORIES-
tupels + CATEGORY_ICONS, `_open_feedback`, styling/token-riders
(`FAINT_TEXT`, `DANGER_HOVER(_STRONG)`, `PANEL_ACTIVE_HOVER`).

### Uitgesloten (bleven werkboom-WIP, verified 0 hits in staged diff)
- Tutorials: `build_tutorials`, `_catalog`, 2× `_ttag`, tutorials-
  CATEGORIES-tuple/icon/keywords.
- MarwanAI: `ui_engine` R4f-blok (`apps.marwanai_web`-import).
- Classroom: `classroom_quiet` ×3.
- VLOEIENDHEID F-01: save_motion-convergentie, `minimal`-speed,
  `reduced_motion`-toggle-verwijdering, boot-preserve.
- Dialog-bounds: `clamp_geometry_to_work_area` (+import).
- `core/i18n.py` en alle andere workstreams.

## 3. Validatie (op de exacte staged blobs, clean HEAD-worktree)

| Test | Resultaat |
|---|---|
| `import apps.settings` | OK |
| `test_settings_center` | **11/11 PASS** |
| `test_app_navigation` | **22/22 PASS** |
| Real-Tk smoke (`u3_smoke`, nl/dark) | **7/7 PASS** — window open, 21 nav-knoppen, kind="page" deep-link reuse, untargeted reuse, `_settings_select_page` incl. bad-page degrade |

Staged diff voor commit geïnspecteerd: 19 hunks, 0 hits op
uitgesloten keywords.

## 4. Eindcontrole

- HEAD: **`aff8f6e`** (parent `c03103c`).
- `apps/settings.py` remainder in werkboom: **+235/−11** — exact de
  uitgesloten WIP (tutorials/marwanai/classroom/F-01/clamp).
- `core/i18n.py`: M, onaangeroerd. `locales/*.json`: M (14 geo-keys).
- 678 statusregels; alle parallelle WIP intact —
  `tools/animation_preview_qa.py` (??), `whiteboard/app/src/
  math/objects.js` (M), `apps/geogebra_window.py` + `docs/geogebra/`
  (??, nieuwe gebruiker-WP-05A-edits), backend/Connected/owner/
  release-WIP enz.
- `whiteboard/app/src/main.js`: niet meer modified — de
  `_prefetchPdfImages`-wijziging zit kennelijk al in een eerdere
  commit (`053224c` e.a.); geen van mijn commits raakte dit bestand.
- Geen push, fetch, deploy, tags. Geen amend/reset/stash.

## 5. Resterende WIP (instekenaar-context)

- `apps/settings.py` rest: tutorials/marwanai/classroom/F-01/clamp
  (~235+/−11) — eigen workstreams, latere commits.
- `core/i18n.py` volledige i18n-laag — aparte commit-kandidaat.
- Alle andere WP-U-6B-uitgestelde streams ongewijzigd.

**Gestopt na de lokale commit — awaiting owner review voor push.**
