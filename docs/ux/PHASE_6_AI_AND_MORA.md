# Phase 6 — MarwanAI & MORA

Date: 2026-11-27 · Verdict: PASSED WITH LIMITATIONS

## MORA

Excluded per directive — not present in repo; no module created,
no registry entry, no dependencies. Documented as future work only.

## MarwanAI (`apps/marwana_ai.py`, 395 ln) — fully inspected

Two surfaces in one file:

1. **MarwanaAI (AI Lab)** — public GitHub candidate research:
   catalog/search, README/releases review dialogs, manual approve/
   revoke, safe download-manifest staging. Security boundary
   ("no automatic execution") enforced in UI copy + `stage()` guard.
   3-pane layout, tokenized, background worker + `_post` GUI marshal.
2. **MarwanaAIChat** — local Ollama chat: model OptionMenu + refresh,
   host profile (RAM/storage/arch), streaming via Queue→UI-thread
   `_poll_stream` batches, Stop/cancel_event, partial-answer discard,
   chat history persist, per-model diagnostics line (tokens, tok/s,
   TTFT, load), model unload on switch (off-thread), Markdown/LaTeX
   render once at completion via shared `ui.chat_formatting`.

## Assessment vs spec §8.1

Already compliant: conversation layout, message hierarchy (user/
assistant tags), input area, send + stop, loading status, error
states, model selection, history, scrolling (`see("end")`), long
message wrap, structured output (chat_formatting), diagnostics.
Ollama integration + permissions untouched.

## Changes made

None — the surface already implements the required UX; speculative
restyling of a working AI pipeline was not justified. Token migration
(P4) already applied.

## MARWANA CHAT (`apps/marwana_chat.py`, 3245 ln)

**Deferred with justification**: largest file in repo, contains
streaming/thread-safety-critical code recently hardened, and the user
is **actively editing it right now** (MarwanAI `@mention`
integration via `core/connected/chat_ai.py` + ai_response flags).
Deep UX pass scheduled as dedicated work after user's feature lands;
migration already applied. Not skipped silently — flagged as the
single biggest remaining Phase-6 item.

## Connected chat AI (user's work, noted)

`ui/chat_window.py` AI-ask/cancel/badge/status + backend ai flags +
`chat_ai` client module + locale keys + backend tests — compatible
with design tokens (`#58D6E8` literals map to ACCENT default);
will be token-aligned in Phase 7 pass.
