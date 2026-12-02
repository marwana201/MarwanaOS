# Phase H — MarwanaOS Workspaces: Design Document

Status: implemented and verified (see `PHASE_H_FINAL_REPORT.md`).

MarwanaOS Workspaces is the multi-user collaboration layer: shared
environments containing members, projects, linked resources,
a workspace chat conversation, invitations (Phase F), activity
history and notifications (Phase D).

## 1. Architecture

```
ui/workspaces_window.py        Tkinter Workspaces app (registry "Workspaces")
ui/owner_workspaces.py         Owner Console tab
core/connected/workspaces.py   WorkspaceService facade (worker threads)
core/connected/admin_workspaces.py  Admin facade
core/connected/client.py       AccountClient.workspace_* methods
core/connected/admin_client.py AdminClient workspace methods
app/static/workspaces.html     Browser experience at /w

api/v1/workspaces.py           ~25 user endpoints
api/v1/admin_workspaces.py     admin overview/search/suspend/restore
services/workspace_service.py  all business logic + authorization
services/invitation_service.py extended: workspace invitation type
services/chat_service.py       require_member gains workspace guard
models/workspace.py            5 new tables
migrations/versions/0008_workspaces.py
```

## 2. Database schema (migration `0008_workspaces`)

### `workspaces`
`id`, `name` (≤120), `slug` (globally UNIQUE, slugified),
`description`, `owner_user_id` FK→users RESTRICT,
`status` (`active|archived|suspended|deleted`),
`visibility` (`private|invite_only`), `archived_at`,
`metadata_json`, timestamps. Indexes on slug/owner/status.

### `workspace_members`
`id`, `workspace_id` FK CASCADE, `user_id` FK CASCADE,
`role` (`owner|admin|member|viewer`),
`status` (`active|left|removed`), `invited_by_user_id`,
`invited_at`, `joined_at`, `left_at`, `last_active_at`, timestamps.
UNIQUE(workspace_id, user_id). `WsMemberStatus` is deliberately a
distinct enum name — chat already owns `MemberStatus`.

### `workspace_projects`
`id`, `workspace_id` FK CASCADE, `name`, `slug`,
UNIQUE(workspace_id, slug), `description`,
`status` (`active|archived|completed`), `created_by_user_id`,
`archived_at`, `metadata_json`, timestamps.

### `workspace_resources`
Reference rows only — `(workspace_id, project_id?, resource_type,
resource_id, display_name, linked_by_user_id)`. UNIQUE on the full
tuple. `resource_type` CHECK allows only `'document'` today;
whiteboard/notes/etc. are reserved extension points — no fake rows.
**Content is never copied**; the original system stays
authoritative.

### `workspace_activity`
Append-only audit: `workspace_id`, `project_id?`, `actor_user_id?`,
`action`, `target_type`, `target_id`, `detail` JSON, `created_at`.
Never stores content, tokens or credentials.

### `chat_conversations` (additive)
`workspace_id`, `project_id` nullable indexed columns link a group
conversation to a workspace context.

## 3. Roles & authorization

Hierarchy: `owner(4) > admin(3) > member(2) > viewer(1)`
(`ROLE_RANK` in models).

Every operation flows through `workspace_service`:

```
account active -> workspace exists & not deleted
-> membership active -> workspace not suspended (members)
-> role sufficient -> operation -> writable check (archived = RO)
```

- **Owner**: everything — settings, members, invites (incl. admin
  role), projects, resources, archive/restore, transfer, soft-delete.
- **Admin**: manage members/projects/resources/invites; cannot
  touch the owner, cannot invite admins, cannot transfer ownership.
- **Member**: read everything, leave.
- **Viewer**: read-only; NOT added to workspace chat.

Hard rules enforced + tested: no self-promotion, no self role
change, admins can't remove/demote owner, final owner can't leave,
ownership transfer is atomic (demote→promote in one transaction,
never zero/two owners), removed members lose access immediately
(both workspace APIs and linked chat via `require_member` guard).

## 4. Lifecycle

`active → archived → active` (owner restores), `active → suspended`
(platform admin only, audited with reason), `active → deleted`
(owner soft-delete; history/resources preserved — nothing is
cascade-destroyed). `owner_user_id` uses `ondelete=RESTRICT` so a
user row can never silently orphan a workspace; account deletion
policy is handled by the account lifecycle, documented as a
production requirement.

## 5. Invitations (Phase F integration)

`InvitationType.WORKSPACE` + `InvitationTargetType.WORKSPACE` added
to the supported set — same table, tokens, expiry, dedup, events,
landing page `/i/{token}`, notification hooks. `permission` carries
the workspace role (`admin|member|viewer`).

