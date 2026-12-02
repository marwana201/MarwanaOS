# System Architecture — MarwanaOS Connected

Status: **Proposal — pending approval. No code changes authorized.**

---

## 1. Architectural style

**Local-first desktop + modular central backend.**

- The desktop app remains the system of record for *local* content and keeps
  working fully offline.
- A new **Connected Services** layer inside the desktop app is the *only*
  place allowed to talk to the network for platform features.
- A central **MarwanaOS Backend** provides identity, authorization,
  notifications, chat, invitations, workspaces, sharing and file storage.
- A future **web surface** (share viewer, invite acceptance, account
  management) reuses the same API.

```
┌──────────────────────────┐         ┌────────────────────────────────┐
│   MarwanaOS Desktop      │  HTTPS  │   MarwanaOS Backend            │
│   (Python/CustomTkinter)  │ ──────► │   ┌──────────┐ ┌────────────┐ │
│                          │  WSS    │   │ REST API │ │ WS gateway │ │
│  Apps (whiteboard, notes,│ ◄────── │   └────┬─────┘ └─────┬──────┘ │
│  chat-AI, …)             │         │        │   services   │        │
│       ▲                  │         │   ┌────▼─────────────▼──────┐ │
│  core/connected/*        │         │   │ Postgres │ Object store │ │
│  (api client, auth, sync)│         │   └──────────────────────────┘ │
│  Local stores (JSON)     │         └────────────────────────────────┘
└──────────────────────────┘                    ▲
        ▲                                      │ HTTPS/WSS
        │ local IPC                             │
   ┌────┴─────────────┐              ┌─────────┴──────────┐
   │ core/event_bus   │              │ Web client (future)│
   │ + AppContract    │              │ share viewer, etc. │
   └──────────────────┘              └────────────────────┘
```

## 2. Desktop-side layering (new code only)

All new connectivity code lives in a new package **`core/connected/`** —
mirroring how `updater/` is already a self-contained package. Nothing in
`apps/` or existing `core/` modules may import sockets/HTTP directly.

```
core/connected/
├── __init__.py
├── config.py            # API base URL, channel, feature flags (in marwanaos.json → "connected")
├── http.py              # thin HTTPS client (urllib-based, timeouts, retries, UA)
├── auth/
│   ├── session.py       # token store, refresh, DPAPI-protected credential file
│   ├── client.py        # login/register/logout/recovery calls
│   └── identity.py      # local account ↔ device binding
├── api/
│   ├── client.py        # typed endpoint wrappers per domain
│   ├── notifications.py
│   ├── chat.py
│   ├── invitations.py
│   ├── workspaces.py
│   ├── share.py
│   └── accounts.py
├── realtime.py          # WebSocket client (thread + reconnect/backoff)
├── sync/
│   ├── engine.py        # outbox/inbox, conflict policy hooks
│   └── stores.py        # per-domain local mirrors (JSON, atomic writes)
└── errors.py            # typed error taxonomy → UI mapping
```

Rules:

- `core/connected/` is the **only** module permitted to perform network I/O
  for platform features (updater/broadcast keep their existing paths).
- All persistence inside Connected still uses `core/storage.py`
  (`atomic_write`) — no new storage mechanism.
- GUI code never blocks on network: every call is async (worker thread or
  `publish_async` onto the event bus), matching `auto_update.py`'s pattern.
- Offline behavior: local mirrors keep last-known state; mutations queue in
  an outbox and flush on reconnect (see §5).

## 3. Backend services (logical decomposition)

The backend is a modular monolith first — one deployable API with internal
service boundaries that can be split later. Recommended technology choices
are in §7; contracts are in `API_CONTRACTS.md`.

| Service | Responsibility |
|---------|----------------|
| **Identity** | Registration, login, password reset, sessions/refresh tokens, MFA-ready, profile |
| **Authorization** | Roles (platform owner/admin/user), workspace roles, share permissions; single choke point for access checks |
| **Notifications** | Create, target, deliver, read-state, preferences; fan-out to online (WS) and offline (pull) clients |
| **Chat** | Conversations (private/group/project/workspace-linked), messages, participants, moderation hooks |
| **Invitations** | Token lifecycle (create/accept/decline/revoke/expire) for accounts, groups, projects, workspaces, shares |
| **Workspaces** | Workspace CRUD, membership, roles, content containers |
| **Share** | Share objects (doc refs + blobs), permission grants, secure links, expiry/revocation |
| **Content** | Blob storage for `.mwb`, notes, lesson files, attachments; metadata index |
| **Audit** | Immutable-ish security/administrative event log (append-only table) |
| **Broadcast** | Platform-level announcements (replaces/augments GitHub feed) |
| **Admin** | Owner-facing user management, security center data, stats |

