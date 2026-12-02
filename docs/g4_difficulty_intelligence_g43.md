# G4.3 — Adaptive Intelligence & Difficulty Detection

Deterministische, lichtgewicht moeilijkheidsschatting bovenop G4.1
(`core/task_understanding.py`) en G4.2 (`core/math_task_profile.py`,
`core/intelligent_routing.py`).

## Module

`core/difficulty_estimator.py`

```python
r = estimate_difficulty(message, *, understanding=None,
                        math_profile=None, attachments=None)
# DifficultyEstimate(difficulty_level, difficulty_label,
#   difficulty_confidence, difficulty_signals, is_uncertain,
#   dimensions, estimation_version, recommendations)
```

`understanding`/`math_profile` zijn optioneel — de estimator roept
`classify_task`/`classify_math_task` zelf aan wanneer ze ontbreken
(zelfde objecten als `analyze_request` gebruikt, geen dubbele
classificatie in de pipeline).

## Vier afzonderlijke dimensies

| Dimensie | Inhoud | Nooit |
|
|---|---|---|
| `task_difficulty` | Complexiteit van de gevraagde taak zelf | — |
| `math_complexity` | Aantal/concepten en stappen in de wiskunde | — |
| `pedagogy_complexity` | Didactische ontwerpcomplexiteit (`None` voor niet-pedagogische taken) | — |
| `education_level` (+ `_ordinal`) | Vmbo/Havo/Vwo/... — **altijd `None`score, informatief alleen** | nooit difficulty |

`education_level` wordt exclusively gerapporteerd; het verbandt niet
mee aan `combined`. "Eenvoudige vraag over vwo" blijft niveau 1;
"complexe didactische analyse voor vmbo" kan niveau 3 zijn.

## Schattingsregels

1. **Basis per dimensie**: `_TASK_BASE` (per G4.1-categorie),
   `_MATH_BASE` (per G4.2 math_task), pedagogy floor 1.0–2.5.
2. **Signalen** (alleen signalenamen in `difficulty_signals`, nooit
   berichtinhoud):
   - task: `_STEP_SIGNALS` +0.5, `_MULTI_SUBTASK` +0.4,
     `_QUESTION_COUNT`-gewogen werkwoorden, math_profile-bodys
     (+0.5 generiek, +1.0 pedagogy-design).
   - math: `_COMPLEX_MATH` +0.8, ≥3 conceptgroepen +0.6, ≥3
     `_STAT_TERMS` +0.8, ≥2 `_QUANTITY_TERMS` +0.5, expliciete
     stappen +0.5.
   - pedagogy: `_PEDAGOGY_SIGNALS` telling (≥3 → +0.7, 2 → +0.3),
     ≥3 werkwoorden +0.2, multi-subtask +0.2, `_SIMPLE_SIGNALS`
     −0.3.
3. **Gewogen aggregatie**: task 0.40 / math 0.35 / pedagogy 0.25,
   genormaliseerd over aanwezige dimensies.
4. **Niveaus**: `combined ≥ 2.40 → 3`, `≥ 1.45 → 2`, anders 1.
5. **Strong-signal upgrade**: math of pedagogy ≥ 2.8, of pedagogy
   ≥ 2.6 met ≥3 hits, of `math:many_concepts` + `task:multi_subtask`
   → niveau 3 (conservatief: vereist expliciete signalen).
6. **Demping**: `_SIMPLE_SIGNALS` ("kort antwoord", "simpel")
   verlaagd confidence en kan level met 1 verlagen.

## Confidence & onzekerheid

`difficulty_confidence` = heuristische 0–1 score uit:
basiszekerheid per herleid type + signaaldekking − straf voor
ambiguïteit (`is_ambiguous` uit G4.1) − straf voor lage
signaaldekking. `is_uncertain=True` wanneer:

- `primary_task` onbekend of `unknown`,
--confidence < 0.35,
- ambigu of tegenstrijdige signalen,
- alle dimensies op de ondergrens zonder enige corroboratie.

Onzeker → standaard niveau 1 (nooit geforceerd naar 2/3).

## Adaptieve aanbevelingen (advisory)

`recommendations` is een bevroren dict per niveau:

- L1: direct antwoord, compact, optionele verificatie.
- L2: gestructureerde uitleg, tussenresultaten checken.
- L3: grondige analyse, meerdere strategieën, expliciete
  verificatie, onderbouwing.

**Geen** van deze aanbevelingen wijzigt automatisch de
antwoordpipeline of routering.

## Integratie

`analyze_request()` in `core/intelligent_routing.py` roept
`estimate_difficulty()` aan (lazy import) en vult het nieuwe veld
`difficulty` van `RequestIntelligence`. `send()` in
`apps/marwana_chat.py` slaat `self._gen_intel` op en toont
`difficulty_level` in diagnostics. Router, `chat_bridge`,
consent-, budget- en free-tier-gates: **ongewijzigd**.

## Benchmark (deze machine, 6000 runs)

| Metriek | Waarde | Doel |
|---|---|---|
| Gemiddeld | 0.463 ms | < 10 ms |
| P95 | 0.721 ms | < 25 ms |
| Max | 33.2 ms (uitbijter, eerste calls) | — |

## Testen

`tools/test_difficulty_estimator_g43.py` — **85 tests, alle PASS**:
basis-, didactische-, dimensie-, onzekerheids-, integratie- en
beveiligingsgroepen.

## Bekende beperkingen

- Heuristisch, niet gekalibreerd — confidence is een score, geen
  kans.
- Concepttelling per regex-familie; subtiele semantiek (bijv.
  "bewijs" zonder expliciete term) kan onder- of overschatten.
- `education_level` detecteert alleen expliciet genoemde niveaus;
  afwezigheid wordt als `None` gerapporteerd, nooit gegokt.
- `math_visualization`/`math_statistics`/`math_geometry` zijn
  uitgesloten van de pedagogy-dimensie (inhoud, niet ontwerp).
- G4.3 adviseert alleen; geen effect op provider- of
  modelkeuze, antwoordlengte of Quality Engine.

## Voorbereiding G4.4

`DifficultyEstimate.dimensions` + `recommendations` zijn de
natuurlijke invoer voor context-intelligence: moet MarwanAI dieper
uiteggen, verifiëren of differentiëren? `RequestIntelligence.
difficulty` is de integratieplek; `analyze_request` blijft de
ene pipeline-ingang.
