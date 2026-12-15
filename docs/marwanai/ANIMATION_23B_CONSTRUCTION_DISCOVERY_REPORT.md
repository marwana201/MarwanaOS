# ANIMATION_23B — Construction Visualization & Mathematical Discovery

**Status: GO WITH LIMITATIONS — opgeleverd voor owner acceptance.**

WP-23 leverde de constructie-interactie (`construct`) met
`place_point` / `connect` / `place_on` en geometrische constraints.
De owner-review was positief over de stap-logica, M en de
stapfeedback, maar signaleerde twee tekorten:

1. De leerling zag alleen het geplaatste punt — niet de volledige
   meetkundige constructie.
2. De leerling kon de constructie uitvoeren maar begreep niet
   *waarom* elk punt op de middellijn even ver van A en B ligt.

Dit WP herstelt beide zonder een tweede geometry-engine.

---

## 1. Oorzaakanalyse — waarom was de middellijn niet zichtbaar?

De volledige renderketen is nageplozen object voor object:

| Object | Bestaat in state | Ontvangen door renderer | Getekend | Voor leerling zichtbaar |
|---|---|---|---|---|
| A, B, segAB | spec-entities | ja | ja | ja |
| M (student) | `c.points` | ja (extraEntities) | ja | ja |
| Q (student) | `c.points` | ja | ja | ja |
| verbindingslijn | `c.segs` | ja | ja | **deels** — alleen het letterlijke segment M–Q |
| "middellijn" | — | — | — | **nee** — bestond alleen als ghost aan het eind |
| punten op de lijn | `c.points` | ja | ja | ja, maar alleen binnen M–Q |

**Conclusie: geen renderbug.** `extraEntities` mergen correct in
`PreviewDocumentStore.render()` en `CanvasAnimationRenderer` tekent
points/segments/labels/polygons. De oorzaak is **model-armoede**:

- `connect` produceerde alleen het letterlijke segment tussen de
  twee geklikte punten — een korte stub M–Q, geen doortrokken
  lijn.
- `place_on` snapte alleen op díe stub, dus "punten op de
  middellijn" kon alleen binnen M–Q.
- Er bestonden geen declaratieve sposób om afgeleide visuals te
  tonen: segmentsplitsing, oneindige lijn, rechthoekmarkering,
  afstandslijnen of een verplaatsbaar onderzoekspunt.
- De ghost-middellijn verscheen pas ná voltooiing — te laat voor
  discoveries tijdens het proces.
- Er was geen begripscontrole: de eigenschap werd nowhere
  getoetst.

Oplossing: declaratieve visuele helpers + draggable
onderzoekspunten + een predict-begripscontrole — alles binnen het
bestaande interactiemodel.

## 2. Rendererherstel

Geen renderer-wijziging nodig. De missing visuals worden als
**afgeleide entities** in `_builtEntities()` opgebouwd uit de
sessiestaat — de renderer remained onaangeroerd:

- `role:'full'` segmenten (oranje, breder) voor doortrokken
  lijnen.
- `polygon`-entities voor rechthoekmarkeringen (renderer
  ondersteunt dit al).
- `segment`+`label`-paren voor split-delen en meetafstanden.

Alles wordt bij elke `_syncBuilt()` opnieuw berekend — correctness
during drag is automatisch.

## 3. Visuele constructie (nieuw in het stapmodel)

Nieuwe declaratieve stapvelden (allemaal gevalideerd in
`validate_animation_spec`):

| Veld | Stap | Werking |
|---|---|---|
| `show_parts` | place_point | splitst een bestaand segment visueel (AM/MB) met afstandslabels |
| `extend` | connect | trekt de getekende lijn oneindig door (geknipt op bounds) als `full_seg_<id>` |
| `right_angle_at` + `right_angle_with` | connect | rechthoekmarkering in het snijpunt (werkt ook als corner het *midden* van een segment is) |
| `measure` | place_point/place_on | live afstandslijnen + labels naar 1–3 refs |
| `draggable` | place_point/place_on | punt grijpbaar ná `done`; `place_on`-punten glijden over hun doellijn, vrije punten binnen bounds |