## 4. Data flow patterns

### 4.1 Notifications

```
Producer (owner console / system / workspace event)
  → POST /notifications (server validates sender rights)
  → Notifications service resolves audience → per-recipient rows
  → Online recipients: WS push; offline: stored, pulled on next sync
  → Desktop: core/connected → event_bus "connected.notification.*"
           → existing notification_service.notify() → toast + center
```

The existing `NotificationService` remains the *display* layer; Connected
notifications are adapted into it via `action_event` deep links.

### 4.2 Chat

```
Send: app → api.chat.send → POST /conversations/{id}/messages
      → server persists, authorizes, fans out via WS to participants
      → recipients' clients upsert into local mirror → UI refresh
History: GET /conversations/{id}/messages?cursor=… (paginated)
```

### 4.3 Share

```
Publish: desktop serializes document (.mwb JSON / note JSON / lesson pkg)
  → POST /shares (metadata) + PUT /blobs/{id} (content, chunked)
  → server stores blob + grant table → returns share URL/token
Open: recipient desktop or web → GET /shares/{token} → authz check
  → download blob → open in app via marwana:// or web viewer
```

### 4.4 Workspaces

Workspace = container with members (roles) + content refs (shared docs,
linked conversations, files). All access checks server-side; desktop caches
membership + listings for offline read.

## 5. Offline & sync strategy

- **Read:** local mirrors serve UI; stale-while-revalidate on reconnect.
- **Write:** domain outbox (`connected_outbox` table-equivalent JSON store);
  idempotency keys on mutating calls; server-side conflict policy per
  resource (last-writer-wins with version vectors for shared docs — Phase H
  decides CRDT vs operational transform; see `RISKS_AND_DECISIONS.md`).
- **Files:** blobs are immutable content-addressed; metadata syncs
  separately. Partial downloads resume.
- **Never block:** every Connected feature has a defined degraded mode
  (chat → read history only; share → "available when online"; notifications
  → local-only).

## 6. Identity model (three distinct layers)

| Layer | Scope | Storage | Can do |
|-------|-------|---------|--------|
| **Local Owner** | this install | `security/owner_registry.json` (scrypt) | Owner Console, broadcasts (legacy), recovery |
| **MarwanaOS Account** | user, cross-device | backend Identity service | login to Connected features, chat, workspaces, share |
| **Workspace role** | per workspace | backend Authorization | view/edit/share/manage within that workspace only |

Rules:
- A local Owner login never implies a platform account or admin rights.
- A platform "owner/admin" role is granted server-side only, never derived
  from the local owner identity.
- Desktop keeps a *device credential* (refresh token, DPAPI-protected)
  separate from the user password.

## 7. Backend technology recommendation

| Concern | Recommendation | Rationale |
|---------|----------------|-----------|
| API framework | **Python 3.13 + FastAPI** | same language/ecosystem as desktop; async; automatic OpenAPI → generates client contracts and docs |
| Database | **PostgreSQL 16** | relational integrity for authz/audit; JSONB for flexible payloads; row-level security optional later |
| Realtime | **WebSocket** (FastAPI/uvicorn) with Postgres `LISTEN/NOTIFY` or Redis pub/sub fan-out | chat + notification push; polling fallback already proven (60 s broadcast poll) |
| Object storage | **S3-compatible** (MinIO self-hosted initially, AWS S3 later) | blobs, versioning, lifecycle/expiry for share links |
| Auth | Server-side sessions: opaque refresh tokens (hashed at rest) + short-lived JWT access tokens; **Argon2id** password hashing | industry standard; JWT only for access, never refresh |
| Deployment | Single VPS/container initially (Docker Compose: api + postgres + minio + caddy for TLS) | lowest ops burden matching team size; scale later |
| Web client | Server-rendered or lightweight SPA **later** (Phase J) | share links must work in browser eventually |

**Explicitly not chosen (yet):** Firebase/Supabase/Auth0 (vendor lock-in,
cost, data residency), custom TCP protocol (unnecessary — HTTPS+WSS
suffices), CRDT-first collab (defer to Phase H decision).

## 8. Security boundaries

- TLS everywhere (Caddy/managed certs); certificate pinning optional later.
- All authorization decisions server-side; desktop never trusts client
  claims.
- Rate limiting per IP + per account on auth endpoints.
- Audit service records admin/security events append-only.
- Owner (platform admin) has **no read access** to private message bodies
  or private document content — moderation is metadata-only (see
  `SECURITY_AND_PRIVACY.md`).

