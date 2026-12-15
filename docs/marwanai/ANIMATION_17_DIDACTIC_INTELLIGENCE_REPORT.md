# ANIMATION_17 — Evidence-Informed Didactic Intelligence

**Status:** implementatie + validatie afgerond — GO WITH LIMITATIONS
**Scope:** fase 1 (didactisch sterke animaties). Geen fase-2/3-werk.
**Git:** geen commits/pushes; alle WP-09 t/m WP-16-functionaliteit behouden.

---

## 1. Theoretische uitgangspunten en operationalisatie

Vijf onderwijskundige theorieën zijn vertaald naar **operationele
ontwerpregels** in `core/math_animation_designs.py`
(`THEORY_RULES`, regels afgedwongen via `didactic_score()` /
`didactic_check()` — geen decoratieve namen):

| Theorie | Operationele regels |
|---|---|
| **A. Cognitive Load (Sweller)** | één didactische functie per timeline-moment; piek-tekstbelasting gemeten over de tijdlijn (`peak_text_load`); complexiteit stapsgewijs via Bruner-stadia |
| **B. Multimedia Learning (Mayer)** | formule/label pas als de visuele relatie betekenis heeft; samenhorenden gelijktijdig (temporal/spatial contiguity); visualisatie draagt de uitleg |
| **C. Variation Theory (Marton)** | tweede parametrische voorbeeldbarepping (`@param:`-sweeps) bewijst algemenenheid; invariant blijft zichtbaar; expectation→resultaat-beats |
| **D. Scaffolding (Bruner)** | scenes dragen `stage` uit `SCAFFOLD_STAGES = concreet → verkennen → schematich → abstract → zelfstandig`; geen directe sprong figuur→formule |
| **E. Retrieval Practice / Self-Explanation** | predict/denk-labels vóór de uitleg; `student_role` + `proof_of_understanding` |

## 2. Architectuuranalyse WP-09 t/m WP-16

De WP-16 reasoning-laag (`didactics.reasoning`, 8 velden) was een
**metadata-eindproduct**: zij beschreef het denkproces maar stuurde
de generator niet. WP-17 maakt de stap van *beschrijven* naar
*afdwingen + meten*:

- `theories`-tags per design claimen welke regels zijn toegepast;
  `didactic_check` valideert de tags tegen `THEORY_RULES` en de
  scene-`stage`-waarden tegen `SCAFFOLD_STAGES` (onbekend → warning).
- `peak_text_load(spec)` simuleert de show/hide-tijdlijn en
  rapporteert piek gelijktijdig zichtbare label/formula-objecten
  én tekens — tekstbelasting over de *tijd*, niet alleen totaal.
- `didactic_score(spec)` — evidence-informed rubriekscore 0–100 over
  tien criteria met rationale per punt (zie §5).

## 3. Didactische ontwerpfase

De reasoning-structuur (WP-16) is behouden als interne
leerdoel-analyse. Nieuw in WP-17: de fase is **gesloten** via
score + warnings — een spec die de regels niet haalt krijgt een
lager label (`goed` ≥80, `matig` ≥60, `onvoldoende` <60) en de
generator weigert AI-specs onder de gate van 40 punten
(`ai_animation_spec` → `None` → eerlijke clarify i.p.v. nepkwaliteit).

## 4. Implementatie en gewijzigde bestanden

**`core/math_animation_designs.py`**
- `THEORY_RULES`, `SCAFFOLD_STAGES`, `MODE_*`-constanten.
- `peak_text_load(spec)`: tijdlijnsimulatie van zichtbaarheid.
- `didactic_score(spec)`: 11 criteria, max 100, rationale-strings.
- `didactic_check` extended: theories/stage-validatie +
  piek-tekstbelasting-warning.
- Alle 6 designs: `theories`-tags + `stage` per scene.
- **pythagoras_klassiek**: denkprikkel "Denk na: hoe verhouden
  a², b² en c² zich?" (show 4700 / hide 6000, vóór de formule).
- **oppervlakte_vs_omtrek**: denkprikkel "Denk na: wat doet h met
  oppervlakte en omtrek?" (show 3300 / hide 4800, vóór de sweep).
- **gelijkvormig_driehoeken**: tekstopschoning — `think1` hidden
  na de sweep (7800); `len_*`-deel-labels, `opd`, `miss` en
  `ratio_all` hidden bij de toepassing/conclusie (10200/11800).
  Piek zichtbare tekst: 17 objecten → 13, en de staart is nu
  alleen de dragende correspondeerlabels + formule.

**`core/math_animation_gen.py`**
- `_AI_SPEC_PROMPT` uitgebreid: `didactics.reasoning` (8 velden),
  `theories`, scene-`stage`, misconceptions, en de vijf
  didactische ontwerpregels (tekstminimalisme, Bruner-stadia,
  retrieval-prikkel, variation, één functie per moment).
