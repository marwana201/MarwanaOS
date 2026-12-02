# MarwanAI Generation 3 — Privacy & Consent

## Data flow to Gemini

Only when ALL gates pass, in this order (provider + router, defence in
depth — a fallback can never bypass them):

1. `cloud_enabled` = true (Settings, default OFF)
2. Consent: `cloud_ask_before` (default ON) → per-request modal;
   OFF = standing consent, a deliberate user choice
3. `cloud_model` selected; vision requests additionally need
   `cloud_vision` + a vision-capable model
4. Budget: `reserve_request` before send (daily limit + monthly budget
   + token cap), settled exactly once
5. `cloud_include_identity` (default OFF) controls whether the
   identity prompt is added as systemInstruction

## Context minimisation (`privacy.py`)

Applied inside `GeminiProvider._to_contents` — no caller can bypass:

- `minimize_messages`: only the most recent
  `cloud_max_context_messages` (default 12) turns are sent.
- `scrub_sensitive`: Google/OpenAI/Slack/GitHub/Bearer key patterns and
  absolute Windows/UNC/POSIX paths are replaced
  (`[API-sleutel verwijderd]`, `[lokaal pad]`) — including inside the
  system prompt.
- Images: only `PreparedImage` payloads (base64 + media_type) are
  attached; file names and paths are never sent. ≤8 images, ≤1024 px.
- Attachments/images are NEVER auto-uploaded: they reach Gemini only
  through the same gated request as the text.

## Consent dialog

Modal before any cloud-capable request. With images it states
explicitly: *"De bijgevoegde afbeelding(en) worden ter analyse naar
Google verzonden."* Declining re-plans without consent — cloud targets
vanish; local path continues.

## What is never sent

- API keys (header only, DPAPI-stored)
- Full prompts/responses in logs or diagnostics
- Local file paths or file names (scrubbed; images de-identified)
- Identity prompt unless `cloud_include_identity` is ON
- Thinking/reasoning content (Gemini `thought` parts → `think`
  events, counted but never displayed or persisted)

## User controls

- Settings → AI Providers: master switch (default OFF), provider mode,
  `ask_before_cloud`, `cloud_include_identity`, `cloud_vision`,
  context window, daily limit, monthly budget, token cap.
- Chat: `☁` button = per-session explicit cloud preference (still
  subject to consent + all gates).
- Budget €0 = fail-closed: cloud simply never engages.

## Free-tier honesty

A free API tier is quota- and model-dependent; Google does not
guarantee availability. The app never presents a model as "free",
never asks for payment details, and never auto-upgrades to a paid
model. App-level budget €0 prevents *app-initiated* spend, but is not
a guarantee about the provider account — documented limitation.
