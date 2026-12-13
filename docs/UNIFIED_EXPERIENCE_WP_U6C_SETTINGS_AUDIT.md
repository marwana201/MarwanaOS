# WP-U-6C — Central Settings Commit Isolation Audit

**Date:** 2026-12-13 · **Scope:** audit + isolatieplan. Geen commits,
geen staging, geen_bestandswijzigingen (alleen dit rapport).
**Basis:** WP-U-3-spec, `UNIFIED_EXPERIENCE_WP_U3_REPORT.md`,
WP-U-6A-plan, WP-U-6B-uitvoering (`c03103c`).

## 1. Git-toestand (geverifieerd)

- Branch `main`, HEAD `c03103c` — de 11 WP-U-6B-commits intact
  (`7cbe0e5`…`c03103c`), i18n-pair `a8112f2`/`6679d38` onaangeroerd.
- 682 statusregels — alle WIP behouden (incl.
  `tools/animation_preview_qa.py`, `whiteboard/app/src/main.js`,
  `apps/geogebra_window.py`-nieuwe WP-05A-edits).
- `apps/settings.py`: **+635/−35, 24 hunks** — ZWAAR gemengd
  (U-3 + Tutorials + MarwanAI R4f + Classroom + VLOEIENDHEID F-01 +
  styling-riders).

## 2. WP-U-3-implementatie reconstructie

Uit `UNIFIED_EXPERIENCE_WP_U3_REPORT.md` + diff-verificatie:

| Onderdeel | Status |
|---|---|
| `open_settings(app, page=None)` signatuur + docstring | Worktree-only (h00) |
| `window._settings_select_page` + `_select_valid` + `return window` | Worktree-only (h23) |
| `_ensure_page` lazy-page-refactor + `_builders`/`_built` | Worktree-only (h22+h04) |
| 3 nieuwe builders `build_general`/`build_account`/`build_connected` | Worktree-only (h21) |
| 3 CATEGORIES-tupels + CATEGORY_ICONS (general/account/connected) | Worktree-only (h21/h22) |
| `_open_feedback` (Home-pagina feedback card, `settings.fb_*`) | Worktree-only (h05/h06) — **U-3** (rapporteert §2 "Over MarwanaOS") |
| Settings-route `kind="page"` in `core/app_navigation.py` | **Reeds gecommit in G2** (`56c6e23`) — `_settings_launch_kwargs`→`{"page":key}`, `_settings_navigate`→`_settings_select_page` |
| `locales/*` `settings.*`-keys (+24) | **Reeds gecommit** in i18n-pair (HEAD-bevat alle `settings.nav_general`, `connected_open`, `nav_tutorials`, `ui_engine*` enz.) |
| `docs/wp_u3/` screenshots | **Reeds gecommit** in G9 (`0abb163`) |
| `test/test_settings_center.py` (nieuw, 11 tests) | Worktree-only (untracked) — **puur U-3** (toetst general/account/connected, signature, locales, config-roundtrip; géén tutorials/marwanai-referenties) |

**Resterende U-3-werk = exact 2 bestanden:** `apps/settings.py`
(geselecteerde hunks) + `test/test_settings_center.py`.

## 3. Hunkclassificatie `apps/settings.py` (24 hunks)

| # | Hunk | Inhoud | Classificatie |
|---|---|---|---|
| h00 | `@@ -9,16` | imports (window_manager+clamp, design-tokens) + `page=None` signatuur | **U-3** (imports deels voor uitgesloten hunks — zie §5) |
| h01 | `@@ -175` | `PANEL_ACTIVE`/`PANEL_ACTIVE_HOVER` token | U-3-adjacent styling rider → **meenemen** |
| h02 | `@@ -211` | `_ttag` nav+window tutorial-targets | **Tutorials — UITSLUITEN** |
| h03 | `@@ -221` | `_ttag2` search tutorial-target | **Tutorials — UITSLUITEN** |
| h04 | `@@ -236` | `_ensure_page(key)` call in select_page | **U-3** |
| h05 | `@@ -318` | `_open_feedback(p)` call | **U-3** |
| h06 | `@@ -328` | `def _open_feedback` (+76) | **U-3** |
| h07 | `@@ -521` | VLOEIENDHEID F-01: save_motion-convergentie, `minimal`-speed, `reduced_motion`-toggle verwijderd, boot-preserve | **VLOEIENDHEID — UITSLUITEN** (G1 committe alleen config-merge; writer-side hoort bij F-01) |
| h08 | `@@ -1238` | `ui_engine` R4f interface-preference (`apps.marwanai_web`) | **MarwanAI — UITSLUITEN** |
| h09 | `@@ -1268` | `nc["classroom_quiet"]` save-regel | **Classroom — UITSLUITEN** |
| h10 | `@@ -1296` | `notif_classroom_quiet` var + `switch_row` | **Classroom — UITSLUITEN** |
| h11–h15 | diverse | `FAINT`→`FAINT_TEXT`, `#28536F`→`PANEL_ACTIVE_HOVER` | U-3-adjacent token riders (zelfde sweep als G1/DS-01) → **meenemen** |
| h16 | `@@ -1745` | `clamp_geometry_to_work_area` release-notes-dialoog | **Dialog-bounds WIP — UITSLUITEN** (1-regelige robustheid; clamp-import valt dan ook weg) |
| h17–h18 | diverse | `FAINT`→`FAINT_TEXT` | **meenemen** (idem h11-15) |
| h19–h20 | diverse | `DANGER_SOFT`/`#4A242E`→`DANGER_HOVER(_STRONG)` | **meenemen** (idem) |
| h21 | `@@ -2295,+418` | **mega-hunk**: `build_tutorials` (~157 ln) + `_catalog` + `build_general`/`build_account`/`build_connected` + CATEGORIES-start | **GEMENGD** — udsnede vereist (zie §4) |
| h22 | `@@ -2322` | CATEGORIES-tail (tutorials-tuple) + CATEGORY_ICONS + `_ensure_page`/`_builders`/`_built` lazy-refactor | **GEMENGD** — udsnede vereist |
| h23 | `@@ -2380` | `_select_valid` + `window._settings_select_page` + `_select_valid(page)` + `return window` | **U-3** |