- `ai_animation_spec`: `didactic_score` in provenance
  (`didactic_score`, `didactic_label`); score < 40 → `None`
  (gevalideerd alternatief / eerlijke clarify).
- `preview_text`: pitch toont "Didactische score: N/100 (label)"
  voor élke spec + bestaande warnings.

**`tools/test_math_animation_gen.py`**
- `_spec_json` verrijkt tot een didactisch degelijke spec;
  nieuwe test `test_ai_spec_didactically_weak_rejected`.

## 5. Didactische score — rubriekspecificatie

| Criterium | Ptn | Operationalisatie |
|---|---|---|
| Leerdoel concreet | 10 | `didactics.goal` aanwezig |
| Voorkennis vastgelegd | 5 | `reasoning.prerequisites` |
| Moeilijkste stap zichtbaar | 10 | `reasoning.hard_step` + timeline met movement |
| Abstract↔visueel | 10 | `visual_discovery` + `abstract_relation` |
| Actieve verwerking | 10 | denk/voorspel/opdracht-label of scene-titel |
| Misconceptions | 10 | `didactics.misconceptions` |
| Transfer/variatie | 10 | ≥2 `@param:`-tweens of `toepassing`-mode |
| Tekstbelasting | 10 | piek ≤400 tekens & ≤20 objecten (5 ptn bij ≤700/≤30) |
| Conclusie | 5 | `didactics.conclusion` |
| Scaffolding-stadia | 10 | ≥3 verschillende `stage`-waarden |
| Spec-gevalideerd | 10 | `didactic_check.ok` |

Labels: `goed` ≥80 · `matig` ≥60 · `onvoldoende` <60.
Discriminatie geverifieerd: catalogus-designs 95–100; spec zónder
`didactics` scoort 30 (`onvoldoende`) en wordt door de AI-gate
geweigerd.

## 6. Resultaten per testonderwerp

| Onderwerp | didactic_score | piek tekst | WebView2-QA |
|---|---|---|---|
| Gelijkvormige driehoeken | 100 | 13e/88c | 18/18 PASS |
| Stelling van Pythagoras (klassiek) | 100 | 7e/89c | 30/30 PASS |
| Stelling van Pythagoras (areas) | 100 | 10e/179c | 30/30 PASS |
| Oppervlakte vs. omtrek | 100 | 5e/95c | 18/18 PASS |
| Lineaire functies | 100 | 3e/96c | (WP-15: 18/18) |
| Kwadratische functies | 100 | 3e/152c | (WP-15: 18/18) |
| Zelfgekozen (self-pool) | via designs | — | — |

## 7. Testresultaten

- Python animatie-suites: **153/153 PASS** (waaronder nieuwe
  didactische-gate-test).
- `tools/js_harness.py`: **4/4 PASS**.
- WebView2-QA (echte renderer): gelijkvormig **18/18**,
  pythagoras **30/30**, oppervlakte **18/18** — 0 label-outside,
  0 overlap, exacte pixel-diff-beweging intact, ink-cover ≤0.05.
- `didactic_check`: 6/6 designs 0 errors / 0 warnings.

## 8. Bekende beperkingen

- `didactic_score` is een **rubric over metadata + timeline**,
  geen geometrische of cognitieve simulatie; het meet of de
  vereiste didactische *structureel* aanwezig is — een spec met
  alleen decoratieve labels scoort niet automatisch.
- `peak_text_load` telt `visible`-events; entities die nooit
  hidden worden tellen vanaf t=0 — conservatief en correct.
- De AI-gate (score <40 → reject) is conservatief; een matige
  AI-spec (40–79) wordt geaccepteerd mét label `matig` in de
  pitch — de gebruiker ziet de eerlijke score.
- `stage`-volgorde wordt niet strikt afgedwongen (alleen
  dekking van ≥3 unieke stadia scoort); scènes die "verkennen"
  ná "abstract" plaatsen worden niet gestraft.
- Geen classroom-onderzoek; "leerlingperspectief" blijft
  gesimuleerd via rubric + denkprompts.

## 9. Aanbeveling

Fase 1 is didactisch significant versterkt: de generator
meet nu zelf of een animatie een leerling zou kunnen helpen
begrijpen, en weigert structureel lege specs. Advies: **owner
acceptance** van de verdiepte Pythagoras + de didactische
score-weergave in de pitch; daarna pas fase 2 (interactie).

## 10. Owner-preview

`tools/marwanai_owner_preview.py` met
`MARWANAI_OWNER_REQUEST="animatie over gelijkvormige driehoeken"`
— de preview toont de opschoning (minder labels in de staart,
denkprikkels, live k-sweep). Screenshot:
`tools/qa_artifacts/owner_preview.png`.

**Einddoel getoetst:** MarwanAI ontwerpt niet langer animaties
omdat ze kloppen — de didactische score en gates dwingen af dat
ze de leerlijn "leerdoel → ontdekken → begrijpen" doorlopen.
