# Phase 6 Preparation — MarwanAI & Chat

Date: 2026-11-27 · Read-only prep.

## Architecture map

- **MarwanAI app**: `apps/marwana_ai.py` (385 ln) — classes
  `MarwanaAI` (window) + `MarwanaAIChat`; Ollama integration;
  token-migrated in P4.
- **MARWANA CHAT**: `apps/marwana_chat.py` (3245 ln) — `MarwanaChat`
  class; local AI chat w/ quality review, correction detection,
  streaming; heavy thread-safety hardening already landed.
- **Connected Chat**: `ui/chat_window.py` (1266 ln) + `core/connected/
  chat.py` — online messaging; **user just added MarwanAI mention
  integration** (`@MarwanAI` → `core/connected/chat_ai.py`,
  ai_response/ai_model flags through client→backend→tests).
- Backend: FastAPI chat endpoints incl. new `ai`/`ai_model` message
  flags (backend tests added by user).

## Phase 6 scope (from master directive §8)

- Conversation layout, message hierarchy, input area, send interaction,
  loading states, error messages, model selection, mode selection,
  history, scrolling, long-message readability, code/structured output.
- Preserve Ollama integration + model behavior; no invented
  filesystem/shell/network/computer-control permissions.
- MORA: excluded entirely.

## Risks

- marwana_chat.py is the largest file (3245 ln) — highest regression
  risk in the program; streaming `_post` guards + thread fixes recent.
- User's in-flight AI-mention feature touches the same file —
  coordinate carefully, do not revert.
- chat_window.py also recently modified (auth gate + AI buttons).

## Testing strategy

- `tools/test_marwana_chat.py`, `tools/test_chat_qa.py`,
  `tools/test_connected.py`, backend `tests/test_chat.py` (incl. new
  AI-flag tests) — run before/after.
- compileall + import smoke.
