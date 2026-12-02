# MarwanAI Generation 3 — Architecture

Status: G3.2–G3.6 implemented and tested; G3.7 live verification pending
API key. Local-first, cloud-optional, privacy-first.

## Overview

```
marwana_chat.send()
  └─ chat_bridge.plan_for_chat()          (consent flow, G3.5)
       └─ router.plan_request()           (deterministic, explainable)
            ├─ local_target()  → ai_model_router.route()  (RAM/vision)
            └─ cloud_target()  → Gemini gates (no network)
  └─ worker thread
       ├─ legacy path: ai_lab.ollama_chat_stream()   (local_only / no plan)
       └─ provider path: router.stream()
            ├─ OllamaProvider  → ollama_chat_stream (identical contract)
            └─ GeminiProvider → v1beta streamGenerateContent (SSE)
```

## Provider modes (`ai.provider_mode`)

| Mode | Behaviour |
|---|---|
| `local_only` (default) | Always Ollama; cloud is never contacted. `plan_for_chat` returns `None` → 100% legacy path. |
| `hybrid_auto` | Ollama preferred; Gemini only when `cloud_enabled` + consent + `cloud_vision` (for images) + budget gates pass. |
| `cloud_only` | Gemini always; provider yields the precise gate error. No fallback. |

## Routing decision table (`router.plan_request`)

- `local_only` → Ollama target or `plan.error`.
- `cloud_only` → Gemini target unconditionally (gates enforced in provider).
- `hybrid_auto` → local primary + cloud fallback when all gates pass;
  cloud primary only when local unavailable or `prefer_cloud`.
- Vision requests: cloud target additionally requires `cloud_vision`,
  a vision-capable model (`cloud_model_caps` from Settings discovery,
  name-heuristic fallback), consent and budget.

## Fallback & retry (`router.stream`)

- Max 2 cloud retries, backoff 1s→2s, cancel-aware; only for
  `rate_limit`/`server`/`timeout`/`network`.
- Max 1 fallback hop; `fallback` + `status` events inform the UI.
- Provider `done` is intercepted and re-emitted once with router
  diagnostics — exactly one `done` per request.
- Once visible `chunk` tokens were emitted, a provider failure ends
  with an honest "incomplete" error — never a second contradictory
  answer.
- Never retry/fallback on: `user_cancel`, `consent_required`,
  `budget_exceeded`, `auth`. `unavailable` IS fallback-eligible.
- One budget reservation per logical request; retries share it.

## Stream event contract

Providers yield `("chunk"|"think"|"status"|"error"|"done"|"fallback", …)`
— identical tuples to the Ollama worker queue, so all UI panels
(progress, thinking indicator, cancel) work unchanged.

## Vision (G3.6)

- `ai_vision.prepare_images`: in-memory decode, EXIF transpose,
  ≤1024 px edge, PNG/JPEG output, ≤20 MB input, ≤8 inline images per
  cloud request.
- Gemini `_to_contents` attaches `inline_data` parts to the LAST user
  turn only; non-`PreparedImage` payloads (paths, bare strings) are
  dropped — fail-closed.
- Local vision unavailable + cloud vision possible → provider path
  takes over (consent dialog explicitly mentions image upload).
- `ai_math_vision.apply_vision_instruction` applies to BOTH paths.

## Math Verifier

- Local path: inline inside `ollama_chat_stream` (badge streamed).
- Cloud path: `chat_bridge.verify_math_answer` runs the SAME
  `verify_math_response` post-hoc in `finish()`, before persistence.
  A Gemini answer is never assumed mathematically correct.

## Model discovery

`GeminiProvider.list_models()` → `GET /v1beta/models`, filtered to
`generateContent`/`streamGenerateContent`, non-chat hints excluded.
Settings "Fetch models" persists `ai.cloud_model_caps`
(`{vision, streaming}` per model) used by the vision gate.

## API key management

DPAPI (`DpapiFileStore`, CryptProtectData, per Windows user) via
`core/ai_providers/secrets.py`. Key file `gemini_api_key.bin` under the
data dir. Never in config, logs, errors or diagnostics. Masked hint
shows last 4 chars only. Corrupt/missing → treated as absent
(fail-closed).

## Configuration keys (`ai.*`)

`cloud_enabled` (false), `provider_mode` (local_only), `cloud_provider`,
`cloud_model`, `cloud_ask_before` (true), `cloud_allow_fallback`,
`cloud_include_identity` (false), `cloud_vision` (false),
`cloud_max_tokens_per_request` (1024), `cloud_daily_request_limit` (50),
`cloud_monthly_budget_usd` (0.0), `cloud_price_*_per_mtok`,
`cloud_max_context_messages` (12), `cloud_model_caps`.

