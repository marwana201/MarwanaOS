# Phase I — MarwanAI in Chat

## Reality check (audit result)
MarwanAI = **local Ollama** at `127.0.0.1:11434`, driven by
`core/ai_lab.py` (`ollama_chat_stream`, `ollama_status`,
`available_model_modes`). The backend has **no AI provider** — there
is no server-side model, no API keys anywhere in the repo, and none
were invented. AI therefore runs **on the requesting user's desktop**.

## Invocation (explicit only)
1. Type `@MarwanAI <question>` (case-insensitive, must start the
   message) in any Chat composer, or
2. Click **Ask MarwanAI** in the composer (inserts the mention).

Normal messages never trigger AI. One request at a time per window;
**Stop** button cancels (`threading.Event` → Ollama stream abort).

## Flow
1. `core/connected/chat_ai.strip_mention` detects the invocation.
2. `ai_status()` checks Ollama + picks first installed model mode.
3. Context = last 30 messages **of that conversation only**
   (`chat_service.messages` — backend already enforced membership),
   mapped to `[{role, content}]`, AI/deleted/system messages skipped,
   bounded to ~12k chars. No cross-conversation or workspace data is
   ever included; revocation is enforced by the existing chat authZ.
4. `ollama_chat_stream` generates locally (stream consumed on a
   worker thread — GUI never blocks).
5. The answer is posted via the normal send endpoint with
   `ai_response=true, ai_model=<model>` → stored in
   `chat_messages.metadata_json.ai` and rendered with a `◈ MarwanAI`
   badge for all participants.

## Identity & honesty
`metadata_json.ai` is **client-asserted** (the server cannot verify
local generation) — it is cosmetic, grants no privileges, and is
documented as such. There is no separate bot user; the response is
authored by the requesting account with the AI badge. A true bot
identity would require a schema-level sender type (future work).

## Failure behavior
Ollama offline / no model / empty / provider error / cancel → clear
status text; human chat is completely unaffected. AI errors never
break normal messaging (tested paths are isolated in `_ask_ai`).

## Private AI conversations
The existing **MARWANA CHAT** app remains the dedicated private
local-AI surface (full history, streaming UI, model picker). Connected
Chat's AI works inside *any* conversation the user can access,
including direct chats. A first-class "AI participant" conversation
type is documented as remaining work.

## Security
- Prompts never leave the user's machine except to localhost Ollama.
- No secrets in frontend, URLs, logs, or repo.
- Context limited to messages the requester is already authorized to
  read; backend membership checks are unchanged and authoritative.
- `ai_response` flag cannot bypass authZ (tested: outsider POST →
  403/404).
