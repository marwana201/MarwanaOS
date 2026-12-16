# ANIMATION_23C — Owner Preview Visibility Fix

**Status: READY FOR OWNER ACCEPTANCE — middellijn aantoonbaar
zichtbaar in echte WebView2-pixels.**

WP-23B rapporteerde 31/31 PASS, maar de owner zag in de echte
preview de loodrechte middellijn niet. Dit WP reproduçeerde het
probleem met **pixel-metingen** (niet object-controles) en herstelde
de oorzaak.

---

## 1. Exacte oorzaak

**Render-volgordebug in `_cConnect`** (`animationInteractions.js`):

```js
this._syncBuilt()          // extraEntities:WITHOUT full line
this._renderConstructPanel()
this.hooks.render?.()      // ← canvas geverfd
if (r.ok) {
  this._extendSeg(...)     // full_seg_lijn pas DAARNA in state
  this._addRightAngle(...) // idem
  this._advanceConstruct() // → _syncBuilt(), GEEN render()
}
```

Tijdens de constructie is playback **gepauzeerd**. De
`PreviewDocumentStore`-rAF-loop roept `render()` alleen aan als
`playback.playing === true` — een gepauzeerde animatie verft het
canvas dus **uitsluitend** via expliciete `hooks.render()`-calls.
Daardoor bestonden `cxs_full_seg_lijn` en `cxm_ra_0` wél in
`extraEntities`, maar werden ze **nooit geverfd** tot de volgende
pointer-actie.

Gevolg voor de leerling: op het moment dat de instructie zegt
*"Plaats P op de oranje middellijn"* was die oranje middellijn
onzichtbaar — hij verscheen pas na de P-klik. De didactische
kern stap was daardoor onbruikbaar.

## 2. Waarom WP-23B-tests het probleem niet ontdekten

De WP-23B WebView2-QA controleerde **object-aanwezigheid**:

```js
s.extraEntities.has('cxs_full_seg_lijn')   // → true ✓
```

…en nam screenshots pas **ná** `done` (waar playback was
hervat en rAF weer renderde). Op dat moment was de lijn al
correct geverfd — de stale-frame ervóór was onzichtbaar voor de
test. Object ≠ pixels: precies de verwarring die WP-23C
benoemt.

## 3. Diagnostiek van de renderketen

Nieuw instrument: `tools/animation_construct_pixels_qa.py`
(voortdurend kept — geen tijdelijke diagnostiek). Per stap:

- `extraEntities`-inhoud, `full_seg_lijn`-coördinaten,
  camera/bounds, **render-call-teller** (`window.__rc` wrap
  om `store.render`), en **echte canvas-pixels** via
  `toDataURL` + kleur-histogrammen (oranje `#fb923c`, teal
  `#2dd4bf`, pink `#f472b6`, …).

Meetresultaten (800×480 canvas, world=identity-mapping):

| Moment | rc | orange px | pink px | Diagnose |
|---|---|---|---|---|
| na connect (vóór fix) | 22 | **4** | **0** | objecten in state, **niet geverfd** |
| na P-plaatsing | 23 | 395 | 16 | eerste render mét extension |
| na done + drags | 44–117 | 220–230 | 13–16 | zichtbaar |

Camera:`{x:16.91, y:17.60, z:14.86}`, bounds
`{xmin:-3.48, xmax:23.48, ymin:-15.98, ymax:13.08}`,
`full_seg_lijn = (10,-15.98)→(10,13.08)` — coördinaten,
knipping en camera waren **overal correct**. Het was puur een
ontbrekende paint-call.

## 4. Uitgevoerde reparatie

Twee gerichte edits in `animationInteractions.js`:

1. **`_cConnect`**: `extend`/`right_angle` nu **vóór**
   `_syncBuilt()` + `hooks.render()` — de afgeleide visuals
   worden in dezelfde paint meegetekend. Volgorde:
   extend/angle → sync → panel → render → advance.
