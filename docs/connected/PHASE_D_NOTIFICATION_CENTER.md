# Phase D — Notification Center & Targeted Notifications

Architecture and design document for the MarwanaOS Connected notification
platform. Implemented on top of the Phase B/C/C.1 account and admin
authentication foundations; nothing in those systems was rewritten.

## 1. Overview

Two experiences share one backend engine:

- **Personal Notification Center** — every online account gets a
  persistent, server-side inbox that survives restarts and works across
  installations.
- **Owner Notification Management** — authenticated online
  administrators compose, target, preview, publish, schedule, retract
  and audit notifications.

The local Owner identity has **no** implicit backend privileges; the
Owner Console notifications tab uses the same online-admin session as
the Accounts tab.

## 2. Data model (migration `0004_notifications`, additive)

### `notifications`

| column | notes |
|---|---|
| `id` | UUID string PK |
| `title`, `body` | required; body is `Text` |
| `category` | controlled vocabulary (see §4) |
| `priority` | `low / normal / high / critical` |
| `status` | `draft / scheduled / published / retracted / cancelled` |
| `targeting_mode` | `all / single / multiple` (`explicit` kept as alias) |
| `target_user_ids` | JSON list of account UUIDs for explicit modes |
| `created_by_admin_id` | FK → `admins.id`, `ON DELETE SET NULL` |
| `published_at`, `scheduled_at`, `expires_at`, `retracted_at` | UTC timestamps |
| `retract_reason` | free text, admin-only |
| `metadata` | JSON escape hatch for future integrations |
| `created_at`, `updated_at` | `TimestampMixin` |

Indexes on `category`, `status`, `created_by_admin_id`,
`scheduled_at`, `expires_at`.

### `notification_recipients`

The inbox row **is** the delivery record — there is no separate
"message" table per user.

| column | notes |
|---|---|
| `id` | UUID PK |
| `notification_id` | FK → `notifications.id`, `CASCADE` |
| `user_id` | FK → `users.id`, `CASCADE` |
| `delivery_status` | `pending / delivered / failed` |
| `delivered_at`, `read_at`, `archived_at` | UTC timestamps |
| `attempt_count`, `last_attempt_at`, `next_attempt_at` | retry bookkeeping |
| `last_error_code` | short machine code, never a stack trace |
| `created_at` | |

`UNIQUE(notification_id, user_id)` — publication is idempotent even
under concurrent publish calls (`INSERT … ON CONFLICT DO NOTHING`).

### `notification_preferences`

`UNIQUE(user_id, category)`; `enabled` boolean. Server-side source of
truth, synchronized across installations.

## 3. Categories, priorities, mandatory rules

Categories: `system`, `security`, `account`, `announcement`, `update`,
`maintenance`, `general` — validated server-side; arbitrary strings are
rejected with 422.

Priorities: `low`, `normal`, `high`, `critical`.

**Mandatory categories** (`system`, `security`, `account`) cannot be
disabled: the preferences PATCH endpoint rejects attempts with
`mandatory_category`, the UI renders them locked, and
`category_is_disabled()` returns `False` for them regardless of stored
rows. Optional categories (`announcement`, `update`, `maintenance`,
`general`) honor per-user preferences at publish time — opted-out
recipients are counted as `skipped_preference`, not delivered.

## 4. Targeting & recipient resolution

Resolution is **always server-side** at publish/preview time; client-
supplied IDs are treated as untrusted input and validated against real
accounts.

| mode | behavior |
|---|---|
| `all` | every `active` account |
| `single` | exactly one account id |
| `multiple` / `explicit` | a deduplicated list of account ids |

Exclusions (reported in previews and publish results, never silently
dropped):

- `unknown_account` — id does not exist
- `deleted_account` — soft-deleted users
- `suspended_account` — suspended users are excluded at publish time
  and receive nothing queued (documented policy)
- `incomplete_profile` — accounts without `profile_completed`

Duplicate ids in the request are deduplicated before resolution.
Previews return `{targeting_mode, eligible_count, excluded_count,
exclusion_reasons}` — no private account fields.

The `targeting_mode` + `target_user_ids` + `metadata` shape leaves room
for future group/workspace targeting without engine changes.

## 5. API

User endpoints (`Authorization: Bearer <user access token>`):

- `GET /api/v1/notifications` — inbox; filters `unread_only`,
  `archived`, `category`, `status_filter=read|unread`, `search`,
  `page`, `page_size` (≤100)
- `GET /api/v1/notifications/unread-count`
- `GET /api/v1/notifications/{id}` — own recipient row only; 404 for
  non-recipients (no existence leak)
- `POST …/{id}/read`, `…/unread`, `…/archive`
- `POST /api/v1/notifications/archive-all-read`
- `GET|PATCH /api/v1/notifications/preferences`
- `GET /api/v1/notifications/stream` — SSE (see §7)

Admin endpoints (`get_current_admin`, `type=admin_access` tokens only):

- `POST /admin/notifications/drafts` — create draft
- `GET /admin/notifications/drafts` — list drafts
- `PATCH /admin/notifications/drafts/{id}` — edit draft only
- `DELETE /admin/notifications/drafts/{id}` — drafts only; published
  history is never deleted
- `POST /admin/notifications/{id}/preview` — resolved recipient counts
- `POST /admin/notifications/{id}/publish` — requires `{"confirm": true}`
- `POST /admin/notifications/{id}/retract` — soft retraction
- `GET /admin/notifications` — publication history
- `GET /admin/notifications/{id}` — detail
- `GET /admin/notifications/{id}/stats` — delivery aggregates