Kleurcodering in de referentie:

- **Wit** `segAB` — de uit สมBD opgave.
- **Blauw** getekende verbindingslijn M–Q.
- **Oranje** doortrokken middellijn (`full_seg_lijn`).
- **Groen** ghost-ter vergelijking aan het eind.
- **Teal** AM/MB-deelsegmenten.
- **Violet/groen/roze** PA, PB / RA, RB-afstandslijnen.
- **Roze** rechthoekmarkering.

Nieuwe geometry-helpers in `constructionGeometry.js`:
`clipLineToBounds` (Liang-Barsky voor oneindige lijn) en
`rightAnglePoints` (vierkant-marker). Geen DOM, geen state.

### Draggable-ontwerpbeslissing

Drag-grab werkt **alleen als `construct.done`**. Tijdens actieve
stappen hebben stapacties voorrang — anders zou een klik bij een
drabbel point per ongeluk een sleep starten i.p.v. de gevraagde
stapactie (R plaatsen bij P). De onderzoekfase is bewust
na-voltooiing: construeren → ontdekken → toetsen.

## 4. Wiskundige ontdekking (referentie-animatie)

Nieuwe stapvolgorde in `_loodrechte_middellijn`:

1. **M** — midpoint-check + `show_parts:segAB` → AM en MB direct
   zichtbaar met afstanden.
2. **Q** — niet op AB.
3. **lijn** — connect M–Q, perpendicular-check, `extend:true`,
   `right_angle_at:M`/`with:segAB` → oranje doortrokken middellijn
   + rechthoekmarkering.
4. **P** — `place_on` op `full_seg_lijn`, `measure:[A,B]`,
   `draggable` → PA=PB labels live; student sleept P over de
   lijn en ziet de afstanden constant.
5. **R** — `place_point` met `not_on_segment`-check op de
   middellijn, `measure:[A,B]`, `draggable` → slept R vrij
   rond en ziet RA≠RB.

Wiskundige correctheid: de getekende lijn is per constructie
loodrecht op AB door midpoint M — dus exact de echte
loodrechte middellijn; PA=PB geldt overal op de lijn.

## 5. Begripscontrole

Nieuwe `predict`-interactie `begrip_middellijn` op 9500 ms
(ná de constructie, tijdens hervatte playback):

> "P ligt op de loodrechte middellijn van AB. Wat geldt voor
> PA en PB?"

- **Correct:** "PA = PB" → feedback legt de locus-eigenschap uit.
- **Fout:** "PA > PB" / "PA < PB" → feedback verwijst terug naar
  de sleep-proof op het canvas.
- **"Hangt af van de plek van P"** → hint zonder de oplossing.

De conclusion is nu twee regels onderin de canvas (past binnen
de label-layout-checks):

> *De loodrechte middellijn van AB:*
> *alle punten die even ver van A en B liggen.*

## 6. Didactische kwaliteitsbeoordeling

| Gate | Resultaat |
|---|---|
| `didactic_score` | **100** ("goed"), 0 errors/warnings |
| `outcome_gate` | ok, honest_level `toepassen` |
| `math_check` | geen errors; construct-checks als machine-getoetst |
| `interaction_check` | ok; summary `{construct:1, predict:1}` |

Didactische metadata is uitgebreid: `student_action` (M/Q/lijn +
P slepen + R vergelijken), `expected_discovery` (eigenschap uit
de sleep-proof), `success_criteria` (inclusief correct
begripsantwoord), `common_misconceptions`. De predict-interactie
heeft eigen purpose/discovery/feedback/criteria/misconceptions.

## 7. Testresultaten

- **Python:** `test_math_animation_designs.py` **65/65** (+7
  WP-23B-tests: helpers in spec, `full_seg_`-registratie,
  afwijzingen van measure/draggable/right_angle/show_parts op
  verkeerde staptypes). Animatie-suite **195/195**.
