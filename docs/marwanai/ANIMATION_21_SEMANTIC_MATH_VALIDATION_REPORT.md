# ANIMATION_21 — Semantic Mathematical Correctness Gate

**Status:** implementatie + validatie afgerond — GO WITH LIMITATIONS
**Scope:** fase 1 afronding. Geen fase-2/3-werk. Geen commits/pushes.

---

## 1. Auditbevindingen

Route van gegenereerde inhoud en wat erop wordt gecontroleerd:

| Inhoud | Structuur-validatie (`validate_animation_spec`) | Semantiek vóór WP-21 | Nu (`math_check`) |
|---|---|---|---|
| Param `expr` | syntax + param-refs | **nee** — falende expr laat param stil op `value` | **ja** — evaluatie + convergentie |
| `math`-sectie | alleen "moet object zijn" | **nee** | **ja** — catalogus-invarianten + param-crosschecks |
| Label/formula-tekst | type + expression-veld | **nee** | **deels** — numerieke `=`-claims nagerekend |
| Curve-expressies | parse-safe | alleen syntax | ongewijzigd (syntax-tier) |
| `to`-waarden in events | declaratieve data | **nee** | ongewijzigd (structureel) |
| Doel/conclusie/vragen/takeaways | aanwezigheidschecks | **nee** | **nee** — eerlijk `unverifiable` |
| Assessment-antwoorden | typen-check | **nee** | **nee** — `unverifiable` |

**Kernbevinding:** vóór WP-21 was *niets* aan wiskundige
betekenis automatisch gecontroleerd — alle gates maten
structuur en metadata. Een spec met `c_squared=144` of een
label "2 + 2 = 5" passeerde elke gate.

## 2. Architectuur van de validatielaag

`math_check(spec)` in `core/math_animation_designs.py` —
vier controles, drie eerlijke tiers:

1. **Afgeleide parameters** — `_eval_derived()` evalueert
   elke `expr` via `eval_parameter_expr` (bestaande
   `math_animation_engine`-infrastructuur, max 4 passes zoals
   de runtime). Resultaten: niet-eindig → **error**;
   non-convergentie (cyclus) → **error**; resultaat buiten
   `[min,max]` → warning (wordt geclampt); `value` ≠
   expr-resultaat → warning.
2. **Numerieke vergelijkingen in tekst** — `_numeric_claims()`
   splitst label/formula-expressies op `=` en evalueert
   *>uitsluitend*> zuiver numerieke schakels (decimalen,
   `+ - * / ^ ² ³ · −`, haakjes) met een strenge AST-whitelist.
   Elke keten moet alle segmenten aan één waarde gelijk
   stellen; afwijking → **error**. Segmenten met letters →
   `unverifiable` (nooit een gok).
3. **Catalogus-invarianten** — `_math_probes()`: per
   `math.design` verifieerbare relaties:
   - `pythagoras_*`: `a²+b²=c²`, vlakken-sommen, én
     `math.a/b` ≡ `param.value` crosscheck.
   - `oppervlakte_vs_omtrek`: `O=w·h`, `P=2(w+h)`,
     math-velden ≡ param-waarden.
   - `gelijkvormig`: `math.k/p/q` ≡ param-waarden, `k>0`.
   - `functie_*`: domeininterval geldig.
   - Onbekende/AI `math.design` → `unverifiable`, geen
     verzonnen invariant.
4. **Eerlijke classificatie** — doel, conclusie, scene-
   leerfuncties, assessment-vragen en symbolische labels
   worden expliciet als `unverifiable` gerapporteerd.

**Integratie:** `outcome_gate` voegt `math_check`-errors toe
 aan `errors` (`ok=False`) en warnings aan `warnings`;
`preview_text` toont "Wiskundige check: N nagerekend; M
tekstclaim(s) niet machinaal te bewijzen" of "FOUT — …".
`ai_animation_spec` erft de handhaving automatisch via de
bestaande outcome-gate — geen dubbele validatie.

## 3. Wat automatisch bewezen wordt

- Elke `expr`-parameter evalueert eindig bij default-waarden
  en de afgeleide keten convergeert (of cyclus → fout).