- `create_invitation` validates: inviter is ws owner/admin (admins
  can't invite admins), role assignable, workspace not
  suspended/deleted, standard expiry/dedup rules.
- `_precheck_grant` revalidates workspace status + inviter role at
  acceptance — a demoted inviter's pending invites fail closed.
- `_apply_grant` → `workspace_service.join_from_invitation`:
  atomic membership insert inside the accept transaction, member
  limit enforced, chat sync, activity events, member notification.
- Admins can revoke pending workspace invites (`admin_revoke`
  extended); workspace owners/admins revoke via the workspace
  endpoint.
- Invite creation notifies the recipient (Phase D, `general`
  category, workspace name in body — never the token).

## 6. Projects

CRUD under `/workspaces/{id}/projects`. Slug unique per workspace.
`active|archived|completed`; archived/completed are read-only.
**No project membership table** — workspace membership is the
baseline boundary (documented extension point). Project actions are
activity-logged; resource links can target a project.

## 7. Resources (Phase E Share integration)

`link_resource` requires: ws owner/admin + writable ws + supported
type + (for documents) doc active AND (linker is doc owner OR holds
`editor` permission). Unlink removes only the reference — the
document is untouched. Opening a resource re-checks Share
permissions at access time; workspace membership never grants
document access by itself. Cross-workspace project references are
rejected (`_get_project` scope check).

## 8. Chat integration (Phase G)

- `POST /workspaces/{id}/chat` get-or-creates ONE primary group
  conversation per workspace (`workspace_id` set, viewers excluded).
- Membership sync is bidirectional-consistent:
  - ws member added (invite accept or direct) → added to linked
    convs with mapped role (owner→owner, admin→admin,
    member→member; viewer→excluded).
  - ws member removed/left/role-demoted → conv member row updated/
    removed in the same transaction.
  - ws archived/deleted → linked convs closed; restore reopens.
- Defense in depth: `chat_service.require_member` additionally
  verifies active workspace membership for `workspace_id`-linked
  conversations, so a stale conv row can't grant access.
- Direct conversations are completely independent; unrelated group
  chats are never converted.
- Removed members lose access to future events (conv member status
  → removed ⇒ SSE fanout excludes them) and to history reads
  (`require_member` fails). Historical messages remain in the DB
  but are unreachable — documented policy.

## 9. Notifications (Phase D)

`general` category via `notify_users` with `workspace_id` metadata:
invite received (invitation service), member joined, removed,
ownership transferred. Actor never self-notifies; no content, no
tokens. All respect user preferences.

## 10. Activity

`workspace_activity` rows for every lifecycle/membership/project/
resource/chat event. `GET .../activity?before_id=` cursor-paginated
(newest first, max 100). Members only; detail payloads contain ids
and non-sensitive metadata only.

## 11. APIs

User (`/api/v1/workspaces`): list/create/get/patch, archive,
restore, delete, transfer, `POST /{id}/chat`, members
list/role/remove/leave, invitations create/list/revoke, projects
CRUD+archive/restore, resources list/link/unlink, activity.

Admin (`/api/v1/admin/workspaces`): overview aggregates, searchable
metadata list, suspend (reason required-ish, audited), restore.
**No content endpoints exist.**

Rate limits: workspace creation per-day; all mutations authenticated.

## 12. Desktop app

`ui/workspaces_window.py` — sidebar workspace list + tabs
(Overview/Members/Projects/Resources/Activity/Settings). Permission-
aware buttons (role from server detail). All I/O on worker threads,
`window.after` marshalling. "Open chat" ensures the conv then opens
the Chat app. Registered as `AppDefinition("Workspaces")`.

## 13. Browser (`/w`)

`app/static/workspaces.html` — same design tokens as invite/share
pages. Email+password sign-in (token in sessionStorage only),
workspace list, detail tabs, invite/create/archive actions.
Backend remains authoritative; no business logic in JS.

## 14. Owner Console

`ui/owner_workspaces.py` — 8 stat cards, search + status filter,
suspend (with reason + confirm) / restore. Admin service facade
`admin_workspaces.py`. Privacy note displayed; no content access.

## 15. i18n

~85 `ws.*` + `owner.ws.*` keys in `locales/en.json` and `nl.json`.

## 16. Security summary

- Centralized `workspace_service` authorization on every route.
- No client-supplied roles/owners/membership trusted anywhere.
- Invitation acceptance revalidates inviter + workspace state.
- Resource links verify document ownership/editor rights.
- Chat guard prevents stale-membership access.
- Admin endpoints expose metadata only; every admin action audited.
- Rate limits on creation; consistent error envelopes; no IDOR
  (all lookups scope-check workspace/project ownership).

## 17. Performance

- Paginated activity (cursor), bounded member/project/resource
  lists, aggregate COUNT queries, no N+1 in list endpoints
  (member/project counts via single queries per workspace row —
  bounded by page size).
- Workspace list loads per-user memberships only.

## 18. Known limitations

- No project-level membership overrides (workspace membership is the
  boundary — documented extension point).
- No workspace-level chat *read-only* role for viewers (excluded
  from conv instead).
- Resource types: documents only; whiteboard/notes reserved.
- No workspace SSE events — UI refreshes on demand (polling model,
  consistent with invitations/share windows).
- `workspace_max_per_user` counts memberships, not ownership.
- GUI/browser code is import-verified + service-tested; manual smoke
  recommended.
