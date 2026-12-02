# MarwanaOS Collaboration

Status: **Proposal (Phase H).** Builds on Invitations (membership),
Share (content grants), Chat (project conversations) and Notifications.

---

## 1. Workspaces

A workspace is a named collaboration space for a group of MarwanaOS
accounts — e.g. "Wiskunde 3HAVO", "Examencommissie", "Lesvoorbereiding
Team".

```
workspaces(id, name, description, avatar_blob_id?, owner_id,
           created_at, archived_at)
workspace_members(workspace_id, account_id, role[owner|admin|editor|
                 viewer], joined_at, invited_by, PK(w,a))
workspace_content(workspace_id, content_type, content_id, added_by,
                  added_at)            -- refs to shares/docs/convos
```

- Exactly one `owner` (transferable); owner can add/remove admins.
- Membership changes are audit-logged and notified.
- Workspaces can be linked to a project chat conversation and to shared
  content collections.

## 2. Roles & rights (workspace scope only)

| Role | view | edit content | share outward | invite members | manage roles | delete workspace |
|------|------|--------------|---------------|----------------|--------------|------------------|
| Owner | ✓ | ✓ | ✓ | ✓ (≤ owner) | ✓ | ✓ |
| Admin | ✓ | ✓ | ✓ | ✓ (≤ editor grant) | ✓ (not owner) | – |
| Editor | ✓ | ✓ | view-only share | – | – | – |
| Viewer | ✓ | – | – | – | – | – |

Rules:

- Workspace roles **never** map to platform roles. A workspace owner has
  zero platform privileges.
- Rights are evaluated server-side per request (`authorize()` choke
  point); the desktop only renders what the API returns.
- Rights changes take effect immediately (membership cache TTL ≤ 60 s).

## 3. Shared rights on content (orthogonal to workspace roles)

Per shared object, grants can be finer than the member role:

```
share_grants(share_id, account_id|workspace_id|"link",
             rights[view|comment|edit|share|manage],
             expires_at?, created_by, revoked_at)
```

- A viewer-role member can still receive an `edit` grant on one document.
- Revoking a grant or membership removes access on next request.
- "Share outward" right controls whether a member may re-share content
  outside the workspace (default: owner/admin only).

## 4. Collaboration features (phased)

**Phase H (foundation):**
- Workspace CRUD + member management UI (desktop) + invite flows.
- Workspace content list (shared docs, links, pinned messages).
- Workspace conversation (chat type `workspace`) auto-synced to membership.
- Activity feed per workspace (who changed what — metadata only).

**Phase I (content integration):**
- Publish `.mwb` whiteboard / note / lesson material to workspace via
  SHARE.md pipeline → appears in workspace content.
- Comments/annotations on shared documents (simple thread model).
- "Copy to my library" for shared items (Teaching Library integration —
  fixes the absolute-path problem by storing content refs, not paths).

**Later:**
- Real-time co-editing (CRDT/OT) — explicitly deferred; v1 uses
  lock-or-branch semantics (see RISKS D-6).
- Whiteboard 3.0 (quickdraw-prototype `.mwbd`) as share payload once
  integrated.

## 5. Offline behavior

- Workspace list + memberships cached (read-only offline).
- Shared content: last-synced copy readable offline if previously opened
  (cached blob, marked "as of <time>").
- Edits offline → outbox → on reconnect, version check:
  - no conflict → apply;
  - conflict → notify "document changed since your edit" with options
    (v1: keep-server-version / download-mine-as-copy). True merge is a
    Phase-I+ decision.

## 6. Notifications integration

- Member added/removed, role changed → notification (category
  `collaboration`, audience = affected user or workspace).
- New content added to workspace → optional digest/broadcast to members
  (respecting prefs + mute).
- Mention support in workspace chat (`@handle`) → direct notification.

## 7. Data model additions

```
workspaces, workspace_members, workspace_content      -- §1
workspace_activity(id, workspace_id, actor_id, action,
                   target_type, target_id, at)        -- audit-lite feed
content_comments(id, share_id, account_id, body,
                 parent_id?, created_at, edited_at)
```

Full DDL in `DATABASE_SCHEMA.md`.

## 8. Acceptance criteria (Phase H)

- Create workspace → invite 2 users with roles → each sees correct
  capabilities (viewer cannot publish).
- Editor invite-as-admin attempt → 403.
- Member removed → immediate loss of access (verify via API + desktop).
- Workspace chat membership auto-follows workspace membership.
- Offline: cached workspace + content readable; edits queue safely.
- All membership/role/content events in audit log.
