# ANIMATION_20 — Phase 1 Final Acceptance & Generalization

**Status:** implementatie + validatie afgerond — GO WITH LIMITATIONS
**Scope:** fase 1 afronding. Geen fase-2/3-werk. Geen commits/pushes.

---

## 1. Audit WP-09 t/m WP-19

Volledige generatieketen (getraceerd in code):

```
bericht
 → is_animation_request / extract_topic / _topic_key
 → designs.choose_design        (6 catalogus-designs)
 → _BUILDERS["pythagoras"]      (legacy eenmalige builder)
 → _SELF_IDEA_RE → self_concept (bedenk-zelf-pool)
 → ai_animation_spec            (AI + score-gate + self-review)
 → AnimationSpecError           (eerlijke clarify)
 → build_animation → validate_or_raise → document
 → preview_text (pitch: Leerbelofte, scores, gates)
```

**Gevonden integratiegat (WP-20 fix):** AI-specs werden
gevalideerd op `didactic_score` (≥40) maar **niet** op
`outcome_gate` — een spec met score 70 maar zonder
`learning_outcome` of met overclaim werd gewoon aangeboden;
de pitch toonde de gate-fout pas achteraf. Catalogus-designs
waren wel safe (alle 6 `ok=True`), maar de AI-laag was minder
streng — precies het gat dat WP-20 §1 vroeg te vinden.

**Geen tegenstrijdige controles** verder: `didactic_score`,
`teacher_review`, `student_check` en `outcome_gate` meten
deels overlappende maar complemented signalen; geen tweevoudige
telling die een zwakte maskeert.

**Scores op inhoud vs. metadata:** `didactic_score` meet
structurele criteria (beweging, tekstload, scenes, theories);
`teacher_review` beoordeelt secties inhoudelijk (o.a. echte
bewegingsdichtheid); `outcome_gate` controleert of de claim
structureel wordt — samenvangend: een spec kan niet
hoog scoren zonder didactische substantie, maar *wiskundige
juistheid van labelteksten* is geen gate-domein (beperking,
§9).

## 2. Architectuuroverzicht van de generatieketen

Zie §1. Drie provenances met correcte strengheid na WP-20:

| Pad | Validatie |
|---|---|
| Catalogus-design | `validate_or_raise` + alle gates `ok` by design |
| Legacy `_BUILDERS` | idem (pythagoras-spec is catalogus-equivalent) |
| AI-spec | `validate_or_raise` ×2 + `didactic_score` ≥40 + **`outcome_gate` ok** + max 1 self-review |

## 3. Integratieresultaten (wijzigingen WP-20)

`core/math_animation_gen.py`:

1. **`_AI_SPEC_PROMPT` uitgebreid** — vraagt nu expliciet
   `outcome` (weten/begrijpen/toepassen + `claimed_level`),
   `student_view`, `route` (A–G), `assessment` (3 types) en
   per-scène LO-velden. Regels: `claimed_level` alleen wat de
   spec structureel draagt; transfer = nieuwe situatie.
2. **`ai_animation_spec` — outcome-gate afgedwongen** —
   `_parse_and_gate` berekent nu `outcome_gate` en bewaart
   `provenance.outcome_gate` (ok/errors/warnings/honest_level).
   outcome-gate-falen triggert dezelfde ene self-review-retry als een
   matige score; critique bevat de gate-errors. Definitieve
   acceptatie vereist **score ≥40 én `og["ok"]`** — anders
   `None` → eerlijke clarify. Geen eindeloze cycli.
3. **Testfixture `_spec_json` verrijkt** met de nieuwe velden
   (echte AI-output bevat ze na prompt-update).

`tools/test_math_animation_gen.py`: +3 regressietests
(gate-handhaving, overclaim-afwijzing, provenance).

## 4. Catalogusonderwerpen (7 designs)

| Onderwerp | outcome_gate | honest_level | teacher | score | Scenes met leerfunctie |
|---|---|---|---|---|---|
| gelijkvormig_driehoeken | ok | toepassen | 95 | 100 | 6/6 |
| pythagoras_klassiek | ok | toepassen | 93 | 100 | 4/4 |
| pythagoras_areas | ok | toepassen | 93 | 100 | 4/4 |
| oppervlakte_vs_omtrek | ok | toepassen | 95 | 100 | 3/3 |
| functie_lineair | ok | toepassen | 94 | 100 | 6/6 |
| functie_kwadratisch | ok | toepassen | 94 | 100 | 5/5 |

(Batch: 5 topics in catalogus tellen als designs; "7 onderwerpen"
uit WP-18includes pythagoras-variant + self-idea-keuzes — alle
dezelfde gate-resultaten.)

## 5. Generalisatie — 5 nieuwe onderwerpen

`build_spec(…, allow_ai=False)` — deterministisch pad:

| Onderwerp | Resultaat | Eerlijke afhandeling |
|---|---|---|
| Breuken optellen/aftrekken | AnimationSpecError → clarify | geen catalogus-match; geen nepfabricatie |
| Procentuele verandering | idem | idem |
| Vergelijkingen oplossen | idem | idem |
| Inhoud cilinder | idem | idem |
| Stelling van Thales | idem | idem |

**Renderer-dekking die er WÉL is** (entity-types):
breuken → `area`/`polygon`; procent → `area`; vergelijkingen →
`axes`/`line`; cilinder → `solid`; Thales → `circle`/`segment`.
Dus de runtime kán ze — de deterministische catalogus dekt ze
nog niet.

