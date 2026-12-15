# WP-MATH-01 — Math Studio & Generator Integration Report

**Status:** CLOSED WITH LIMITATIONS
**Branch:** main · **Uitgangspunt:** `2ca18de` (na WP-WHITEBOARD-01) → **HEAD:** `f1d6b42`
**Version:** `1.0.0-preview.1` (ongewijzigd)

---

## 1. Commits

| Commit | Inhoud |
|---|---|
| `28bdc67` | Lesson-context closure: `core/lesson_context/` facade, `lesson_orchestrator`, `lesson_profiles` (M6-5, default `personalized_nine_slide`), `lesson_workflow` 1.2, `display_context` threading-hardening, +3 testsuites (**12 files, +2389**) |
| `640ca8d` | Opgavengenerator 2.0/3.0: `math_generator`, `math_gen_engine` (3.6k ln), `math_gen_verify`, `math_gen_ai` (Cloud→Ollama→Templates via `ai_providers.router`), `math_render` + `math_document_gen` (**8 files, +7596**) |
| `418a067` | Math Studio app/model: `apps/math_studio.py` +1289, `core/math_studio.py` corruptie-backups, `core/math_html.py` gen_spec/visual_options + Edge-UDD-cleanup, `core/math_visualizer.py` +780 (**12 files, +5265**) |
| `f1d6b42` | AI Math Animations 2D: `math_animation` parameter-bindings, `math_animation_engine` SceneState-bindings, `math_animation_gen` + `math_animation_designs`, `math_verifier` M6-3, preview scene-navigatie, vision-battery + docs (**105 files, +6242**) |

**Totaal:** 4 commits, ~21.700 regels.

## 2. Architectuur & dependency map

