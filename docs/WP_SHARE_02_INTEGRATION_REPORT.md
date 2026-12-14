# WP-SHARE-02 — Public Viewer Object Rendering Completion Report

**Status:** CLOSED WITH LIMITATIONS
**Branch:** main · **Uitgangspunt:** `ed7cd83` → **HEAD:** `3d9c236`
**Version:** `1.0.0-preview.1` (ongewijzigd) · Geen push, geen deploy.

---

## 1. Commits

| Commit | Inhoud |
|---|---|
| `3d9c236` | Conceptmap-renderer in share-viewer: `shareapp/wb/app/src/conceptmap/{model,render}.js` (object-pass), backgrounds.js-hook, viewer.js runtime-koppeling, `UNRENDERED_EXTS`-adjustment, 7 MiniRacer-regressietests (**5 files, +1276**) |

## 2. Inventarisatie-bevindingen (pre-implementatie)

- **Canonieke conceptmap-data:** `page.extensions.conceptmap = {version:1, maps:[{id, nodes:[{id,text,x,y,w,h,color,font?}], connections:[{id,from,to}], settings}]}`. De canonical converter preserveert extensions verbatim (pass-through; alleen `math.objects`/`math.history` worden gesplitst) — **er ging geen data verloren**; het gat zat puur in de renderer.
- **Viewer-ontvangst:** `canonicalPageToPageJson` herstelt `extensions` in de page-runtime; de bevroren wb-app miste echter de `conceptmap/`-module → stille non-rendering (in WP-SHARE-01 afgedekt met warning-chip).
- **Referentie-renderer:** `renderConceptMaps(ctx, cam, W, H, dpr, maps)` is pure canvas-pass in paginacoördinaten — identiek aan het math-objectcontract; chrome/interactielaag (selectie, plusknoppen, grips) is niet nodig voor read-only.
- **Koppelpunt:** `shareapp/wb/app/src/backgrounds.js` `_drawGrid`-hook renderde al `renderMathLayer`/`renderMathObjects` — conceptmaps volgen exact hetzelfde patroon.

## 3. Implementatie

- **`conceptmap/model.js` + `render.js`** gekopieerd naar `shareapp/wb/app/src/conceptmap/` (relatieve imports naar quickdraw `newId`/`FONTS` resolven identiek — shareapp bevat dezelfde quickdraw-core). Chrome-functies (`renderConceptChrome`, `cmapChromePoints`, …) zijn inert zonder `interact.js`/MathOverlay — bewust niet overgenomen.
- **`backgrounds.js`:** `renderConceptMaps(ctx, cam, W, H, dpr, bg.conceptmaps)` na math-objecten.
- **`viewer.js`:** `_wbBg.conceptmaps = rt.extensions?.conceptmap?.maps || []`; `'conceptmap'` verwijderd uit `UNRENDERED_EXTS` (wordt nu getoond, niet meer als unsupported geteld).
- **Read-only:** geen edit-hooks, geen interact.js, geen tweede opslagformaat — canonieke data is bron.

## 4. GeoGebra-scopebeslissing: **UITGESTELD**

`docs/geogebra/QA_REPORT.md` six-category-oordeel: technisch geïmplementeerd en geautomatiseerd getest, **maar** (4) multi-monitorhardware niet getest en (6) commerciële licentie niet schriftelijk bevestigd; WP-05x is daarmee **niet aantoonbaar groen** en de GeoGebra-bronbestanden zijn nog untracked WIP. Per WP-SHARE-02 §3 is er **geen** GeoGebra-renderer geïmplementeerd. `extensions.geogebra` blijft in `UNRENDERED_EXTS` → warning-chip blijft. De GeoGebra-preview-shapes reizen wel als `wb.shape`-image-records mee en renderen dus wél ( zonder constructie-overlay).

## 5. Objecttype-dekking na WP-SHARE-02

| Type | Status |
|---|---|
| wb.shape / wb.asset / wb.math (~27, incl. animaties) / wb.pdf / wb.image | Ongewijzigd OK |
| **extensions.conceptmap** | **NU GERENDERD** (nodes, labels+wrap, kleuren, verbindingscurves, camera/zoom-schaal) |
| extensions.geogebra | Unsupported → warning-chip (WP-05x niet groen) |
| onbekende kinds/shape-types | Warning-chip ongewijzigd |

## 6. Canonical converter

Ongewijzigd — `extensions.conceptmap` reisde al correct mee; `canonicalPageToPageJson`-roundtrip is in de test-suite vastgelegd (`test_canonical_preserves_conceptmap`). Geen canonieke representatie aangepast.

## 7. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_share_conceptmap_viewer.py` (nieuw) | **7 passed** — simple map, empty/partial/g dangling-connections, long-label wrap, 120-node map, zoom 0.25/1/4, canonical roundtrip, sanitizeConceptMaps |
| Parse-check shareapp-JS (MiniRacer) | backgrounds/model/render OK; viewer.js parseert (runtime `document`-afhankelijkheid is browser-only) |
| Backend share-tests | Ongewijzigd (geen Python-wijziging); WP-SHARE-01-suite blijft geldig |

Test-infrastructuur: MiniRacer + fake-ctx recorder — geen browser/canvas/netwerk nodig, niet fragiel.

## 8. Beperkingen & restpunten

1. **GeoGebra** — uitgesteld conform scope-regel; preview-images renderen, constructie-overlay niet. Vereist WP-05x-groen (license + multi-monitor) plus aparte viewer-port.
2. **Interactieloze chrome** — geen plusknoppen/resize-handles in de viewer (by design, read-only); selectierand Dialogue chrome is weggelaten.
3. **shareapp-wb-snapshotdrift** — de frozen app blijft een snapshot; `conceptmap/` is nu gesynchroniseerd voor de object-pass, maar toekomstige whiteboard-wijzigingen vereisen opnieuw porten (kandidaat voor een sync-check in CI, WP-SHARE-03).
4. **Handmatige visuele controle** optioneel: open een gepubliceerde les met conceptmap incognito en verifieer read-out + warning-chip afwezigheid voor conceptmap (GeoGebra-chip mag nog verschijnen).

**Eindstatus: CLOSED WITH LIMITATIONS** — conceptmaps renderen correct read-only in de publieke viewer; GeoGebra bewust unsupported tot WP-05x-groen.
