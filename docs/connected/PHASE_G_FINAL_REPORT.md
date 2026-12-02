# Phase G — MarwanaOS Chat: Final Report

**Verdict: PASSED WITH LIMITATIONS** — see §10 for the full list.
Design document: `docs/connected/PHASE_G_MARWANAOS_CHAT.md`.

## 1. What was implemented

A complete messaging subsystem: direct + group conversations, full
message lifecycle (send/edit/delete/reply/reactions), cursor
pagination, search, read receipts, unread counts, realtime SSE
delivery with replay, presence, typing indicators, Phase D
notification integration, blocking, reporting, a native desktop app,
and a privacy-safe Owner Console overview.

## 2. Changed / new files

Backend:
- `backend/models/chat.py` (new, ~313 lines) — 7 tables + enums.
- `backend/models/user.py` — `show_presence` field.
- `backend/models/notification.py` — `"message"` category added to
  enum + `OPTIONAL_CATEGORIES`.
- `backend/models/__init__.py` — exports.
- `backend/services/chat_service.py` (new, ~792 lines).
- `backend/services/chat_messages.py` (new, ~462 lines).
- `backend/services/chat_events.py` (new, ~157 lines).
- `backend/services/notification_service.py` — `notify_users`
  gained optional `metadata` kwarg (mapped to `metadata_json`);
  bug fixed where the kwarg was silently dropped.
- `backend/api/v1/chat.py` (new, ~707 lines, ~30 endpoints).
- `backend/api/v1/admin_chat.py` (new, ~89 lines).
- `backend/app/main.py` — routers wired.
- `backend/app/config.py` — chat settings block.
- `backend/schemas/chat.py` (new).
- `backend/migrations/versions/0007_chat.py` (new).
- `backend/tests/test_chat.py` (new, ~701 lines, 29 tests);
  `tests/test_migrations.py` head → `0007_chat`.

Desktop:
- `core/connected/chat.py` (new, ~303 lines) — `ChatService` +
  singleton, SSE client, token refresh.
- `core/connected/admin_chat.py` (new) + admin methods moved out of
  `client.py` onto `AdminClient`.
- `core/connected/http.py` — SSE `iter_lines` streaming support.
- `core/connected/client.py` — `chat_*` methods.
- `ui/chat_window.py` (new, ~1266 lines) — full Chat window.
- `ui/owner_chat.py` (new, ~224 lines) — Owner Console tab.
- `ui/owner_console.py` — Chat tab wired.
- `core/app_registry.py` — `AppDefinition("Chat", ...)` registered.
- `locales/en.json`, `locales/nl.json` — ~95 new keys each.

Docs: this report + `PHASE_G_MARWANAOS_CHAT.md`.

## 3. Migrations

`0007_chat` (revises `0006_invitations`): creates the 7 chat tables
with FKs, CHECK constraints, unique constraints and indexes; adds
`users.show_presence`. Verified **upgrade → downgrade → upgrade** on
PostgreSQL 16.4; full chain `0001→0007` clean.

## 4. Test results (exact)

| Suite | SQLite | PostgreSQL 16.4 |
|---|---|---|
| `pytest backend/tests` | **260 passed** | **260 passed** |
| `tools/test_connected.py` | 53/53 OK | — |
| `tools/run_tests.py` | 37/38 OK* | — |
| Alembic 0007 up/down/up | — | PASSED |

\* The single failure, `test_update_foundation.py`, is environmental:
the Store Python on PATH is now an ARM64 build, so its
`binary_architecture()` assertion (`== "x64"`) fails. The identical
script **passes under `.venv` python** ("Update foundation tests
passed"). Unrelated to Phase G — no updater code was touched.

PG instance: PostgreSQL **16.4** (EnterpriseDB Windows binaries,
`C:/Users/marwa/AppData/Local/Temp/pg16bin`), database
`marwana_test_g` created with `ENCODING 'UTF8'` — the pre-existing
`marwana_test` DB is WIN1252 and cannot store emoji reactions.

New UTF8 DB was created rather than modifying the old one.

## 5. Security verification (automated, all passing)

Covered by `test_chat.py` (29 tests): direct dedup, non-member
isolation (read + send), group role enforcement (add/remove/role/
rename/transfer/close), self-promotion impossible, final-owner
protection, ownership transfer atomicity, new-member history cutoff
(`seq > joined_seq`), removed-member immediate cutoff, message
validation + `client_key` idempotency, edit window + own-only,
soft-delete content hidden, reply same-conversation enforcement,
reaction dedup + controlled emoji set, unread correctness (own
messages excluded), prefs/pin/mute/archive, membership-scoped
search, block policy (no new DM, frozen existing DM), reports flow,
admin overview metadata-only, presence privacy setting, typing
events, message notification + mute, SSE pub/sub delivery,
SSE endpoint auth rejection, suspended-account rejection, group
moderator delete.

## 6. Bugs found & fixed during implementation

- `send_message` advanced the sender's read cursor → peer's earlier
  messages wrongly counted read. Removed.
- `notify_users(metadata=...)` silently dropped — mapped attribute
  is `metadata_json`. Fixed; chat deep-link metadata now persists.
- SSE stream waited ~25 s for first heartbeat → immediate `connected`
  event on subscribe.
- Group member endpoints now resolve username/email/uuid refs
  server-side (consistent with DM creation).
- `HttpClient.delete` cannot send a body → reaction removal uses
  `?emoji=` query param.

## 7. Limitations (documented in design doc §17)

- **Single-process SSE**: pub/sub is in-memory asyncio; multi-worker
  deployments need a shared broker. No Redis dependency added.
- Presence is coarse in-memory state; resets on restart.
- Mentions not parsed (`notify_pref=mentions` stored, behaves as
  `all`).
- Group membership uses direct add by owner/admin — Phase F
  invitations are platform-level and were not extended into a
  group-invite acceptance flow (documented policy decision).
- No attachments/media/voice — explicitly out of scope.
- GUI windows are code-reviewed + service-tested; **manual smoke of
  the desktop Chat window and Owner Console tab is recommended** —
  they were not interactively clicked through.
- WIN1252-encoded databases cannot store emoji reactions — UTF8 is
  required for full reaction support (noted; PG default installs
  are UTF8).

## 8. Git & WIP preservation

- No commits, no pushes, no branches, no tags — working tree only.
- All Phase A–F WIP preserved; QuickDraw untouched.
- `git status` WIP count grew only by Phase G files (expected).

## 9. Remaining production requirements

- Shared event bus for multi-instance realtime.
- Persistent presence store if cross-restart accuracy is needed.
- Mention parsing if `mentions` notify pref is to differ from `all`.
- Group-invitation acceptance flow if desired (extend Phase F).
- Load testing of SSE fan-out and history pagination at scale.

## 10. Acceptance criteria status

All 29 criteria in mission §29 are implemented; items verified by
automated tests are marked in §5. Items requiring manual GUI smoke
(desktop window UX, Owner Console rendering) are implemented and
import-verified but flagged in §7.

**Phase H has not been started. Awaiting explicit approval.**