## Diagnostics

Metadata only: provider, model, route_reason, error_category, retries,
fallback, elapsed, token counts, math_verifier status. No prompts,
keys, responses or personal data.

## G3.5.1 — UX overhaul, catalogus & switching

- `core/ai_catalog.py` (new, pure logic): local/cloud catalog
  normalization, category assignment (snel/standaard/krachtig/vision/
  code — name tokens + reported size/caps only, no invented
  benchmarks), 16 GB RAM warning (>9 GB), favorites
  (`ai.favorite_models`), unified `filter_catalog`,
  `cloud_model_choice` (display↔API mapping), and
  `provider_status_snapshot` — the single source distinguishing
  mode / cloud_enabled / key_status / expected provider.
- Settings → AI Providers rebuilt: provider-mode segmented control,
  honest status line (mode · local conn · cloud key-state · expected
  provider · check time; green ONLY on verified local connection),
  model catalog browser (search, provider/category/vision filters,
  name/size sort, favorites, per-provider select for Gemini).
- `cloud_model` + `cloud_model_display` persisted together — the menu
  restores by API name after restart; "— geen —" honestly means no
  cloud model (no fake "auto").
- Advanced limits panel: frame is packed directly under its toggle
  button (was appended at page bottom → appeared "unreliable").
- Chat: compact provider badge (`Ollama · mode` / `Gemini · model` /
  `Hybride · Ollama standaard`) refreshed per send — configured route
  only; actual provider still reported via status events +
  diagnostics. A running request keeps its plan snapshot; later
  Settings changes apply to the NEXT request only.

## G3.5.2 — In-chat provider & model selection

- Chat toolbar gained a provider selector (Lokaal / Cloud /
  Automatisch) and a cloud-model picker. The selector writes
  `ai.provider_mode` directly — ONE source of truth shared with
  Settings (`local_only` / `cloud_only` / `hybrid_auto`).
- "Cloud" maps to `cloud_only`: the router produces a Gemini target
  with NO fallbacks; every gate failure (key, consent, budget, model,
  disabled) surfaces as a clear provider error — never a silent local
  answer. This fixes the earlier `prefer_cloud` behaviour where a
  failed gate silently degraded to Ollama.
- Cloud model menu: "— geen —", stored model, favorites, ≤3
  recommendations, discovered models, "Meer modellen…" → shared
  catalog dialog (`apps/model_catalog.py`, extracted from Settings).
- Provider badge shows configured route; after each generation it
  shows the ACTUAL provider+model from router diagnostics until the
  next request. A running request keeps its plan snapshot — selector
  changes affect the NEXT request only.

## G3.5.2-EXTRA — Gemini catalog intelligence

- `ai_catalog.classify_gemini()` splits raw `/models` discovery into
  chat / vision / experimenteel / gemma / agents / media / overig —
  deduplicated by canonical API id. Only `chat` entries (confirmed
  streaming generation, text I/O) are selectable in chat or catalog.
- `gemini_free_tier()` maps IDs to free/paid/unknown via a VERIFIED
  table (gemini-3.8-flash, 3.6-flash, 3.5-flash-lite, 3.1-flash-lite
  are free; gemini-4-*, pro, image families paid; rest unknown).
  Discovery alone never proves free access.
- `cloud_free_tier_only` (default off) blocks non-free models in both
  hybrid and cloud_only plans — fail-closed on lookup errors.
- Catalog dialog shows classified entries with tier labels
  (gratis/betaald/onbekend); "Selecteer" exists only for
  chat-compatible models. Agents/media remain visible under "alle"
  for diagnostics only.

## G3.5.3 — Consent persistence & context toolbar

- New `ai.cloud_consent_persistent` (default False). The consent
  dialog offers "Onthouden — niet opnieuw vragen"; checking it writes
  the flag once. `plan_for_chat` skips the dialog when set — every
  OTHER gate (key, budget, vision, model) still applies.
- Revocation: Settings → AI Providers → "Cloudtoestemming onthouden"
  off → next request prompts again (read fresh per request).
- `cloud_ask_before` semantics unchanged: False = implicit consent,
  True = ask per request unless standing consent was granted.
- Chat toolbar: cloud-model picker is HIDDEN under Lokaal
  (`cloud_picker_visible`), shown for Cloud/Automatisch; Cloud with
  no model shows an explicit hint pointing at "Meer modellen…".