```text
Math Studio UI (apps/math_studio.py)
  → core.math_studio (documentmodel, opslag, corruptie-backup)
  → core.math_content (committed)
  → core.math_generator / math_gen_engine / math_gen_verify (templates, deterministisch)
  → core.math_gen_ai → core.ai_providers.router (cloud→ollama→templates)
  → core.math_visualizer (gen_spec → MathVisualization)
  → core.math_html → headless Edge PDF (UDD-cleanup)
  → core.math_whiteboard_transfer → lesson_whiteboard → apps.whiteboard.deliver_lesson
AI Math Animations 2D
  → core.math_animation (spec/validatie/bindings)
  → core.math_animation_engine (runtime parameters/derived)
  → core.math_animation_gen/designs (intent→spec, scenes)
  → whiteboard animationPreviewApp (scene-chips)
  → core.math_verifier (onafhankelijk answer-check, M6-3)
Lesson-flow
  → core.lesson_profiles (M6-5) → lesson_workflow 1.2
  → core.lesson_context (facade) → lesson_controller (committed)
  → core.lesson_orchestrator
````

**Runtime-deps die op HEAD al bestonden maar de module misten (nu gesloten):**
- `apps/marwanai_web/chat_engine.py` → `core.math_document_gen` (lazy)
- `marwana_chat_parts/dialogs.py` → `core.math_render` (M6-6 async formule-render)
- `core/notification_service.py`, `ui/desktop_widgets.py` → `core.lesson_context`

## 3. Provider- & fallbackgedrag

- `math_gen_ai` hergebruikt **uitsluitend** `core.ai_providers.router` — geen tweede router.
- Volgorde: Cloud (toestemming via `ask_consent`) → Ollama → Templates.
- `provider_mode` (`local_only`/`hybrid_auto`/`cloud_only`) en `prefer_cloud` worden door de router gehonoreerd; **geen providerdefaults of gebruikersconfig gewijzigd**.
- `math_gen_verify` + `math_verifier` (M6-3): ontbrekende claim fabriceert geen VERIFIED; losse variabele is geen expressie.

## 4. Documentcompatibiliteit

- `core/math_studio.py`: `_backup_if_corrupt` preserveert corrupt origineel vóór overschrijven; `schema_version` ongewijzigd; migratiepaden onaangeroerd.
- `lesson_workflow` 1.1→1.2: `profile`-veld optioneel; `generic` reproduceert exacte G4.7-pipeline (g475/g476-tests expliciet `profile="generic"`).
- Geen persistent formatbreuken; `validate_lesson_spec`/`SPEC_VERSION` stabiel.

## 5. Validatie

| Suite | Resultaat |
|---|---|
| lesson-context/workflow/profiles/stability/flow | **250 passed** |
| generator + gen3 | **110 passed, 3 skip** |
| math_html + ai_document_integration | **64 passed** |
| studio stress/e2e/incremental/storage/export/editor | **16 + 29 + 40 + ~69 passed** (stress 3min, e2e 46s, incremental+storage 99s, export+editor 305s) |
| animation gen/designs/wb-transfer/verifier | **94 passed** |
| regressie: math_stream_integration, lesson_context_recommendations, marwanai_web_chat, lesson_lifecycle, lesson_recommendation_e2e | **120 passed** |
| `import main` | OK |

**Testreparaties (test-only, geen assert verzwakt):**
1. `test_math_studio_stress.py::test_repeated_write_failures_keep_retry_alive` — autosave-timer (1500ms) ging op trage machine tijdens `_flush` af → `AUTOSAVE_MS=60000` patch.
2. `test_math_studio_editor.py::test_failed_save_keeps_dirty` — idem + teardown-hang: dirty=True triggerde modale `askyesnocancel` in `_on_close` → `monkeypatch.undo()` + successful `_save_now()` voor teardown.
3. `core/math_html.py` — **echte defectfix**: `gen_spec`-block met `btype=="graph"` renderde BOTH viz-SVG én slope-grafiek (test `test_gen_spec_precedence_over_slope_graph` faalde) → `elif btype == "graph" and not viz_svg`.
4. `core/math_html.py` — `_schedule_udd_cleanup` werd alleen geschedule't als synchrone `rmtree` faalde; test eist deferred cleanup per render → nu altijd geschedule't (thread returnt direct als map weg is).

## 6. Bewust behouden WIP (uitgesloten streams)

| Stream | Resterende WIP |
|---|---|
| **Tutorials (DEFER, Q3)** | `apps/math_toolbox.py` `_ttag`-registrations |
| **Display Guard (WP-DG-01)** | `core/lesson_controller/state.py` dg-watcher-hunks |
| **i18n (WP-I18N-02)** | `apps/lesson_assistant.py` `tr()`-hunks |
| **GeoGebra/Share** | `geogebra*`, `shareapp`, `test_geogebra_studio.py` |
| **Junk** | `math_studio_documents.json` (root-document dump), `tools/_*` probes/CSV's |

## 7. Bekende beperkingen

1. **`personalized_nine_slide` is nu het DEFAULT lesprofiel** —averse-change t.o.v. committed baseline; `generic` is expliciet beschikbaar. MarwanAI lesson_flow roept `lw.start()` zonder profile → krijgt nine-slide. Dit is de M6-5-ontwerpinvisible; gemeld als restrictie.
2. `math_gen_engine.py` is 3.6k regels generator-code — grotendeels getest maar comprehensie-debt; belongs possibly aan een latere refactor-WP.
3. `math_render`/`math_document_gen` healed de MarwanAI lazy imports maar de chat-side features (async formule-render, document-generatie) zijn alleen smoke-getest, geen end-to-end UX.
4. Vision-battery results (`*.jsonl`) zijn artefacten van een eerdere run; de battery is rerunnable maar niet in CI vastgelegd.
5. `test_math_studio_editor.py` is een trage GUI-suite (~5min); twee autosave-races zijn gefixt maar timing-gevoeligheid kan op nog tragere machines opspelen (de guard-fixture dekt alle niet-Autosave-tests al).

## 8. Resterende afhankelijkheden & ownerbesluiten

- Geen nieuwe ownerbesluiten. Volgende streams: WP-DG-01 (Display Guard), WP-SHARE-01 (Connected share), WP-I18N-02 (locales), WP-GEOGEBRA-01 (indien WP-05x groen), WP-REL-02 (preview.1→1.0.0).
- `lesson_assistant.py` i18n-hunks vereisen locale-sleutels `lesson_assistant.*` — valideren in WP-I18N-02 vóór commit.

## 9. Git-representatie

- Geen push/fetch/tag; `version.json` = `1.0.0-preview.1`.
- Geen brede staging; alle math-kernbestanden waren ongemixt (geen crafted blobs nodig — geen foreign-hunks in de kernbestanden; `math_toolbox`/`lesson_assistant`/`state.py` komplett weggelaten).
