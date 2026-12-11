# WP-Connected-13.2 · Implementation Report — Teams as the Workspace Home

## 1. Baseline and integrity

- Branch `main`, HEAD `06bb93e` (WP-13.1 commit), `origin/main` `7eedca7`
  — 4 local commits ahead, none pushed.
- 541 porcelain entries at start; all parallel WIP preserved. No
  staging, commits, pushes or deploys in this package.
- Blueprint decisions applied: Connected = canonical collaboration
  surface; standalone Workspaces untouched; everyday collaboration in
  Connected, destructive administration stays in Workspaces (D1).

## 2. WorkspaceService capability inventory

All contracts verified against `core/connected/workspaces.py`,
`core/connected/client.py` and `backend/services/workspace_service.py`:

| Operation | Contract | Classification |
|---|---|---|
| list / get | `list()`, `get(id)` | Everyday — implemented |
| members (read) | `members(id[, status])` | Everyday — implemented |
| invitations (read/revoke) | `invitations(id)`, `invite_revoke(id, iid)` | Everyday for owner/admin — implemented |
| invite | `invite(id, email, role)` | Everyday for owner/admin — implemented |
| projects (read/create) | `projects(id)`, `project_create(id, name)` | Everyday for owner/admin — implemented |
| resources (read/link) | `resources(id)`, `resource_link(...)` | Everyday for owner/admin — implemented |
| activity | `activity(id, before_id)` | Everyday — implemented (read-only, first page) |
| create | `create(name, desc, visibility)` | Everyday — implemented (default `invite_only`) |
| rename | `update(id, name=...)` | Non-destructive — implemented for owner/admin |
| leave | `leave(id)` | Everyday, confirmed — implemented (non-owner) |
| chat link | `chat_link(id)` | Everyday — implemented via shell `_open_ws_chat` |
| member_role / member_remove | role changes, removals | **Deferred** — admin ops stay in Workspaces |
| archive / restore / delete / transfer | lifecycle/destructive | **Deferred** — Workspaces |
| project_update / archive / restore | project admin | **Deferred** — Workspaces |
| resource_unlink | destructive | **Deferred** — Workspaces |
| visibility change | `update(visibility=)` | **Deferred** — settings surface stays in Workspaces |

No backend changes were needed — every implemented feature maps to an
existing endpoint.

## 3. Implemented functionality

New module `ui/connected_teams.py` — `TeamsPane`, mirroring the
`ConversationPane` pattern (host plumbing, lazy build, seq-guarded
loads). `connected_window.py` delegates the whole Teams tab to it.

- **Teams overview**: scrollable workspace list, client-side
  name/slug search (no extra request — list endpoint returns all
  memberships), role + status badges, "New team" dialog (name +
  description, `text_limits` validation), empty states, auto-select
  of first workspace.
- **Workspace home**: header with name/slug/role/status and actions —
  Open team chat (existing WP-12B `chat_link` flow, unchanged),
  Invite (owner/admin), Rename (owner/admin), Leave (non-owner,
  confirmation dialog).
- **Sections** (sub-tabs): Overview (description, member/project/owner
  stats, recent activity), Members (roles, pending invitations +
  revoke for owner/admin), Resources (linked documents with Open via
  the existing Share path + link picker over own Share documents for
  owner/admin), Projects (list + create for owner/admin), Activity
  (workspace activity feed).
- **Deep links**: `kind="workspace"` navigation now opens the actual
  workspace home (previously a messagebox summary); Overview team
  cards jump straight into the workspace.
- **Refresh plumbing**: `_refresh_workspaces()` on the shell refetches
  the list after create/leave; `_ws_done` repaints the pane.

Permission model: UI gating mirrors server rules (`owner`/`admin`
manage; `viewer` read-only; invitations fetched only for managers) —
the server remains authoritative and errors surface as status text.

## 4. Deferred or unsupported

- All destructive/admin operations listed above — intentionally absent
  (D1). Documented, not silently dropped.
- Per-workspace unread badges: no contract exists; not fabricated.
- Projects are metadata containers only (no task/checklist model
  exists); only create + list are exposed.
- Resource types other than `document` (the only backend-supported
  type) render read-only with a "no preview" label.
- Workspace activity shows the first page (50 items); no pagination
  control (endpoint supports `before_id` — future polish).
- Live two-account verification not performed — same documented
  limitation as 12B/13.1; all flows are contract + unit tested.

## 5. Files changed

- `ui/connected_teams.py` — **new**, ~840 lines
- `ui/connected_window.py` — Teams tab delegated to pane; `_open_ws_chat`
  retained (12B tests + pane delegate); `_refresh_workspaces` added;
  workspace deep link + Overview cards open the workspace home
- `locales/en.json`, `locales/nl.json` — +7 `connected.team_*` keys each
  (74 `connected.*` total, parity verified); all other `ws.*` keys
  reused from the existing standalone namespace
- `test/test_connected_13_2.py` — **new**, 24 tests
- `test/test_connected_notif_sse.py` — key count 67→74; key-usage scan
  extended to `connected_teams.py`

## 6. Tests and results

- `test_connected_13_2.py`: **24/24** — helpers, filtering, role
  gating, selection/extras loading, stale-seq guard, invitation
  manager-only fetch, all mutation service calls, leave semantics,
  resource open routing, chat delegation.
- Regression: `pytest test/ -k connected` — **136 passed**;
  `tools/test_connected.py` — **72/72**.
- One flaky timing test (`test_multiple_listeners_all_receive`) failed
  once under load, passes in isolation and on re-run — unrelated SSE
  subscribe lifecycle test.

## 7. Standalone Workspaces regression

`ui/workspaces_window.py` untouched (zero diff). Its service facade is
shared, not duplicated — Connected calls the same `workspace_service`
methods. No `ws.*` locale keys modified.

## 8. Localization parity

74 `connected.*` keys in both `en.json` and `nl.json` — verified
equal. Teams UI reuses the existing `ws.*` namespace (already
translated); only 7 new Connected-specific keys added. No hardcoded
user-facing strings in new code (`T()`/`tr()` everywhere; raw status
values like role names come from the server enum).

## 9. Security and permission verification

- No raw HTTP from UI — all calls via `workspace_service`.
- Deep links re-fetch through the service (authorization re-checked).
- Resource open goes through `share_service.document_content` — Share
  permissions enforced server-side; the workspace resource row stores
  only `resource_id`, never content.
- Invite role hint mirrors `ASSIGNABLE_ROLES`; admin invites remain
  owner-only server-side.
- Leave requires explicit confirmation; owner cannot leave (UI hides
  the action, matching standalone).
- `text_limits.validate_text`/`guard_paste` applied to all text input,
  same as standalone.

## 10. Remaining limitations

- Widget-level rendering untested headlessly (same constraint as
  13.1) — layout verified by code review only; no physical GUI run.
- No workspace unread/activity badge on the Teams nav tab.
- Invitation list only refreshes on section reload, not SSE-driven.
- `visibility` field displayed implicitly via status; no editor.

## 11. Recommended next step

**WP-Connected-13.3** — symmetric deep links: standalone Chat and
Workspaces gain "Open in Connected" entry points using the existing
`core.connected.navigation` contract (blueprint package 13.3, size S).
Alternatively **13.4** (conversation-list search inside
`ConversationPane`) if messaging polish is preferred first.
