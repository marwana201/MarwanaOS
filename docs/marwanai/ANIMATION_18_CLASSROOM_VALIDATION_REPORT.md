# ANIMATION_18 — Didactic Classroom Validation & Quality Refinement

**Status:** implementatie + validatie afgerond — GO WITH LIMITATIONS
**Scope:** fase 1. Geen fase-2/3-werk. Geen commits/pushes.

---

## 1. Audit van WP-09 t/m WP-17

| Laag | Wat het echt doet | Wat het NIET doet |
|---|---|---|
| `didactics`-metadata (goal/arc/scenes/modes) |Stuurt scene-indeling, pitch en checks |Is declaratief — de renderer leest het niet |
| `reasoning` (WP-16) |Legt de denkstructuur vast, wordt getoetst op volledigheid |Beïnvloedt de spec pas via handmatig design-werk |
| `theories`/`stage` (WP-17) |Gekozen ontwerplabels; didactic_check valideert tags |Meet niet of de animatie de rules *visually*Graduates |
| `didactic_score` (WP-17) |Rubric 0–100 over 11 structurele criteria |Was te grof: metadata-aanwezigheid is niet gelijk aan didactische venta |
| `peak_text_load` |Echte tijdlijnsimulatie van zichtbare tekst |Correct, maar alleen tekst — niet "begrip" |

**Kritische bevinding:** de catalogus-designs scoren alle 95–100 —
de rubric differentieerde tussen "goede" en "slechte" specs maar
niet tussen decatalogus-ontwerpen zelf. Dat is geen fout van de
scorer; het betekent dat de designs structureel goed zijn. De
werkelijke didactische venta zat in de *inhoud*: variatie-dimensies,
denkpauzes op het juiste moment, en concrete tegenvoorbeelden.

## 2. Beoordelingsmethodiek

Twee complementaire instrumenten (beide in
`core/math_animation_designs.py`):

- **`teacher_review(spec)`** — strengere docentbeoordeling, vijf
  secties × 20 ptn (=100): A wiskundige uitleg, B didactische
  opbouw (scène-volgorde t.o.v. Bruner-stadia wordt daadwerkelijk
  op monotoniciteit getoetst), C leerlingactiviteit (denkprikkels,
  bewerkbare parameters, werkvormen), D visuele uitleg
  (param-tweens, bewegingsdichtheid t.o.v. show/hide,
  highlights/signaling, geometrische diversiteit), E
  lesgeschiktheid (validatie, duur, tekstbelasting, warnings).
  Verdict: `lesgeschikt` ≥80 / `bruikbaar met
  docentbegeleiding` ≥60 / `onvoldoende` <60.
- **`student_check(spec)`** — drie-momenten-toets (voor/tijdens/na)
  plus per animatie ≥3 toepassingsvragen: één herkenning, één
  redenering, één transfer met nieuwe getallen. Vragen leven in
  `didactics.assessment` — handgeschreven per design, gekoppeld
  aan het échte leerdoel (niet de animatietekst herhalend).
  Expliciete disclaimer: toetsontwerp, geen gemeten leerwinst.

## 3. Resultaten per onderwerp

| Onderwerp | didactic_score | teacher_review |) Vragen | WebView2-QA |
|---|---|---|---|---|
| Gelijkvormige driehoeken | 100 | 95 lesgeschikt | 4 | 18/18 PASS |
| Pythagoras (klassiek) | 100 | 93 lesgeschikt | 4 | 30/30 PASS |
| Pythagoras (areas) | 100 | 93 lesgeschikt | 4 | 30/30 PASS |
| Oppervlakte vs. omtrek | 100 | 95 lesgeschikt | 4 | 18/18 PASS |
| Lineaire functies | 100 | 94 lesgeschikt | 4 | 18/18 PASS |
| Kwadratische functies | 100 | 94 lesgeschikt | 4 | 18/18 PASS |
| Zelfgekozen (self-pool) | via designs | idem | idem | — |

**Drie zwakste (vóór verbetering):** `functie_lineair` (91,
zwakste=D visuele uitleg 14 — te weinig signaling, geen
denkpauze-op-maat), `functie_kwadratisch` (91, idem),
`pythagoras_klassiek` (93 — slechts één gesweepte dimensie; de
klassieker toonde variatie alleen in a).

