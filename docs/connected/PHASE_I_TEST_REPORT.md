# Phase I — Test Report

## Backend (SQLite) — 308/308 PASS
- `tests/test_collaboration.py`: 20 tests — WB/note create+state,
  ops apply/reject, authZ matrix (share, workspace roles, viewer,
  archived), revocation→404, suspended account, versions+restore,
  presence, ops log catch-up, admin overview, storage keys.
- `tests/test_chat.py`: 32 tests incl. 3 new AI-flag tests
  (roundtrip, normal-not-ai, authZ bypass attempt).
- `tests/test_auth_ux.py`: 3 (login page, safe-next, ws redirect).
- Full suite incl. Phases A–H: **308 passed**.

## Desktop — PASS
- `tools/test_auth_gate.py`: 13.
- `tools/test_chat_ai.py`: 8 (mention parsing, history mapping,
  context bounds).
- `tools/test_connected.py`: 66 regression.

## PostgreSQL 16 — PENDING
Migration `0009_collaboration` written dialect-safe (JSON, FK,
indexes) but **not yet executed against PG16** — required before
sign-off.

## Browser / GUI manual — NOT PERFORMED
No browser collab page exists yet; desktop collab UI not wired;
AI-in-chat verified by unit tests + code path, not by live GUI run.