Every mutating admin action appends an `AdminEvent`
(`notification_draft_created/updated/deleted`, `notification_published`,
`notification_retracted`, `notification_cancelled`,
`notification_previewed`) with admin id, target id, counts and outcome —
never bodies, tokens or secrets.

## 6. Delivery engine

Delivery is **persistent and database-backed** — the inbox row created
at publish time *is* the delivery. There is no broker, queue or
in-memory state, so nothing is lost on restart and duplicate processing
cannot create duplicates.

- **Publish** resolves recipients, skips preference-disabled optional
  categories, inserts recipient rows inside the request transaction.
  Unique constraint + `ON CONFLICT DO NOTHING` ⇒ idempotent.
- **Scheduled** notifications (`scheduled_at` in the future) stay in
  `scheduled` status with zero recipients; `process_scheduled(now)`
  publishes due ones. Callers: tests and any future scheduler loop.
- **Retries** — `mark_failed()` applies bounded exponential backoff:
  `next_attempt_at = now + min(5·2^(attempt-1), 60)` minutes, max 5
  attempts, then `failed` permanently. `process_pending()` transitions
  due `pending` rows to `delivered` and skips notifications that are no
  longer `published` (expired/retracted stop delivering).
- **Expiration** — `expires_at` is informational for display; expired
  notifications are not newly delivered by `process_pending`.
- **Retraction** — soft: status flips to `retracted`/`cancelled`,
  `retracted_at`/`retract_reason` recorded, history and inbox rows
  preserved. No destructive deletion of published data.

Operational limitation: `process_scheduled`/`process_pending` must be
invoked by *something* — there is no embedded scheduler thread in the
API process. In the dev deployment a periodic caller (or manual call)
is required; this is documented rather than hidden. Multiple workers
calling these functions concurrently are safe because all state
transitions are row-level and idempotent.

## 7. Realtime — SSE

`GET /api/v1/notifications/stream` is an authenticated
`text/event-stream` endpoint. After a publish commits, the server sends
each affected user a ping `{"type":"notification","notification_id":…}`
— **never content**. Clients refetch the inbox over the normal
authenticated API, so:

- a missed/dropped ping loses nothing (inbox is source of truth)
- reconnects are safe (client just refetches)
- users only ever receive pings for their own `user_id`
- no content crosses accounts, ever

Implementation: `services/notification_events.py` — an in-process
`user_id → set[Queue]` registry. `ping_user` is called post-commit and
never blocks publication (full queues drop the ping).

**Limitation:** the registry is per-process. With multiple backend
workers a ping published on worker A is invisible to a connection held
by worker B — clients must still poll/refetch (the desktop does poll
`unread-count` every 60 s as a fallback). A shared broker would be
needed for multi-worker realtime; not implemented (no paid infra).

## 8. Security model

- User endpoints derive identity exclusively from the bearer token;
  no client-supplied user id is ever consulted.
- `/{id}` detail returns 404 for non-recipients — no existence leak.
- User tokens and admin tokens are mutually exclusive (existing
  `type=access` / `type=admin_access` claim separation, unchanged).
- Read/archive state changes are scoped by `user_id` in the WHERE
  clause — cross-account writes are impossible by construction.
- Recipient resolution never trusts client ids; unknown/suspended/
  deleted/incomplete accounts are excluded server-side.
- Audit events record actor, action, target, counts, timestamp —
  never notification bodies, tokens or credentials.
- Rate limiting: unchanged from Phase C (login/register/etc.); inbox
  endpoints are read-mostly and paginated (≤100/page).

Threat-model notes: SSE pings leak only "a notification id exists for
you" to the rightful owner; timing side channels reveal nothing about
other users. Preview responses expose only aggregate counts.

## 9. Desktop integration

- `core/connected/client.py` — typed `/notifications` methods on
  `AccountClient`.
- `core/connected/notifications.py` — `NotificationService` facade
  (token-or-refresh, offline-safe `NotificationResult`), singleton
  `notification_center`.
- `ui/notifications_window.py` — **Notifications** app (registered in
  `core/app_registry.py`): inbox list, category/status/search filters,
  archived view, detail pane, mark read/unread, archive, archive-all-
  read via detail actions, preferences dialog, unread badge, signed-
  out and offline/empty/loading states. All network on worker threads.
- Realtime: SSE endpoint exists server-side; the desktop currently
  uses the 60 s unread-count poll fallback (documented). Wiring a
  persistent SSE client into Tkinter is possible but was not required
  for correctness — inbox polling is the supported path.

## 10. Owner Console integration

New **Notifications** tab (`ui/owner_notifications.py`, registered in
`owner_console.py`) between Accounts and Audit:

- **Composer** — title, message, category, priority, targeting mode,
  optional expiry, recipient-id entry for explicit modes.
- **Preview** — resolves recipients server-side and shows eligible /
  excluded counts before publishing.
- **Publish** — requires a draft + fresh preview; audited.
- **History** — status, category, priority, mode, recipient count.
- **Stats** — per-notification delivered/pending/failed/read/archived.
- **Retract** — draft→cancelled, published→retracted.

`core/connected/admin_notifications.py` reuses the admin auth/refresh
plumbing; `AdminClient` gained typed notification methods. Admin sign-in
is shared with the Accounts tab — no separate credential path.

## 11. i18n

82 new keys in `locales/en.json` and `locales/nl.json` covering the
Notification Center, preferences dialog and Owner Console tab.

## 12. Operational limitations

- Dev outbox email only — unrelated to this phase but unchanged.
- SSE is single-process (see §7); desktop uses polling fallback.
- No embedded scheduler — `process_scheduled` needs an external caller.
- Recipient selection in the console is by account UUID (copied from
  the Accounts tab); a picker UI is a future enhancement.
- GUI behavior verified by imports/service tests only — manual smoke
  test recommended.
