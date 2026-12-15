# ANIMATION_19 — From Beautiful Animations to Meaningful Learning

**Status:** implementatie + validatie afgerond — GO WITH LIMITATIONS
**Scope:** fase 1. Geen fase-2/3-werk. Geen commits/pushes.

---

## 1. Analyse van WP-09 t/m WP-18

De architectuur had drie cumulatieve gaten:

1. **Geen uitkomst-contract** — `didactics.goal` was een zin, geen
   meetbare belofte. "Begrijpen dat a de ricoef is" is geen
   uitkomst; "ik kan Δy per stap x voorspellen" is dat wel.
2. **Metadata zonder functie-toets** — `scenes` hadden title/role/
   stage maar geen controleerbare leerfunctie. Een "mooie" scène
   en een didactische scène waren niet te onderscheiden.
3. **Score kon niet falen op uitkomst** — `didactic_score` 100/100
   was haalbaar zonder dat vaststond wát de leerling moet kunnen.
   De pitch toonde "27 events, 13 objecten" — Techniek, niet
   onderwys.

## 2. Architectuur van de Learning Outcome Engine

Alles in `core/math_animation_designs.py`, gekoppeld via
`_didactics(...)`:

- **`outcome`** — `_outcome(weten, begrijpen, toepassen,
  claimed_level)`: de drie cognitieve niveaus (weten /
  begrijpen / toepassen) plus een eerlijke claim.
- **`student_view`** — `_student_view(sees, discovers,
  question, better_after)`: het leerlingperspectief, los van de
  docentformulering.
- **`route`** — `_route(...)`: de A–G leerroute (startpunt →
  leerprobleem → ontdekking → verklaring → verankering →
  toepassing → eindconclusie); geen starre volgorde, alle 7
  stappen zijn invulbaar.
- **Scene-velden** — `LO_SCENE_FIELDS` = `learning_purpose`,
  `student_question`, `expected_discovery`, `visual_evidence`,
  `takeaway`. Elke scene in alle 6 designs heeft ze nu.

Gates:

- **`learning_outcome(spec)`** — normalizeert de outcome en
  berekent `supported_level` structureel: `toepassen` vereist een
  transfer-vraag én (bewerkbare parameter of `@user`-return);
  `begrijpen` vereist abstracte relatie + beweging + ≥2
  scene-functies; `weten` vereist doel + conclusie.
- **`outcome_gate(spec)`** — hard errors (geen doel, geen
  outcome, overclaim) + warnings (onvolledige route, scènes
  zonder leerfunctie, ontbrekende vraag-typen, conclusie die
  niet op `route.eindconclusie` aansluit) + `completeness`-
  telling. `didactic_score`/`teacher_review` omzeilen deze
  gate niet — de pitch toont alle drie.

## 3. Docent- vs. leerlingperspectief

`student_view` is de verplichte "leerling-engine": *wat ziet de
leerling, wat moet hij ontdekken, welke vraag beantwoordt hij na
afloop, wat kan hij beter?* De pitch toont dit als
**Leerbelofte** — concreet, zonder "27 events / 13 objecten":

> Leerbelofte — Je ontdekt: de steilte is a — bij a=0 wordt het
> horizontaal · Na afloop kun je: ik kan voor elke a/b-
> combinatie de grafiek voorspellen · Centrale vraag: hoe
> steiler wordt de lijn als ik a vergroot? · Je oefent: een
> nieuwe grafiek bij gegeven a en b schetsen; voorspellen wat
> a=0 doet
> Niveau: toepassen (ondersteund door deze animatie)

## 4. Lineaire functie — voor/na

**Voor (WP-18):** grafiek → punt → a-sweep → b-sweep → conclusión.
Zes scenes zonder learner purpose; "vergelijking" ontbrak;
conclusie was docentaal ("a = ricoef (helling)").

**Na (WP-19):**
- Nieuwe scene **"Vergelijking"** (9800ms): twee vaste
  referentie-lijnen (`ref1`: 2x−1 steil, `ref2`: −x+3 dalend) —
  gecontroleerde vergelijking met andere richtingscoëfficiënten.
- **`dlabel`**: live "Δx = 1 → Δy = {dy}" met afgeleide param
  `dy` (expr `a`) — de stapgrootte-koppeling is visueel benoemd
  tijdens de sweep.
- **`zero`-note** (WP-18) behouden: a=0 → horizontale lijn.
- Conclusie in leerlingentaal: *"a vertelt hoeveel y verandert
  als x één stap groter wordt; b is waar de lijn de y-as kruist"*.