## 9. Versioning & compatibility

- API is versioned in the path (`/v1/…`); desktop ships minimum-supported
  version; server supports N and N-1 client versions.
- Feature flags per channel (`beta`/`stable`) via config + server
  capabilities endpoint — mirrors the updater's channel model.
- Schema migrations server-side only; desktop mirrors tolerate unknown
  fields (forward-compatible JSON, like `chat_sessions` `version` field).

## 10. Diagrams

### 10.1 System context
See §1 diagram.

### 10.2 Authentication flow
```
Desktop                     Backend Identity
  │  POST /auth/login            │
  │  (handle/email + password)   │
  │ ───────────────────────────► │ verify Argon2id, check lockout
  │ ◄──── access JWT (15 min)    │ + refresh token (hashed, 30 d)
  │     + refresh token          │
  │  store refresh in DPAPI file │
  │                              │
  │  POST /auth/refresh ────────►│ rotate refresh, new access JWT
  │                              │
  │  WS connect (Bearer JWT) ───►│ realtime channel per user
```

### 10.3 Authorization flow (every request)
```
Request → authenticate (JWT) → load principal
        → authorize(resource, action, principal, membership/role)
        → deny: 403 + audit event   allow: proceed + audit if sensitive
```

### 10.4 Notification data flow — see §4.1.
### 10.5 Chat data flow — see §4.2.
### 10.6 Invitation flow
```
Inviter → POST /invitations {target, scope, rights, ttl}
Server → token (256-bit, hashed at rest), stores invite
Invitee → GET /invitations/{token} (preview) → POST …/accept|decline
Server → on accept: create membership/grant, notify inviter, audit
Expiry/revocation invalidates token immediately (single-use semantics)
```

### 10.7 Collaboration flow
```
Workspace owner → POST /workspaces → invite members (roles)
Members → shared docs listed via GET /workspaces/{id}/content
Edit → doc service (versioned blobs / CRDT later) → events → notifications
Rights change → PATCH membership → immediate effect + audit
```

### 10.8 Share flow — see §4.3.

## 11. Dependency map between components

```
Accounts ──► Authorization ──► Chat, Invitations, Workspaces, Share, Admin
Notifications ──► Accounts (recipients), Workspaces (audiences), Chat (msg alerts)
Invitations ──► Accounts, Workspaces, Share, Chat (group invites)
Share ──► Content (blobs), Authorization (grants), Invitations (link invites)
Workspaces ──► Share (workspace shares), Chat (project convos), Notifications
Owner Console ──► Admin, Broadcast, Audit, Update Manager
Desktop apps ──► core/connected/* ──► Backend API ──► all services
Updater (existing) ──► independent; may later consume backend release channel
```

## 12. What stays untouched

- `core/owner_auth.py`, `core/owner_recovery.py`, `ui/owner_console.py`
  (extended, not replaced — see `OWNER_CONTROL_CENTER.md`).
- `updater/` package and its GitHub-manifest flow (backend channel is an
  *additional* provider, not a replacement — Phase A decision).
- All local app storage formats (`.mwb`, `notes.json`, etc.) — Connected
  adds references/shares, not migrations.
- `core/event_bus.py`, `core/app_contract.py`, `core/storage.py` —
  reused as-is.

---

## Phase C addition — Online Administration

A third identity layer was added on top of the Phase B account system:

- **`admins` / `admin_sessions` / `admin_events` tables** (migration
  `0002_admin_lifecycle`) — separate from `users`; Argon2id credentials,
  rotating opaque refresh tokens (SHA-256 at rest), JWTs with
  `type=admin_access` that user-token validation rejects and vice versa.
- **Provisioning is CLI-only** (`backend/scripts/provision_admin.py`) —
  no public registration endpoint exists.
- **`/api/v1/admin/*`** — auth (login/refresh/logout/sessions/password),
  stats, account list/detail, suspend/reactivate/delete/revoke-sessions,
  read-only audit. Every endpoint enforces `get_current_admin`
  server-side and fails closed.
- **Desktop**: `core/connected/admin_{client,session,auth,accounts}.py`
  + Owner Console **Accounts** tab (`ui/owner_accounts.py`) with a
  separate admin sign-in, live stats, searchable/paginated table,
  detail view, reason-gated suspend/delete (typed `DELETE` confirm) and
  session revocation. Admin tokens persist in a separate DPAPI blob
  (`admin_session.bin`).
- Full reference: `PHASE_C_ACCOUNT_MANAGEMENT.md`.