- Zuiver numerieke `=`-claims in labels (bijv. "25 + 144 =
  169", "1/4 + 1/4 = 2/4") — nagerekend, niet trusted.
- Catalogus-invarianten: Pythagoras-relaties, opp/omtrek,
  param↔math-field consistentie.

## 4. Wat alleen gecontroleerd wordt

- Expr-resultaat binnen param-bereik (mechanisch), `value`↔
  expr-afwijking — warnings, geen harde fout.
- `to`-waarden en curve-expressies: structureel gevalideerd,
  semantiek trusted door de parser maar niet door deze gate
  herleid.

## 5. Wat niet automatisch verifieerbaar is

- Alle vrije NL-tekst: goals, conclusies, takeaways, scene-
  beschrijvingen, assessment-vragen en verwachte antwoorden.
- Symbolische claims met letters ("y = ax + b", "a′/a = k").
- De *didactische*& juistheid van een expr (de gate bewijst
  dat `dy = a` rekent, niet dat `dy = a` de juiste didactiek
  is).

## 6. Adversarial testresultaten

10 nieuwe tests in `tools/test_math_animation_designs.py` —
**allemaal PASS**:

| Fixture | Signaal | Resultaat |
|---|---|---|
| "1/4 + 1/4 = 2/8" in label | foutieve vergelijking | hard error, gate `ok=False` |
| "25 + 144 = 169" | correcte vergelijking | proven |
| "y = ax + b" | symbolisch | unverifiable, géén error |
| expr `a/0 + b*0` | niet-eindig | hard error |
| expr-cyclus p1↔p2 | non-convergentie | hard error |
| `math.c_squared=144` | invariants-tamper | hard error |
| `math.area=999` | O≠w·h | hard error |
| `math.a=7` (param=5) | crosscheck | hard error |
| AI-spec "2 + 2 = 5" | integratie | `ai_animation_spec` → `None` |
| alle 6 catalogus | schoon | 0 errors, proven 1–7 |

## 7. Regressieresultaten

- Python animation+studio suite: **218/218 PASS**
- js_harness: **4/4 PASS**
- WebView2 `animation_preview_qa` (gelijkvormig): **18/18 PASS**
- Geen catalogus-design regressie: alle `math_check ok`,
  `outcome_gate ok`, scores ongewijzigd.

## 8. WebView2-bewijs

- Preview QA 18/18 (entities, sliders, scene-chips,
  pixel-diff-beweging, 0 label-overlap/outside, 0 JS-fouten).
- Owner-preview "gelijkvormige driehoeken": alle
  driver-stappen PASS; pitch toont de nieuwe
  "Wiskundige check …"-regel; screenshot
  `tools/qa_artifacts/owner_preview.png`.

## 9. Resterende beperkingen

- Semantiek van vrije tekst is per definitie onbegrensd — de
  gate is eerlijk over wat hij *niet* bewijst (`unverifiable`).
- Numerieke claims worden alleen gevlagd bij **letters-vrije**
  vergelijkingen; "2/8 = 1/4" in een context die "optellen"
  suggereert is correct als staat — context-semantiiek is
  geen gate-domein.
- Catalogus-probes dekken de 6 bekende designs; nieuwe
  topics zonder `math.design`-invariant vallen terug op de
  generieke tiers (expr + numerieke claims) — geen
  verzonnen dekking.
- `unverifiable` is classificatie, geen charge — tekst kan
  fout zijn zonder dat de gate het ziet; dat is eerlijkheid,
  geen verberging.

## 10. Gevolgen voor fase 1-acceptatie

Het WP-20-gat ("hoge score, incorrecte wiskunde") is gedicht
voor alles wat *machinaal detecteerbaar* is: kapotte exprs,
cycli, foutieve numerieke vergelijkingen en catalogus-
invarianten worden hard geblokkeerd; de pitch is expliciet
over hoeveel er truly is nagerekend. Fase 1 blijft
**READY FOR OWNER ACCEPTANCE — GO WITH LIMITATIONS**,
met de eerlijke disclaimer dat vrije tekst semantisch
onbegrensd blijft.

**Geen commit/push. Fase 2/3 niet gestart.**
