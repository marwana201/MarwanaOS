# WP-MARWANAI-ANIMATION-13 — Text Layout, Label Positioning & Visual Readability

Datum: 2026-02-14. Scope: label-/tekstlayout in de preview- en
whiteboard-renderer. WP-12-beweging volledig behouden; geen
nieuwe engine, interactietypes of scene-herontwerp.

---

## 1. Audit — oorzaken

**Renderer** (`whiteboard/app/src/math/animationRenderer.js`,
voorheen 47 regels): labels werden één-voor-één direct op het
ankerpunt getekend — `fillText` links uitgelijnd, baseline op de
anker-y, font `clamp(11,30, 1.4·z)`. Er was:

- **Geen bounds-check** → labels op ankers buiten/ rand van de
  camera-bounds (bijv. `len_a` op x=-3.6, `formula` op y=-11.4,
  `think1` op y=-6.9) vielen deels buiten het canvas als de
  fitBounds-camera krapODER was dan de tekst breed.
- **Geen overlap-resolutie** → `len_*`-labels, `ratio_all`,
  `opd`, `miss` en `formula` konden over elkaar en over de
  driehoeken heen vallen.
- **Geen meetkunde** → `ctx.measureText` werd nooit aangeroepen;
  de renderer wist niet hoe breed tekst was.
- Labels schaadden al wél mee met zoom (`1.4·z`, clamp 11–30px) —
  dat was correct en is behouden.

**Laag-indeling:** de problemen zaten volledig in
*schermcoördinaten* (ná camera-transform), niet in wereldcoords
of parameter-bindingen — die waren correct (WP-11/12).
`CanvasAnimationRenderer` wordt zowel door de preview
(`animationPreviewApp.js`) als door whiteboard-playback
(`animationObject.js`) gebruikt → één fix dekt beide.

## 2. Implementatie — layout-pass

`_drawTextBlock` in `animationRenderer.js`:

1. **Twee passes:** eerst alle geometrie, dan alle
   `label`/`formula`-entities (matrix/vector/etc. ongewijzigd
   via `renderAdvanced2D`).
2. **Meten:** `ctx.measureText` → echte breedte; hoogte
   `px·1.25`; bbox t.o.v. anker meegegeven.
3. **8 kandidaten** per label: origineel (links van anker),
   rechts uitgelijnd, boven, gecentreerd boven, gecentreerd,
   onder, rechts-boven,(offset). Scoring: (a) binnen canvas met
   4px-marge, (b) geen overlap met reeds geplaatste labels
   (2px tolerantie), (c) minimale verplaatsing. First-fit-break
   bij een perfecte plek → deterministisch, geen willekeur.
4. **Noodval-clamp** in canvas als geen kandidaat past;
   `textAlign` left/right/center past bij de kandidaat.
5. **`lastLayout`**： finale bboxes per frame voor QA.

Labels bewegen mee met parameters omdat hun *ankers*
parameter-gebonden zijn — de layout herberekent elke frame
opnieuw (60fps durante tweens).

## 3. Gewijzigde bestanden

- `whiteboard/app/src/math/animationRenderer.js` — layout-pass
  (enige renderer-wijziging).
- `tools/animation_preview_qa.py` — layout-checks +
  endstate-seek dynamisch (`duration-200` i.p.v. vaste 8950).

Geen Python-wijzigingen; geen spec-wijzigingen; geen
ontwerp-wijzigingen.

## 4. Dynamische tests (echte WebView2)

| Spec | Checks |
|---|---|
| gelijkvormig (k-sweeps 0.35/0.92/@user) | **16/16** — 17 labels op eindframe, 0 outside, 0 overlaps |
| Pythagoras (a/b-sliders + sweep) | **28/28** — 7 labels, 0/0 |
| Oppervlakte vs omtrek (h-sweep) | **16/16** — 5 labels, 0/0 |

Layout-check meet de échte `lastLayout` van de gerenderde
frame: bbox-buiten-canvas en pairwise overlap geteld.
Parameters/scrollen herberekenen de layout live elke frame
(`syncPlaybackParams` uit WP-12 ongewijzigd). Verschillende
venstergroottes: de
canvas-backing is vast 800×480; CSS schaalt mee — layout werkt
in backing-pixels en is venster-onafhankelijk (kleine canvas =
CSS-schaal, geen herlayout nodig).

## 5. Beperkingen

- **Label-vs-geometrie**: overlap van tekst met *lijnen/vlakken*
  wordt niet expliciet vermeden — de halo (donkere stroke) houdt
  leesbaarheid; geometrie heeft prioriteit qua tekenvolgorde.
  Candidates die over het midden van de figuur vallen worden
  niet gestraft — bewuste keuze (minder "verborgen" labels).
- Venstergrootte verandert de layout niet (backing canvas vast);
  bij extreme aspect-ratio's kan CSS-schaling tekst reliëf.
- `matrix`/advanced2D-tekst valt buiten de layout-pass.
- Label-prioriteit = spec-volgorde; geen expliciet
  "belangrijkste-eerst"-gewicht.

## 6. Testresultaten

- js_harness: **4/4** (mock-ctx zonder `.canvas` afgevangen —
  fallback 800×480).
- Python-regressie: **269/269** (ongewijzigd).
- WebView2 QA: gelijkvormig **16/16**, Pythagoras **28/28**,
  oppervlakte **16/16** — inclusief nieuwe
  `labels inside canvas` + `no label overlap` checks.
- GUI Math Studio: JS-only wijziging — suite niet opnieuw
  gedraaid (vorige run 53/53, geen Python-delta).

## 7. Screenshots

`tools/qa_artifacts/animation_preview/`: `04d_label_layout.png`
(eindframe met layout), `04c_motion_mid.png` (mid-sweep),
`05_labels_endstate.png`, `01_initial_t0.png`.

## 8. Eindoordeel

**GO WITH LIMITATIONS** — tekst is aantoonbaar binnen canvas en
overlap-vrij op alle geteste specs en tidstippen;-label-dichtbij-
geometrie blijft een visuele afweging (halo i.p.v. harde
vermijding). Owner-review van de live preview
(gelijkvormige driehoeken) staat open.
