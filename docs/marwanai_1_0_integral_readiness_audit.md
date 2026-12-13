# MarwanAI 1.0 — Integrale Systeemaudit (Readiness)

**Type:** Read-only audit, verificatie en rapportage.
**Datum:** 2026-12-04 · **Machine:** Samsung Galaxy Book4 Edge (Snapdragon X Plus, ARM64, 16 GB, Windows 11) — de enige testmachine.
**Scope:** MarwanAI als subsystem van MarwanaOS 1.0.0. Geen code gewijzigd; geen commits; geen live betaalde calls.

---

## 1. Executive summary

MarwanAI is een samenhangend, goed/beveiligd systeem: de G3-providerarchitectuur, G4-toolbeveiliging, G4.7-lespipeline (inclusief M6-4-hardening en M6-5-negen-diaprofiel), M6-2-chatmodularisering en M6-3-evaluatie zijn aanwezig, aan elkaar geknoopt en offline volledig getest (**46/46 PASS**). Er zijn **geen blokkerende code-defecten** gevonden.

De readiness wordt bepaald door **proces- en verificatiegaten**, niet door codefouten:

- **384 gewijzigde/nieuwe bestanden oncommitted** — álle milestone-werk (G3 t/m M6-5, B6-x) staat als WIP in de working tree; HEAD is `6372ac0` (v1.0.0-beta.5). Voor een "stabiele 1.0.0" is dit de grootste niet-technische blocker: er is geen gevalideerde, herleidbare baseline.
- Live Gemini-validatie is (correct) nooit uitgevoerd → cloudpad is offline-gate-verifieerd maar **niet live-bewezen**.
- JS-side tests (`lesson-ipc-test.js`) en live-Ollama-generatie zijn **niet automatisch gedraaid**.
- De test runner vereist de **venv-interpreter**; `python` op PATH (WindowsApps) heeft geen pytest → 11 tests falen met `ModuleNotFoundError` (omgeving, geen productdefect).

**Eindstatus: READY WITH CONDITIONS** —Conditions onder §10.

---

## 2. Onderzochte commit en Git-status

- **HEAD:** `6372ac0 chore(release): publish 1.0.0-beta.5 updater manifest`
- **Git-status:** 384 regels `git status --short` — overwegend ` M` (modified) voor MarwanAI-, Math Studio-, Whiteboard-, Release- en UI-bestanden plus `??` voor nieuwe testbestanden, `tools/`, `ui/tutorials/`, `whiteboard/app/src/math/`, docs.
- **Betekenis:** alle G3/G4/B6-0/M6-1…M6-5-opleveringen én **actieve gebruiker-WIP** (o.a. `apps/math_studio.py` B6-MS9 incrementale renderer, `core/math_html.py`, `worksheet_flow.py`) zijn oncommitted. Geen destructive Git-operaties uitgevoerd; WIP onaangeroerd.
- Recente-historiek (uit docs): G3 GO, G4.1–G4.7 GO, G4.7.6 hardening, B6-0 testinfra GO, M6-1 lab-convergentie GO, M6-2 chat-decompositie GO, M6-3 quality/eval GO (met restricties), M6-4 hardening GO, M6-5 profiel GO.

---

## 3. Architectuuroverzicht

```
Gebruiker
  └─ apps/marwana_chat.py  (MarwanaChat = 12 mixins, M6-2)
       ├─ conversation.py   → provider-plan via chat_bridge.plan_for_chat
       │                     → router.stream() → OllamaProvider | GeminiProvider
       ├─ lesson_flow.py    → LessonWorkflow (preview→edit→confirm→broker)
       │                     → whiteboard.add_lesson ToolRequest
       ├─ worksheet_flow.py → worksheet-tools (gebruiker-WIP)
       ├─ quality.py        → teacher-intelligence QA (bevroren QE aangeroerd)
       └─ providers.py      → provider-badge, consent-dialoog, cloud-picker

apps/marwana_ai.py (Lab) → core/ai_lab.py → OllamaProvider (alleen lokaal)

core/ai_providers/  router · base · local_ollama · gemini · privacy · budget · secrets
core/ai_tools/      registry · policy(+ConfirmationBroker) · executor · orchestrator · catalog
core/lesson_*       generator → content → profiles(9-dia) → whiteboard → workflow
core/               task_understanding · intelligent_routing · math_task_profile ·
                    difficulty_estimator · context_intelligence · math_verifier ·
                    math_step_verifier · math_visualizer · ai_math_vision · ai_catalog
```

