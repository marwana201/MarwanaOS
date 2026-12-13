# Round 49 — MarwanAI Impactanalyse (beta.6 → 1.0)

**Project:** MarwanaOS · **Scope:** MarwanAI-subsysteem
**Datum:** 2026-12-03 · **Type:** Analyse (read-only, geen implementatie)
**Bron:** `docs/roadmap/BETA6_COMPLETE_PRODUCT_AND_STABILITY_AUDIT.md`
(Round 49) + directe code-verificatie van de AI-suite

---

## 1. Afbakening van MarwanAI in de repository

"MarwanAl" uit Round 49 §3D is **bevestigd = de AI-suite** (geen
aparte component). MarwanAI bestaat uit **twee chatoppervlakken** plus
de deterministische intelligentie-laag:

| Laag | Componenten |
|---|---|
| Chat (hoofd) | `apps/marwana_chat.py` (~4.400 r — grootste monoliet) |
| Chat (lab) | `apps/marwana_ai.py` — "MarwanAI Lab": modelcatalogus + **eigen lokale Ollama-chat** |
| Providers (G3) | `core/ai_providers/` — base, router, chat_bridge, local_ollama, gemini, privacy, budget, secrets |
| Tools (G4.6) | `core/ai_tools/` — registry, policy, executor, catalog, chat_bridge, orchestrator |
| Intelligentie | `core/task_understanding`, `intelligent_routing`, `difficulty_estimator`, `context_intelligence`, `math_task_profile`, `math_intelligence`, `intent_recognizer`, `teacher_intel` |
| Wiskunde | `core/math_verifier`, `math_step_verifier`, `math_visualizer`, `algebra_engine`, `math_content/` |
| Lesworkflow (G4.7) | `core/lesson_generator`, `lesson_content`, `lesson_whiteboard`, `lesson_workflow` + `apps/whiteboard*.py` + JS `insertLesson()` |
| Overig | `core/ai_lab` (model discovery), `ai_catalog`, `ai_vision`, `ai_model_router`, `ai_math_vision`, quality-pipeline (`quality_pipeline.md`) |

**Kwantiteit:** ~30 AI-testbestanden in `tools/`; 797 tests in de
G4.x-suites alleen al (laatste run G4.7.6).

## 2. Huidige architectuur (feitelijk)

```
marwana_chat.send()
  → slash-commando's → LESWORKFLOW (G4.7.5, vroege intercept)
  → social-intent → G4.2 intel/math-plan (advisory)
  → G4.6 select_tools → ToolExecutor (registry→schema→policy→confirm)
  → G3 plan_for_chat → provider (Ollama | Gemini-free-tier)
  → ollama_chat_stream / provider-stream → quality-check (apart)

lesworkflow: is_request → plan → content → preview → confirm
  → whiteboard.add_lesson (L2) → deliver_lesson → insertLesson()
```

Scheiding van verantwoordelijkheden is intact; de workflow is
volledig provider-onafhankelijk (G4.7.6 GO).

## 3. Status van G3 en G4

| Fase | Status |
|---|---|
| G3 providerarchitectuur | **GO** — Ollama lokaal, Gemini optioneel onder consent/budget/privacy, `cloud_free_tier_only`, secrets veilig |
| G4.1–G4.5 intelligentie | **GO** — task understanding, routing, difficulty, context, math-intelligence+visualizer |
| G4.6 tool-use | **GO** — registry/policy/executor/catalog/orchestrator + confirm-UI |
| G4.7.1–G4.7.6 lesgeneratie | **GO** — planner → content → IPC → chat-workflow → hardening; 797 regressietests, 14/14 GUI |

## 4. Relevante Round 49-bevindingen voor MarwanAI

| R49-bevinding | Betrekking op MarwanAI |
|---|---|
| §3D "MarwanAl" = AI-suite | Bevestigd; naamverwarring opgelost |
| §2.2 `marwana_chat.py` 4.307 r | **Grootste monoliet** — nu ~4.400 r na G4.7.5; decompositie-kandidaat #1 (B6-6) |
| §13.6 duplicatie `marwana_ai` vs `marwana_chat` | **Bewezen kloof** (zie §5) |
| §3B Math Studio testdekking "onduidelijk" | AI-suite zelf heeft 797+ tests; Math-Studio↔AI-grens dunner |
| B6-5 Fase "AI-kwaliteit & Teacher Intelligence" | Direct.MarwanAI-fase: quality-metrics, math_verifier-dekking, teacher_intel-eval, provider-fallbacks |
| §15 risiko "prestaties" | MarwanAI-specifiek: provider-call latency, preview-grootte, workflow-geheugen |

## 5. Openstaande technische problemen

**Bewezen:**

1. **MarwanAI Lab omzeilt de G3/G4-pijplijn** — `apps/marwana_ai.py`
   roept `core.ai_lab.ollama_chat_stream` direct aan: géén
   providerrouter, géén tool-laag, géén quality-check, géén
   consent/budget-flow. Lokaal-only dus privacy-ok, maar twee
   chatervaringen met verschillende capaciteiten = inconsistentie
   en maintenance-duplicatie.
2. **`marwana_chat.py` monoliet** (~4.400 r) — alle G4.x-functies
   in één bestand; extractie van lesworkflow/tool-laag naar eigen
   module is de grootste decompositie-kans.

