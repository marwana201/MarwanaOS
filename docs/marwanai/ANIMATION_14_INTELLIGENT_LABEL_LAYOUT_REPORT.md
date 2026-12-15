# ANIMATION_14 — Intelligent Label Layout & Collision Resolution

**Status:** GO WITH LIMITATIONS — awaiting owner review
**Scope:** `whiteboard/app/src/math/animationRenderer.js`, `tools/animation_preview_qa.py`
**Basis:** WP-12 (echte tweens) + WP-13 (twee-pass layout) behouden.

---

## 1. Audit van het resterende probleem

Met een live WebView2-probe (`tools/_wp14_probe.py`) op de
igualvormig-spec werd `renderer.lastLayout` uitgelezen op de
eindframe (direct seek, zonder afspeel-historie). Gevonden:

- **Label-label-overlap was reëel:** de concludeformule
  `Gelijkvormig ⇔ …` (bbox 522×27 px) zat op y≈82–109 en overlappende
  de rij `Denk na: welke zijden schalen mee?` (y≈86–113).
- **Oorzaak analyse:**
  - De canvas is 800×480. De formule is 522 px breed — er is geen
    horizontale band van ~27 px vrij tussen de gestapelde
    tekstregels (rijpitch ≈ 48 px, labelhoogte ≈ 27 px → gauche
    gaten van ~21 px).
  - De WP-13-kandidaten waren begrensd tot 8 vaste offsets op
    ≤ ~40 px van de anker. De "stille zones" (onderrand y≈420–476,
    bovenzone y≈4–35) waren **onbereikbaar** — de ring bestond
    simpelweg niet.
  - Candidates werden gescoord op de **ongeclampte** box: een
    kandidaat die na clamp perfect in de stille zone valt, kreeg
    `inb=1` (1e6 straf) en viel af.
- **Label-geometrie:** WP-13 meet(te) geen dekking. Label `c = 10`
  stond midden in de grote driehoek.
- **Pad-afhankelijkheid:** `_prevLabels` ontbrak → een directe seek
  naar de eindframe kon een andere layout geven dan sequentieel
  afspelen (owner-review vs. QA-pad).

Onderscheid uit de opdracht:

| Type | Bevinding |
|---|---|
| label-label | ja — concludeformule vs. denkregel (zie boven) |
| label-formule | idem (formula-kind valt in dezelfde pass) |
| label-geometrie | ja — `c = 10` midden in driehoek; niet gemeten |
| tween-only | pool — kaders clustering rond slider-uiteinden |
| tekstlengte | formule 522 px — breedte is reëel, geen bug |

## 2. Implementatie (`animationRenderer.js`)

### 2.1 Candidate-generatie (bepaald, ~120 per label)

1. **Vorige frame-offset** (stabiliteit, eerste kandidaat).
2. **9 lokale varianten** (links/rechts/ boven/onder/centraal,
   als WP-13 plus 2 extra diagonalen).
3. **Ring rond de anker** met dynamische straal
   `gap = th + 9·dpr`, stralen `{1, 1.8, 2.7, 3.6, 5, 6.5, 8, 10, 12}×gap`
   × 12 hoeken — de stralen 8–12× (~250–370 px) reiken de
   onder-/bovenrand-stille zones.
4. **Rechter-uitlijn ring** (12 stuks, straal `gap`) voor
   smalle labels die links van de anker passen.

### 2.2 Scoring (deterministisch)

Per kandidaat, op de **geclampte** box:

```
score = outside·1e6 + labelOverlap·1e4 + inkCover·4000 + dist − prevBonus(250)
```

- `outside`: box na clamp niet binnen 4 px-marge.
- `labelOverlap`: intersect met reeds geplaatste bbox (+2 px pad).
- `inkCover`: fraction pixels met alpha>100 in de box —
  **echte geometrie-dekking** (zie 2.3).
- `dist`: Manhattan-afstand van de anker (voorkeur nabije plek).
- `prevBonus`: kleine bonus voor de vorige frame-positie —
  stabiliteit zonder collisions te overrulen (250 ≪ 1e4).

Top-20 kandidaten op cheap-score → coverage-meting → beste score.
Bij gelijkspel wint de kleinste verplaatsing.

### 2.3 Ink-bitmap (echte geometrie-collision)

Na de geometrie-pass, vóór de tekst-pass:

- `ctx.canvas` wordt éénmaal per frame via `drawImage` geschaald
  naar een ¼-res offscreen (200×120) en uitgelezen
  (`getImageData`, ~96 KB — geen full-frame readback per frame).
- `_inkCoverage(box)` telt alpha>100-pixels in de box.
- **Drempel 100:** vlakken worden met `globalAlpha=.18` getekend
  (~alpha 46) en tellen dus níet mee als "te bedekken" geometrie;
  lijnen, stippen en randen (alpha≈255) wel. Dit voorkomt valsen
  alarmen zoals labels die een riveelgevuld vierkant doorsnijden.