Lagen zijn gescheiden: router beslist provider, policy beslist permissie, executor executeert, broker beveiligt mutaties, workflow orkestreert lessen. Tooloutput is `untrusted=True` (data, geen instructie).

---

## 4. Resultaten per auditonderdeel

### Audit A — Architectuur en integratie — **PASS**

| Controle | Resultaat | Bewijs |
|---|---|---|
| Chat correct opgesplitst, publieke interface intact | PASS | `MarwanaChat` = 12 mixins; `test_chat_modular_m62` PASS (method-telling afgedwongen) |
| Lab gebruikt gedeelde Ollama-provider, geen cloud | PASS | `test_lab_uses_shared_provider_adapter`, `test_lab_has_no_direct_ollama_stream_call`, `test_lab_stays_local_no_cloud_imports` PASS; `ai_lab.py` importeert geen `ai_providers.gemini`/router |
| Provider/task/context/math gescheiden | PASS | router.py (provider), task_understanding/intelligent_routing (taak), context_intelligence (context), math_* (wiskunde) — geen vermenging |
| Geen dubbele implementatie | PASS | één router, één executor, één broker, één lesson-pipeline; Lab en Chat delen `OllamaProvider` |
| Imports/modulegrenzen gezond | PASS | AST-importgraph over 177 core-modules: 1 "cyclus" (`config→storage→logger→config`) is **function-level lazy import**, imports slagen (verified); geen circulaire top-level imports |
| Fouten correct doorgegeven | PASS | `ProviderError.category` → router `NEVER_FALLBACK`/`RETRYABLE` → eerlijke UI-meldingen; tool `ToolResult.status`closed set |
| Logging/diagnostiek | PASS | `_diagnostics` (provider/model/tokens/verifier-status, counts only), `tool_audit` JSONL, `budget` ledger, route `diagnostics` |

### Audit B — Providerarchitectuur, privacy en kosten — **PASS** (live cloud NOT VERIFIED)

Harde eisen, alle offline-geverifieerd in code én tests:

| Eis | Status | Bewijs |
|---|---|---|
| `local_only` nooit cloud | PASS | `plan_request` local_only→`local_target` alleen; `test_local_only_never_routes_to_cloud` PASS |
| Cloud expliciet toegestaan | PASS | `plan_for_chat`: probe→`ask_consent()` UI-dialoog→re-plan zónder consent bij decline; `cloud_ask_before` + revocable `cloud_consent_persistent` |
| Geen betaalde modellen | PASS | `cloud_free_tier_only` → `gemini_free_tier(model)=="free"` vereist; tabel conservatief (`unknown`/`paid` → blocked); `test_gemini_gate_offline` PASS |
| Geen onverwachte billing | PASS | `budget.check_request` fail-closed (default maandbudget 0.0 → cloud geweigerd vóór netwerk); `reserve_request` vóór eerste cloud-poging, settles exact once; retries delen één reservering |
| Leerlinggegevens niet onbedoeld naar cloud | PASS | `gemini.py`: `privacy.minimize_messages` + `scrub_sensitive` (API-key/path-patronen) op élke tekst vóór verzending; consent per request |
| Onbekende free-tier ≠ bewezen gratis | PASS | `gemini_free_tier` returnt `unknown` default; alleen expliciete tabel = `free` |
| API-key DPAPI | PASS | `secrets.py`: DPAPI-encrypted blob (CryptProtectData), per-user |
| Provideruitval/timeout/cancel | PASS | `RETRYABLE` (rate_limit/server/timeout/network) max 2 backoff; `NEVER_FALLBACK` (user_cancel/consent/budget/auth); zichtbare tokens → geen silent restart, eerlijke partial-error; `test_ai_fallback_m63` 9/9 PASS |
| `local_only` trustworthy vs Ollama-cloud-modellen | PASS m.b.t. | `MODEL_MODES` (ai_lab) bevat alleen lokale kleinmodellen; `gpt-oss:120b-cloud` is geïnstalleerd maar **niet selecteerbaar** via router — verified bounded |

