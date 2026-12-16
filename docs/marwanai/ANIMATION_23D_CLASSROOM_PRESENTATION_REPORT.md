# WP-MARWANAI-ANIMATION-23D — Classroom Presentation Quality & Intelligent Visual Communication

**Status: READY FOR OWNER ACCEPTANCE**
**Scope:** fase 2 — geen WP-24, geen fase 3, geen nieuwe interactietypen.

---

## 1. Analyse van de oorspronkelijke visuele chaos

De WP-23C-owner zag aan het eind van de constructie een scherm
met ~25 objecten tegelijk: A, B, AB, M, Q, P, R, seg_lijn,
full_seg_lijn, AM/MB-split + labels, een rechthoekmarker,
vier afstandslijnen met vier labels, de ghost-middellijn en
meerdere tekstregels. Drie oorzaken:

1. **Wiskundig foutieve meetwaarden.** De owner zag `MA = 7,5`
   en `MB = 8,5`, `PA = 9,1` en `PB = 9,4`. De midpoint-check
   (`tol: 0.7`) en perpendicular-check (`tol_deg: 6`) laten
   *bijna*-oplossingen slagen, maar de getoonde objecten behielden
   de onnauwkeurige tekening — de labels claimden iets dat de
   geometrie niet waarmaakte. Voor een klas is dat fataal:
   "de middellijn" maar PA ≠ PB.
2. **Ghost-reveal als modder.** De `reveal`-ghost tekende de
   *echte* middellijn exact bovenop de studentlijn — twee
   samenvallende lijnen in verschillende kleuren.
3. **Geen expliciet presentatiemodel.** Er was geen declaratieve
   plaats waar MarwanAI vastlegt *welke* communicatielaag per
   leermoment past; tekst, beeld en Q&A werden impliciet door de
   spec-ontwerper gekozen.

## 2. Ontwerpregels voor klassikaal gebruik

De animatie ondersteunt de docent; zij concurreert niet om
.aandacht:

- Toon alleen wat het huidige leermoment nodig heeft.
- Tekst is auxiliar; het beeld is de les.
- Q&A alleen als actieve denkactiviteit didactisch rendeert.
- Meetwaarden moeten exact zijn — een klas rekent mee.
- Replay is een first-class PAD, geen bijwerking.

## 3. Implementatie van progressive disclosure

Geen nieuw rendersysteem: disclosure gebeurt via de bestaande
mechanismen, nu correct aangestuurd:

- **Constructiestappen** tonen alleen de objecten van de
  lopende stap plus de afgeronde constructie (bestaand
  WP-23/23B-gedrag, nu pixel-geverifieerd).
- **Ghost verwijderd** uit de referentie — deconstraints
  garanderen correctheid; de oranje lijn ís het bewijs.
- **`snap_exact`** (nieuw, declaratief): op een geslaagde
  `midpoint`-check snapt het punt exact op midpoint(A,B);
  op een geslaagde `perpendicular`-check roteert het
  verbindingssegment exact 90° om het scharnierpunt
  (het endpoint op de referentielijn). De student ervaart
  "het klopt" — de classroom-ziet exacte waarden.
- **Meetwaarden** PA/PB (op de lijn) en RA/RB (erbuiten)
  blijven bewust *tegelijk* zichtbaar: dat is moment 5 van
  het leerpad (vergelijking), geen ruis.

## 4. Intelligent Visual Communication Engine

Nieuw declaratief spec-veld **`presentation`**
(`core/math_animation.py` gevalideerd, runtime-neutraal):

```json
"presentation": {
  "default": "visual" | "visual_text" | "visual_qa" | "visual_explain",
  "rationale": "waarom deze vorm",
  "moments": [{"at_ms": 4000, "mode": "visual_qa", "note": "..."}]
}
```

- **`visual`** — uitsluitend beeld/beweging.
- **`visual_text`** — beeld + korte functionele tekst
  (labels, conclusion).
- **`visual_qa`** — beeld + denk-/keuzevraag; vereist een
  interactie (predict/choice/construct/drag) in de buurt.
- **`visual_explain`** — beeld + bondsredenering.

MarwanAI kiest per moment; het model is metadata + validatie +
gates, geen tweede engine. `presentation_check()` in
`math_animation_designs` waarschuwt semantisch (bv.
`visual_qa`-moment zonder interactie, `visual`-default met
heavy tekstlast); `didactic_check`/`didactic_report` nemen de
waarschuwingen mee. De AI-spec-prompt
(`_AI_SPEC_PROMPT`) vraagt het veld nu ook op.

### Gekozen vormen per catalogusdesign

