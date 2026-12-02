# G4.5 — Mathematical Intelligence 2.0 & Visual Mathematics Engine

Generatie 4, fase G4.5. Bouwt voort op G4.1–G4.4 zonder parallelle
taa classifiers of pipelines te introduceren.

## 1. Architectuur

```
User Request
   │
   ▼
G4.1 Task Understanding ─┐
G4.2 Math Task Profile ─┤
G4.2 Capabilities ──────┤
G4.3 Difficulty ────────┤  → RequestIntelligence
G4.4 EducationalContext┘
   │
   ▼
core/math_intelligence.py  → MathResponsePlan (advisory)
   │     ├─ verification_targets  (step_chain/equation/
   │     │                        statistics/geometry)
   │     ├─ explanation_strategy  (compact/steps/deep/direct)
   │     ├─ didactic_notes        (G4.3+G4.4 provenance)
   │     └─ visualization         (MathVisualization | None)
   ▼
core/math_visualizer.py    → gevalideerde spec + SVG +
                             whiteboard-items
core/math_step_verifier.py → stapketen-/statistiek-/meetkunde-
                             verificatie (exact + numeriek)
```

De planlaag is **advisory**: hij kiest nooit provider/model,
raakt geen gates aan, en faalt altijd "zacht" (viz = None).

## 2. Math Verification 2.0 — `core/math_step_verifier.py`

Stapketen-verificatie bovenop `math_verifier` (exacte
Fraction/Polynomial-rekenkunde) en `algebra_engine`:

- `A = B` herleidingen → exacte polynoom-equivalentie.
- `A = B` vergelijkingen → `AlgebraEngine.solve_equation`:
  oplosbaar → correct (notitie met oplossing), inconsistent
  (bv. `2x+5 = 2x+7`) → incorrect.
- Numerieke fallback op monstpunten voor niet-polynoom
  expressies; domeinfouten → `insufficient_info`, nooit
  verzonnen.
- `StepStatus`: correct / not_equivalent / incorrect /
  insufficient_info. Een stap wordt **niet** goedgekeurd
  omdat het eindantwoord toevallig klopt.
- `verify_statistics_claim`: mean/mediaan/modus/stddev uit
  een dataset, claim-parsing (`gemiddelde is 5`, `mean=5`).
- `verify_geometry_claim`: Pythagoras, driehoeksongelijkheid.

Bekende beperking: `2x+5 = 3x+5` als *herleiding* is strikt
 genom vergeLEDEN fout, maar als vergelijking oplosbaar
(x=0) — de verifier classificeert hem als geldige
vergelijkingsstap. Documented trade-off.

## 3. Mathematical Visualization Engine — `core/math_visualizer.py`

### Veilige expressie-parser
`ast`-gebaseerd, whitelist van operatoren/functies
(`sqrt abs sin cos tan asin acos atan exp ln log floor ceil
min max`), constanten `pi e tau`, variabele `x`. Impliciete
vermenigvuldiging (`2x`, `2(x+1)`, `)(`), `^`/`²`/`³`.
`ExprError(ValueError)` — **belangrijk**: `f()` laat
`ExprError` nooit door als domeinfout (re-raise), zodat
`open('x')` of `x.__class__` nooit compileren.

### Visualisatietypen (6 generatoren)
| Type | Functie | Inhoud |
|---|---|---|
| `function_graph` | `gen_function_graph` | polyline-segmenten gesplitst op discontinuïteiten/asymptoten; y-range via percentielen (outliers rekken assen niet op); annotaties: nulpunten (sign-change+bisection mét poolguard), vertex exact via `math_verifier.parse_polynomial`; meervoudige functies |
| `number_line` | `gen_number_line` | markers (open/dicht) + intervallen met open/gesloten eindpunten |
| `fraction_model` | `gen_fraction_model` | genormaliseerde breuken (`gcd`), optioneel compare→LCM-gelijkwaardigheid |
| `geometry` | `gen_geometry_triangle` | SSS via cosinusregel of coördinaten; driehoeksongelijkheid + degenerate-area-check; Pythagoras-annotatie |
| `statistics_*` | `gen_statistics_chart` | bar/histogram/boxplot/line; μ, mediaan, modus, σ exact berekend; histogrambins afgeleid |
| `algebra_tiles` | `gen_algebra_tiles` | oppervlaktemodel (a+b)(c+d) met cel-labels |

### Renderers
- `to_svg(v)` → self-contained SVG (axes, ticks, labels,
  legend, annotations). Geen `<script>`, geen events,
  alle invoer ge-escapet (`_esc`). Deterministisch.
- `to_whiteboard_items(v)` → neutrale item-dicts voor
  Whiteboard-3.0: `function`-objecten (interactief via
  veilige expr-parser in de webapp), `segment`, `circle`,
  `polygon`, `triangle`, `text`, `formula` (LaTeX).
  Functies worden als bewerkbare expressie geëxporteerd,
  niet als platte afbeelding.