**Niet-geverifieerd:** live Gemini-call (bewust overgeslagen — geen betaalde/mogelijk factureerbare calls). De offline gates zijn exhaustief getest; het live pad is "structureel aannemelijk" maar niet "live bewezen".

### Audit C — Wiskundige en didactische intelligentie — **PASS WITH LIMITATIONS**

- **Verificatie:** `math_verifier.py` (symbolische polynomial/rational/Diophantine-verificatie, `VerificationStatus.VERIFIED` alleen bij onafhankelijke bevestiging), `math_step_verifier.py` (stapketens), `ai_math_vision.py` (observational uncertainty-analysis). `verify_math_answer` is ook voor **Gemini-antwoorden**ynchron in `finish()` gedraaid — een cloud-antwoord wordt nooit voor correct aangezien (`conversation.py:587-607`).
- **Eerlijkheid:** `test_unverifiable_answer_is_unverified_not_verified` PASS; `test_math_vision` 10/10 (uncertainty detected); theme/"onbekend"-fallbacks in lesprofiel expliciet.
- **Taakherkenning/context/moeilijkheid:** `task_understanding`, `intelligent_routing.analyze_request`, `math_task_profile`, `difficulty_estimator`, `context_intelligence` — alle getest in `task_intel_g4` (8 testbestanden) en consumpt-based door lesprofiel-quiz.
- **Beperkingen:** de kleinste lokale modellen (qwen2.5-coder:0.5b … qwen3:1.7b, qwen3-vl:2b) hebben inherent beperkte wiskundecapaciteit — de architectuur communiceert dit eerlijk (errors/uncertainty), maar **live generatie-kwaliteit is niet in deze audit gemeten**. Didactische "leerproces-ondersteuning vs alleen antwoord" is gedekt door prompt-lagen en QA-pipeline, maar subjectief.

### Audit D — Tool Use en veilige uitvoering — **PASS**

| Eis | Status | Bewijs |
|---|---|---|
| Registry immutable, permissie in definitie | PASS | `ToolDefinition.__post_init__`: level≥2 ⇒ `requires_confirmation=True`; level 3 ⇒ `enabled=False` geforceerd |
| Geen shell/PowerShell/Python-exec | PASS | `catalog.py` comment + grep: geen subprocess/eval/exec in `core/ai_tools`; alleen whitelisted domeintools (math/whiteboard/docs/apps) |
| Onbeperkte filesystem-toegang | PASS | file/document-tools zijn gescoped; geen arbitrary path-tool in catalogus |
| Level 2+ expliciete confirm | PASS | `policy.evaluate` + `ConfirmationBroker` |
| Level 3 uitgeschakeld | PASS | registry + policy dubbel afgedwongen; `test_confirmation_security_intact` PASS |
| Bevestigingen single-use, request+args-bound | PASS | `consume()` eist request_id én identieke arguments; `_used` FIFO-4096; `test_ai_hardening_m64` replay-tests PASS |
| Ongeldige args vóór handler | PASS | `validate_arguments` (type/required/enum/maxLength/min/max/items) → denied vóór execute |
| Workflow-limieten | PASS | `MAX_STEPS=5`, geen recursie/tool-chaining, stop bij denied/failed, `cancel()` |
| Timeouts/cancellation | PASS | per-tool `timeout`, executor `done.wait`+`release`, orchestrator cancel-events |
| Onbetrouwbare tooloutput | PASS | `ToolResult.untrusted=True`; output gecapt bij 8000 chars |
| M6-4 bounding | PASS | `_idem_done` FIFO-512, broker `_pending`≤256/`_used`≤4096, `_cancel_events` release+cap |

### Audit E — Persoonlijke lesgeneratie — **PASS**

**E1 Workflow:** lesverzoek → `plan_lesson` → `generate_content`/`build_lesson_profile` → preview → edit/herbouw → `classify` → confirm → ConfirmationBroker → async plaatsing (M6-4 queue+poller) → resultaat. `lesson_flow.py` hergebruikt ongewijzigd; `test_lesson_workflow_g47` + smoke `test_lesson_request_reaches_workflow`/`test_preview_can_be_generated` PASS.