## 4. Commitbaarheid: **JA — veilig isoleren mogelijk (geverifieerd)**

`apps/settings.py` is niet kern-geïntegreerd maar **append/getableerd**:
destripte blokken zijn contiguous en functioneel autonoom
(lazy `core.tutorials`/`apps.marwanai_web`-imports; closures). Er
is géén onlosmakelijke verweving zoals bij de oude inschatting
"sterk verweven" — de vermeende complexiteit zat in de hunkgrootte
(h21 = +418), niet in semantische coupling.

**Geverifieerde isolatie (candidate build, GEEN staging):**
werkboom-bestand minus 10 removal-regio's → compileert, importeert,
16 categorieën (HEAD's 13 + general/account/connected), nul
residuen (`tutorials`, `marwanai_web`, `ui_engine`, `classroom_quiet`,
`clamp_geometry`) in de candidate.

**Verificatie in clean HEAD-worktree** (`git worktree`, candidate als
`apps/settings.py` + `test_settings_center.py`):
- `import apps.settings` — OK
- `test_settings_center`: **11/11 PASS**
- `test_app_navigation`: **22/22 PASS**
- Real-Tk smoke (aangepaste `u3_smoke.py`, HEAD-i18n-compatible):
  **7/7 PASS** — window open, 21 nav-knoppen, kind="page" deep-link
  reuse, untargeted reuse, `_settings_select_page` incl. bad-page
  degrade (nl/dark).

### Voorgestelde commit (ter uitvoering in een aparte WP)

```
feat(settings): WP-U-3 central settings categories + page deep-links

apps/settings.py (crafted): page param, _settings_select_page,
lazy _ensure_page, build_general/build_account/build_connected,
3 CATEGORIES+icons, _open_feedback, FAINT_TEXT/DANGER token riders.
UITGESLOTEN: build_tutorials+_catalog+_ttag×2+tutorials-CATEGORY/
icon/keywords (tutorials WIP), ui_engine R4f (MarwanAI),
classroom_quiet×3 (classroom WIP), F-01 motion/boot write-path
(VLOEIENDHEID), clamp_geometry (dialog-bounds WIP).
test/test_settings_center.py (nieuw, 11 tests).
```

Crafting-techniek: `git hash-object -w` + `update-index --cacheinfo`
van de geverifieerde candidate (zelfde methode als WP-U-6B).

## 5. Aandachtspunten / risico's

- **`core/i18n.py` is óók uncommitted WIP** (HEAD = 12-regelige stub;
  werkboom = volledige catalog/missing-keys/reload-machinerie). De
  candidate-tested BERUST op HEAD-i18n — `tr()` valt terug op
  title-case bij ontbrekende keys, maar alle `settings.*`-keys staan
  in HEAD-catalogi → correct NL/EN. De geavanceerde i18n-laag is een
  APARTE commit-kandidaat (eigen workstream, buiten U-6C).
- **h00-import:** candidate behield de uitgebreide design-import
  (wordt gebruikt door meenomen-riders) maar revertede de
  window_manager-import naar HEAD (clamp alleen voor h16).
- **`FAINT` blijft geimporteerd** in candidate (unused, onschuldig).
- **Geen locale-wijziging nodig** — alle relevante `settings.*`-keys
  zaten al in HEAD; `nav_tutorials`/`ui_engine*`-keys blijven
  ongebruikt-WIP in de catalogi (pariteit intact, 2895/2895).
- **Tussenstand consistentie:** na de U-3-commit bevat de committed
  settings.py géén tutorials/marwanai/classroom/motion-F01-code;
  werkboom behoudt alles. `activate_app("Settings", kind="page")`
  werkt direct (route was al gecommit).
- **test_settings_center.py** is het ENIGE U-3-testbestand; de
  real-Tk smoke-scripts (`u3_smoke.py`) zijn tooling, niet
  commit-bedoeld.

## 6. Blockers

**Geen.** De sebelumnya veronderstelde "sterke verweving" is bij
hunk-niveau analyse niet-confirmed: alle niet-U-3 blokken zijn
bounded en automatisch detecteerbaar. Wel adresseren: decandidate
moet bij uitvoering opnieuw worden herbouwd EN her-verifieerd
(werkboom kan sindsdien zijn gewijzigd — o.a. lopende
geogebra/conceptmap-WIP van de gebruiker).

## 7. Git-bescherming

Geen staging, geen commits, geen writes naar tracked bestanden.
Alle 682 statusregels intact. Gebruikte methodes: `git diff/show`,
temp-bestanden in `%TEMP%`, twee tijdelijke `git worktree`-checkouts
(verborgen, verwijderd na gebruik — admin-entry gepruned).