## 4. Gerichte verbeteringen (vóór → na)

1. **`pythagoras_klassiek`** — toegevoegd: `@param:b`-sweep
   (6400→8300ms, dan terug naar `@user`) + sluitende
   highlights op 9500ms, duration 9000→9900ms. De invariant
   a²+b²=c² is nu in **twee** dimensies aangetoond (variation
   theory), niet alleen in a.
2. **`_functie_spec` (lineair + kwadratisch)** — toegevoegd:
   `zero`-label tijdens de a-sweep ("let op: a = 0 → …") dat het
   **gegenvoorbeeld** benoemt dat de sweep al continu passeert;
   highlights op `graph`/`concl`/`fx` (signaling, Mayer);
   `think` wordt bij de conclusie opgeruimd (minder tekst).
3. **`assessment`-vragen** voor alle 6 designs — herkenning /
   redenering / transfer met nieuwe getallen (bv. Pythagoras:
   "a=6, b=8 → voorspel c"; gelijkvormig: "10-14-18 gehalveerd →
   ontbrekende zijde").

## 5. AI-kritiek op eigen werk (§5)

`ai_animation_spec` is uitgebreid met een **begrensde
self-review**: specs met didactic_score 40–69 krijgen exact één
opvolgende prompt mét concrete critique (zwakke rationale-punten
+ verbetersuggesties). Wordt de tweede spec beter → die wint;
anders blijft de gevalideerde eerste. Score <40 → `None`
(eerlijke clarify). Geen eindeloze cycli; deterministische
builders blijven de fallback. `provenance.self_review` legt de
verbetering vast.

## 6. WebView2-beoordeling (echte renderer)

`tools/animation_preview_qa.py` op dezespecs:

| Spec | Resultaat |
|---|---|
| pythagoras (klassiek, incl. b-sweep) | **30/30 PASS** |
| lineaire functie (incl. zero-note) | **18/18 PASS** |
| kwadratische functie | **18/18 PASS** |
| gelijkvormige driehoeken | **18/18 PASS** (WP-17-run) |
| oppervlakte vs. omtrek | **18/18 PASS** (WP-17-run) |

Geverifieerd: labels binnen canvas, 0 overlap over alle frames,
exacte pixel-diff-beweging tijdens tweens, ink-cover ≤0.05,
scene-chips + slider-live-updates, JS-error-vrij.

## 7. Tests

- Python animatie-suites: **153/153 PASS**.
- `tools/js_harness.py`: **4/4 PASS**.
- `didactic_check`: 6/6 designs 0 errors / 0 warnings.
- `teacher_review` op een spec zónder didactics: daalt naar
  ~30–40 en verdict "onvoldoende" — de rubrick differentieert.

## 8. Bekende beperkingen

- `teacher_review` is een **expert-rubric over de spec** — het
  simuleert docent-oordeel, geen classroom-metimg.
- `student_check`-vragen zijn **toetsontwerpen**; er is geen
  empirisch bewijs van leerwinst.
- De self-review verbetert alleen AI-specs; deterministische
  designs worden niet automatisch herschreven (bewust — fallback
  moet stabiel blijven).
- `stage`-volgorde wordt getoetst op monotoniciteit maar scenes
  zonder `stage` tellen niet mee.

## 9. Eindadvies over fase 1

De didactische architectuur is nu **gesloten over feedback**:
genereren → validate → score → (AI:) zelfkritiek → eerlijke
pitch met tweelaags oordeel (didactic_score + teacher_review).
De drie zwakste animaties zijn gericht versterkt. Fase 1 is
inhoudelijk gereed voor **owner acceptance**; daarna pas fase 2
(interactie voorbij sliders).

## 10. Owner-preview

`MARWANAI_OWNER_REQUEST="animatie over de stelling van
Pythagoras, een andere variant"` → `pythagoras_areas` (meest
verdiepte ontwerp). Voor de WP-18-specifieke scène:
`"animatie over een lineaire functie"` toont de nieuwe
zero-note tijdens de a-sweep. Screenshots:
`tools/qa_artifacts/owner_preview.png`.