**E2 Profiel `personalized_nine_slide` (M6-5):** gespecificeerd in §12 van `marwanai_personalized_lesson_architecture_m65.md`; hier de audit-check:

| Spec-eis | Status |
|---|---|
| Precies 9 dia's, vaste volgorde | PASS — `SLIDE_COUNT` assert + 34-test suite |
| Volledig witte achtergrond | PASS — `PAGE_BACKGROUND` op élke pagina + JS `theme`/`background` validatie |
| A4-landscape | PASS — `PAGE_FORMAT` per pagina |
| Dia 1 Welkom + auto onderwerp | PASS |
| Dia 2 quiz: occurringknowledge óf eerdere stof (nooit beide) | PASS — `analyze_context`+`classify_*` keuze, `voorkennis`/`eerdere_stof` |
| Dia 3/7 twee verschillende uitlegblokken | PASS — `_EXPLAIN[key][0/1]` + `_GENERIC_EXPLAIN`, apart visualisatie-element |
| Dia 4/8 twee kolommen, geen uitwerkingen | PASS — `_slide_practice`, problem-only items, leeg schrijfvlak |
| Dia 5 alleen vaste vraag | PASS — `_slide_homework_talk` |
| Dia 6 huiswerk met lege invulplekken | PASS — `_homework_items` ("blz. ____") |
| Dia 9 exact kopie dia 6 | PASS — zelfde `hw_items`-tuple (geen regeneratie) |
| Bewerkbare objecten, geen dia-afbeelding | PASS — native item-dicts |
| `generic`-profiel beschikbaar | PASS — `profile="generic"` → `None` → oude G4.7-section-pipeline; tests gepind |

**E3 M6-4-hardening:** durable webapp-dedup (localStorage rid→result), async plaatsing (worker+queue+UI-poller), eerlijke fout bij timeout ("NIET blind opnieuw"), geen vals succes, annuleer tijdens placing → eerlijke melding, broker/broker-bounding. `test_ai_hardening_m64` 19/19 PASS + GUI 14/14 (M6-4) en 14/14 (M6-5).

### Audit F — Testkwaliteit en regressies — **PASS** (met environment-caveat)

- `tools/run_ai_tests.py --all` met **`.venv/Scripts/python.exe`**: **46/46 PASS** (11 categorieën: smoke, providers_g3, task_intel_g4, tools_g46, lesson_workflow_g47, chat, lab, math_support, evaluation, hardening).
- **Environment-caveat:** `python` op PATH = WindowsApps python3.13 **zonder pytest** → 11 tests falen direct met `ModuleNotFoundError`. Geen productdefect; de runner moet met de project-venv gedraaid worden (documenteren in testdocs/CI).
- **Live tests:** `test_live_ollama_provider_available`, `test_live_llm_evaluation` — SKIPPED by design (nooit in CI).
- **Niet automatisch gedraaid:** `whiteboard/app/test/*.js` (geen node/headless browser), GUI-scripts (`_tmp_m64_gui.py`, `_tmp_m65_gui.py` — handmatig, 14/14), `_manual` live-provider tests.
- Geen flaky-tests waargenomen in deze run; testvolgorde-afhankelijkheid niet aangetoond (pytest per-file subprocess isolatie).

### Audit G — Gebruikerservaring en betrouwbaarheid — **PASS WITH LIMITATIONS**