- Scenes dragen nu `learning_purpose` t/m `takeaway`; route
  bevat alle 7 stappen; outcome claimt `toepassen` (ondersteund:
  3 sliders + transfer-vraag + `@user`-returns).

`functie_kwadratisch` kreeg dezelfde scene-velden en outcome/
route, maar zonder referentielijnen (daar is a=opening, geen
helling — een aparte didactische route, geen kopie).

## 5. Resultaten per testonderwerp

| Onderwerp | outcome-gate | level | scenes met leerfunctie | vragen |
|---|---|---|---|---|
| Gelijkvormige driehoeken | ok, 0 warn | toepassen | 6/6 | 4 |
| Pythagoras klassiek | ok, 0 warn | toepassen | 4/4 | 4 |
| Pythagoras areas | ok, 0 warn | toepassen | 4/4 | 4 |
| Oppervlakte vs. omtrek | ok, 0 warn | toepassen | 3/3 | 4 |
| Lineaire functie | ok, 0 warn | toepassen | 6/6 | 4 |
| Kwadratische functie | ok, 0 warn | toepassen | 5/5 | 4 |

Let op: `claimed_level` is overal `toepassen` omdat elke spec
structureel transfer ondersteunt (sliders + transfer-vraag +
`@user`-return). Dat is een *structuur*-claim, geen
leerwinst-bewijs — de disclaimer staat in `student_check.let_op`.

## 6. Leeruitkomst-gate

`outcome_gate` staat nu in de pitch: bij warnings/errors verschijnt
"Leeruitkomst-gate: …". Test: spec zonder `didactics` → errors
("geen leerdoel", "geen learning_outcome") + warnings; spec met
`claimed_level="toepassen"` maar zonder transfer-vraag →
hard error "overclaim". Eerlijk falen is mogelijk.

## 7. Leerlinggerichte leerbeloften

Zie §3 — pitch-regel "Leerbelofte" + "Niveau:". Technische stats
(`entity_count`, `duration`) blijven maar staan niet meer
centraal in de didactische Tie.

## 8. Toetsvragen (vóór → na)

`student_check` produceert nu per vraag: `question`,
`expected_understanding`, `common_wrong_answer`, `feedback`,
`learning_outcome_id` (weten/begrijpen/toepassen). Backfill komt
uit `reasoning`/`outcome`/`misconceptions` — afgeleid, niet
verzonnen. Voorbeeld (Pythagoras areas):

- **herkenning** (weten): "Welk gekleurde vlak hoort bij a², b²,
  c²?" — misvatting: "leerlingen kijken alleen naar de zijden".
- **redenering** (begrijpen): "Als a én b verdubbelen, wat
  gebeurt er met elk vlak — en klopt dat met de formule?"
- **transfer** (toepassen): "Nieuwe driehoek a=6, b=8: voorspel
  c en welke vlakken samengaan."

## 9. WebView2-QA

| Spec | Resultaat |
|---|---|
| lineaire functie (refs + dy + scenes) | **18/18 PASS** — `dy` getoond als derived param, 6 scene-chips |
| kwadratische functie | **18/18 PASS** |
| python suites (animation+studio+gen+designs) | **197/197 PASS** |
| js_harness | **4/4 PASS** |

Geen JS-errors; labels binnen canvas; pixel-diff-beweging intact.

## 10. Bekende beperkingen

- `supported_level` is een **structuur-meting** (vraag + params +
  return), geen didactische effect-meting.
- `route`-stappen zijn tekstuele promises; de gate controleert
  aanwezigheid, niet of de animatie de stap ook visueel
  waarmaakt.
- Scene-`visual_evidence` is zelfbeschrijving — de renderer
  verifieert die claim niet automatisch (WP-14 dekt wel
  overlap/coverage).
- `student_check`-vragen zijn nog docenten-toetsontwerpen; er is
  geen item-analysis of difficulty-data.

## 11. Eindadvies over fase 1

De "mooie plaatjes → betekenisvolle learning"-kloof is
gedicht op structur niveau: élke animatie heeft nu een
toetsbaar uitkomstcontract, een leerroute, scene-functies en een
eerlijke niveau-claim die kan falen. Fase 1 is gereed voor
**owner acceptance**.

## 12. Owner-preview

`MARWANAI_OWNER_REQUEST="animatie over een lineaire functie"` —
de pitch toont de Leerbelofte + Niveau; de preview toont de
nieuwe "Vergelijking"-scène (~9.8s), de live Δy-label tijdens de
a-sweep en de referentielijnen. Screenshot:
`tools/qa_artifacts/owner_preview.png`.