2. **`_advanceConstruct`** (non-complete pad): expliciete
   `hooks.render?.()` toegevoegd — elke constructiestaat-
   wijziging wordt nu gegarandeerd gepaint, want rAF staat
   stil tijdens pauze.

Geen renderer-wijziging, geen hardcoded coördinaten, geen
nieuwe types. `_completeConstruct`, `_cPlacePoint`,
`_cPlaceOn`, `_constructUndo`/`Reset`, `_cDragMove` bleken al
correct geordend (render na sync).

## 5. Resultaten van de geometrische tests

- JS harness: **7/7 PASS** (construct-flow onaangetast).
- Python: **87/87** designs+animation, **108/108** rest van de
  animatie-suite — geen regressies.
- Pixel-QA per stap: M-split (teal 301–350 px), Q, connect,
  P, R, drags — alle verwachte kleuren op verwachte plekken.

## 6. Resultaten van de echte WebView2-tests

`animation_construct_pixels_qa.py`: **10/10 PASS**

- **Na connect:** orange=397 px, pink=16 px → de volledige
  middellijn + rechthoekmarkering zijn **direct** zichtbaar.
- **Gedurende alle stappen** (P-plaatsing, R, done): oranje
  lijn blijft staan (220–397 px), teal-split zichtbaar,
  measures en ghost aanwezig.
- **Tijdens drags:** lijn stabiel, geen regressie.
- 0 JS-fouten.
- Screenshots per stap in `tools/qa_artifacts/construct_pixels/`
  (`px_00_start` … `px_08_R_dragged`).

`animation_preview_qa.py` (bestaande suite): **31/31 PASS**
op de middellijn-spec.

## 7. De vier statussen — expliciet uit elkaar

| Status | Waarde |
|---|---|
| Technisch object aanwezig in runtime | ✅ (was dat ook al) |
| Renderopdracht uitgevoerd | ✅ **ná fix** (was ❌ tussen connect en volgende klik) |
| Middellijn zichtbaar in screenshot | ✅ pixel-bewezen (orange≈230–397 px) |
| Middellijn zichtbaar in echte owner-preview | ✅ zelfde codepad (`animation-preview.html` via `MathAnimationPreviewClient` → `PreviewHost`); owner-preview herstart met gefixte JS |

## 8. Regressieresultaten

- Middellijn-spec WebView2: **31/31** + pixel-QA **10/10**
- Gelijkvormig (drag/predict/choice): **23/23** (WP-23C-run)
- Pythagoras: **30/30**
- Python animatie-suite: **195/195**
- js_harness: **7/7**

## 9. Resterende beperkingen

- De pixel-QA dekt de preview-app; de owner-preview opent die
  in de externe browser (`webbrowser.open`) — zelfde code, andere
  windowafmetingen; pixel-dichtheid verschilt maar zichtbaarheid
  is garandeerd omdat render-volgorde nu correct is.
- De fix is SPECIFIEK voor de construct-pad; `drag`/`predict`/
  `choice`-panelen zijn DOM-gebaseerd en waren nooitaffected.
- Geen nieuwe didactische functionaliteit toegevoegd (scope).

## 10. Instructies voor owner acceptance

1. De owner-preview is herstart met de gefixte code —
   **sluit een eventueel open oude preview-tab** en gebruik de
   nieuwe.
2. Vraag *"animatie over de loodrechte middellijn"* → preview.
3. Doorloop de 5 stappen. **Direct na het verbinden van M–Q
   moet de oranje doortrokken middellijn + roze rechthoek
   zichtbaar zijn** — nog vóórdat P wordt geplaatst.
4. Sleep P over de oranje lijn: PA = PB blijft gelijk.
   Sleep R erbuiten: afstanden ongelijk.
5. Beantwoord de begripsvraag.

**Acceptatiecriterium behaald:** de middellijn is niet alleen
een object in de runtime — hij wordt aantoonbaar geverfd op het
canvas op het moment dat de leerling hem nodig heeft.
