# Phase C — Account Management & Owner Administration

Complete administrative layer for MarwanaOS Connected: a **separate online
administrator identity**, secure provisioning, account lifecycle management,
session revocation and a tamper-evident audit trail — all surfaced in the
existing Owner Console.

---

## 1. Architecture

Three identities remain strictly separated:

| Identity | Storage | Credential | Token type |
|---|---|---|---|
| **A. Local Owner** | `core/owner_auth.py` (local, DPAPI-adjacent) | local passphrase | local session token — never sent to backend |
| **B. Online Account** | `users` table | Argon2id hash | JWT `type=access` + rotating refresh |
| **C. Online Administrator** | `admins` table | Argon2id hash | JWT `type=admin_access` + rotating refresh |

Enforcement points:

- `security/passwords.decode_access_token` accepts **only** `type=access`.
- `security/passwords.decode_admin_access_token` accepts **only**
  `type=admin_access`.
- Admin endpoints depend on `api/admin_deps.get_current_admin`, which
  resolves the admin JWT **and** validates the backing `admin_sessions`
  row (revocation + expiry checked on every request).
- Admin tokens presented to `/api/v1/auth/*` fail (wrong `type`); user
  tokens presented to `/api/v1/admin/*` fail the same way. Verified by
  tests in both directions.
- No endpoint accepts client-supplied role/permission fields; there is no
  public admin registration route anywhere.

## 2. Provisioning

`backend/scripts/provision_admin.py` is the **only** way to create an
administrator:

```
.venv/Scripts/python.exe backend/scripts/provision_admin.py \
    --email owner@example.com            # prompts for password via getpass
    [--name "Owner"] [--add]
```

- Requires a migrated database; deliberate local operator action.
- Refuses when an admin already exists unless `--add` is passed
  explicitly.
- Password policy identical to user passwords (`validate_password_policy`).
- No credentials in source, logs, or API surface; the script never prints
  the password.
- Additional admins can be provisioned later with `--add` (each is a full
  administrator — there are no lesser admin roles in Phase C).

## 3. Admin authentication

Endpoints under `/api/v1/admin/auth/`:

| Endpoint | Purpose |
|---|---|
| `POST /login` | email+password → access (15 min default) + refresh token pair; rate-limited per IP |
| `POST /refresh` | rotate refresh token; **atomic claim** (single `UPDATE … WHERE revoked_at IS NULL`), reuse → whole family revoked |
| `POST /logout` | revoke current session |
| `POST /logout-all` | revoke every session of the admin |
| `GET /me` | current admin profile |
| `GET /sessions` | admin's own sessions (id, ip, ua, active, current) |
| `POST /change-password` | verify current password → rehash → revoke all sessions |

Failed logins return a generic `Invalid email or password.` and write an
`admin_login_failed` audit event (with dummy-hash timing equalization,
same as user login).

## 4. Authorization model

`get_current_admin` fails closed on: missing token, malformed/expired JWT,
wrong token type, unknown/suspended admin, revoked session, expired
session. Every denial writes an `authorization_denied` audit event.
Session `last_activity_at` is touched per request.

## 5. Account management API

`/api/v1/admin/accounts` (all require admin token):

| Endpoint | Notes |
|---|---|
| `GET /admin/stats` | totals by status, verified split, signups last 7d |
| `GET /admin/accounts` | `q` (email/name ILIKE), `status`, `email_verified`, `created_*`, `last_login_*` ISO filters, `sort`+`order`, `limit`≤200, `offset`; returns id/email/name/status/verified/timestamps/active_sessions — **never** hashes or tokens |
| `GET /admin/accounts/{id}` | detail + last 50 sessions (metadata only, no token material) |
| `POST …/suspend` | `{reason}` required → status=suspended, all sessions revoked |
| `POST …/reactivate` | `{confirm:true}` required → status=active; sessions NOT restored |
| `POST …/delete` | `{reason}` + `confirm:"DELETE"` → soft delete (status=deleted, deleted_at, sessions revoked, email_verified cleared) |
| `POST …/revoke-sessions` | `{session_id?}` — one or all of the account's sessions |
| `GET /admin/audit` | read-only event list (`admin_id`, `action`, `target_id`, paging) |

