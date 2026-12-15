# ANIMATION_23 — Interactive Mathematical Construction

**Status:** opgeleverd voor owner-review · **Scope:** fase 2 (constructie-interacties) · **Datum:** 2026-12

---

## 1. Audit

De WP-22-runtime bood een declaratief interactiemodel
(`spec.interactions`: drag/predict/choice), een pointer-laag in
`animationInteractions.js`, entity-resolutie via
`hooks.state()`, parameter-koppeling via `setParameter` en een
DOM-vrij testbare kern. Wat ontbrak voor échte constructies:

- **Geen geometry-evaluatie** — er waren geen predicaten voor
  "punt is midden", "lijn staat loodrecht" e.d.
- **Geen student-gecreëerde entiteiten** — de renderer kent
  alleen spec-entities; er was geen kanaal om live getekende
  punten/segmenten te tonen.
- **Geen stapsgewijze opbouw** — predict/choice zijn
  eenmalige momentopnames; een constructie is een reeks
  afhankelijke handelingen met trạng-toestand, undo en
  feedback per stap.

Bestaande whiteboard-geometrie (`interact.js`) is canvas-code
voor het bord, niet herbruikbaar als declaratief model — er is
bewust **geen** tweede geometry-engine gebouwd; de nieuwe
predicaten zijn klein, puur en gedeeld getestar.t

## 2. Gekozen architectuur

Eén nieuw interactietype in hetzelfde declaratieve model:

```json
{"id": "construct_middellijn", "type": "construct",
 "at_ms": 4000, "prompt": "...", "bounds": {...},
 "steps": [ {"id": "M", "action": "place_point",
             "instruction": "...", "check": {...},
             "feedback": {"fail": "..."} }, ... ],
 "reveal": {"type": "perp_bisector", "segment": "segAB"}}
```

- **`constructionGeometry.js`** (nieuw, ~120 regels): pure
  predicaten op wereldcoördinaten — `dist`, `midpoint`,
  `distToSegment`, `distToLine`, `angleBetween`,
  `isPerpendicular`, `isParallel`, `closestOnSegment` en
  `evalGeometryCheck(check, resolve)`. Geen DOM, geen state.
- **`animationInteractions.js`**: constructie-sessie
  (`this.construct`) met `points`/`segs`/`counts`/`history`/
  `pending`. Drie acties:
  - `place_point` — klik in `bounds` (geklemd); check per klik,
    live feedback; bij slagen wordt de stap vastgezet.
  - `connect` — twee punten (spec-ankers of zelfgeplaatste punten,
    snap ≤24px) verbinden tot `seg_<stap>`; `must_include`
    eist verplichte eindpunten; herhaald drawen vervangt de
    vorige poging.
  - `place_on` — klik binnen `snap_tol` px van een doel-segment
    → gesnapt punt; `repeats` voor meerdere controlepunten.
- **Rendering:** student-elementen worden als entity-dict
  (`cxp_*`/`cxs_*`) via `hooks.syncBuilt` in
  `store.extraEntities` verzameld en in
  `PreviewDocumentStore.render` bovenop de playback-state
  gemerged. Spec-mutatie: nee.
- **Panel:** `math-construct-panel` — stap-teller, instructie,
  numerieke feedback, knoppen ↶Ongedaan / Reset / Sluiten.
- **Vuren:** net als predict/choice alleen tijdens lopende
  playback (`update(t, playing)`); pauzeert, en `play()` hervat
  na voltooiing. Seek/pauze vuurt nooit.
- **Undo:** stap-niveau — verwijdert alle elementen van de
  doelstap en latere stappen, zet `stepIndex` terug. Reset
  wist alles. Geen listeners-lck: dispose ruimt panel én
  extraEntities.

### Constraint-soorten (declaratief, gevalideerd)

`midpoint`, `equidistant`, `on_segment`, `not_on_segment`,
`perpendicular`, `parallel` — met `points`/`segment`/`segment2`/
`tol`/`tol_deg`. Refs: anker-entiteiten (type `point` /
segment-achtig), producten van **eerdere** stappen
(`place_point` → step-id, `connect` → `seg_<id>`) en `@new`
(het element van de lopende stap). Voorwaartse refs zijn
validatiefouten.

## 3. Didactische integratie

- `interaction_check()`: summaryInclude `construct`; warnings
  bij ontbrekende `purpose`/`expected_discovery`, geen enkele
  getoetste stap, of lege steps.
- `didactic_score()`: constructies tellen mee als actieve
  verwerking (interactions ≠ leeg).
- `math_check()`: elke constructie-check is **machine-getoetst**
  → `proven`; vrije instructie-/feedbacktekst blijft eerlijk
  `unverifiable`.
- `supported_level()`/`_transfer_supported()`: `drag`/`construct`
  tellen als manipulerende interactie → een spec met
  transfervraag + constructie ondersteunt `toepassen`structureel.
- `didactic_check()`: geen "slideshow"- of "geen interactie"-
  warnings meer voor specs met drag/construct.
