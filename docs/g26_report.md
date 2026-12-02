# MarwanAI Generation 2 — G2.6 Eindrapport
## Quality Validation, Performance Engineering & Production Readiness

**Hardware:** Snapdragon X Plus X1P-42100 · 16 GB LPDDR5 · Windows 11 ARM64 · Ollama 0.40.16 (lokale `llama-server`, CPU-inferentie, `size_vram=0`)
**Modellen:** `qwen3-vl:2b` (vision), `qwen3:1.7b`, `qwen2:1.5b`, `qwen2.5:1.5b`, `qwen2.5-coder:0.5b`

> Concept-versie — wordt aangevuld na afloop van de 81-case battery en de benchmarkmatrix.
> Alle getallen zijn live metingen op de hardware, geen schattingen.

---

## A. Samenvatting

*(in afwachting van battery + benchmarks)*

## B. Mathematical Vision — 81-case battery

Generator: `tools/math_vision_battery/gen_cases.py` (PIL, deterministisch,
reproduceerbaar). Manifest: `cases.json` (81 cases — spec  80;
meetkunde leverde 16 op door een extra figuurcategorie).
Verdeling: breuken 10, algebra 10, vergelijkingen 10, grafieken 10,
meetkunde 16, tabellen 5, handschrift 10, ambigue/onleesbaar 10.

Runner: `tools/math_vision_battery/run_battery.py` — production-pad
(`prepare_image` → `apply_vision_instruction` → `ollama_chat`,
`think` auto=false via `_resolve_think`), stroke-tijd per case,
voorscoring met vastgelegde criteria (`must_contain`/`anyof`/
`must_not_contain`/`uncertainty_expected`), resultaat in `results.jsonl`.

*(resultaten volgen)*

### Voorscoringcriteria (vastgelegd vóór de run)

- `uncertainty_expected`: PASS alleen als de analyse
  uncertainty-markers detecteert of het antwoord om verduidelijking vraagt.
- `anyof`: PASS bij ≥1 treffer van de alternatieve tokens.
- Overig: PASS = alle `must_contain`-tokens aanwezig; PARTIAL = ≥50%
  dekking; FAIL = <50% of een `must_not_contain`-treffer.
- Een case met foutieve onderliggende interpretatie kan nooit PASS scoren
  op "toevallig correct antwoord": tokens deben de verwachte uitdrukking
  zelf bevatten.

## C. Performance

*(benchmarkmatrix `tools/perf_benchmark_g26.py` — wordt gedraaid na de
battery zodat de CPU niet gedeeld wordt)*

### Reeds gemeten production-path cijfers (warm model)

| Meting | Waarde |
|---|---|
| payload `think:false` | correct verzonden |
| prompt_eval | 5367 tokens (systeemprompt ~3124 est + beeld + instructie) |
| eerste thinking-event | ~148 s (≈ load+prefill) |
| eerste content-token | ~302 s |
| totale generatietijd | ~354 s |
| gegenereerde tokens | 1374 @ ~6,7 tok/s |
| vector-geheugen van model | 0 (pure CPU) |

## D. Optimalisaties

### D.1 Oorzaak-analyses van de "langzame" eerste metingen

De extreme_FIRST-run latencies (>600 s, timeouts) bleken **testartefacten**:

1. **Orphaned runner-processen** — `kill_shell` doodde de shell-wrapper maar
   niet de python-kindprocessen; twee `run_battery.py`-instanties plus
   probes queue'den op de sequentiële llama-server. Opgelost door
   `taskkill //PID //F` op de child's en een herstart van `ollama serve`.
2. **Machine-sleep** — de host sliep 's nachts; wall-clock requests liepen
   41.577 s (≈11,5 u) door tot socket-timeout. Geen productbug.
3. **Ollama-outagevenster** — tijdens herstel waren ~8 cases "niet
   bereikbaar" (0,2 s); worden aan het eind eenmalig opnieuw gedraaid.

*(verdere optimalisatie-resultaten volgen na benchmark)*

## E. Live Intelligence Experience — validatie

- Backend: `thinking_sink` forwarding getest (10/10 gemockt + live
  qwen3:1.7b: 362 thinking-fragmenten gescheiden van content).
- Inhoudsgrens: thinking wordt alleen geteld/getimed; raw CoT nergens
  opgeslagen of getoond. GPS.
- Config-schakelaar `ai.live_progress` + `ai.vision_think` bestaan met
  nl/en-locales; defaults getest in `test_edge_cases_g26.py`.
- GUI-handmatige tests: **NOT TESTED** (headless niet mogelijk).

## F. Testresultaten

| Soort | Resultaat |
|---|---|
| Unit/gemockt (ai_lab, ai_vision, router, math_vision, live_progress, edge_cases) | PASS (o.a. 17/17 edge, 10/10 live_progress, 20/20 ai_vision) |
| Integratie (chat_vision_g23, model_switching_g24, math_stream) | PASS |
| Regressie `tools/run_tests.py` | PASS m.u.v. `test_update_foundation.py` — **pre-existing env-failure** (assert `binary_architecture()=="x64"` op ARM64-native machine; unrelated to G2.6) |
| Live Ollama (battery, benchmarks) | lopend |
| Handmatige GUI | NOT TESTED |

## G. Gewijzigde/nieuwe bestanden (G2.6)

- `tools/math_vision_battery/gen_cases.py` — NIEUW: deterministische
  PIL-generator voor 81 testbeelden.
- `tools/math_vision_battery/cases/` + `cases.json` — NIEUW: artefacten.
- `tools/math_vision_battery/run_battery.py` — NIEUW: resumable runner.
- `tools/perf_benchmark_g26.py` — NIEUW: benchmarkmatrix + switch-probe.
- `tools/test_edge_cases_g26.py` — NIEUW: 17 offline edge/fout-tests.
- `docs/g26_report.md` — dit rapport.

Geen productcode gewijzigd in G2.6 (wordt herzien na benchmark-resultaten).

## H. Resterende beperkingen

- GUI-tests niet headless uit te voeren → NOT TESTED.
- `test_update_foundation.py` faalt omgevingsredenen (ARM64 vs x64-assert).
- Lege-content responses van qwen3-vl:2b komen sporadisch voor
  ("Ollama gaf geen tekstueel antwoord terug") —unner PARTIAL-dekking in battery.
- ~350 s/case → volledige 81-case battery is een urenlang traject;
  pertains bovenal prefill (~150 s) + ~6,7 tok/s CPU-generatie.

## I. Advies voor G2.7

*(wordt definitief na battery + benchmarkdata)*

- Vision-UX: live-progressinschatting grotendeels correct; overwogen of
  devision-instructie beknopter mag (meet op subset).
- Overweeg `MAX_EDGE_PX` 1024→768 ná een voor/na-batterypilot op ~20
  cases; prefill daalt naar schatting ~30-40%.
- Systeemprompt (~3124 est. tokens) is de grootste tekstpost per request;
  een vision-specifieke slankere variant verdien een A/B op kwaliteit.
