# Phase G — MarwanaOS Chat: Design Document

Status: implemented and verified (see `PHASE_G_FINAL_REPORT.md`).

MarwanaOS Chat is the central messaging application inside MarwanaOS:
direct (1:1) conversations, group conversations, realtime delivery over
SSE, read receipts, unread tracking, reactions, replies, search,
presence/typing, Phase D notification integration, blocking and
reporting, a native desktop client, and a privacy-safe Owner Console
overview.

## 1. Architecture

```
ui/chat_window.py            Tkinter Chat window (registry app "Chat")
core/connected/chat.py       ChatService — auth, retries, SSE client
core/connected/admin_chat.py AdminChatService — Owner Console calls
core/connected/client.py     AccountClient.chat_* HTTP methods
core/connected/http.py       SSE streaming support (iter_lines)

api/v1/chat.py               user-facing chat router (~30 endpoints)
api/v1/admin_chat.py         admin overview + report review
services/chat_service.py     conversations, membership, groups, blocks,
                             reports, admin overview
services/chat_messages.py    send/edit/delete/reply/reactions/history/
                             search/read-state/notifications
services/chat_events.py      in-process SSE pub/sub + replay buffer
models/chat.py               ORM models + enums
migrations/versions/0007_chat.py
```

Boundaries are enforced: routers only translate HTTP ↔ Pydantic;
all authorization and persistence live in services; the desktop
window never touches the network directly.

## 2. Database schema (migration `0007_chat`)

### `chat_conversations`
`id` (uuid36 PK), `conv_type` (`direct|group`, CHECK), `title`,
`status` (`active|closed`), `created_by_user_id` FK→users CASCADE,
`direct_key` (nullable, UNIQUE — canonical `uuid_a:uuid_b` pair key for
direct dedup), `last_message_id`, `last_message_seq`,
`last_message_at`, `seq_counter` (per-conversation monotonic sequence
for stable ordering + read cursors), `metadata_json`, timestamps.

### `chat_conversation_members`
`id`, `conversation_id` FK CASCADE, `user_id` FK CASCADE,
`role` (`owner|admin|member`), `status` (`active|left|removed`),
`joined_at`, `left_at`, `last_read_seq` (int cursor),
`last_read_at`, `notify_pref` (`all|mentions|none`),
`muted_until`, `archived_at`, `pinned`, timestamps.
UNIQUE(conversation_id, user_id); CHECKs on role/status.

### `chat_messages`
`id`, `conversation_id` FK CASCADE, `seq` (per-conversation),
`sender_user_id` FK CASCADE, `msg_type` (`text|system`), `content`
(Text), `client_key` (idempotency), `reply_to_id` (self-FK, SET NULL),
`edited_at`, `deleted_at`, `deleted_by_user_id`, timestamps.
UNIQUE(conversation_id, seq); UNIQUE(conversation_id, sender_user_id,
client_key) — client-generated idempotency key prevents duplicate
sends on retry.

### `chat_message_reactions`
`id`, `message_id` FK CASCADE, `user_id` FK CASCADE, `emoji`,
timestamps. UNIQUE(message_id, user_id, emoji).

### `chat_blocks`
`blocker_user_id`, `blocked_user_id`, `reason`, timestamps.
UNIQUE pair, CHECK blocker ≠ blocked.

### `chat_reports`
`reporter_user_id`, `target_type` (`account|message|conversation`),
`target_id`, `reason`, `details`, `status` (`open|resolved|dismissed`),
`resolved_by`, `resolved_at`, timestamps.

### `chat_events`
Durable per-user event rows used as the SSE replay buffer
(`id` autoincrement, `user_id`, `event_type`, `payload` JSON,
`created_at`). Bounded retention; see §7.

`users.show_presence` (Boolean, default true) added by the same
migration — privacy control for presence visibility.

## 3. Conversation model

