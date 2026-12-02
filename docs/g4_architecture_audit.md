# G4.0 — Architecture Audit & Roadmap
## MarwanAI Generation 4 — Intelligent AI Experience

Status: **ONTWERP — wacht op goedkeuring voor G4.1.**
Datum: 2026-12-01 · Apparaat: Galaxy Book4 Edge (X1P-42100, 16 GB, Win11 ARM64)

---

## 1. Huidige architectuur (Gemeten in code)

### 1.1 Aanroeppad per chatbericht

```
apps/marwana_chat.py :: send()
 ├─ slash-commands (/onthoud, /geheugen …)          → lokaal, geen model
 ├─ intent_recognizer.classify_social_intent()      → social shortcuts
 │    (greeting/thanks/status/identity — deterministisch, geen LLM)
 ├─ ai_vision.prepare_images()                      → base64, ≤1024px
 ├─ _retrieval_context() + _build_attachment_context()
 ├─ ai_model_router.route(message, images, mode)    → LOKALE modelkeuze
 │    (RAM-drempels voor vision, MODE-selector voor tekst)
 ├─ ai_math_vision.apply_vision_instruction()       → vision prompts
 ├─ chat_bridge.plan_for_chat()                     → PROVIDER-router (G3)
 │    ├─ probe met hypothetische consent
 │    ├─ consent-dialog (eenmalig of persistent)
 │    ├─ router.plan_request → local_only/cloud_only/hybrid_auto
 │    └─ budget.reserve_request() vóór netwerk-IO
 └─ worker-thread:
      _work_provider()  → router.stream() → Gemini SSE of Ollama NDJSON
      _work_local()     → ai_lab.ollama_chat_stream() (legacy pad)
 na finish():
      Math Verifier (inferentieel, post-hoc) + provider_metrics in diagnostics
      quality_worker (ACHTERGROND) → teacher_intel.run_quality_pipeline()
        ├─ task_intent.classify_task_intent()   (Fase 6.1)
        ├─ response_classifier.classify_response() (Fase 6.2)
        └─ quality_strategy.build_quality_strategy() (Fase 6.3)
```

### 1.2 Bestaande intelligente componenten (reeds aanwezig!)

| Component | Bestand | Rol |
|---|---|---|
| Social intent | `core/intent_recognizer.py` | Deterministische social shortcuts, substantive terms nooit onderschept |
| Task intent | `core/task_intent.py` | Deterministische classificatie: lesson_plan_*/math_*/general; referent-resolutie |
| Response classifier | `core/response_classifier.py` | Wat het antwoord ís (multi-label, eerlijke confidence) |
| Quality strategy | `core/quality_strategy.py` | Welk Quality-Engine-checks gelden per intent×response |
| Quality pipeline | `core/teacher_intel.py` | Multi-round review/improve (achtergrond) |
| Math Verifier | `core/math_verifier.py` | Deterministische verificatie: integralen, snijpunten, algebra (Fraction-rekenkunde) |
| Math vision | `core/ai_math_vision.py` | Wiskundigeanalyse van antwoorden/beelden |
| Algebra/Geometry engines | `core/algebra_engine.py`, `geometry_engine.py` | Symbolische helpers |
| Local model router | `core/ai_model_router.py` | MODE-keuze + vision-RAM-drempels |
| Provider router | `core/ai_providers/router.py` | local/cloud/hybrid, gates, fallback-regels |
| Provider bridge | `core/ai_providers/chat_bridge.py` | Consent, provider-labels, catalog-helpers |
| Catalog intelligence | `core/ai_catalog.py` | Classificatie, free-tier-tabel, favorieten |
| Context/digest | `apps/marwana_chat.py` + `core/chat_sessions.py` | Sessie-opslag, digest-samenvatting, token budget |
| User memory | `core/ai_lab.py::load_user_memory/remember_fact` | Slash-command geheugen |
| Search | `core/search_engine.py` | Retrieval-context voor prompts |
| Resource stats | `core/system.py` (psutil), `ai_model_router._ram_available_mb` | RAM/CPU |
| Runtime lifecycle | `core/ai_runtime.py` | Ollama start/stop, model-unload guards |
| Tool-laag ( embryonaal ) | `core/app_registry.py`, `app_contract.py`, `whiteboard_bridge.py` | App-definities, venstercontracten |

### 1.3 Provider- en gate-laag (G3 — bevroren basis)

