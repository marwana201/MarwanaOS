# G4.2 — Mathematics Teacher Intelligence & Intelligent Capability Routing

Bepaalde: 2026-12 (G4.2 implementatiefase)
Modules: `core/math_task_profile.py`, `core/intelligent_routing.py`
Integratie: `apps/marwana_chat.py` (`send()` + diagnostics)
Tests: `tools/test_intelligent_routing_g42.py` (105 tests)

## Architectuur

```
bericht + attachments
   │
   ├─ core.task_understanding.classify_task        (G4.1, ongewijzigd)
   ├─ core.math_task_profile.classify_math_task    (G4.2, nieuw)
   └─ core.intelligent_routing.analyze_request     (G4.2, nieuw)
        → RequestIntelligence(understanding, math_profile, capabilities)
   │
   ├─ MARANAA_CHAT.send(): advisory metadata → diagnostics
   │     (task_type · math_task · task_capabilities)
   │
   └─ plan_intelligent_route(...)  (G4.2 advisory API)
        → IntelligentRoutingResult(task_type, math_task,
           required_capabilities, selected_provider/model,
           selection_reason, confidence, alternatives, gates, notes)
```

**De intelligentielaag adviseert. De G3-providerarchitectuur
(`ai_model_router` + `ai_providers.router` + `chat_bridge`) beslist
wat daadwerkelijk is toegestaan.** Er is geen enkele wijziging in
consent-, budget-, free-tier-, vision- of fallback-gates.

## Wiskundige taakprofielen (14)

`math_explanation`, `math_problem_solving`, `math_verification`,
`math_error_analysis`, `math_misconception`, `math_exercise_generation`,
`math_assessment`, `math_differentiation`, `math_lesson_design`,
`math_didactics`, `math_visualization`, `math_geometry`,
`math_statistics`, `math_curriculum`.

Context-gates:
- **math_ctx** (vergelijking of wiskunde-domein-stammen) → alle profielen.
- **edu_ctx** (les/toets/leerling/...) → pedagogy-taken
  (`_EDU_TASKS`) plus self-contextualiserende profielen
  (`_SELF_CTX_TASKS`: error/misconception/verification/solving).
- Geen context → `math_task=None` (nooit geforceerd).

Drempel `_MIN_TASK_SCORE=2.0`: zwakke support-signalen alleen
bijv. "functie") kronen geen subtaak. Afbeeldings-bijlage verscherpt
default `math_problem_solving` → `math_error_analysis`.

`education_context` bevat alleen EXPLICIET genoemde niveau/onderwerp
(havo/vwo/leerjaar/topic) — nooit verzonnen.

## Capability-mapping

Basis per `task_type` + extra per `math_task` + attachment-soorten
(image→vision, doc→document_analysis, code→code) + `long_context`
bij grote input. `system_task` → `tool_use` (G4.6-terrein, advisory
notitie). `math_verification` wordt door de deterministische Math
Verifier uitgeoefend — capability is pipelines satisfied, met notitie.

## Modelselectie (advisory)

- Kandidaten: geïnstalleerde Ollama-modellen (`/api/tags`,
  VERIFIED caps: vision/code; `context_tokens` = onbekend) +
  geconfigureerde Gemini (`gemini_free_tier`, discovery-vision).
- `_HARD_CAPS` (vision/code/long_context) moeten VERIFIED zijn;
  taal-/wiskundecaps zijn ASSUMPTIES voor chat-modellen
  (`_BASE_CAPS`) en worden als zodanig genoteerd.
- Mode-filter: `local_only`→alleen lokaal, `cloud_only`→alleen cloud,
  `hybrid_auto`→beide met lokale voorkeur (G3-pariteit).
- Voorkeur: `ai.last_mode`-model eerst, dan catalogusvolgorde.
- Geen kandidaat → `selected_*=None` + eerlijke reason +
  `alternatives` (waarom-niet per afgewezen model).

## Integratie in send()

`analyze_request()` draait per bericht vóór alle routing
(<1 ms, geen I/O). Resultaat → `_gen_intel` → bij finish in
`_diagnostics`: `task_type`, `math_task`, `task_capabilities`;
`show_diagnostics` toont compact `· {math_task|task_type}`
(alleen informatief, geen content).

## Benchmark (deze machine)

| Pad | Gemiddeld | P95 | Doel |
|---|---|---|---|
| analyze_request | 0.148 ms | 0.271 ms | <10 ms |
| plan_intelligent_route (fixtures) | 0.444 ms | 0.742 ms | <25 ms |

`plan_intelligent_route` zonder fixtures doet één extra localhost
`/api/tags`-aanroep (zelfde als bestaande G3-router);
`analyze_request` is puur CPU.

## Bekende beperkingen

- Taakprofiel is heuristisch; vakoverschrijdende pedagogy-taken
  (bijv. een geschiedenis-lesplan) kunnen `math_lesson_design`
  krijgen — capabilities identiek, label approximatief.
- `context_tokens` voor Ollama is onbekend → `long_context`
  niet-blockerend.
- `tool_use` nooit satisfied (G4.6).
- G4.1 `primary_task` kan "controleer deze uitwerking" niet als
  mathematics zien; `math_task` corrigeert dit downstream.
- Advisory-resultaat wordt (nog) niet afgedwongen — echte selectiewijziging
  is een latere fase na G4.3/G4.8.