- **JS harness:** **7/7** — `animation-construct-test.js`includes
  de volledige WP-23B-flow: split-entities, `full_seg_lijn`-knip,
  ra-marker, measure-labels, lijn-gebonden drag, vrije drag,
  bounds-klamp, ghost, predict-vuur, undo-guard na done.
- **WebView2 QA:** **31/31 PASS** — zie §8.
- **Regressie WebView2:** gelijkvormig **23/23**, Pythagoras
  **30/30** — drag/predict/choice/slots ongewijzigd.

## 8. WebView2-bewijs

Echte PointerEvents in de echte preview:

- Constructie voltooid in 5 echte klikstappen (`step=5`,
  `resolved=['construct_middellijn']`).
- `extraEntities` bevat aantoonbaar: `cxs_full_seg_lijn`
  (oranje), `cxm_ra_*` (polygon), `cxs_split_M_0/1`,
  `cxm_P_1_A/B`, `cxm_R_A/B`, `cxg_bisector`.
- **P gesleept** van (10,2) naar (10,6): `pY=6.0`.
- **PA = PB blijft gelijk tijdens sleepen**: `PA = 10.0` /
  `PB = 10.0` na verplaatsing (live herberekend).
- Predict-panel verschijnt; correcte keuze "PA = PB" klikbaar.
- 0 JS-fouten.
- Screenshots: `09_construct_done.png`, `10_predict_answer.png`
  in `tools/qa_artifacts/`.

## 9. Regressies

- Alle catalogus-designs ongewijzigd functioneel; alleen de
  middellijn-spec is uitgebreid.
- `predict`/`choice`/`drag` ongewijzigd voor niet-construct
  specs (gelijkvormig 23/23).
- Sliders, afgeleide parameters, scene-chips, label-layout,
  Whiteboard-playback: ongewijzigd (Pythagoras 30/30).
- De generieke predict-QA-sectie slaat construct-specs nu over —
  de predict is daar de begripscontrole die de construct-sectie
  zelf afhandelt; anders zou een forward-seek de construct
  "te vroeg" laten vuren (WP-22-regel).

## 10. Resterende beperkingen

- De onderzoekspunten (P, R) zijn alleen versleepbaar **ná**
  `done` — tijdens lopende stappen hebben stapacties voorrang
  (bewuste keuze tegen shadowing).
- `measure`-labels zijn gebakte tekst per sync — geen
  parameter-binding;LIVE correct tijdens drag omdat `_builtEntities`
  elke sync herbouwt.
- `right_angle_with` vereist dat de corner op beide segmenten
  ligt; Snijpunt-binnen-segment wordt ondersteund, zuivere
  kruising van twee actoren niet als stepped conflict.
- De distance-labels kunnen bij extreme posities overlappen met
  puntlabels — visueel geaccepteerd, geen layout-engine.
- Whiteboard-objecten playback-only (documenteerde WP-22-limit);
  interacties leven in de preview.

## 11. Instructies voor owner acceptance

1. Open MarwanAI → vraag *"animatie over de loodrechte
   middellijn"*.
2. Wacht tot de constructie-prompt verschijnt (±4s in de
   animatie).
3. Volg de 5 stappen: M midden, Q ernaast, verbind M–Q
   (let op oranje doortrokken lijn + rozererechthoek), P op de
   lijn, R erbuiten.
4. **Sleep P over de oranje lijn** — PA en PB blijven gelijk.
   **Sleep R rond** — afstanden worden ongelijk.
5. Beantwoord de begripsvraag "PA = PB".
6. Vergelijk met de groene ghost-middellijn.

**Verwachte leerroute:** zien → zelf plaatsen → zelfsembly Sleepen→
PA=PB constant vs ongelijk→ eigen conclusie formuleren →
begripstoets.

---

*WP-23B is een gerichte fase-2verbetering van WP-23. Fase 3
(Whiteboard-lesgeneratie) is niet gestart. Geen commits/pushes.*
