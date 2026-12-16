# WP-MARWANAI-01 — MarwanAI Reimagined Integration & Dependency Closure Report

**Status: CLOSED WITH LIMITATIONS**
**Basis: HEAD `4f4da34` (post WP-STARTUP-01); scope: MarwanAI IN per WP-SCOPE-01 Q1/Q2, R4H GO WITH LIMITATIONS**

## 1. Commits (5, all local, none pushed)

| Commit | Scope |
|---|---|
| `8a33640` | `feat(marwanai)` chat modularization — `apps/marwana_chat.py` → facade over new `apps/marwana_chat_parts/` (13 mixin modules + `math_editor.html`), new `ui/chat_display.py`, `ui/chat_formatting.py` math-render hooks, `apps/math_input_server.py`, `core/animation_proposals.py`, `chat_sessions` atomic-write, `ai_lab.chat_system_prompt` (cloud/local parity + study guidance + truncated-stream rejection), ai_providers M6-4 hardening, ai_tools bounded caches, `model_catalog`→`ui.dialogs` (**30 files, +6,670/−3,751**) |
| `d3d0110` | `feat(marwanai)` Reimagined workspace — `apps/marwanai_web/` (host, launcher, bridge, chat_engine 2,481 ln, accept_driver, static UI), **`apps/marwana_ai.py` deleted**, crafted `app_registry` (MarwanAI entry removed, GeoGebra excluded), crafted `settings` (web/tk `marwanai_ui_engine` preference + F-01 motion migration + release-notes clamp; tutorials/classroom_quiet excluded), `main.py` `--marwanai-web` frozen entry (**18 files, +9,006/−419**) |
| `4ee2147` | `feat(lessons)` G8.x dependency closure — `core/ai_spec_extract.py`, `core/lesson_ai_content.py`, `lesson_content`/`lesson_whiteboard` extensions, `lesson_generator` regex split, `teacher_intel.cancelled` (**6 files, +672**) |
| `173ded7` | `test(marwanai)` — 6× `test_marwanai_web_*` (137 tests), M62/M64/B6-MS5/M66 suites + e2e/owner-preview tools (**15 files, +5,110**) |
| `75587bc` | `docs(marwanai)` — R1–R4H reimagined series, user previews, ANIMATION_01–08, M61–M66 docs (**35 files, +7,728**) |

New HEAD: **`75587bc`**.

## 2. Dependency closure verified

- **Launch path:** registry "MARWANA CHAT" → `open_marwana_chat()` → `marwanai_ui_engine=="web"` (default, absent key = migrated) → `launcher.start_web_workspace()` (spawned child + handshake) → any failure → `notify_fallback` + Tk `MarwanaChat`. `"tk"` remains explicit opt-out. No code path touches the stored preference on fallback.
- **`apps/marwana_ai.py` removal (Q2):** zero remaining references — grep for `marwana_ai`/`open_marwana_ai`/`apps.marwana_ai` across the tree is clean; registry entry removed in same commit as the deletion; `test_app_registry.py` WIP (expects removal) remains for the registry-owning stream.
- **marwanai_web imports:** only committed modules (`core.i18n`, `core.chat_sessions`, `core.config`, `core.window_manager`, `core.webview_i18n`, `ui.chat_display`, `ui.chat_formatting`, `ui.design`, `core.text_limits`, `core.animation_proposals`, `core.ai_providers.chat_bridge`) — all now committed.
- **lesson_flow runtime deps:** `ai_spec_extract` + `lesson_ai_content` were untracked → committed in `4ee2147`; without them the async workflow degraded to clarify-only.

## 3. Test results

- `test_marwanai_web_*` (6 files): **137 passed**
- `test_chat_modular_m62` + `test_latex_modal_regression` + `_b6ms5_ai_doc_acceptance` + `tests/test_m66_math_input.py`: **36 passed**
- `test_ai_hardening_m64.py`: **19 passed** — required one test repair: `_start_preview` assumed the pre-G8.x synchronous workflow map; updated to pump the fake eventloop for the committed async contract (test-only change, no assertion weakened)
- `test_i18n_foundation.py`: **17 passed, 0 skips** — the `math_editor.html` consumer-wiring skip resolved by this WP (backend `i18n.js` skip may remain for its stream)
- `import main`: OK; `apps.marwanai_web.launcher/bridge/chat_engine` imports OK; `ui_engine_pref()` = `"web"` default confirmed

## 4. Config & provider preservation

- `marwanai_ui_engine` defaults to `"web"` when absent → existing users migrate silently; `"tk"` opt-out preserved; preference only changes on explicit Settings choice.
- `local_only`/`hybrid_auto`/`cloud_only`/`prefer_cloud` untouched — provider routing lives in committed `core.ai_providers` + `core.ai_lab`; diffs were hardening-only (no policy changes). Ollama settings untouched.
- Missing-provider behavior: engine/bridge return structured errors; Tk fallback engages on workspace spawn failure only.

## 5. Crafted-blob exclusions (remain WIP for owning streams)

- `app_registry.py`: GeoGebra Studio entry (geogebra_studio untracked — WP-05x conditional)
- `settings.py`: `_ttag` tutorial targets, `build_tutorials` page, `classroom_quiet` notification toggle
- `main.py`: app_lifecycle/tutorials/install_history wiring (still WIP from STARTUP-01)
- Not committed: `ui/chat_window.py` (Connected), `core/lesson_controller/*` (lesson assistant), dialog-consistency/icon/consistency-pack tests, `tests/ai/`, `tests/_m66_*` probes, `test_i18n05_*`, MarwanCraft, `MarwanaOS-Geogebra.spec`, db-shm/wal junk, locales (i18n stream — tr() falls back to English/friendly key until WP-I18N-02)

## 6. Known R4H limitations (carried forward)

- WebView2 runtime required for default path; absent runtime → Tk fallback (verified code path, runtime presence check in `launcher.webview2_runtime_present()`).
- `--marwanai-web` entry is for frozen builds; source-run workspace spawn uses the same host module.
- No manual UX acceptance required (Q10); bridge/handshake evidence from R4H stands.
- Locale keys for new chat/web strings pending i18n-consumer WP — UI shows English/fallback text meanwhile.

## 7. Remaining risks/dependencies

- `test_app_registry.py` WIP expects the committed registry state — verify it passes once its stream commits (it also expects "Connected" gating — Connected stream).
- lesson_controller/display-context WIP uncommitted — lesson assistant UI stream.
- GeoGebra registry entry still pending conditional WP-05x.

**Eindstatus: CLOSED WITH LIMITATIONS** — MarwanAI Reimagined fully integrated on the committed mainline; limitations are the deferred-stream items in §5–§7, none blocking 1.0.0-preview.1.