**AI-pad bewezen met mock-provider:** een handgemaakt maar
weldegelijk spec voor "breuken optellen" (twee stroken,
1/4+1/4→2/4=1/2, morph-beweging) door `ai_animation_spec` →
**geaccepteerd**, `outcome_gate ok`, `honest_level=begrijpen`
(geen overclaim — geen editable params/transfer), score 70,
warnings eerlijk vastgelegd (geen transfervraag). De keten
werkt dus mechanisch voor niet-catalogus-onderwerpen; de
inhoudelijke kwaliteit hangt af van de provider-output die de
dubbele gate nu net zo streng beoordeelt als catalogus-werk.

## 6. Adversarial testresultaten

8 nieuwe regressietests in `tools/test_math_animation_designs.py`
+ 3 in `test_math_animation_gen.py` — **allemaal PASS**:

| Fixture | Verwacht signaal | Gemeten |
|---|---|---|
| 14 spam-labels | piek-textload + score-daling | peak>15, warnings, score<100 |
| transfer weggelaten | hard overclaim-error | `og.ok=False`, "overclaim" |
| scenes zonder leerfunctie | warnings | beide warnings aanwezig |
| outcome verwijderd | hard error | "geen learning_outcome" |
| conclude = Sahara-tekst | route-mismatch warning | "conclusie sluit niet aan" |
| alle motion gestript | slideshow-warning | "geen … beweging" |
| entities leeggemaakt | hard error + lage docente | errors + total<100 |
| AI-spec zonder outcome | afwijzing | `None` na self-review |
| AI-spec overclaim toepassen | afwijzing | `None` |
| elke catalogus-spec | transfervraag fully-fields | 6/6 designs OK |

**Eerlijk gemeten gat:** *wiskundige incorrectheid in
labelteksten* (bijv. "a²+b²=c³") is geen gate-domein — de
gates meten structuur enconsistentie, niet semantiek. WP-09 t/m
19 builders genereren correcte formules; AI-specs leunen op de
provider. Dit is een gedocumenteerde beperking, geen verbloemd
risico.

## 7. Verbeterde animaties (vóór/na)

- **AI-laag**: voor WP-20 kon een AI-spec met score ≥40 maar
  zonder uitkomstcontract worden aangeboden. Nu: outcome-gate
  + promptvereisten + self-review-dekking → zelfde strengheid
  als catalogus.
- **Pitch**: `Leerbelofte` + `Niveau` + `Didactische score` +
  `Docentbeoordelling` + `Leeruitkomst-gate`-status; de
  redundante `Leerlingen:`-regel is verwijderd (WP-19).

## 8. WebView2-bewijs

| Test | Resultaat |
|---|---|
| `animation_preview_qa.py` — oppervlakte_vs_omtrek | **18/18 PASS** (sliders, derived params, scene-chips, pixel-diff-beweging, 0 label-overlap/outside, 0 JS-fouten) |
| `js_harness.py` | **4/4 PASS** |
| Python animation+studio suite | **208/208 PASS** |
| Owner-preview — "animatie over de stelling van pythagoras" | alle driver-stappen PASS (send→done→preview→reply), screenshot `tools/qa_artifacts/owner_preview.png` |

Let op: preview_text-pitch is chat-laag (geen aparte WebView2-
screenshot van de tekstballen); de preview zelf is gevalideerd.

## 9. Bekende beperkingen

- `supported_level`/`outcome_gate` meten **structuur**, geen
  empirische leerwinst — geen classroom-data.
- Wiskundige semantiek van vrije tekst (labels, conclusies) is
  niet machine-gevalideerd.
- AI-spec-kwaliteit is provider-afhankelijk; de gate vangt
  structurele gaten maar niet elke subtiele didactische fout.
- `route`-stappen zijn promises; de gate controleert
  aanwezigheid, niet visuele waarmaking per stap.
- Generalisatie naar nieuwe onderwerpen vereist een werkende
  AI-provider; zonder provider is het antwoord een eerlijke
  clarify (by design).

## 10. Eindoordeel over fase 1

**READY FOR OWNER ACCEPTANCE — GO WITH LIMITATIONS.**

De keten is consistent: élke spec (catalogus, legacy of AI)
doorloopt validatie + didactic_score + outcome_gate; de pitch
presenteert alle oordelen eerlijk; zwakke specs worden
afgewezen of eenmalig gereviewd. De 6 catalogus-designs zijn
didactisch sterk (teacher 93–95, 0 warnings, transfer-vragen
met nieuwe getallen); generalisatie is mechanisch bewezen en
eerlijk begrensd door provider-afhankelijkheid.

## 11. Owner acceptance-instructies

1. De preview draait: **Pythagoras** (stelling van Pythagoras).
   Let op de Leerbelofte bovenaan het voorstel, de scene-chips
   in de preview en de scene-functies (denken → verkennen →
   conclusion).
2. Optioneel zelf testen in MarwanAI:
   - `animatie over een lineaire functie` → Vergelijking-scène
     ~9.8s, live Δy-label tijdens a-sweep.
   - `animatie over het optellen van breuken` → eerlijke
     clarify of (met provider) AI-spec met gates.
   - `preview` → WebView2-player; sliders zijn live.
3. Screenshots: `tools/qa_artifacts/owner_preview.png`.

**Geen commit/push. Fase 2/3 niet gestart — wacht op owner
review.**