All list inputs are validated server-side; search uses parameterized
SQLAlchemy `ilike` — no string-built SQL.

## 6. Account status lifecycle

```
pending_verification ──verify──▶ active ◀──reactivate── suspended
                                    │                        │
                                    └────delete──────────────┤
                                                          ▼
                                                     deleted (terminal)
pending_deletion: reserved for a future grace-period flow.
```

- Login now requires `status == "active"`; suspended → 403
  `account_suspended`, every other non-active status → generic 401.
- `deleted` is terminal — reactivation of a deleted account is rejected.
- Soft delete preserves the row and all audit history; hard deletion is a
  documented future decision (retention/legal), not implemented.

## 7. Audit

`admin_events` table: id, admin_id (FK→admins, SET NULL), action, target
type/id, result (ok/denied), reason, ip, user_agent, JSON detail,
created_at. Actions recorded include admin login success/failure, logout,
logout-all, password change, session revocation, authorization denials,
account list/view/stats/audit views, and every account mutation — **in the
same transaction** as the mutation, so an action and its audit row commit
or roll back together. There is no write endpoint for events.

## 8. Desktop integration (`core/connected/`)

| Module | Role |
|---|---|
| `admin_client.py` | typed wrappers for every `/admin/*` endpoint; `AdminTokenPair`, `AdminMe` |
| `admin_session.py` | `AdminSessionManager` — separate in-memory session + separate DPAPI blob `admin_session.bin` |
| `admin_auth.py` | `AdminAuthService` facade: login / restore / refresh / logout (mirrors `AccountAuthService`) |
| `admin_accounts.py` | `AdminAccountService`: obtains/refreshes a valid admin token (one retry on 401) and exposes stats/list/detail/actions; returns `AdminResult` |
| `http.py` | `params=` query-string support added (GET only) |

All calls are synchronous and must run on worker threads. No admin
credential is stored in plaintext; the refresh token lives only in the
DPAPI-protected `admin_session.bin`.

## 9. Owner Console — Accounts tab

New sidebar tab **Accounts** (`ui/owner_accounts.py`, wired in
`ui/owner_console.py`):

- **Admin sign-in gate**: email+password form, separate from the local
  Owner gate; explains the identity separation.
- **Overview**: stat strip (total/active/suspended/pending-deletion/
  new-7d) from `GET /admin/stats`.
- **Table**: search (400 ms debounce), status + verified + sort + order
  filters, pagination (50/page), loading/empty/error states, refresh.
- **Detail view**: profile fields, active-session count, session list
  with per-session revoke, action bar.
- **Actions**: suspend & delete require a typed reason; delete additionally
  requires typing `DELETE`; reactivate & revoke-sessions use confirm
  dialogs; every destructive path explains consequences first.
- **States**: offline, expired admin session (auto sign-out → login),
  permission denied and malformed responses all map to readable messages.
- i18n: full `owner.acct.*` key set in `locales/en.json` + `nl.json`.

## 10. Security notes & limitations

- Admin JWTs share `jwt_secret` with user tokens but are type-separated;
  a leaked user token can never act as admin and vice versa.
- Rate limiting on admin login/refresh reuses the existing sliding-window
  limiter (`admin_login:` / `admin_refresh:` buckets).
- `pending_deletion` status exists but the grace-period flow is deferred.
- Single admin role — no per-permission scoping yet (all admins are full
  administrators).
- Audit `detail` for list views stores the search query (useful, but note
  it can contain user-typed PII — acceptable for an admin audit trail).
- GUI automation unavailable: UI verified by import checks + service-level
  tests; manual verification recommended.

## 11. Test commands

```
.venv/Scripts/python.exe -m pytest backend/tests            # 95 tests
MARWANA_DATABASE_URL="postgresql+psycopg://…" \
  .venv/Scripts/python.exe -m pytest backend/tests          # PG 16
.venv/Scripts/python.exe tools/test_connected.py           # 53 tests
.venv/Scripts/python.exe tools/run_tests.py                # 38 scripts
```
