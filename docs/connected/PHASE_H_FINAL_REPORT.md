# Phase H — MarwanaOS Workspaces: Final Report

**Verdict: PASSED WITH LIMITATIONS** — see §9.
Design document: `docs/connected/PHASE_H_WORKSPACES.md`.

## 1. What was implemented

A complete workspace/collaboration foundation: workspaces with
owner/admin/member/viewer roles, Phase F invitation integration,
projects, Share-document resource linking, workspace chat (Phase G
integration with membership sync + defense-in-depth guard),
notifications, activity timeline, desktop app, browser page,
Owner Console tab, EN+NL i18n, and a 25-test suite.

## 2. Changed / new files

Backend (new):
- `backend/models/workspace.py` (~280 lines) — 5 tables + enums.
- `backend/services/workspace_service.py` (~1130 lines).
- `backend/api/v1/workspaces.py` (~460 lines, ~25 endpoints).
- `backend/api/v1/admin_workspaces.py` (~85 lines).
- `backend/schemas/workspace.py`.
- `backend/migrations/versions/0008_workspaces.py`.
- `backend/tests/test_workspaces.py` (~555 lines, 25 tests).
- `backend/app/static/workspaces.html` (browser app).

Backend (modified):
- `models/chat.py` — `workspace_id`/`project_id` columns on
  Conversation.
- `models/invitation.py` — `WORKSPACE` type + target enabled.
- `models/__init__.py`, `app/main.py` (routers + `/w` page),
  `app/config.py` (limits), `tests/conftest.py` (cleanup),
  `tests/test_migrations.py` (head → 0008).
- `services/invitation_service.py` — workspace type validation,
  acceptance revalidation, grant hook, admin revoke, notification.
- `services/chat_service.py` — `require_member` workspace guard.

Desktop:
- `core/connected/workspaces.py`, `core/connected/admin_workspaces.py`
  (new services).
- `core/connected/client.py` (+~186 lines workspace methods),
  `admin_client.py` (+32 lines).
- `ui/workspaces_window.py` (~857 lines), `ui/owner_workspaces.py`
  (~270 lines), `ui/owner_console.py` (tab), `core/app_registry.py`
  (app entry).
- `locales/en.json`, `nl.json` (+~85 keys each).

Docs: `PHASE_H_WORKSPACES.md` + this report.

## 3. Migrations

`0008_workspaces` (revises `0007_chat`): 5 new tables with FKs,
CHECKs, UNIQUEs, indexes; 2 additive nullable columns on
`chat_conversations`. Verified upgrade → downgrade → upgrade on
PostgreSQL 16.4 (head `0008_workspaces`) and full-chain upgrade on
SQLite.

## 4. Test results (exact)

| Suite | SQLite | PostgreSQL 16.4 |
|---|---|---|
| `pytest backend/tests` | **285 passed** | **285 passed** |
| `tools/test_connected.py` | 53/53 OK | — |
| `tools/run_tests.py` | see §8 note | — |
| Alembic 0008 down/up on PG | — | PASSED |

New: 25 workspace tests covering lifecycle, slug dedup, isolation,
roles (incl. escalation/self-change/owner protection), atomic
transfer, leave/remove, invite create/list/revoke/accept/role-
escalation, project CRUD + archive policy, resource link/unlink +
permission enforcement + unsupported types, chat link + member
removal cutoff + viewer exclusion + invite-sync, activity, invite
notification, admin overview/search/suspend/restore/auth.

PG: PostgreSQL **16.4**, database `marwana_test_h` (UTF8, created
fresh — existing DBs untouched).

## 5. Security verification (automated)

Non-member 403s on detail/members/projects/activity; cross-workspace
project IDOR → 404; member can't invite or create projects; admin
can't invite admins or remove owner; role endpoint rejects `owner`;
owner can't leave; revoked invite can't accept (409); suspended
workspace denies members (403); admin endpoints require admin auth;
resource link requires doc ownership/editor; viewer excluded from
chat; removed ws member loses chat history access (403); stale conv
membership can't bypass ws check.

## 6. Bugs found & fixed during implementation

- `MemberStatus` name collision between chat and workspace models →
  workspace enum renamed `WsMemberStatus`.
- `limiter.hit` doesn't exist → `limiter.check` used.
- `notify_invitation_created` produced wrong copy for workspace
  invites → workspace-specific branch added.
- Workspace invite endpoint never notified recipient → added
  `notify_invitation_created` call.
- `record_event` kwargs verified against signature.
- conftest cleanup didn't know workspace tables → added (children
  before parents before User).
- `error-code → HTTP` mapping gaps (`cannot_remove_owner` etc.) →
  explicit map entries.

## 7. Limitations (documented in design doc §18)

- No project-level membership overrides (workspace membership is the
  boundary; extension point documented).
- Viewers excluded from workspace chat rather than read-only.
- Resource types: `document` only (Share); whiteboard/notes/etc.
  reserved — no fake records.
- No workspace realtime events — refresh-on-demand model.
- Owner account suspension/deletion policy: `owner_user_id` FK is
  RESTRICT; account deletion is soft-delete in this platform, so
  ownership survives — documented.
- GUI windows + browser page are import-verified and
  service-tested; **manual smoke recommended**.

## 8. Git & WIP preservation

- No commits/pushes/branches/tags; QuickDraw untouched; all Phase
  A–G WIP preserved.
- `tools/run_tests.py`: 37/38 — sole failure is the known
  environmental `test_update_foundation.py` (Store Python is ARM64;
  passes under `.venv` — verified again this phase).

## 9. Remaining production requirements

- Project-level access overrides if narrower scoping is needed.
- Read-only chat role for viewers if desired.
- Workspace event push (SSE) if live UI updates are needed.
- Additional resource types as their backends mature.
- Ownership-succession policy if the owner account is hard-deleted.

**Phase I has not been started. Awaiting explicit approval.**
