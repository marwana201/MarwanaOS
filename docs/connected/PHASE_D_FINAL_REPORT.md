# Phase D — Final Report: Notification Center & Targeted Notifications

**Verdict: PASSED WITH LIMITATIONS**

Design document: `docs/connected/PHASE_D_NOTIFICATION_CENTER.md`

Phase D implemented a complete server-persistent notification platform:
personal inboxes for online accounts, a full admin composer/publish/
retract/audit surface in the Owner Console, server-side targeting with
preview, an idempotent database-backed delivery model, authenticated
SSE realtime with a polling fallback, server-side preferences with
mandatory security categories, and full EN/NL localization.

No git operations were performed; all pre-existing WIP (including the
QuickDraw prototype files) is untouched.

---

## 1. Changed / new files

### Backend — new

| file | purpose |
|---|---|
| `backend/models/notification.py` | `Notification`, `NotificationRecipient`, `NotificationPreference` + enums (`NotificationCategory`, `NotificationPriority`, `NotificationStatus`, `TargetingMode`, `DeliveryStatus`) and `OPTIONAL_CATEGORIES` |
| `backend/migrations/versions/0004_notifications.py` | additive migration (3 tables, FKs, indexes, unique constraints) |
| `backend/services/notification_service.py` | targeting/resolution, publish, retract, scheduled processing, retry/backoff, inbox queries, stats |
| `backend/services/notification_events.py` | in-process SSE pub/sub registry |
| `backend/schemas/notifications.py` | pydantic request/response schemas |
| `backend/api/v1/notifications.py` | user endpoints + SSE stream |
| `backend/api/v1/admin_notifications.py` | admin composer/history/stats/retract endpoints with audit |
| `backend/tests/test_notifications.py` | 36 tests |

### Backend — modified

- `backend/models/__init__.py` — register notification models
- `backend/models/admin_event.py` — 7 new `AdminEventType` codes
- `backend/app/main.py` — wire both routers
- `backend/tests/conftest.py` — clean notification tables between tests
- `backend/tests/test_migrations.py` — head assertion → `0004_notifications`

### Desktop — new

- `core/connected/notifications.py` — `NotificationService` facade + singleton
- `ui/notifications_window.py` — Notification Center app
- `ui/owner_notifications.py` — Owner Console Notifications tab
- `core/connected/admin_notifications.py` — admin notification facade

### Desktop — modified

- `core/connected/client.py` — 10 typed `/notifications` methods
- `core/connected/admin_client.py` — 11 typed `/admin/notifications` methods
- `core/app_registry.py` — "Notifications" app entry
- `ui/owner_console.py` — new tab + render dispatch
- `locales/en.json`, `locales/nl.json` — 82 new keys each

### Docs

- `docs/connected/PHASE_D_NOTIFICATION_CENTER.md`
- `docs/connected/PHASE_D_FINAL_REPORT.md` (this file)

## 2. Database

Migration `0004_notifications` (revises `0003_account_profiles`):

- `notifications` — UUID PK, title/body/category/priority/status,
  targeting mode + JSON target ids, admin FK (`SET NULL`),
  published/scheduled/expires/retracted timestamps, metadata JSON;
  indexes on category, status, admin, scheduled_at, expires_at.
- `notification_recipients` — the inbox **is** the delivery record;
  `UNIQUE(notification_id, user_id)`; delivery_status, delivered/read/
  archived timestamps, attempt_count/next_attempt_at/last_error_code.
- `notification_preferences` — `UNIQUE(user_id, category)`, enabled.

Verified on **SQLite** and **PostgreSQL 16.4**: full `pytest` suite,
Alembic upgrade → downgrade → re-upgrade (head = `0004_notifications`).

## 3. API implementation

User (`/api/v1/notifications`, bearer user token):
inbox (paginated ≤100, filters: unread/archived/category/read-status/
search), unread-count, detail (404 for non-recipients), read/unread/
archive, archive-all-read, preferences GET/PATCH, SSE `/stream`.

Admin (`/api/v1/admin/notifications`, `get_current_admin` only):
drafts create/list/update/delete (delete drafts-only), preview,
publish (`confirm:true` required), retract, history, detail, stats.
All mutations audit-logged via `AdminEvent`.