- Per interactie zijn de zes didactische velden verplicht
  bruikbaar (`purpose`, `student_action`,
  `expected_discovery`, `feedback_strategy`,
  `success_criteria`, `common_misconceptions`).

## 4. Referentie-animatie: loodrechte middellijn

Nieuw catalogus-design `loodrechte_middellijn` (Design #7):

1. Leerling ziet A(2,0), B(18,0) en segment AB.
2. **Stap M** — `place_point`, check `midpoint(M,A,B)`
   tol 0.7; faal-feedback toont MA en MB in decimalen.
3. **Stap Q** — `place_point`, check `not_on_segment(Q,segAB)`.
4. **Stap lijn** — `connect`, `must_include:["M"]`, check
   `perpendicular(@new, segAB, tol_deg:6)`; feedback toont de
   gemeten hoek.
5. **Stap R** — `place_on` op `seg_lijn`, `repeats:3`, check
   `equidistant(P,A,B)` tol 0.9; feedback toont PA/ PB per
   punt — de eigenschap wordt experimenteel ontdekt.
6. `reveal.perp_bisector` tekent na voltooiing de echte
   middellijn als groene ghost ter vergelijking.

Constructie blijft **wiskundig correct**: 학생 kan de
perpendicular-check niet passeren zonder echte 90° (±6°), en de
equidistant-checken betrappen een onnauwkeurige lijn via
meetbare afstandsverschillen.

## 5. Tests

**Python** (`test_math_animation_designs.py`, +13 tests):
- referentie-spec valideert en passeert `outcome_gate` /
  `didactic_score` (80, "goed") / `math_check`;
- afwijzingen: onbekende actie, forward-reference, ongeldige
  constraint-kind, ontbrekende instruction/target, omgekeerde
  bounds, ontbrekende `at_ms`, constructie zonder checks
  (warning), `toepassen`-support via construct+transfer.

**JavaScript** (MiniRacer):
- `construction-geometry-test.js` — alle predicaten en
  `evalGeometryCheck` (inclusief `@new`-refs).
- `animation-construct-test.js` — volledige flow: vuurf-for-
  playing-guard, foute M/Q/verbinding afgewezen met feedback,
  juiste volgorde voltooit, repeats tellen, ghost-reveal,
  undo herstelt stap, reset wist staat.

**Regressie:**
- `test_math_animation_designs.py`: **58/58**
- animatie-suite (gen/engine/preview/studio/whiteboard/
  marwanai_web): **137/137**
- js_harness: **7/7** (waaronder de 3 nieuwe testbestanden)

**WebView2** (`animation_preview_qa.py`, spec =
"animatie over de loodrechte middellijn"): **22/22 PASS**
- construct-panel verschijnt op `at_ms`; echte
  PointerEvent-klikstappen voltooien M→Q→lijn→3 punten;
  `done=true`, `resolved`, ghost `cxg_bisector` in
  `extraEntities`; 0 JS-fouten; screenshots
  `09_construct_done.png` e.a.

## 6. Beperkingen

- **Whiteboard-playback:** `interactions` blijven een
  preview-laag-feature; `animationObject.js` negeert het veld
  (onveranderd, gedocumenteerd).
- **Coördinaten:** student-elementen leven in
  `extraEntities` — ze zijn niet persistente spec-data en
  verschijnen niet in Math-Studio-documenten.
- **Connect-kandidaten:** alleen bestaande punt-entiteiten en
  zelfgeplaatste punten; vrije raster-punten of snappen op
  titik/doorsneden is fase-3-materiaal.
- **place_on** snapt op segment (geklemd), niet op de
  oneindige lijn — bewust conservatief.
- Constraints zijn 2D-Euclidisch; geen congruentie of
  cirkel-constraints in v1 (arquitectuur is uitbreidbaar).
- `common_misconceptions` e.d. zijn strings (validator);
  per-stap didactische velden zijn optioneel.

## 7. Advies voor WP-24

1. **Meetinteracties** (`measure`): live afstanden/hoeken als
   student-entiteiten tonen — hergebruikt `dist`/`angleBetween`.
2. **Meerdere studentsets**: `connect` met >2 punten of
   polygoon-sluiting.
3. **Persistente constructies**: student-elementen optioneel
   in het document opslaan (schema-optie, geen stille mutatie).
4. **Whiteboard-koppeling**: `interactions` ook laten leven in
   `animationObject.js` zodat bord-afspelingen construeren
   kunnen (fase-3Voorwaarde).
5. **Rijkere constraints**: `point_on_circle`, `equal_length`,
   `angle_equals` — vereist entity-type-cirkels in refs.

## 8. Eindoordeel

**GO WITH LIMITATIONS.** De constructie-interactie is
declaratief, gevalideerd (Python), machine-getoetst (JS),
didactisch 게integreerd en in echte WebView2 bewezen
(22/22). De middellijn-referentie laat de leerling de
constructie zelf bouwen terwijl constraints de wiskundige
juistheid bewaken — precies de WP-23-ambitie.
