# Phase B Implementation — Account & Authentication Foundation

Status: **Implemented (local development only).**
Scope: backend foundation, database, auth system, desktop integration
foundation, tests, documentation. No production deployment.

---

## 1. What was built

A modular-monolith FastAPI backend under `backend/` plus a desktop
integration package `core/connected/`. The existing local-first desktop
app is unchanged and keeps working when the backend is unreachable.

### Identity separation (hard rule)

Three identity layers remain strictly separate:

| Layer | Store | Phase B status |
|-------|-------|----------------|
| Local MarwanaOS Owner | `core/owner_auth.py` (scrypt, local files) | untouched |
| Online MarwanaOS Account | backend `users` table (Argon2id) | implemented |
| Workspace roles | — | later phase |

A MarwanaOS Account never becomes the local Owner. Owner credentials are
never sent to or reused by the backend. All permissions are validated
server-side.

## 2. Backend structure

```
backend/
  app/            config.py (pydantic-settings), db.py (engine/session),
                  main.py (app factory, error envelope, CORS)
  api/v1/         health.py, auth.py, dev.py, router.py, deps.py
  core/           (JWT helpers live in security/; package reserved)
  models/         user.py, session.py, auth_event.py, email_token.py, base.py
  schemas/        auth.py, common.py (Pydantic request/response models)
  services/       auth_service.py, email_service.py, email_tokens.py
  security/       passwords.py (Argon2id + JWT + policy), rate_limit.py
  migrations/     Alembic env + versions/0001_initial.py
  tests/          pytest suite (conftest + 5 test modules)
  Dockerfile, docker-compose.yml, alembic.ini, requirements.txt, .env.example
```

## 3. Database schema (migration 0001)

- **users**: `id` (UUID str PK), `email` (unique, normalized),
  `password_hash` (Argon2id), `display_name`, `status`
  (active|suspended), `email_verified`, `created_at`, `updated_at`,
  `last_login_at`, `metadata_json`.
- **sessions**: `id` (UUID), `user_id` FK, `refresh_hash` (SHA-256 of the
  opaque refresh token — plaintext never stored), `created_at`,
  `expires_at`, `last_activity_at`, `revoked_at`, `revoked_reason`
  (rotated|reuse|logout|logout_all|password_change|password_reset),
  `ip_address`, `user_agent`. Rotation retires the old session row and
  creates a fresh one.
- **auth_events**: append-only security event log — register, login_ok,
  login_fail, logout, refresh, session_revoked, password_change,
  password_reset, email_verified — with `event_type`, `ip_address`,
  `user_agent`, `detail` JSON, `created_at`. No passwords or tokens are
  ever written.
- **email_tokens**: `purpose` (verify_email|password_reset),
  `token_hash`, `expires_at`, `used_at`, `user_id` FK — single-use,
  hashed at rest.

UUIDv7-style time-ordered IDs are not used; IDs are `uuid4` strings.
This is a documented deviation from `API_CONTRACTS.md` (proposal stage).

## 4. Authentication flows

- **Register** `POST /api/v1/auth/register` → 201 + token pair.
  Disabled unless `MARWANA_REGISTRATION_ENABLED=true` (default off).
  Rate-limited 10/hour per IP.
- **Login** `POST /api/v1/auth/login` → token pair. Uniform
  `invalid_credentials` for unknown email / wrong password / suspended
  distinctions where appropriate; a dummy Argon2id verify equalizes
  timing. Rate-limited 5/min per IP.
- **Refresh** `POST /api/v1/auth/refresh` → rotated token pair. Rotation
  is atomic: the old session row is claimed (`revoked_reason="rotated"`)
  via a conditional UPDATE and a fresh session row is issued. Presenting
  an already-rotated token — sequentially **or concurrently** — triggers
  **reuse detection**: the entire session family is revoked
  (`token_reuse`) and an auth event is recorded. A concurrent
  same-token refresh can never create two valid branches: exactly one
  request wins the claim; the loser is classified as reuse.
- **Logout** `POST /api/v1/auth/logout` (revokes current session),
  **`POST /api/v1/auth/logout-all`** (revokes all sessions).
- **Profile** `GET /api/v1/auth/me`.
- **Password change** `POST /api/v1/auth/password` — requires current
  password, revokes all sessions on success.
- **Sessions** `GET /api/v1/auth/sessions`, `DELETE /api/v1/auth/sessions/{id}`
  — cannot revoke the current session via the per-session endpoint
  (use logout).