### 2.4 Stabiliteit

`_prevLabels: Map(id → {dx,dy,align})` — de gekozen offset t.o.v.
de anker wordt bewaard en als eerste kandidaat + bonus injecteerd.
Labels Springen niet meer links-rechts bij successive frames;
collisions gaan altijd voor op stabiliteit.

### 2.5 Fallback

Als alle ~120 kandidaten overlappen of buiten vallen: de laagste
score wint alsnog (overlap<outside<ver). Text wordt **nooit**
stilletjes weggelaten — `lastLayout` expose `cover` per box
voor QA. Er is geen spec in de huidige designs die de fallback
necessiteit aantoont; de stille-zone-ring vangt de echte gevallen.

## 3. Gewijzigde bestanden

- `whiteboard/app/src/math/animationRenderer.js` — herschreven
  `_drawTextBlock` + `_ensureInk`/`_inkCoverage` (~120 regels).
  Geldt voor preview én whiteboard-playback (zelfde renderer).
- `tools/animation_preview_qa.py` — per-frame labelscan over
  alle tween-kwartielen + begin/eind; nieuwe checks
  `labels clean across frames` en `geometry coverage bounded`.
- `tools/_wp14_probe.py` — tijdelijke diagnose-probe (behouden
  als reproduceerbaar instrument).

Geen wijzigingen aan specs, runtime, engine of preview-app —
WP-12-tweens en WP-13-basis onaangeroerd.

## 4. Testresultaten (echte WebView2)

| Spec | Check | Resultaat |
|---|---|---|
| gelijkvormig | 18/18 PASS | 10 frames gescand: **0 overlap, 0 outside**, max ink-cover **0.00**, 17 labels |
| Pythagoras | 30/30 PASS | 8 frames: 0/0, max cover **0.07** |
| Oppervlakte/omtrek | 18/18 PASS | 8 frames: 0/0, max cover **0.02** |
| js_harness | 4/4 PASS | (`document` afwezig → ink-pad offline uit, WP-13-gedrag) |
| Python animatie-tests | **152/152 PASS** | 9 testbestanden |
| Math Studio GUI | zie §5 | unittest/pytest suite |

Screenshots (in `tools/qa_artifacts/animation_preview/`):
`01_initial_t0`, `02_generic_param`, `04c_motion_mid`,
`04d_label_layout`, `04e_mid_animation`, `05_labels_endstate`.

### Concreet verschil (gelijkvormig, eindframe)

| Label | WP-13 | WP-14 |
|---|---|---|
| concludeformule | y≈82–109, **overlapt denkregel** | y≈4–31, top-stille zone, 0 overlap |
| `c = 10` | midden in driehoek | naast schuin, cover 0 |
| alle 17 labels | 0 overlap (QA-pad), overlap op direct-seek-pad | 0 overlap op **beide** paden |

## 5. Bekende beperkingen

- **Pad-afhankelijkheid blijft in principe bestaan** via de
  prev-bonus (250). In de praktijk alleen relevant bij exacte
  score-gelijkstand; determinisme per frame is gewaarborgd,
  layout over tijd is "sticky" (bewust, voor stabiliteit).
- Ink-bitmap is ¼-res → dekking is een schatting op ~4 px-raster;
  zeer dunne diagonalen kunnen net tussen Samples vallen.
- `cover`-drempel 0.6 in QA is een alarmgrens, geen harde eis —
  vertex-labels mogen een stip huesen.
- Geen compact-presentatie-mode (tekens verkorten) geïmplementeerd:
  met ~120 kandidaten + stille zones was die niet nodig voor de
  huidige designs. Bij toekomstige specs met >25 labels kan dit
  alsnog relevant worden.
- GUI-suite: Python-only regressie (renderer is JS); de
  whiteboard-playback gebruikt dezelfde renderer-class — visueel
  동일, functioneel onaangeroerd.

## 6. Oordeel

**GO WITH LIMITATIONS.** De owner-geobserveerde overlap
(concludeformule op denkregel) is gereproduceerd, oorzaakt en
structureel opgelost: ruimere candidate-ruimte, echte
pixel-gebaseerde geometrie-collision, gecorrigeerde clamp-score
en frame-stabiliteit. Per-frame meting over 8–10 frames per spec
ton 0 label-label-overlaps en 0 labels buiten canvas; maximale
geometrie-dekking 0.07 (Pythagoras,_randpixel) respectievelijk
0.00 (gelijkvormig). Visuele acceptatie door owner staat nog
uit — de screenshots staan klaar in `tools/qa_artifacts/`.
