# Notifications Platform

Status: **Proposal.** Extends `core/notification_service.py` (display +
local store) with a backend delivery/targeting layer — the local service
remains the renderer.

---

## 1. What exists today

- `NotificationService` singleton: `Notification{id,title,message,
  source_app,timestamp,priority,category,read,action_event,persistent}`.
- Categories: system/application/update/calendar/note/backup/security.
- Priorities: low/normal/high/critical; quiet hours + per-app filters +
  min-priority floor; high/critical break through quiet hours.
- Persistence `notifications.json` (cap 100, retention 7 d), toasts
  (`ui/toast.py`), Notification Center drawer (`ui/notification_center.py`),
  deep-link `action_event` re-published on the event bus.
- Producers today: notes saves, backups, updates, broadcasts.

## 2. Target model

Two planes, deliberately separated:

- **Delivery plane (backend):** creates notifications for *audiences*,
  resolves recipients, stores per-user state, pushes via WS, serves
  history/sync.
- **Presentation plane (desktop, existing):** renders toasts + center,
  handles local-only notifications, applies user prefs.

```
Server NotificationService                Desktop
  create(content, audience, channel)   →   WS push / sync pull
  resolve audience → recipient rows        → core/connected → adapter
  store per-user (read_at, dismissed)      → notification_service.notify()
  → toast + center + badge                 → local prefs still apply
```

Adapter rule: every remote notification maps to the existing `Notification`
dataclass (new optional fields `remote_id`, `workspace_id`, `kind`), so
toasts/center/deep-links work unchanged.

## 3. Audiences (server-side resolution)

| Audience type | Example |
|---------------|---------|
| `all_users` | platform announcement |
| `users:[ids]` | direct notification to accounts |
| `role:admin` etc. | all platform admins |
| `workspace:{id}` | all members (optionally role-filtered) |
| `conversation:{id}` | chat message alerts |
| `share_grant:{id}` | "X shared a document with you" |

Resolution happens once at publish → fan-out rows per recipient (or a
recipient-query index for `all_users` scale). Sender authorization is
checked per audience type (see §6).

## 4. Channels & categories

Extend categories: `system, security, updates, announcements,
collaboration, account, chat, share` (map old↔new in adapter).

Channels per notification: `in_app` (center+toast), `badge`,
`email` (later), `push` (future mobile). v1: in_app only; schema reserves
channel column.

## 5. User preferences

Server stores per-account prefs; desktop caches mirror:

```
notification_prefs(account_id,
  channel_defaults JSONB,        -- per category: in_app on/off, min priority
  muted_workspaces JSONB,        -- workspace_id → muted
  quiet_hours JSONB,             -- reuse existing local quiet-hours schema
  digest_mode bool)              -- future
```

Local `notifications.*` config remains the *device-level* layer (position,
sound, toast duration); server prefs govern *delivery*. Effective setting =
intersection (server allows → device decides presentation).

## 6. Authorization for senders

| Sender | Allowed audiences |
|--------|-------------------|
| Platform owner/admin | all |
| Workspace owner/admin | that workspace (+ its members) |
| Workspace editor | workspace (announcements only, no security/account cats) |
| Regular user | self-only system notifs; chat/share/invite generated notifs |
| System services | internal audiences (password reset, invite received…) |

Every publish → audit event (`notification.published` with audience
summary, never full recipient list in plaintext for large audiences).

## 7. Data model

```
notifications(id, dedupe_key, kind, category, priority, title, body,
              actor_id?, workspace_id?, deep_link JSONB,
              created_at, expires_at)
notification_recipients(notification_id, account_id, read_at,
              dismissed_at, delivered_at, PRIMARY KEY(n,a))
notification_prefs(account_id PK, ...)        -- §5
delivery_events(id, notification_id, account_id, channel, status, at)
```

Dedupe key prevents double-send on retry (`chat.msg.{id}` etc.).

## 8. Desktop integration

- `core/connected/api/notifications.py`: `list(unread)`, `mark_read`,
  `mark_all`, `prefs get/put`, WS handler → adapter →
  `notification_service.notify(...)` + `action_event` deep links like
  `connected.open_chat {conversation_id}`.
- Unread badge on taskbar already reads `get_unread_count()` — remote
  notifications flow through the same counter.
- Offline: WS disconnect → poll `GET /notifications?since=` every 60 s
  (same cadence as broadcast poll); outbox not needed (read-state only).

## 9. Acceptance criteria

- Owner publishes to `all_users` → all online users get toast+center
  entry; offline users get it on next launch.
- Workspace notification reaches members only; non-members get 403/empty.
- Read state syncs across devices.
- Per-category mute works end-to-end; quiet hours still respected.
- A regular user cannot publish to any audience (403 + audit).
- Local notifications (notes, backups) unaffected when backend down.
