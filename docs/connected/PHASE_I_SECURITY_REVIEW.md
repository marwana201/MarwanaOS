# Phase I — Security Review (collaboration + AI)

## Enforced server-side (tested)
- Collab doc access: share/workspace authZ on every REST call;
  revoked share → 404 (anti-enumeration); non-member → 404;
  archived workspace → read-only; viewer role → ops rejected 403.
- Op log: idempotent `client_op_id` replay; per-op type allowlist;
  payload size caps; `resync_required` for stale clients;
  `SELECT … FOR UPDATE` serialization per document.
- Presence: ephemeral, TTL-swept, never grants access; heartbeat
  re-validates permission.
- SSE: authenticated per-user stream; recipients recomputed from
  *current* authorization at publish time.
- AI flag: cosmetic metadata only; cannot bypass conversation
  membership (403/404 verified).

## Client-side guarantees
- AI context = only messages fetched through authorized chat API.
- No tokens/keys in URLs; Ollama is localhost-only.

## Remaining review items (honest)
- `ai_response` flag is client-asserted — a malicious client could
  badge a human-typed message as AI. Cosmetic only; mitigation would
  need a server-verified bot identity (future).
- SSE is single-process; multi-worker deployment needs a broker.
- Browser `collab.html` not yet implemented — no browser collab
  attack surface added yet.