- Streaming + cancel + sessie-isolatie: `cancel_event`, `stream_queue`, `_gen_sid`-binding (finish() schrijft naar eigenaar-sessie, niet het-viewed) — code-geverifieerd + tests.
- Provider-status badge, consent-dialoog, fallback-meldingen — aanwezig.
- **UI-blokkades:** M6-4 async-plaatsing loste de ~45s-blokkade op; quality-check loopt op daemon-thread.
- **Echte GUI-acceptatie (eerder these sprints, zelfde machine):** M6-4 14/14, M6-5 14/14 — preview/confirm/placing/done via échte whiteboard-webapp (9 pagina's, 63 objecten, profile-echo).
- **Beperkingen:** confirm-dialoog blijft modaal (worker-side 180s auto-deny; UI-dialoog zelf geen timeout — pre-existing UX); kleine lokale modellen → lange resonstijden op ARM64 mogelijk; user's math_studio WIP is instabiel-in-ontwikkeling (buiten MarwanAI-core maar in dezelfde app).

---

## 5. Uitgevoerde tests en exacte resultaten

| Test | Interpreter | Resultaat |
|---|---|---|
| `run_ai_tests.py --all` | `.venv/Scripts/python.exe` | **46/46 PASS** |
| idem | `python` (WindowsApps) | 11× `ModuleNotFoundError: pytest` — env-fout, niet product |
| `ollama_status()` live-check | venv | Ollama beschikbaar; modellen: gpt-oss:120b-cloud, qwen3-vl:2b, qwen2:1.5b, qwen2.5:1.5b, qwen3:1.7b, qwen2.5-coder:0.5b |
| AST import-cycle scan | — | 177 core-modules, 1 lazy-import cyclus (harmless) |
| Git-status inspectie | — | 384 modified/untracked, HEAD `6372ac0` |

Eerdere sprint-resultaten (deze audit hergebruikt, niet herhaald): M6-4 GUI 14/14, M6-5 GUI 14/14, M6-5 unit 34/34, M6-4 unit 19/19.

## 6. Niet uitgevoerde tests en redenen

| Test | Reden |
|---|---|
| Live Gemini API-call | Betaalde/mogelijk factureerbare externe call — spec-verboden; offline gates zijn exhaustief |
| Live Ollama-generatie | Geen Generation-call nodig voor readiness; `ollama_status`=wél checked (available) |
| `whiteboard/app/test/*.js` | Geen node/headless browser op machine |
| GUI-scripts | Reeds recent gedraaid (M6-4/M6-5, 14/14); spec beveelt geen nieuwe whiteboard-documenten aan — bestaande resultaten hergebruikt |
| `_manual` live-provider suite | Vereist echte provider-sleutels — bewuste skip |

## 7. Gevonden defecten

**Geen blokkerende productdefecten.**

Minor/informatief:
1. `python` op PATH ≠ project-venv → test-runner faalt zonder venv ( tooling/documentatiepunt).
2. Executor-idempotency replay retourneert marker i.p.v. stored resultaat (M6-4 gedocumenteerd; eerlijk, geen valse success).
3. Confirm-dialoog heeft geen UI-side timeout (worker-side 180s auto-deny wel) — pre-existing UX-punt.
4. FIFO-evictie van host rids/results — met durable dedup niet-onveilig; gedocumenteerde restgrens.

## 8. Risico's en beperkingen

- **Release-hygiëne (grootste):** 384 uncommitted bestanden — geen gevalideerde baseline; reproduceren van "de geteste state" is onmogelijk zonder commit/tag.
- **Live cloud ONVERIFIED:** alle cloud-gates zijn offline bewezen; een live Gemini-call is nooit gedaan.
- **Kleinmodel-kwaliteit:** 0.5–2b parameter modellen → real-world wiskunde-accuracy op deze hardware is structureel begrensd; architectuur is eerlijk maar productwaarde hangt af van acceptabele foutenpercentages (niet in deze audit gemeten).
- **JS-testgat:** whiteboard JS-wijzigingen (M6-4 dedup, M6-5 validatie) zijn code-reviewed en indirect via échte webapp bewezen, maar niet unit-getest.
- **Actieve WIP-contaminatie:** user's math_studio/worksheet WIP draait parallel; `test_chat_modular_m62`-constante is bros voor nieuwe chat-methoden (bekend ontwerp).

## 9. Reeds bekende beperkingen die nog bestaan

Overgenomen uit M6-4/M6-5/G3/G4-docs (ongewijzigd actueel):

1. JS-dedup/validatie niet headless getest.
2. Executor-idempotent replay → generieke fout i.p.v. stored output.
3. Confirm-dialoog modaal, geen UI-timeout.
4. FIFO-evictie host-side (niet-onveilig door durable dedup).
5. `_EXPLAIN` dekt alleen gekende topics; `_GENERIC_EXPLAIN`/invul-sjablonen voor de rest.
6. Quiz-type-keuze is context-gebaseerd met `eerdere_stof`-fallback.
7. Onbekende Gemini-modellen = `unknown` free-tier → geblokkeerd onder `cloud_free_tier_only` (correct, maar beperkt modelkeuze).
8. Live cloud-validatie nooit uitgevoerd.

## 10. Aanbevelingen, geprioriteerd

| # | Ernst | Aanbeveling |
|---|---|---|
| R1 | **Hoog** | Commit/tag de huidige state als release-candidate-baseline (of MarwanAI-subset) vóór 1.0.0 — 384 uncommitted bestanden is onhoudbaar voor "stabiele 1.0". |
| R2 | **Hoog** | Documenteer in testdocs/CI dat `run_ai_tests.py` de **project-venv** vereist (`.venv/Scripts/python.exe`); optioneel guard in `run_ai_tests.py` die pytest-presence checkt. |
| R3 | **Gemiddeld** | Één live Gemini smoke-test (gratis tier-model, lage kosten) vóór release om het cloudpad end-to-end te bewijzen — of expliciet "cloud = offline-verified only" declareren in release notes. |
| R4 | **Gemiddeld** | JS-testen draaien zodra node/headless beschikbaar is; tot die tijd M6-4/M6-5 JS-wijzigingen als "reviewed+indirect bewezen" labelen. |
| R5 | **Gemiddeld** | Evaluatie van kleinmodel-wiskunde-accuracy op de testmachine (bestaande eval-suite met live-Ollama, optioneel) om realistische Didactische-verwachtingen vast te leggen. |
| R6 | **Laag** | Executor-idempotent replay → stored output retourneren (kleine VERVOLG-fix, geen blocker). |
| R7 | **Laag** | UI-side timeout op confirm-dialoog (consistent met worker-side 180s). |
| R8 | **Laag** | `_EXPLAIN`-tabellen uitbreiden voor topics buiten de huidige dekking. |

## 11. Eindbeoordeling

| Aspect | Beoordeling |
|---|---|
| Architectuur | **PASS** — samenhangend, gescheiden lagen, geen defecten |
| Functionaliteit | **PASS** — 46/46 offline tests, workflows complete |
| Wiskundige betrouwbaarheid | **PASS WITH LIMITATIONS** — verifier-stack echt, kleinmodel-accuracy live onbekend |
| Didactische kwaliteit | **PASS WITH LIMITATIONS** — structurering/testen goed, subjectieve leskwaliteit docente-te beoordelen |
| Privacy en beveiliging | **PASS** — consent/budget/scrub/DPAPI/fail-closed alle bewezen |
| Provider- en kostenbeheersing | **PASS** (live cloud NOT VERIFIED) |
| Whiteboard-lesgeneratie | **PASS** — G4.7+M6-4+M6-5, 9-dia profiel, GUI-bewezen |
| Testdekking | **PASS WITH LIMITATIONS** — 46/46 offline; JS/live gaps |
| GUI en gebruikerservaring | **PASS WITH LIMITATIONS** — async-M6-4 gefixt, modal-confirm + kleinmodel-latency |
| **Algemene MarwanAI 1.0-readiness** | **READY WITH CONDITIONS** |

### Eindstatus: **READY WITH CONDITIONS**

**Onderbouwing:** er is geen enkele blokkerende code- of beveiligings-tekortkoming; alle hard-eisen uit de spec zijn offline bewezen (46/46, plus eerdere 14/14+14/14 GUI). De conditions zijn afgebakend en niet-blokkerend-voor-code-maar-wel-voor-release: (R1) commit-baseline, (R2) venv-documentatie, (R3) optionele live-cloud smoke of expliciete declaratie, (R4/R5) testdekking-extensions. Zolang deze.conditions vóór de 1.0.0-release worden afgetekend, is MarwanAI gereed.

---

*Audit uitgevoerd read-only. Geen productcode gewijzigd, geen commits, geen live betaalde calls, geen tweede MarwanaOS-instantie gestart. Bestaande WIP (o.a. math_studio B6-MS9) onaangeroerd.*