## 4. Delivery implementation

- Publish resolves recipients server-side inside the request
  transaction; unique constraint + `ON CONFLICT DO NOTHING` ⇒
  idempotent under concurrent publish (tested with racing threads).
- Scheduled notifications publish via `process_scheduled(now)`.
- Retries: `mark_failed` → backoff `min(5·2^(n-1), 60)` min, max 5
  attempts → permanent `failed`; `process_pending` recovers due rows
  and skips non-published notifications.
- Soft retraction preserves all history; drafts can be hard-deleted.

## 5. Realtime

Authenticated SSE endpoint emits content-free pings per user id after
commit; clients refetch the inbox (source of truth). Heartbeats every
25 s. **Limitation:** per-process registry — multi-worker deployments
need a shared broker; desktop uses a 60 s unread-count poll fallback.

## 6. Desktop changes

- **Notifications app** (System category): filterable/searchable inbox,
  detail pane, read/unread/archive actions, preferences dialog with
  locked mandatory categories, unread badge, signed-out/offline/empty/
  loading states. All network on worker threads.
- **Owner Console → Notifications tab**: composer (title/body/
  category/priority/target/expiry/recipient ids), preview with
  eligible/excluded counts, publish (draft + fresh preview required),
  history, per-notification stats, retract. Shares the admin session
  with the Accounts tab — local Owner gets no implicit privileges.

## 7. Security findings

Verified by tests: cross-account inbox isolation, 404 (not 403) for
non-recipient detail, user tokens rejected on admin endpoints (401),
mandatory categories cannot be disabled (422), unknown/suspended/
deleted/incomplete accounts excluded server-side, duplicate target ids
deduplicated, concurrent publish cannot duplicate recipients,
retracted notifications stop pending delivery, audit events recorded
for draft/publish/retract/preview with no bodies or secrets.

No security boundary violations found.

## 8. Exact test results

| suite | SQLite | PostgreSQL 16.4 |
|---|---|---|
| `pytest backend/tests` | **175 passed** | **175 passed** |
| `tools/test_connected.py` | 53/53 OK | — |
| `tools/run_tests.py` | All 38 scripts passed | — |
| Alembic up/down/up | PASSED (incl. `test_migrations.py`) | PASSED manually |

Phase D added 36 tests covering: inbox CRUD-equivalents, filters,
search, pagination params, unread count, cross-account isolation,
preferences (incl. mandatory enforcement), delivery blocking for
opted-out categories, draft lifecycle, publish confirmation, preview,
history, stats, retraction, invalid enum rejection, audit events,
single/multiple/all targeting, dedup, unknown/suspended exclusion,
idempotent + concurrent publish, scheduling, retry backoff (5 attempts,
60-min cap), pending recovery, retraction blocking, SSE auth + ping
payload + live stream.

## 9. Untested / manual-verification items

- **GUI behavior is import/service-tested only** — the Notification
  Center window, preferences dialog and Owner Console tab were not
  exercised in a live Tkinter session. Recommend a manual smoke test:
  sign in → open Notifications → publish from Owner Console → verify
  inbox, badge, read/archive, preferences.
- SSE tested via `TestClient` streaming and direct pub/sub; a real
  browser/EventSource client was not used (desktop uses polling).
- Multi-worker SSE delivery limitation is documented, not tested.

## 10. Remaining limitations

- No embedded scheduler — `process_scheduled`/`process_pending` need an
  external periodic caller in production-like deployments.
- SSE registry is single-process.
- Owner Console recipient selection is by pasted account UUID; a
  searchable account picker is future work.
- `expires_at` is display/informational; hard expiry enforcement on
  read is not implemented.
- Desktop realtime uses 60 s polling, not the SSE stream.

## 11. Git / WIP preservation

- No commits, pushes, merges, tags or branch changes.
- No `git reset/clean/stash`; all pre-existing modifications and
  untracked files preserved.
- `experiments/quickdraw-prototype` not touched by this phase.
- Phase E (Share/Chat/Invitations/Workspaces) not started.