**Potentieel (niet live-bewezen):**

3. IPC-timeout→host-restart-tussen-door kan theoretisch een dup
   doc geven (G4.7.6 gedocumenteerde grens; fail-safe
   foutafhandeling dekt het)
4. Bevestigingsdialoog synchron op UI-thread (tot ~45s bij trage host)
5. `_lesson_rids`(200)/`_lesson_results`(50) FIFO-evictie — na
   extreme volumes kan een oude rid opnieuw queue'en
6. Quality-check coverage: `_maybe_quality_check` is optioneel en
   wordt overslagen op/social/local-responses — dekking niet
   exhaustief gevalideerd
7. Gemini-pad: code gereed maar in deze sessie niet live getest
   (Ollama-route wél) — B6-5 moet beide routes evalueren

**Architectonale risico's:**

8. Testsprawl: ~30 AI-testbestanden in `tools/` naast ad-hoc
   `_tmp_*` scripts — B6-0 hervorming nodig
9. Geen CI-testgate voor AI-suites (`.github/workflows/release.yml`
   is release-only) — regressies kunnen onopgemerkt sluipen
10. `teacher_intel` (1.833 r) en `math_visualizer` (1.753 r) zijn
    grote modules; stabiliteit goed (tests) maar wijzigingsrisico
    bij toekomstige phases

## 6. Integratieproblemen (Chat ↔ Studio ↔ Whiteboard)

| Keten | Status |
|---|---|
| Chat → lesworkflow → whiteboard.add_lesson | ✅ GO (G4.7.5/6) |
| Chat → math tools (solve/calc/analyze) | ✅ G4.6 |
| Chat → visualisatie → whiteboard.add_visualization | ✅ G4.5/G4.6 |
| Whiteboard → formule-editor → Math Studio | ✅ (user-side Fase 2.x,lopend) |
| Math Studio → whiteboard_bridge → whiteboard | ✅ blok→items |
| **MarwanAI Lab ↔ hoofdpijplijn** | ❌ **ontkoppeld** (bevinding 1) |
| Provider ↔ quality-engine | ✅ gescheiden, quality apart |

## 7. Prioriteiten voor beta.6 (MarwanAI-deel)

Voorgestelde MarwanAI-fases, aansluitend op R49-pijlers:

- **M6-0 — Fundament:** AI-testselectie in B6-0-gherstructureerde
  testsuite opnemen; smoke-test "chat+les+tool" als releasegate.
- **M6-1 — Lab-convergentie:** MarwanAI Lab-chat routeren via
  `plan_for_chat` of expliciet labelen als "eenvoudige lokale
  modus"; geen stille capaciteitsverschillen.
- **M6-2 — MarwanAI-ontvetting:** `marwana_chat.py` opsplitsen —
  lesworkflow, tool-laag en provider-routing naar eigen modules
  (interface-behoudend, geen gedragswijziging).
- **M6-3 — Kwaliteitsevaluatie (B6-5):** case-suite NL-lesvragen →
  verified-answers; math_verifier-dekking; provider-fallback
  zonder Ollama; Gemini-route live-test (free tier only).
- **M6-4 — Hardening-restpunten:** UI-thread-nonblocking voor
  plaatsing, FIFO-grenzen evalueren, timeout-recovery documenteren.

## 8. Voorgestelde ontwikkelfases (volgorde)

1. **B6-0** (R49): testinfra — AI-suites meenemen.
2. **M6-1** Lab-convergentie (klein, hoge consistentiewaarde).
3. **M6-3** Kwaliteitsevaluatie (B6-5 invulling).
4. **M6-2** Ontvetting (groot, na stabilisatie van features).
5. **M6-4** Rest-hardening.
6. **B6-7** release-audit.

## 9. Risico's en afhankelijkheden

- M6-2 hangt af van B6-0 (tests moeten eerst stabiel gestructureerd
  zijn om refactors uit te voeren);
- M6-3 Gemini-test vereist geldige free-tier key + consent-flow;
- Quality Engine blijft frozen — elke "AI-kwaliteits"wijziging moet
  buiten de engine om (routering, context, verificatie-dekking);
- MarwanAI Lab-wijziging raakt `core/ai_lab` — aparte testdekking
  (controleren in B6-0).

## 10. Acceptatiecriteria (per voorgestelde fase)

- **M6-1:** Lab-chat gebruikt providerrouter of toont expliciete
  "lokale modus"-badge; geen functionele regressie; tests groen.
- **M6-2:** marwana_chat.py <2.500 r; alle G4.x-suites + GUI-flow
  (les→preview→confirm→doc) ongewijzigd groen.
- **M6-3:** case-suite ≥90% verified-correct op tratamiento
  topics; fallback zonder Ollama graceful; Gemini free-tier live
  PASS of honest unavailable.
- **M6-4:** plaatsing non-blocking of ≤5s UI-block; gedocumenteerde
  FIFO-grenzen; timeout-recovery-pad getest.

---

*Analyse-only. Geen productbestanden gewijzigd. Wacht op expliciete
goedkeuring voor de eerstvolgende ontwikkelfase (M6-1 of B6-0).*
