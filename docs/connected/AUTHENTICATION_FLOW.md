# Authentication Flow — MarwanaOS Connected (Phase B)

Base path: `/api/v1`. All bodies are JSON; all errors use the envelope
`{"error":{"code","message","details"}}`.

## Token model

- **Access token** — JWT (HS256), claims `sub` (user id), `sid`
  (session id), `type:"access"`, `iat`, `exp`, `jti`. TTL 15 min
  (`MARWANA_ACCESS_TOKEN_TTL_SECONDS`). Sent as
  `Authorization: Bearer <jwt>`.
- **Refresh token** — opaque `secrets.token_urlsafe(48)`, TTL 30 days.
  Stored server-side **only as SHA-256**; rotated on every use.

## Endpoints

| Method & path | Auth | Purpose |
|---------------|------|---------|
| POST `/auth/register` | — | create account → 201 + token pair (disabled by default) |
| POST `/auth/login` | — | email + password → token pair |
| POST `/auth/refresh` | — | rotate refresh token → new pair |
| POST `/auth/logout` | Bearer | revoke current session |
| POST `/auth/logout-all` | Bearer | revoke all sessions |
| GET `/auth/me` | Bearer | current profile |
| POST `/auth/password` | Bearer | change password (revokes all sessions) |
| GET `/auth/sessions` | Bearer | list own sessions (`current` flag) |
| DELETE `/auth/sessions/{id}` | Bearer | revoke one session (not current) |
| POST `/auth/verify-email/request` | — | queue verification (uniform response) |
| POST `/auth/verify-email/confirm` | — | consume verification token |
| POST `/auth/password-reset/request` | — | queue reset (uniform response) |
| POST `/auth/password-reset/confirm` | — | consume reset token → all sessions revoked |

## Sequence — register → login → refresh → logout

```
Client                     Server
  |-- POST /auth/register -->|  (only if MARWANA_REGISTRATION_ENABLED)
  |<-- 201 {access,refresh} -|
  |
  |-- POST /auth/login ----->|  (after logout or on another device)
  |<-- 200 {access,refresh} -|
  |
  |-- GET /auth/me ----------|  Bearer access
  |<-- 200 {profile} --------|
  |
  |-- POST /auth/refresh --->|  {refresh_token}
  |<-- 200 {new pair} -------|  old refresh hash replaced
  |
  |-- POST /auth/logout ---->|  Bearer access
  |<-- 200 {ok} -------------|
```

## Refresh rotation & reuse detection

1. Client sends current refresh token.
2. Server hashes it, finds the session, checks `revoked_at IS NULL`
   and `expires_at > now`.
3. On success: the old session row is retired (`revoked_reason="rotated"`)
   and a **new** session row is created with the new refresh hash —
   rotation is a fresh session, not an in-place update.
4. If the presented token's hash matches a session revoked with reason
   `rotated` → reuse detected: all sessions for that user are revoked
   (`revoked_reason="reuse"`) and the client gets 401 `token_reuse`.
   The client must re-authenticate.

## Failure semantics

- Unknown email, wrong password, and malformed requests all return
  401 `invalid_credentials` (login) — no account enumeration. A dummy
  Argon2id verify runs for unknown users to equalize timing.
- Suspended accounts → 403 `account_suspended`.
- Rate limits → 429 `rate_limited` + `Retry-After` header.
  Buckets: login 5/min, register 10/h, refresh 30/min per IP.
- Expired/invalid access JWT → 401 `unauthorized`.
- Password change requires the current password; on success **all**
  sessions are revoked (`password_change`) — the caller must log in
  again everywhere.
- Password reset consumes a single-use token and revokes all sessions.

## Email verification & reset (dev provider)

No provider is selected. `services/email_service.py` defines an
`EmailService` protocol; `DevOutboxEmailService` records messages in
memory (+ optional JSONL file) and **never claims an email was sent**.
With `MARWANA_DEV_MODE=true`, `GET /api/v1/dev/outbox` exposes the queued
tokens for local testing. Tokens are single-use, expire (verify 24 h,
reset 1 h), and are stored only as SHA-256 hashes.