`plan_for_chat` → `plan_request` → `ProviderTarget` → `router.stream` →
retry/fallback-regels (NEVER_FALLBACK: user_cancel/consent/budget/auth).
Budget: reserve→settle exact-once, TTL pending, unpriced≠0.
Privacy: DPAPI key, scrub secrets+paths, context≤12, identity opt-in,
vision apart consent, `cloud_free_tier_only` fail-closed.

---

## 2. Sterke punten

1. **Deterministische intent-laag bestaat al** (task_intent/response_classifier/
   quality_strategy) — G4.1/G4.2 bouwen darauf voort i.p.v. te dupliceren.
2. **Provider-gates zijn volwassen** — consent persistent/one-time,
   budget, free-tier, vision-scheiding; live-geverifieerd (G3.7 GO).
3. **Fallback-regels correct** — geen tweede antwoord na eerste token,
   no-fallback sets expliciet.
4. **Eerlijke diagnostiek** — provider/model/fallback/token-timings in
   diagnostics; badge toont ACTUAL provider.
5. **Resource-bewustheid aanwezig** — RAM-drempels voor vision,
   keep_alive, unload-guards.
6. **368 tests groen** — solide regressiebasis.

## 3. Technische beperkingen / hiaten t.o.v. G4

| # | Hiaat | Huidige staat |
|---|---|---|
| B1 | Taakbegrip넷werk/selectie | `task_intent`.classificeert pas in de ACHTERGROND (quality metadata), niet vóór modelkeuze. INTENTS-dekking: alleen lesplan+wiskunde+general — geen code/document/creatief/onderzoek/systeem |
| B2 | Modelselectie per taak | `ai_model_router` kiest MODE op basis van laatstekeuze/handmatig; geen taak→capability-mapping, geen difficulty-niveaus |
| B3 | Difficulty-detectie | Afwezig — geen Fast/Balanced/Advanced-schatting |
| B4 | Context-intelligentie | Digest+tail Only; geen relevante-historie-selectie, geen.explicit retrieval beyond search snippets |
| B5 | Math 2.0 | Verifier dektalyse/algebra; geen tussenstappen-check, geen foutpatronen, geen niveau-adaptatie |
| B6 | Tool-laag | Alleen slash-commands + app_registry (UI). Geen capability-profiel/contracten voor chat-tools |
| B7 | UX-intelligentie | Badge+status goed; geen taaktype/difficulty/fallback-reden zichtbaar |
| B8 | Resource-intelligence | Alleen vision-RAM-drempel; geen proactieve drukbewaking, geen unload-before-load |
| B9 | Benchmark | Geen reproduceerbare G4-benchmark; G3.7 had ad-hoc live tests |

## 4. Concrete verbeterkansen (gekoppeld aan G4.x)

- **G4.1**: Breid `task_intent`-stijl deterministische classificatie uit
  naar een `task_understanding`-laag die VÓÓR de router draait
  (chat_pipeline.orchestrator). Reuse `_SUBSTANTIVE_TERMS`-patronen.
  Output: `{task_type, confidence, signals}` → input voor router.
- **G4.2**: `task_type` + `difficulty` + `needs_vision` +
  `context_tokens` → score-functie over MODE-catalogus
  (capaciteiten uit `ollama_models_detailed`) én cloud-keuze.
  Altijd case: user-explicit modelkeuze wint.
- **G4.3**: Deterministische difficulty-features (aantal stappen
 /connectieven,/operator-dichtheid, documentlengte, task_type-weights)
  → niveau 1/2/3 → mapped op MODE's die er al zijn
  (Potato=fast, Balanced(+)=mid, Ultra=advanced) + cloud tiers.
- **G4.4**: Relevante-historie-selectie via search_engine-scoring op
  eerdere turns i.p.v. blind "last N"; digest alleen als fallback.
  Bestaande memory (slash-geheugen) blijft führend.
- **G4.5**: Math Verifier uitbreiden met tussenstappen-parser
  (detecteer "=>", genummerde stappen) + veelvoorkomende-fouten
  heuristieken; niveau-adaptieve uitleg via prompt_profile.
- **G4.6**: `tool_registry` met capability-profiel per tool;
  starters: open_app (uit app_registry), calc (algebra_engine),
  search_local. Bevestiging vereist voor write/external-acties.
- **G4.7**: Statusregel uitbreiden met `taak · niveau · reden` —
  compact, geen CoT.
- **G4.8**: `resource_manager`: psutil-based pre-flight check
  (RAM+CPU) → degrade=model-keuze; combine met bestaande unload-guards.
- **G4.9**: `tools/benchmark_g4.py`: deterministische cases per
  taaktype, mocks voor providers + optionele live-free-tier runs,
  JSON-rapport (latency/first-token/correctheid/resource).

