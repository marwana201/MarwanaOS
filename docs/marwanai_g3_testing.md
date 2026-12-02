# MarwanAI Generation 3 — Testing

All tests are offline/mocked — no paid or uncontrolled API calls.
Live Gemini verification requires a user-supplied API key (G3.7).

## Suites

| Suite | Tests | Scope |
|---|---|---|
| `tools/test_ai_providers_g32.py` | 22 | Provider abstraction, Gemini SSE, DPAPI key, budget |
| `tools/test_provider_router_g33.py` | 37 | Routing modes, retry/fallback, cancel, double-answer prevention |
| `tools/test_privacy_budget_g34.py` | 43 | Scrubbing, windowing, reservations, concurrent limits |
| `tools/test_chat_providers_g35.py` | 43 | chat_bridge, consent flow, settings persistence, key lifecycle |
| `tools/test_vision_g36.py` | 51 | Image payload, vision gates, cloud vision routing, Math Verifier |

Regression suites (all green at G3.6): `test_ai_lab`,
`test_ai_model_router` (14), `test_ai_vision` (20), `test_math_vision`
(10), `test_edge_cases_g26` (18), `test_chat_vision_g23` (12),
`test_chat_ai` (9), `test_chat_expansion`, `test_chat_formatting`,
`test_chat_qa`, `test_connected` (53), `test_data_isolation` (11),
`test_config_persistence` (11).

## Test isolation

G3.4+ suites set `MARWANAOS_DATA_DIR` to a temp dir BEFORE core imports
so config/ledger/credentials never touch the real user profile.

## Live verification procedure (requires API key)

1. Settings → AI Providers: enable cloud, enter key (DPAPI), fetch
   models, pick a free-tier model (e.g. `gemini-3.8-flash`), set
   `provider_mode` = hybrid_auto, budget limits as desired.
2. Text test: "Leg uit waarom het product van twee negatieve
   getallen positief is." — expect `● Gemini · <model>` status, one
   `done`, token metrics, one ledger entry.
3. Vision test (only with `cloud_vision` ON + consent): harmless
   image, no personal data — verify `inline_data` parts, scrubbed
   text, provider label.
4. Fallback: invalid model name or revoked key → expect honest error,
   no silent paid route; transient failure → local takeover message.

## Known pre-existing failure

`test_update_foundation.py` — ARM64/x64 PE-assert environment issue,
unrelated to G3.

## G3.5.1

`tools/test_catalog_g351.py` — 38 tests: catalog normalization,
categories, RAM warnings, recommendations (installed-only), cloud
entries (free_tier always unknown), filters/favorites, display↔API
mapping, status snapshots (enabled≠ready), provider-switching
sequences via plan_for_chat, limit sanitization. GUI: settings window
construction smoke-tested on the dev machine; click-through
interactions NOT manually verified — reported as such.

## G3.5.2

`tools/test_chat_selector_g352.py` — 24 tests: choice↔mode mapping,
config persistence, restart restore, model-menu construction
(order/dedupe/favorites/≤3 recs), explicit Lokaal/Cloud/Automatisch
plan behaviour, cloud_only never degrading to local under
key/consent/budget failure, vision routing per mode, gate errors at
provider level. GUI: chat window construction smoke-tested (selector
state verified); click-through NIET GETEST.

## G3.5.2-EXTRA & G3.5.3

- `tools/test_catalog_intel_g352.py` — 24 tests: classification
  (chat/vision/experimenteel/gemma/agents/media/overig), dedupe,
  free-tier table (free/paid/unknown, argon≠free), ≤3 recommendations
  with verified-free first, chat-menu excludes non-compatible models,
  free-tier-only gate in hybrid + cloud_only.
- `tools/test_consent_g353.py` — 18 tests: persistent consent skips
  dialog, one-time asks every request, revocation immediate,
  ask_before=False stays implicit, declined consent replans without
  cloud, vision remains a separate gate, budget still blocks under
  standing consent, toolbar visibility helper + transitions.
- GUI smoke (real window): picker hidden under Lokaal, visible for
  Cloud/Automatisch, missing-model hint shown. Click-through of the
  consent dialog itself NIET GETEST.

## G3.7 — Live verificatie (2026-12-01, Galaxy Book4 Edge)

### Pre-live audit
PASS: DPAPI-key (connected, masked hint only), provider_mode=cloud_only,
cloud_model=gemini-3.5-flash-lite (verified free tier),
cloud_free_tier_only=True, budget $1.00, consent_persistent=False,
cloud_vision=True, identity-inclusion=AAN (expliciete gebruikerskeuze),
config-bestand bevat GEEN key of secrets.

### Free-tier verificatie (officiële bron)
Google AI Studio pricing-pagina + modelpagina, gecontroleerd
2026-12-01: `gemini-3.5-flash-lite` en `gemini-3.8-flash` =
"Free of charge" input+output; 3.8-flash input modalities
Text/Image/Video/Audio/PDF. Let op: free tier ⇒ Google kán
prompts/antwoorden gebruiken voor productverbetering;
quotum is per project, geen billing-account.
URL: https://aistudio.google.com/docs/pricing

### Live tekstgeneratie
- gemini-3.8-flash: 1× SUCCESS ('42', done=1, usage vastgelegd),
  daarna 3× HTTP 503 (transient, server-side; error correct als
  categorie `server` gesurfaceerd, geen fallback-storm).
- gemini-3.5-flash-lite: SUCCESS ('10', ~1s, done=1).
- 17×23-spec-prompt: 2× 503 — getransiente serverfout, geen bug.
- Usage-ledger: 10 requests today, $0.000965indicatief, 4 unpriced
  (mislukte requests correct NIET als 0 geboekt).

### Live vision
PASS via gemini-3.5-flash-lite: synthetische PNG (rode vierkant,
blauwe cirkel, groene driehoek, "42") correct beschreven;
usage promptTokensDetails toont IMAGE=1064 tokens → inline_data-pad
end-to-end bevestigd; 3 chunks, done=1, ~1s.

### Fallback/foutmatrix
Volledig gedekt door mocks: G3.3 (37 tests: 429/503/504/timeout/
network/auth/consent/budget/cancel, pre/post-first-token,
double_done) + G3.4 (43 budget/privacy) + G3.5.3 consent (18).
Live 503's bevestigden echte foutafhandeling.

### Security/privacy
- Key: DPAPI-bestand apart van config; corrupt blob → 'missing'
  (nooit stil geaccepteerd); geen keys in logs/rapporten.
- Scrubbing: secrets + Windows/POSIX paden; context max 12 msgs.
- Budget: reservering voor I/O, settle exact-once, TTL op stale
  pending, crash ⇒ pending sterft met proces (geen fantoom-budget;
  ongeregistreerde usage mogelijk = conservatief).

### Performance (dit apparaat)
- gemini-3.5-flash-lite: first chunk ≈0.97s, total ≈1s (tekst+beeld).
- gemini-3.8-flash: first chunk 4.34s ( succes ), 503's 0.76–4.3s.
- Ollama qwen2.5-coder:0.5b: first chunk 10.2s (incl. model load),
  total 10.3s → cloud_flash-lite ~10× sneller op simple queries.

### Regressies
15 suites, 368 tests — ALLES GROEN (zie suite-lijst hierboven).

### Bekende beperkingen
- gemini-3.8-flash was op 2026-12-01 herhaaldelijk 503 (Google-side);
  3.5-flash-lite is de nu actieve, schnellere free-tier-keuze.
- Free-tier quotum is per project; dagelijkse RPD-limieten variëren
  en zijn alleen in AI Studio zichtbaar.
