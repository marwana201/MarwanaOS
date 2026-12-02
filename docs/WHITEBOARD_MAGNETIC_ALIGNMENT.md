# Whiteboard 3.0 — Magnetic Alignment: Acceptatie & Freeze

**Status: ACCEPTED — IMPLEMENTATION COMPLETE**

Datum: 2026-02 · Scope: `whiteboard/` webapp (geïntegreerd in
MarwanaOS via pywebview). Dit document sluit de magnetische
uitlijningsfase definitief af. Er is **geen productcode**
gewijzigd in de freeze-fase; alleen documentatie.

## 1. Architectuur

Magnetisch uitlijnen is onderverdeeld in drie lagen:

```
Quickdraw-editor (vendor, hooks only)
   │  editor.snap.resolve(pagePt, opts) / editor.snap.end()
   ▼
SnapBridge (app/src/snap-bridge.js)
   │  gate-logica,rasterdetectie, scene-cache per gesture,
   │  visuals → mathOverlay._qdSnap
   ▼
snap.js + math/snap.js (unified resolver)
      passes: punten → H/V-assen → rasterpunten → 15°-hoek
```

- De resolver is **unified**: math-objecten en Quickdraw-shapes
  worden genormaliseerd naar paginacoördinaten (`'q:'`-id-prefix
  voorkomt domein-botsingen). Afstanden in CSS-px → zoom-invariant.
- De bridge bouwt scene-data **maximaal één keer per gesture**
  (cache-key: session + camera + viewSize + pagina).
- Visuals lopen via `onVisuals` → `mathOverlay._qdSnap` → overlay-
  canvas (stippellijnen + Snap-punt + contextlabel). Werkt ook
  als math-modus `'none'` is — QD-interacties hebben een eigen laag.
- Self-exclusion: versleepde objecten (incl. Alt-copies en
  multi-selectie) zijn uitgesloten als snap-doel.

## 2. Twee regimes

| Regime | Activering | Werking |
|---|---|---|
| **Lijnuitlijning — ALTIJD** | `opts.always` in editor-hooks: line/arrow create, translate van alleen-lijnen-selectie, start/end-handles | Onafhankelijk van raster, snap-setting en math-config. Snapt op objectranden/-middens/-hoeken, lijn-endpoints, H/V-assen en (indien actief) raster. |
| **Object-magnetisme** | `mathConfig.snap === true` **of** actief `grid`/`dots`-patroon (page-level of doc-`settings.grid` via `effectivePattern`) | Bedient geo/text/note/image e.a..translate en geo-create. Spacing-keten: `page.background.spacing` → `doc.settings.gridSpacing` → patroon-default. |

Patronen `axes`, `axes-numbered`, `iso`, `numberline` leveren **geen**
raster-snapping (alleen `grid`/`dots` zijn `GRID_KINDS`).

## 3. Ondersteunde objecttypen

- **Altijd**: `line`, `arrow` (create, translate, start/end-handles;
  bend-handle is geen snap-punt).
- **Via regime 2**: `geo` (rectangle, square, circle, ellipse,
  triangle, polygon), `text`, `note`, `image` en overige QD-shapes
  bij translate; `geo` bij create-sleep.
- **Buiten scope (bewust)**: freehand `draw`/`highlight`,
  `_dragResize`, `_dragRotate` — geen snap-hooks (bestaand ontwerp).

## 4. Besturing

- **Ctrl** (vast durante sleep): tijdelijke bypass → resolver
  returned `null`, visuals gewist; snap hervat direct bij loslaten.
- **Shift**: 15°-hoekbeperking voor lijnachtigen; asvergrendeling
  bij translate. Shift wint bij conflicten — snaps die de
  hoekbeperking breken worden verworpen.
- **Alt**: copy-drag; origineel én kopieën uitgesloten als doel.
- Touch en pen werken via dezelfde pointer-codepath.

## 5. Acceptatietests uitgevoerd

**Handmatig (echte applicatie, CDP-gestuurde PointerEvents):
27/27 PASS**

- A: lijn-snap (corner, H-, V-as, pijl) + overlay-visuals + cleanup
- B: Ctrl-bypass en mid-gesture hervatten
- C: Shift 15° en Shift+Ctrl-combinatie
- D: grid-fine/dots/blank-regime voor rects, lijn blijft snappen
- E: lijn-translate, rect object-snap, start/end-handles,
  gemengde selectie, self-exclusie
- F: touch-pointer, pen-pointer, pinch-zoom (z 1→3) + snapcorrectheid

**Geautomatiseerd: ~970 assertions, 0 failures**

| Suite | Resultaat |
|---|---|
| snap-always (nieuw, 28 tests) | 28/28 |
| snap-qd | 105/105 |
| snap-scene | 52/52 |
| math-snap | 39/39 |
| select-unified | 85/85 |
| history-keys/unified/mixed/mixed-ops | 31/56/40/37 |
| archive / archive-compat | 33/33 / 46/46 |
| ux-b / ux-c | 32/32 / 36/36 |
| math-integration/formula/func/geom/measure | 35/32/46/59/44 |
| test.html (hoofdsuite) | 234/234 |

De 28 `snap-always`-regressietests
(`app/test/snap-always.{html,js}`) dekken: always-lijnsnapping,
object-gate, doc-grid fallback, gridSpacing, zoom, visuals,
pointercancel, lesmodus en documentroundtrip.

## 6. Gewijzigde bestanden (implementatiefase)

- `app/src/snap-bridge.js` — snap-gate herschreven
  (`always`/`cfg.snap`/raster), `_bgPattern` met
  `effectivePattern`-fallback, spacing-keten page→doc→patroon.
- `quickdraw/packages/core/src/editor.js` — `always:true` in
  `_dragLineish`, `_dragHandle`, `_dragTranslate` (`ss.lineOnly`).
- `app/src/main.js` — `getDocSettings`-hook.
- `app/test/snap-always.{html,js}` — nieuwe regressiesuite.
- `app/test/test.js`, `app/test/archive-compat-test.js` —
  grid-default-asserties bijgewerkt (`grid-coarse`→`blank`,
  conform eerdere productdefault-wijziging).

## 7. Resterende hardwarevalidatie — NOT TESTED

Fysieke digiboard-hardware is **niet** gevalideerd. Open handmatige
controles:

- Echte vingerinvoer op het digiboard.
- Echte stylusinvoer (druk/helling).
- Palmcontact tijdens schrijven.
- Gelijktijdige aanrakingen in de praktijk.
- Praktische beoordeling van snap-tolerantie (10 CSS-px default) en
  zichtbaarheid van hulplijnen op het bord.

De pointer-codepaden zijn via synthetische `pointerType:'touch'`
en `'pen'`-events aangetoond; tactiele ergonomie vergt het echte
apparaat.

## 8. Vaste boundaries

`.mwbd`-formaat ongewijzigd; geen refactors; geen toolbar-
wijzigingen; Quickdraw-hooks en math-snap-engine onaangeroerd in
deze fase. Bij een aantoonbaar defect: alleen dat defect fixen +
gerichte regressietest toevoegen.
