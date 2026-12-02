# API Contracts — MarwanaOS Connected

Status: **Proposal.** All endpoints versioned `/v1`. Transport: HTTPS JSON;
realtime: WSS. Auth: `Authorization: Bearer <access_jwt>` unless noted.
Errors follow §9. FastAPI will generate OpenAPI → contract tests.

---

## 1. Conventions

- IDs: UUIDv7 strings (time-ordered).
- Timestamps: RFC 3339 UTC.
- Pagination: cursor-based `?cursor=&limit=` → `{items, next_cursor}`.
- Idempotency: `Idempotency-Key` header or `client_msg_id` field on
  mutations; server dedupes 24 h.
- Rate limits: `429` + `Retry-After`.
- Feature flags: `GET /v1/capabilities` → `{features:{chat:true,…},
  min_client_version}`.

## 2. Auth (`/v1/auth`)

| Method & path | Body → Response | Notes |
|---------------|-----------------|-------|
| POST `/register` | `{handle,display_name,email?,password}` → `201 {account_id}` (+verify token sent) | rate-limited; uniform errors |
| POST `/verify` | `{token}` → `{account_id}` | email verification |
| POST `/login` | `{handle_or_email,password}` → `{access_token,refresh_token,expires_in,account}` | sets lockout on fails |
| POST `/refresh` | `{refresh_token}` → new pair | rotation; reuse → revoke family |
| POST `/logout` | `{refresh_token}` → `204` | revokes that credential |
| POST `/password/forgot` | `{email}` → `202` | uniform response always |
| POST `/password/reset` | `{token,new_password}` → `204` | revokes all sessions |
| GET `/me` | → `Profile` | auth required |
| PATCH `/me` | `{display_name?,bio?,avatar_blob_id?,visibility?}` → `Profile` | |
| DELETE `/me` | → `202` | grace period then anonymize |
| POST `/me/export` | → `202 {job_id}` | GDPR export, async |
| GET `/devices`, DELETE `/devices/{id}` | session management | Security Center |

## 3. Accounts & Admin (`/v1/accounts`, `/v1/admin`) — platform admin only

| Method & path | Purpose |
|---------------|---------|
| GET `/v1/admin/accounts?query=&status=&cursor=` | search/list users |
| GET `/v1/admin/accounts/{id}` | detail (metadata only) |
| POST `/v1/admin/accounts/{id}/block` / `/unblock` | status change |
| PATCH `/v1/admin/accounts/{id}/roles` | grant/revoke platform roles |
| GET `/v1/admin/audit?action=&actor=&from=&to=&cursor=` | audit query |
| GET `/v1/admin/audit/export?format=csv|json` | export |
| GET `/v1/admin/stats` | dashboard aggregates |
| GET `/v1/admin/security/events` | login/lockout/tamper events |

Every admin mutation requires `Idempotency-Key` and writes audit events.

## 4. Notifications (`/v1/notifications`)

| Method & path | Purpose |
|---------------|---------|
| GET `/notifications?unread=&category=&cursor=` | list own |
| POST `/notifications/{id}/read` | mark read |
| POST `/notifications/read-all` | mark all |
| GET/PUT `/notification-prefs` | per-category/channel prefs |
| POST `/notifications` (admin/ws-admin scope) | publish `{audience,category,priority,title,body,deep_link,scheduled_at?}` |
| GET `/notifications/{id}/delivery-stats` (admin) | delivery counts |

Audience DSL: `{all:true} | {users:[ids]} | {role:"admin"} |
{workspace:id} | {conversation:id}`.

## 5. Chat (`/v1/chat`)

| Method & path | Purpose |
|---------------|---------|
| GET `/conversations?cursor=` | list mine (with last msg + unread) |
| POST `/conversations` | create `{type,title?,member_ids?}` |
| GET `/conversations/{id}` | detail + members |
| PATCH `/conversations/{id}` | rename/archive/mute |
| POST `/conversations/{id}/members` | add `{account_id}` (perm check) |
| DELETE `/conversations/{id}/members/{aid}` | remove/leave |
| GET `/conversations/{id}/messages?cursor=&limit=` | history (authz per request) |
| POST `/conversations/{id}/messages` | send `{body,reply_to?,client_msg_id}` |
| PATCH `/messages/{id}` | edit own (15 min) |
| DELETE `/messages/{id}` | soft-delete own |
| PUT `/messages/{id}/reactions/{emoji}` / DELETE | reactions |
| POST `/chat/blocks` `{account_id}` / DELETE | block |
| POST `/chat/reports` `{conversation_id,message_id?,reason}` | report |