### Intentie-detectie & extractie
`generate_visualization(message, math_profile=,
educational_context=, difficulty=)`:
- `detect_visualization_intent`: expliciete intentie
  (teken/visualiseer/graph/…) of `math_visualization`-profiel.
- LHS-ankered expressie-extractie (`f(x) = …`, `y = …`),
  `_try_parse_expr` trimt trailende woorden tot parseerbaar.
- Extractoren: interval (`-3 ≤ x < 5`), breuk (`3/4`),
  dataset (`data: 3, 5, 7`), driehoek-zijden, coördinaten.
- Detail-niveau uit G4.3/G4.4: L1/PO → `eenvoudig`
  (geen grid/extra annotaties), L3 → `uitgebreid`.
- Ongeldige invoer → `None` of `ExprError`; nooit een
  misleidende figuur.

## 4. Chat-integratie (`apps/marwana_chat.py`)

In `send()`, direct na `analyze_request`:
1. `plan_for_message(message, self._gen_intel)` →
   `self._gen_math_plan` (try/except → None, fail-soft).
2. Als `plan.visualization` bestaat: compacte
   systeemaantekening in `full_message` (de model weet dat
   er een echte grafiek is — geen "hier zou je…"-tekst).
3. Als de message `whiteboard|bord` bevat én een spec
   bestaat: `to_whiteboard_items` → `open_whiteboard`.
4. Diagnostics: `math_task`, `visualization`,
   `explanation_strategy`, `verification_targets`.
   Plan wordt na gebruik gereset (`_gen_math_plan = None`).

Geen wijzigingen aan routing, providers, consent of budget.

## 5. Didactische aanpassing

`explanation_strategy`: L1→`compact`, L2→`steps`,
L3→`deep`, onbekend→`direct`. `didactic_notes` neemt
lesfase, leerdoel, voorkennis en moeilijkheid over uit
G4.3/G4.4 als provenance-annotaties — de planlaag
*_forceert_ geen antwoordvorm, het adviseert.

## 6. Performance (gemeten, deze machine)

| Meting | Waarde |
|---|---|
| `generate_visualization` (6 scenario's) | avg 2.6 ms, max 9.2 ms |
| `plan_for_message` (incl. analyze_request-delta) | avg 1.0 ms, max 3.2 ms |
| `to_svg` (function_graph 241 pts ×3) | <5 ms |
| Doel <100 ms eenvoudig / <500 ms complex | **ruim gehaald** |

Geen LLM-call, geen modelinitie, pure CPU.

## 7. Testen

- `tools/test_math_visualizer_g45.py` — **70 tests**:
  parser (incl. injectie-afwijzing), alle 6 typen,
  numerieke correctheid (n(Texture) nulpunten,
  vertex, histogram-som, boxplot-kwartielen,
  driehoeksoppervlakte), SVG-veiligheid, whiteboard-export.
- `tools/test_math_intelligence_g45.py` — **56 tests**:
  stapketen (equivalentie, vergelijkingen, inconsistente
  vergelijkingen, insufficient_info), statistiek,
  meetkunde, plan-contract, G4.1–G4.4-integriteit,
  privacy/security-invarianten.
- **Totaal: 126 tests, 0 failures.**

Regressiesweep: 29 suites (G4.1–G4.4, G3.x, providers,
vision, math_*, chat_*, catalog, consent, isolation,
config, lab, edge_cases) — **allemaal OK**.

## 8. Privacy & beveiliging

- Pure-lokaal: geen network, geen provider-imports in
  de nieuwe modules (getest).
- AST-whitelist parser; geen `eval`/`exec`; SVG ge-escapet;
  whiteboard-expressies genormaliseerd (`^`, geen
  functiedefinities van de model).
- Diagnostics bevatten alleen typen/labels, geen
  berichtinhoud of secrets.
- `.mwbd`-formaat onaangeroerd; whiteboard-items zijn
  additive via bestaande `_post_items`-IPC.

## 9. Bekende beperkingen

- Stapverifier: herleiding-vs-vergelijking ambiguïteit
  (zie §2); acceptabel Trade-off, gedocumenteerd.
- Visualisatie-intentie is regex-heuristisch; subtiele
  formuleringen ("hoe ziet de helling eruit") kunnen
  onder-detecteren.
- Interactiviteit: whiteboard `function`-objecten zijn
  wel interactief (expr-parser), maar SVG in chat is
  statisch; dynamische parameter-sliders zijn G4.6+-werk.
- `app_context`-bron voor visualisatie (bv. "de grafiek
  van daarnet") is niet coupled — alleen expliciete
  expressies in de huidige message.
- Statistische grafieken accepteren alleen-inline data;
  geen import uit worksheets/csv.

## 10. Voorstel G4.6

Kandidaten: (a) chat-embedded interactieve visualisatie
(drielagen-SVG of whiteboard-iframe-in-chat), (b) koppeling
van `EducationalContext.prior_knowledge` aan concrete
 misconceptions-remediëring in de step-verifier,
(c) visualisatie-historie ("toon dezelfde grafiek maar
met a=3") via conversation-context, (d) Math Studio:
werkblad-vragen automatisch van visualisatie voorzien.
