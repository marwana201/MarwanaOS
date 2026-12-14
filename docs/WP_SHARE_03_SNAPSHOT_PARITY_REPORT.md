# WP-SHARE-03 — Whiteboard & Public Viewer Snapshot Parity Report

**Status:** CLOSED
**Branch:** main · **Uitgangspunt:** `42b014f` → **HEAD:** `<commit-hieronder>`
**Version:** `1.0.0-preview.1` (ongewijzigd) · Geen push, geen deploy.

---

## 1. Commits

| Commit | Inhoud |
|---|---|
| `<zie git log>` | `tools/test_share_snapshot_parity.py` — semantische pariteitscontrole (**+9 tests**) + dit rapport |

## 2. Pariteitsstrategie

Gekozen: **semantische contractcontroles** boven bestandsvergelijking. De shareapp is een bewust bevroren, read-only snapshot — bestandsdrift is expected en correct. De controle dwingt af dat *objecttypen, rendererinterfaces en classificaties* niet ongemerkt divergieren:

| Controle | Mechanisme |
|---|---|
| Module-inventaris | elke `whiteboard/app/src/**/*.js` moet in shareapp bestaan of in `ALLOWED_ABSENT` (met reden) — nieuwe modules falen de test |
| Gesynchroniseerde renderers | `conceptmap/{model,render}.js` byte-identiek (pure render-pockets) |
| Object-kinds | canonieke `KIND_*` ⊆ viewer `KNOWN_KINDS` |
| Math-objecten | `OBJECT_TYPES`-sleutelsets witb↔shareapp identiek |
| Extensions | elke `extensions.<key>` geclassificeerd rendered/unsupported — nieuwe types kunnen niet stil verdwijnen |
| Shape-types | `case`-types in beide quickdraw-versies identiek én ⊆ viewer `KNOWN_SHAPE_TYPES` |
| Warning-pad | `unsupportedReport`/`UNRENDERED_EXTS`/'geogebra' intact; 'conceptmap' er correctly uit |
| Integratie | backgrounds.js roept `renderConceptMaps`; viewer.js levert `conceptmaps` |

## 3. Gevonden verschillen (inventarisatie)

- **Module-afwezigheid (allemaal allowlisted):** `geogebra.js` (WP-05x deferred), `share/{shareui,publishflow,i18n}.js` (edit/publish-only), `conceptmap/interact.js` (edit-only).
- **Bestandsdrift (toegestaan, bevroren snapshot):** `main.js`, `math/*` (o.a. animation*), `pdf/images.js`, `persistence.js`, `images.js`, `export.js`, `thumbnails.js`, `history.js`, `archive.js`, `contextmenu.js`, `instruments.js`, `i18n*.js`, quickdraw `editor/index/shapes/ui/css`. Dit is inherent — de viewer wordt niet meebeweept.
- **Objectdekking:** 31 math-types identiek; 8 shape-types identiek; canonical kinds gedekt; extensions `{math,pdf,conceptmap}` rendered, `{geogebra}` unsupported-with-warning.

## 4. Toegevoegde tests

`tools/test_share_snapshot_parity.py` — **9 tests, alle groen**:

1. `test_module_inventory_parity`
2. `test_synced_render_files_identical`
3. `test_canonical_kinds_covered_by_viewer`
4. `test_math_object_types_parity`
5. `test_extensions_classified`
6. `test_shape_types_parity`
7. `test_warning_path_intact`
8. `test_drawgrid_integration`
9. `test_canonical_viewer_files_present`

Plus herhaling van `test_share_conceptmap_viewer.py` (7 tests) — **totaal 16 groen**. Auto-discovered door `tools/run_tests.py` (`test_*.py` glob). Geen browser/netwerk/prod.

## 5. Testresultaten

```
pytest tools/test_share_snapshot_parity.py tools/test_share_conceptmap_viewer.py
→ 16 passed
```

## 6. Gedeelde rendererarchitectuur — advies

**Niet nodig op dit moment.** De pariteitscontrole is de veiligste soluzione: een gedeelde renderer-lib zou de frozen-snapshot-eigenschap (stabiele publieke weergave Onafhankelijk van desktop-WIP) opgeven en een build/publish-keten vereisen. Herbeoordelen alleen als de viewer frequent moet meebewegen met whiteboard-rendering of als duplicatie-contracten breken — de test signaleert dat tijdig.

## 7. Beperkingen

- De controle is **contract-gebaseerd**: nieuwe objecttypen in andere representaties (bv. nieuwe canonical kinds zónder `KIND_*`-const) vereisen dat de conventie wordt nageleefd —-documented in de test.
- `math/*`-drift wordt niet contents-vergeleken; alleen `OBJECT_TYPES`-pariteit. Functionele regressies in gedrifte math-renderers vallen buiten deze WP (viewer is frozen by design; een defect in de snapshot is acceptabel tot een bewuste re-sync).
- GeoGebra blijft excluded (WP-05x niet groen).

**Eindstatus: CLOSED** — pariteitsbewaking operationeel; drift is detecteerbaar en vereist bewuste classificatie.