- **Direct**: `POST /conversations/direct {user}` resolves the target
  by username / email / uuid. `direct_key` is the sorted pair of user
  ids; a UNIQUE constraint plus `INSERT ... ON CONFLICT`-style
  get-or-create guarantees exactly one DM per pair, even under
  concurrency. Self-DM rejected.
- **Group**: `POST /conversations/group {title, member_ids[]}` —
  creator becomes `owner`; other refs resolved server-side.
- Members see `other_user` profile summary (username, display_name)
  for direct conversations and member lists for groups; nothing else
  is exposed.
- `status=closed` groups reject new messages but keep history.

## 4. Membership & roles

Roles: `owner` > `admin` > `member`.

- Owner: everything — rename, add/remove members, set roles,
  transfer ownership, close group.
- Admin: add/remove non-owner members, set member/admin roles
  (cannot touch owner, cannot grant owner).
- Member: read, send, react, reply, leave.
- Clients can never set their own role; `set_member_role` and
  `add_member` validate actor permissions server-side.
- Final owner cannot be removed or leave without transferring
  ownership first (service raises `ChatError`).
- Ownership transfer is a single transaction: demote old owner to
  admin, promote target to owner, emit audit + SSE events.
- **History policy**: new members only see messages with
  `seq > joined_seq` (the conversation's seq at join time). Existing
  history is not silently exposed. Leaving sets `status=left`;
  removed members lose all future access immediately (every query
  filters on active membership).

## 5. Message lifecycle

- Send: content validated (non-empty, ≤4000 chars), server timestamp,
  `seq` allocated under a row lock on the conversation
  (`seq_counter`), sender identity always from the auth token —
  client cannot spoof. `client_key` idempotency: a retry with the
  same key returns the already-persisted message (`created=false`).
- Edit: own messages only, within `chat_edit_window_minutes`
  (default 15), not after deletion; sets `edited_at`. Admins cannot
  edit others' messages.
- Delete: own messages soft-deleted (`deleted_at`, content retained
  in DB but never serialized — API returns `deleted: true` with no
  content). Group owner/admin may delete any message
  (`moderation` flag in audit); emits `message_deleted_by_mod`.
- Replies: `reply_to_id` must reference a message in the same
  conversation; deleted/missing parents serialize as
  `reply_deleted: true`.
- Reactions: controlled emoji set validated server-side
  (`chat_allowed_emojis`); UNIQUE(message,user,emoji) prevents
  duplicates; add/remove via POST and DELETE (`?emoji=` query param
  because the desktop HTTP client has no DELETE body).
- Message types `text` and `system` only; other types reserved.

## 6. History, pagination, search

- Cursor pagination on `seq`: `GET .../messages?before=<seq>&limit=`
  returns newest-first page; client walks backwards. Max limit
  enforced (default 50, cap 100).
- Indexes on `(conversation_id, seq)`, `(conversation_id,
  last_message_at)`, `(sender_user_id)`, `(user_id)` membership.
- Unread count per conversation = messages with `seq >
  last_read_seq` excluding own sends — computed via COUNT, no
  per-user message rows.
- Search: `GET /chat/search?q=&conversation_id=` — `ILIKE` on
  `content` restricted to active memberships; conversation filter
  additionally enforced. Bounded result count.

## 7. Realtime (SSE)

`services/chat_events.py` mirrors the Phase D `notification_events`
pattern: a single-process `asyncio` pub/sub plus a per-user durable
`chat_events` table used as a replay buffer.

- `GET /api/v1/chat/stream` — authenticated SSE. On connect the
  server emits an immediate `connected` event, then replays missed
  `chat_events` rows (bounded by `Last-Event-ID` / since cursor),
  then live events, with heartbeats.
- Events are published **post-commit** via SQLAlchemy
  `after_commit` session hooks — a rolled-back transaction never
  emits. Payloads carry ids/seq/type only; clients refetch content
  through authorized REST endpoints, so SSE never leaks message
  bodies to unauthorized subscribers (they simply receive no events
  for conversations they aren't members of).
- Event types: `message`, `message_edited`, `message_deleted`,
  `reaction`, `read`, `typing`, `presence`, `member_*`,
  `conversation_*`, `report_resolved`.
- Desktop `ChatService.start_stream()` runs the SSE reader on a
  daemon thread; events are marshalled to Tk via `window.after`.
  On stream failure it backs off and the UI falls back to polling
  (`POLL_FALLBACK_SECONDS = 30`) plus manual refresh.
- **Limitation**: single-process pub/sub. Multi-worker deployments
  would need a shared broker (documented, not required — no Redis
  dependency introduced).

## 8. Presence & typing

- Presence is bounded in-memory state in `chat_events.py`
  (user → {status, last_seen}); refreshed by SSE connect/disconnect
  and explicit heartbeat. `users.show_presence=false` hides the
  user entirely (they appear offline and their last_seen is not
  disclosed).
- Typing: `POST .../typing` is rate-limited and relayed as a
  transient `typing` event to other members only; expires
  client-side (~4 s). Never persisted.
- Presence/typing failure never blocks message delivery — all
  delivery paths degrade gracefully.

## 9. Read receipts & unread

- `last_read_seq` per member; `POST .../read {seq}` advances it
  monotonically (never backwards — `GREATEST` semantics).
- `POST .../unread` resets cursor to mark unread for testing/UX.
- Unread counts are returned in the conversation list payload.
- Read state changes emit `read` events so peers can render
  ✓✓-style receipts for direct conversations (last-read seq of the
  peer vs message seq).
- Own messages never count as unread.

## 10. Notifications (Phase D integration)

- `chat_messages.send_message` calls `notify_users` for other
  members after commit, category `"message"` (added to the
  notification enum and `OPTIONAL_CATEGORIES` so users can mute it).
- `metadata` = `{conversation_id, message_id}` → notification click
  deep-links into the conversation.
- Respects: per-member `notify_pref` (`all|mentions|none`),
  `muted_until`, per-conversation prefs, global Phase D preferences.
- Sender is never notified of their own message; one notification
  per recipient per message (dedup by construction — single
  `notify_users` call).
- Group "mentions" are not implemented this phase; `notify_pref`
  values are stored for forward compatibility.

## 11. Blocking & reporting

Blocking policy (documented, tested):

- Blocked user cannot *initiate* a new DM with the blocker
  (`create_direct` rejects).
- Existing DM: blocked user's sends are rejected with a generic
  error; the block is not revealed.
- Group chats are unaffected (blocking is a DM-level control).
- `GET /chat/blocks` lists the caller's own blocks only.
- Block/unblock emit audit events without message content.

Reporting:

- `POST /chat/reports` — target_type `account|message|conversation`,
  reason category + optional details.
- Reports land as `open` in `chat_reports`; no automatic punitive
  action. Admins review via `/admin/chat/reports` and resolve or
  dismiss (audit-logged).
- **Privacy**: admin endpoints expose report metadata and reporter
  identity only — never message content, never conversation
  transcripts. There is intentionally no admin message-browsing
  endpoint.

## 12. Desktop application

`ui/chat_window.py` (~1270 lines) — registered as app **"Chat"**
(the name "MARWANA CHAT" belongs to the local AI app
`apps/marwana_chat.py`).

- Three-pane layout: conversation sidebar (search, pin/mute/archive
  indicators, unread badges, previews) · message area · optional
  info panel (members, roles, group actions).
- Bounded rendering: history pages in lazily ("Load earlier"),
  newest page rendered on open; no unbounded widget trees.
- Composer: multiline, Enter=send / Shift+Enter=newline, char-limit
  feedback, reply context bar, send-failure keeps draft.
- All network I/O on worker threads; UI updates via `window.after`.
- Status bar shows connection state (connecting/online/
  reconnecting/offline/signed-out) driven by SSE status callbacks.
- Group info panel: member list with roles, add/remove (permission-
  aware), rename, transfer ownership, leave, close.
- DM header: peer username/display name + presence dot.
- i18n: ~75 `chat.*` keys in `locales/en.json` + `nl.json`; all
  user-visible strings go through `tr()`.

`core/connected/chat.py` `ChatService` follows the
`invitations.py` pattern: `_token_or_refresh`/`_call` with automatic
refresh-on-401, `ChatResult` envelope, `start_stream()`/`stop_stream()`
SSE lifecycle, `on_event`/`on_status` callbacks.

## 13. Owner Console

New **Chat** tab (`ui/owner_chat.py` + `admin_chat.py` +
`api/v1/admin_chat.py`):

- Aggregate cards: total/direct/group conversations, active
  memberships, total messages, messages last 7 days, open reports,
  live SSE connection count.
- Report list with status filter; resolve/dismiss actions
  (audit-logged server-side).
- Explicit privacy note in the UI; **no message-content access
  exists anywhere in the admin API**.

## 14. API surface (`/api/v1/chat`)

Conversations: `GET/POST /conversations`, `POST
/conversations/direct`, `POST /conversations/group`, `GET/PATCH
/conversations/{id}`, `PATCH .../prefs`, `POST .../read`,
`POST .../unread`, `POST .../leave`, `POST .../close`,
`GET/POST/DELETE .../members[/{uid}[/role]]`, `POST .../transfer`.
Messages: `GET/POST .../messages`, `PATCH/DELETE
.../messages/{mid}`. Reactions: `POST/DELETE
/messages/{mid}/reactions`. Read state, `GET /search`, `GET/POST
/presence`, `POST .../typing`, `GET /stream` (SSE), `GET/POST/DELETE
/blocks`, `GET/POST /reports`, `GET/PATCH /settings`.
Admin: `GET /admin/chat/overview`, `GET
/admin/chat/reports`, `POST /admin/chat/reports/{id}/resolve`,
`GET /admin/chat/health`.

All endpoints: JWT auth (`get_current_auth`), per-route rate limits
via the Phase B limiter, consistent error envelope
`{code, message, ...}`, Pydantic schemas in `schemas/chat.py`.
Suspended and soft-deleted accounts are rejected at the auth layer.

## 15. Security summary

- Membership checked on every conversation/message/member route.
- Sender identity server-side only; `client_key` idempotency.
- Role escalation impossible (no self-role endpoints; service-level
  checks).
- Atomic ownership transfer; final-owner protection; removed members
  lose access immediately.
- Search/history/pagination all membership-scoped.
- SSE subscription is per-user token; events fan out only to active
  members; payloads contain no message bodies.
- Blocks enforced at DM creation and send.
- Reports are metadata-only for admins; audit events never store
  message content.
- Rate limits on send/typing/DM-create/report endpoints.

## 16. Performance notes

- Per-conversation `seq` gives O(log n) cursor pagination and cheap
  unread counts; indexes on all hot paths.
- Conversation list does one query + one member-count/preload pass —
  no N+1.
- SSE replay buffer bounded (`chat_events` retention swept on
  subscribe); in-memory presence/typing maps are bounded by design.
- UI renders ≤ page-size message widgets; earlier pages load on
  demand.
- Single-process SSE is the documented ceiling; horizontal scaling
  requires a broker (out of scope, no Redis dependency added).

## 17. Known limitations

- Single-process realtime (see §7); multi-instance deployments need
  a shared event bus.
- Presence is coarse (online/offline + last_seen), in-memory only —
  restarts reset it; documented privacy trade-off.
- Mentions are not parsed; `notify_pref=mentions` is stored but
  behaves as `all` until mention support lands.
- No file/media messages, no typing persistence, no read-receipt
  granularity beyond per-member last-read seq.
- GUI windows are code-reviewed and service-tested; manual smoke of
  the full desktop flow is recommended before release.
- Invitation integration: Phase F invitations are platform-level;
  group membership uses direct member-add (owner/admin permission).
  No invitation-acceptance gate for group adds — documented policy.
