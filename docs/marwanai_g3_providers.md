# MarwanAI Generation 3 — Providers

## Ollama (local, default)

`OllamaProvider` — thin adapter over `ai_lab.ollama_chat_stream`.
Identical payload, think-sink, math-verifier and timeout behaviour as
the pre-G3 chat path. `generation_options` (model mode) is forwarded.
Images go through the Ollama `images` contract (base64 list).

## Gemini (`core/ai_providers/gemini.py`)

- Endpoint: `POST {base}/v1beta/models/{model}:streamGenerateContent?alt=sse`
- Auth: `x-goog-api-key` header; key from DPAPI store only.
- Model discovery: `GET /v1beta/models`, filtered to models supporting
  `generateContent`/`streamGenerateContent`; TTS/live/embedding/etc.
  excluded via `_NON_CHAT_HINTS`.
- Vision capability: `model_supports_vision()` — discovery-recorded
  `cloud_model_caps` first, conservative name heuristic fallback.
- SSE parsing tolerates fragmentation, noise lines and `[DONE]`;
  `thought` parts → `think` events (never in content);
  `promptFeedback.blockReason` → honest refusal error.
- `usageMetadata` → canonical token keys for budget accounting.

### Free-tier availability (verified Nov 2026 docs)

Free-tier-eligible text models reported by Google AI Studio pricing
(include vision-capable Flash models): `gemini-3.8-flash`,
`gemini-3.5-flash-lite`, `gemini-3.6-flash`, `gemini-3.1-flash-lite`.
`gemini-2.5-flash` is deprecated for new projects (API access limited
to existing users, auto-routes Dec 2026). Free tier is per-project,
quota-limited (reported ~5 RPM / ~20 RPD Flash, ~15 RPM / ~500 RPD
Flash-Lite — not guaranteed). Image *generation* models and Gemini 4
require billing. A model found via `list_models` is NOT automatically
free — always verify on the pricing page before relying on it.

## Error taxonomy (`base.ProviderError`)

`user_cancel`, `consent_required`, `budget_exceeded`, `auth`,
`rate_limit`, `server`, `timeout`, `network`, `unavailable`,
`invalid_response`, + router-level categories. Messages are fixed
templates — never contain request content, keys or paths.

## Retry / fallback policy

See `docs/marwanai_g3_architecture.md`. Summary: ≤2 cloud retries
(1s→2s backoff, transient categories only), ≤1 fallback hop,
point-of-no-return at first visible token, cancel always wins.

## Adding a provider

Implement the `Provider` protocol (`chat_stream` yielding the
StreamEvent tuples), register in `router.default_providers()`, add
config keys under `ai.cloud_*`, extend `chat_bridge` labels. No UI
changes needed — the event contract is shared.

## G3.5.1 — Model catalog

- Local models come from `ollama_models_detailed` (/api/tags:
  name/size/capabilities). Categories are heuristic and labelled as
  such; size drives the 16 GB RAM warning.
- Cloud models come from `GeminiProvider.list_models()`; capabilities
  persisted to `ai.cloud_model_caps` on fetch. `free_tier` is ALWAYS
  "unknown" in the UI — discovery never implies free pricing.
- Favorites are per provider (`provider:name` keys), stored under
  `ai.favorite_models`; they never change routing by themselves.

## G3.7 — Release-verificatie (2026-12-01)

Actieve cloudconfig: `cloud_only` + `gemini-3.5-flash-lite`
(verified free tier, vision-capable, ~1s responses). Bij
voorkeuren: `cloud_free_tier_only=True`, budget $1.00,
`cloud_consent_persistent` intrekbaar via Settings.
Free-tier caveat: Google mag free-tier prompts gebruiken voor
productverbetering — geen gevoelige data insturen.