| Design | default | Momenten |
|---|---|---|
| pythagoras_areas | visual_text | visual → visual_text → visual_text |
| pythagoras_klassiek | visual_text | visual → visual_text → visual |
| gelijkvormig | visual_qa | visual → visual_qa (drag) → visual_qa (predict) → visual_qa (choice) |
| oppervlakte_vs_omtrek | visual_text | visual → visual_text |
| functie_lineair | visual_text | visual → visual_text → visual_text |
| functie_kwadratisch | idem | idem |
| loodrechte_middellijn | visual_qa | visual → visual_qa (construct) → visual (PA=PB-bewijs) → visual_qa (predict) |

## 5. Replay- en resetimplementatie

Eén consistente resetstrategie (`PreviewDocumentStore`):

- **`stop`** → `_fullReset()`: `playback.stop()` (positie 0),
  `runtime.resetParameters()` (nieuwe runtime-methode — alle
  params + afgeleiden terug naar spec-defaults), alle
  `resetHooks` (interacties), dan render.
- **`play` op het einde** → `_maybeReplayReset()` detecteert
  `position >= duration` en doet dezelfde reset vóór het
  afspelen — "Replay" is dus identiek aan "Stop → Play".
- **`AnimationInteractions.reset()`** wist: construct-sessie,
  `resolved`/`fired`, panels, `extraEntities`, drag-state —
  de spec zelf muteert nooit.
- Geen dubbele objecten: `extraEntities` wordt vervangen,
  niet geaccumuleerd (pixel- en object-geverifieerd).

Getest in échte WebView2: na volledige constructie +
begripsvraag → `stop` geeft `pos=0, built=0, construct=False,
resolved=0, fired=0`; `play` laat de constructie opnieuw
vuren.

## 6. Wiskundige validatie van de middellijn

- **M:** `snap_exact` → exact (10,0); MA = MB = 8.0.
- **MQ:** snap roteert het segment exact 90° om M; Q's
  studentpunt beweegt mee. De doortrokken lijn is de
  échte middellijn.
- **P:** sleept over `full_seg_lijn`; PA = PB exact
  (WebView2-labels: `PA = 10.0`, `PB = 10.0` — identiek).
- **R:** vrij punt erbuiten; RA ≠ RB remains zichtbaar.
- Conclusie consistent met de getoonde geometrie.

## 7. Testresultaten

- **Python:** 209/209 animation-tests (+6 WP-23D: snap_exact
  in spec, snap_exact-validatie, presentation in alle
  catalogusdesigns, fasevolgorde middellijn,
  presentation-validatie, didactic_report-koppeling).
- **JS-harness:** 7/7 — incl. nieuwe snap_exact-test (M:
  9.5→10 exact; MQ: ~5.7° scheef → exact verticaal; full-lijn
  op x=10) en reset-test (construct herstart schoon).
- **WebView2 middellijn:** **35/35 PASS** — incl. replay-pad
  (stop reset + refire) en `PA = PB = 10.0` exact.
- **WebView2 regressie:** gelijkvormig **23/23**,
  Pythagoras **30/30**.
- **Pixel-QA:** 10/10 — oranje lijn + marker direct zichtbaar
  na connect, stabiel door alle stappen en drags.

## 8. WebView2-screenshots

`tools/qa_artifacts/construct_pixels/px_*.png` — begin, M,
Q, connect, P, R, drags. `tools/qa_artifacts/09_construct_done.png`,
`10_predict_answer.png`, `11_replay_construct.png` (nieuwe
replay-bewijs).

## 9. Regressies

Geen: drag/predict/choice, sliders, parameters, alle
catalogusdesigns, Math Studio- en Whiteboard-paden ongewijzigd.
`reveal`-mechanisme blijft beschikbaar voor toekomstige specs.

## 10. Resterende beperkingen

- `presentation` is declaratieve metadata + gates; de renderer
  consumed het niet — visuele eisen worden nog steeds door de
  spec-ontwerper waargemaakt (metpixel-QA als vangnet).
- `visual_explain` heeft nog geen dedicated runtime-object;
  de mode is declaratief gedefinieerd en gevalideerd.
- `opd`-instructietekst blijft tijdens de (gepauzeerde)
  constructie zichtbaar — bewust: het is de opdrachtkader;
  het constructie-panel geeft de stapinstructies.
- Seek-achteruit herstart `fired` maar niet `resolved`
  (bestaand WP-22-gedrag; replay-pad dekt de classroom-case).

## 11. Instructies voor owner acceptance

1. Sluit een eventueel open preview-tab (oude JS).
2. De owner-preview draait met de middellijn-spec.
3. Doorloop: intro (alleen A, B, AB) → constructiestappen →
   sleep P (PA = PB exact) → sleep R (ongelijk) → predict →
   **Stop** (schone start) → **Play** (alles opnieuw).
4. Let op: géén ghost-lijn, géén MA≠MB, PA=PB exact.

**Eindoordeel: GO** — classroom-presentatie is rustiger,
wiskundig exact en replay is betrouwbaar.