- **Email flows** (dev-provider): `/verify-email/request|confirm`,
  `/password-reset/request|confirm` — uniform responses, tokens only
  visible via the dev outbox.

Tokens: access = JWT HS256, 15 min TTL, claims `sub`, `sid`, `type`,
`jti`, `iat`, `exp`. Refresh = opaque `secrets.token_urlsafe(48)`,
30-day TTL, stored as SHA-256 only.

Password policy: 10–128 chars, must not equal the email local part.
Email normalized (trim + lowercase) before storage/lookup.

## 5. API foundation

- Base path `/api/v1`, OpenAPI at `/api/docs` + `/api/openapi.json`.
- `GET /api/v1/health` (liveness, no DB), `GET /api/v1/ready`
  (checks DB; returns only `{"status": "ready"|"not_ready"}` — driver
  error details are never echoed, as they can contain credentials).
- Consistent error envelope `{"error":{"code","message","details"}}`;
  auth endpoints map domain codes to HTTP statuses.
- Input validation via Pydantic; user IDs/roles/status are never taken
  from client claims — identity comes from the verified JWT `sub`/`sid`
  only.
- CORS off by default; `MARWANA_CORS_ORIGINS` opt-in for browser clients.
  The desktop client does not need CORS.

## 6. Desktop integration (`core/connected/`)

| Module | Responsibility |
|--------|----------------|
| `errors.py` | `ConnectedError` hierarchy (Offline, Auth, SessionExpired, RateLimited) |
| `config.py` | `ConnectedConfig` — base URL (`MARWANA_CONNECTED_BASE_URL`), timeouts |
| `http.py` | `HttpClient` — stdlib urllib, JSON, Bearer auth, typed error mapping; never raises non-Connected errors |
| `credentials.py` | `CredentialStore` protocol; `DpapiFileStore` (Windows DPAPI via `win32crypt`/`ctypes` fallback), `MemoryCredentialStore` for tests |
| `session.py` | `AccountSession` + `SessionManager` — thread-safe, persists the token pair only through the credential store |
| `client.py` | `AccountClient` — typed wrappers for every `/api/v1/auth` endpoint |
| `status.py` | `ConnectionStatus` — cached health/ready probe, never raises |
| `auth.py` | `AccountAuthService` — login/register/restore/refresh/logout orchestration returning `AuthOutcome` |

All network calls are synchronous-but-off-main-thread by contract:
callers must invoke them from worker threads; nothing here touches
Tkinter. On backend unavailability every entry point degrades to
`OfflineError`/`AuthOutcome(offline=True)` and local state (including a
persisted session) is preserved — no blocking retry loops.

Refresh-token persistence on Windows uses DPAPI (`CryptProtectData`)
through a `CredentialStore` abstraction so other platforms can slot in
later. Tokens are never written to plaintext JSON settings.

## 7. Security measures (summary; details in SECURITY_REVIEW.md)

Argon2id hashing; short-lived JWTs; rotating refresh tokens with reuse
detection; hashed-at-rest refresh/email tokens; uniform auth failure
responses; per-IP rate limits on login/register/refresh; server-side
authorization on every endpoint; Pydantic validation; no secrets in
logs; dev outbox gated behind `MARWANA_DEV_MODE`.

## 8. Deviations from proposal docs

The `docs/connected/*.md` files are marked **Proposal**. Phase B
implements a conservative subset with these deliberate differences:

- Path prefix is `/api/v1` (not `/v1`) to match the existing repo
  convention of namespaced API mounts.
- Login/register use **email** as the identifier; the `handle` field
  from `ACCOUNT_SYSTEM.md` is deferred to a later phase.
- Registration defaults **disabled**; the proposal's open-registration
  flag exists as `MARWANA_REGISTRATION_ENABLED`.
- Refresh tokens are carried in the JSON body (not cookies); the
  desktop is a first-party client, not a browser.
- Account deletion, admin endpoints, workspaces, chat, invitations,
  notifications, shares are **not** implemented (later phases).
- JWT algorithm HS256 (symmetric) for local dev; ES256/EdDSA upgrade is
  documented as future work.

## 9. Known limitations

- Rate limiting is in-memory per process — fine for single-instance dev,
  not multi-worker production.
- SQLite is the zero-dependency default; PostgreSQL 16 works via
  docker-compose or `MARWANA_DATABASE_URL`.
- Email "sending" is a dev outbox only — no provider selected.
- No email verification gate on login yet (field exists; flow exists;
  enforcement policy undecided).
- `is_production_like` warns on insecure defaults but does not hard-fail.