## 5. Voorgestelde modulegrenzen

```
core/task_understanding.py   — NIEUW: task_type + difficulty (deterministisch)
core/intelligent_router.py   — NIEUW: score-functie → RouteDecision uitgebreid
core/context_manager.py      — NIEUW: relevante-historie-selectie
core/tool_registry.py        — NIEUW: capability-contracten (G4.6)
core/resource_manager.py     — NIEUW: pre-flight resource check (G4.8)
core/ai_providers/router.py  — UITBREIDEN: task/difficulty-input (geen breuk)
core/ai_model_router.py      — UITBREIDEN: difficulty→mode mapping
apps/marwana_chat.py         — plug-in punt in send() vóór provider-plan
```

Bestaande task_intent/response_classifier/quality_strategy blijven
VRWAUWBAAR voor de Quality Engine — task_understanding is een
aparte, lichtere pre-router classificatie (niet dubbel: andere timing,
ander doel, andere output).

## 6. Afhankelijkheden tussen fases

```
G4.1 task_understanding ──► G4.2 intelligent_router ──► G4.3 difficulty
        │                                                    │
        └──────────────► G4.4 context_manager (gebruikt task_ref)◄┘
G4.6 tool_registry (open_state, salons) ─► G4.7 UX toont tool-keuze
G4.8 resource_manager ─► input voor G4.2 router (capability-penalty)
G4.9 benchmark ──► alle voorgaande (eindvalidatie)
```

Volgorde049 is logisch; G4.5 (Math 2.0) is grotendeels independent
(tussentijds parser) maar profiteert van G4.3 niveau-informatie voor
uitlegdiepte.

## 7. Risicoanalyse

| Risico | Impact | Mitigatie |
|---|---|---|
| Verkeerde task-classificatie stuurt privacygevoelige vraag naar cloud | Hoog | task_understanding output is ALLEEN router-input; consent/budget/privacy-gates onaangeroerd; `local_only` untouched |
| Extra latentie door classificatie | Laag | Deterministisch regex/lexicon, <1ms; geen LLM-call |
| Modelwissel-spaghetti (MODE'sToday's catalogus is klein) | Gemiddeld | User-explicitkeuze wint altijd; fallback = configured_mode |
| Context-selectie verliest info | Gemiddeld | Altijd tail behouden + digest; selectief alleen als score-drempel gehaald |
| Tool-laag misbruikt voor OS-toegang | Hoog | Capability-profielen, allowlist, confirm-prompt voor writes, geen shell-toegang |
| Resource-check false positives | Laag | Alleen warning/degrade, nooit hard-block zonder user consent |
| Benchmark vervuilt echte config | Gemiddeld | MARWANAOS_DATA_DIR=tempdir in tests (bestaand patroon) |

## 8. Teststrategie (per fase)

- Deterministische unit tests per module (geen netwerk).
- Router-scenario's als matrix (task×difficulty×mode×gates).
- Regressie: alle 15 bestaande suites + nieuwe suite per fase.
- G4.9: benchmark-script met fixture-set (~40 cases), mockproviders
  als default, `--live` flag voor free-tier validatie.

## 9. Complexiteitsinschatting

| Fase | Complexiteit | Toelichting |
|---|---|---|
| G4.0 | — | Dit document |
| G4.1 | Klein-Middel | ~200 regels + tests; grotendeels lexicon-expansie van task_intent-patronen |
| G4.2 | Middel | Score-functie + MODE-metadata verrijken; router-plumbing |
| G4.3 | Klein | Feature-extractie + drempels; calibratie met testset |
| G4.4 | Middel | Historie-scoring + integratie in prompt-opbouw |
| G4.5 | Middel-Groot | Tussenstappen-parser is het lastige deel; Verifier zelf blijft |
| G4.6 | Groot | Tool-contracten + confirm-flow + registry; security-zwaar |
| G4.7 | Klein | UI-status |
| G4.8 | Klein-Middel | psutil-pre-flight + degrade-logica |
| G4.9 | Middel | Benchmark-harness + fixtures + rapport |

## 10. GO/NO-GO voor G4.1

**Aanbeveling: GO.** De basis is exceptioneel Suitable: er is al een
deterministische intent-pijplijn, een volwassene provider-laag en een
volledige testinfrastructuur. G4.1 is de laagste-risico, hoogste
Informationsopbrengst-fase: ze definieert de classificatie die G4.2
t/
G4.3 nodig hebben, zonder de bevroren G3-gates te raken.

**Wacht op expliciete goedkeuring.**