Non-member access → `404` everywhere.

## 6. Invitations (`/v1/invitations`)

| Method & path | Purpose |
|---------------|---------|
| POST `/invitations` | create `{kind,invitee?,scope,rights,ttl?,message?}` → `{url,expires_at}` |
| GET `/invitations/{token}` | public preview (scope/rights/inviter only) |
| POST `/invitations/{token}/accept` / `/decline` | decide |
| GET `/invitations?status=pending` | my incoming/outgoing |
| DELETE `/invitations/{id}` | revoke (inviter/scope-admin) |

## 7. Workspaces (`/v1/workspaces`)

| Method & path | Purpose |
|---------------|---------|
| GET/POST `/workspaces` | list mine / create |
| GET/PATCH/DELETE `/workspaces/{id}` | detail/update/archive |
| GET `/workspaces/{id}/members` | roster + roles |
| POST `/workspaces/{id}/members` | add directly or via invitation |
| PATCH `/workspaces/{id}/members/{aid}` | change role |
| DELETE `/workspaces/{id}/members/{aid}` | remove |
| GET `/workspaces/{id}/content` | shared items list |
| POST `/workspaces/{id}/content` | attach share/content ref |
| GET `/workspaces/{id}/activity` | activity feed |

## 8. Share & Content (`/v1/shares`, `/v1/blobs`)

| Method & path | Purpose |
|---------------|---------|
| POST `/shares` | create `{kind,content_type,content_id?,permissions,password?,ttl?,max_accesses?}` |
| GET `/shares` | "shared with me" inbox |
| GET `/shares/{id}` | metadata (rights-filtered) |
| PATCH `/shares/{id}` | update permissions/expiry/password |
| DELETE `/shares/{id}` | revoke |
| POST `/shares/{id}/grants` | add account/workspace grant |
| DELETE `/shares/{id}/grants/{gid}` | revoke grant |
| GET `/s/{token}` | **public** link resolution → metadata or 410 |
| POST `/s/{token}/unlock` | `{password}` → short-lived view grant |
| POST `/blobs` → `201 {blob_id,upload_id}` | init upload |
| PUT `/blobs/{id}/parts/{n}` | chunk upload |
| POST `/blobs/{id}/complete` | verify sha256 → ready |
| GET `/blobs/{id}` / `GET /blobs/{id}/download` | authorized fetch |
| GET `/shares/{id}/revisions` | version list |

## 9. Realtime (WSS `/v1/ws`)

Client connects with `Authorization: Bearer`. Server pushes:

```jsonc
{"type":"notification.new", "data":{...}}
{"type":"chat.message",  "data":{"conversation_id":...,"message":{...}}}
{"type":"chat.typing",   "data":{"conversation_id":...,"account":{...}}}
{"type":"presence",      "data":{"account_id":...,"state":"online|away"}}
{"type":"share.updated", "data":{"share_id":...}}
{"type":"workspace.membership", "data":{...}}
{"type":"session.revoked","data":{}}        // force re-auth
```

Client→server: `chat.typing`, `ping`. Ordering/dedupe per CHAT.md §6.
Fallback: 60 s polling of `/notifications?since=` + conversation heads —
same cadence as today's broadcast poll.

## 10. Error model

```json
{"error":{"code":"NOT_FOUND|FORBIDDEN|CONFLICT|RATE_LIMITED|
          UNAUTHORIZED|VALIDATION|EXPIRED|REVOKED|PAYLOAD_TOO_LARGE",
          "message":"human text","retryable":false,"request_id":"…"}}
```

HTTP mapping: 400 VALIDATION, 401 UNAUTHORIZED, 403 FORBIDDEN,
404 NOT_FOUND (incl. non-member), 409 CONFLICT, 410 EXPIRED/REVOKED,
413 PAYLOAD_TOO_LARGE, 429 RATE_LIMITED, 500 generic.

## 11. Contract rules

- Server is authoritative for authz; client may cache but must revalidate
  on 403.
- Additive-only changes within `/v1`; breaking → `/v2`.
- Every endpoint listed here gets: OpenAPI entry, authz test, rate-limit
  test, audit-event check where mutating.
- Desktop client generated/hand-written against this doc; contract tests
  run in CI both sides.
