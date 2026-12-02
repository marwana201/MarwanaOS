# PHASE C — FINAL REPORT
## Complete Account Management & Owner Administration

**Verdict: PASSED WITH LIMITATIONS**

All acceptance criteria are implemented and verified on both SQLite and a
real PostgreSQL 16.4 server. Limitations are documented in §17 — chiefly
that GUI automation was unavailable (UI verified structurally + via
service-level tests) and that `pending_deletion` is a reserved status
without a grace-period flow yet.

---

## 1. Architecture implemented

Three strictly-separated identities:

- **A. Local Owner** — unchanged (`core/owner_auth.py`); its session never
  authorizes backend calls.
- **B. Online Account** — Phase B `users` + `type=access` JWTs.
- **C. Online Administrator** — NEW `admins` table, Argon2id credentials,
  `admin_sessions` with rotating opaque refresh tokens (SHA-256 at rest),
  `type=admin_access` JWTs.

Token types are mutually exclusive by construction:
`decode_access_token` requires `type=="access"`,
`decode_admin_access_token` requires `type=="admin_access"`. Verified by
tests in both directions.

## 2. Administrative identity design

Separate model (`models/admin.py`), separate session table
(`models/admin_session.py`), separate audit table
(`models/admin_event.py`), separate service
(`services/admin_auth_service.py`), separate dependency
(`api/admin_deps.py`), separate desktop session store
(`admin_session.bin` via DPAPI). No code path promotes a user account to
admin; no request field can influence authorization.

## 3. Provisioning mechanism

`backend/scripts/provision_admin.py` — local CLI only:

- No public registration endpoint exists anywhere.
- Refuses when an admin exists unless `--add` (deliberate operator flag).
- Password via `--password` or interactive `getpass` (never echoed/logged).
- Argon2id hash via the same `hash_password` used for users.
- Verified live against PostgreSQL: first provision OK, second refused
  (`admin_exists`), `--add` created a second admin.

## 4. Security decisions

- Fail-closed `get_current_admin`: missing/malformed/expired/wrong-type
  token, unknown or suspended admin, revoked or expired session → 401,
  each denial audit-logged.
- Admin refresh uses the same atomic-claim pattern as user refresh
  (`UPDATE … WHERE revoked_at IS NULL`, rowcount check); reuse revokes
  the entire family. **Verified concurrently on PG**: 5 threads → exactly
  1 winner, losers `token_reuse`, replay → `token_reuse`.
- Rate limiting: `admin_login:` / `admin_refresh:` buckets on the existing
  sliding-window limiter.
- Generic login errors + dummy-hash timing equalization.
- Login now requires `status=="active"` for ALL accounts — suspended →
  403 `account_suspended`; `pending_verification`, `pending_deletion`,
  `deleted`, unknown → generic 401 (previously only `suspended` was
  blocked).
- No secrets in any admin payload (test asserts absence of
  `password_hash`/`argon2`/`refresh_hash`/plaintext password).

## 5. Database migrations

`migrations/versions/0002_admin_lifecycle.py` (0001 untouched):

- `users.deleted_at` timestamptz NULL
- `admins` (unique email index, status index)
- `admin_sessions` (FK→admins CASCADE, unique refresh_hash index)
- `admin_events` (FK→admins SET NULL, action/admin/created indexes)

Verified: `upgrade head → downgrade base → upgrade head` on **both**
SQLite and PostgreSQL 16.4; `\d` inspection confirmed PKs, UNIQUE
constraints, FKs with correct `ON DELETE` actions, timestamptz, JSON.

## 6. API endpoints

```
POST /api/v1/admin/auth/login|refresh|logout|logout-all|change-password
GET  /api/v1/admin/auth/me|sessions
GET  /api/v1/admin/stats
GET  /api/v1/admin/accounts            (q, status, email_verified,
                                        created_*, last_login_*,
                                        sort, order, limit≤200, offset)
GET  /api/v1/admin/accounts/{id}
POST /api/v1/admin/accounts/{id}/suspend        {reason}
POST /api/v1/admin/accounts/{id}/reactivate     {confirm, reason?}
POST /api/v1/admin/accounts/{id}/delete         {reason, confirm:"DELETE"}
POST /api/v1/admin/accounts/{id}/revoke-sessions {session_id?}
GET  /api/v1/admin/audit               (read-only)
```

## 7. Account management functionality

- List: pagination, ILIKE search on email/display_name, status &
  verified filters, date-range filters, 5 sortable columns, bounded
  limit, active-session counts — all parameterized SQLAlchemy.
- Detail: profile, verification, timestamps, active session count, last
  50 sessions with metadata (never token material).
- Suspend: reason required → status + all sessions revoked + audit.
- Reactivate: explicit `confirm:true` → active; sessions NOT restored.
- Delete: reason + literal `DELETE` confirm → soft delete
  (`status=deleted`, `deleted_at`, sessions revoked, `email_verified`
  cleared); row + audit preserved; terminal state.
- Session revocation: single or all per account; revoked sessions fail
  immediately (checked per-request in `get_current_admin` / user deps).

## 8. Owner Console changes

- New **Accounts** sidebar tab (`ui/owner_console.py` +3 lines wiring).
- New module `ui/owner_accounts.py` (~950 lines): separate admin
  sign-in card, stat strip, debounced search, status/verified/sort/order
  filters, paginated table, detail panel with session list, suspend /
  reactivate / revoke-all / per-session revoke / two-step delete
  (reason → type `DELETE`), offline/expired-session/error states.
- All network on worker threads; results marshalled via `window.after`.
- Palette/typography/spacing mirror existing console conventions.

## 9. Desktop integration

`core/connected/`: `admin_client.py` (typed wrappers), `admin_session.py`
(separate DPAPI blob `admin_session.bin`), `admin_auth.py` (facade),
`admin_accounts.py` (service with one-shot 401→refresh→retry), `http.py`
(query-param support). `__init__.py` exports the admin surface.
`credentials.py` gained `default_admin_credential_path()`.

## 10. Audit implementation

`admin_events` append-only table; every security-relevant action writes a
row **in the same transaction** as the mutation (login success/failure,
logout, logout-all, password change, session revoke, authorization
denied, account list/view/stats/audit views, suspend/reactivate/delete/
revoke-sessions — including denied attempts). No write endpoints exist;
ordinary users get 401 on `/admin/audit`.

## 11. Files changed (Phase C)

**Backend (new):**
`models/admin.py`, `models/admin_session.py`, `models/admin_event.py`,
`services/admin_auth_service.py`, `services/admin_account_service.py`,
`api/admin_deps.py`, `api/v1/admin_auth.py`, `api/v1/admin_accounts.py`,
`schemas/admin.py`, `scripts/provision_admin.py`,
`migrations/versions/0002_admin_lifecycle.py`,
`tests/test_admin.py`

**Backend (modified):**
`models/__init__.py`, `models/user.py` (+`deleted_at`, lifecycle statuses),
`security/passwords.py` (+admin token fns),
`services/auth_service.py` (non-active login block),
`app/main.py` (router wiring), `tests/conftest.py` (admin tables cleanup),
`tests/test_migrations.py` (new tables/head revision)

**Desktop (new):**
`core/connected/admin_client.py`, `admin_session.py`, `admin_auth.py`,
`admin_accounts.py`, `ui/owner_accounts.py`

**Desktop (modified):**
`core/connected/__init__.py`, `core/connected/http.py` (+params),
`core/connected/credentials.py` (+admin path),
`ui/owner_console.py` (tab wiring), `tools/test_connected.py` (+19 tests)

**Locales:** `locales/en.json`, `locales/nl.json` (+~70 `owner.acct.*`
keys each)

**Docs:** `docs/connected/PHASE_C_ACCOUNT_MANAGEMENT.md` (new),
`PHASE_C_FINAL_REPORT.md` (this file), additions to
`SYSTEM_ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `BACKEND_SETUP.md`

## 12. Test commands & exact results

| Command | Result |
|---|---|
| `pytest backend/tests` (SQLite) | **95 passed** (60 prior + 35 new) |
| `pytest backend/tests` (`MARWANA_DATABASE_URL=postgresql+psycopg://…`) | **95 passed** on PG 16.4 |
| `python tools/test_connected.py` | **53/53 OK** (34 prior + 19 new) |
| `python tools/run_tests.py` | **All 38 scripts passed** |
| Concurrent admin refresh (5 threads, PG) | exactly 1 winner; losers+replay → `token_reuse` |
| Provisioning CLI (PG) | provision ✓, refuse-second ✓, `--add` ✓ |
| Alembic up/down/up (PG + SQLite) | all succeeded |

## 13. PostgreSQL verification evidence

Portable PostgreSQL **16.4** binaries (same EDB zip as B.2), trust auth
on `localhost:55432`, disposable cluster — **deleted after use**.
Evidence: `alembic upgrade head` applied 0001+0002; `\d admins` /
`\d admin_sessions` / `\d admin_events` showed correct types, UNIQUE
`ix_admins_email`/`ix_admin_sessions_refresh_hash`, FKs
(`admin_sessions→admins CASCADE`, `admin_events→admins SET NULL`);
full suite 95/95 on PG; concurrent admin refresh race resolved exactly
once; downgrade→upgrade cycle clean.

## 14. SQLite verification evidence

Default `pytest backend/tests` run (95 passed) uses SQLite via
`MARWANA_DATABASE_URL` default; migration tests exercise upgrade/downgrade
on scratch SQLite files.

## 15. Manual GUI verification

**Not performed** — no display automation available in this environment.
Verified instead: `import ui.owner_accounts` / `ui.owner_console` clean,
all service-layer behavior covered by 19 new desktop unit tests, i18n
keys present in both locales. Recommend a manual smoke test of the
Accounts tab (sign-in → list → suspend → delete) before release.

## 16. Negative-authorization coverage

Tests prove: anonymous → 401 on all admin endpoints; normal user token →
401 on admin endpoints; admin token → 401 on user `/auth/me`; expired/
revoked admin session → 401; suspended user login → 403; deleted user
login → 401; role-escalation fields ignored; garbage tokens → 401; audit
endpoint unreadable by users.

## 17. Known limitations

- `pending_deletion` status is reserved; no grace-period/self-service
  deletion flow yet.
- Single admin role — every provisioned admin has full power; no
  permission scoping or admin-approval workflows.
- Admin audit `detail` may contain admin-typed search text (PII) — by
  design for an admin trail, noted for privacy review.
- GUI not automation-tested (see §15).
- Rate limiter is in-memory per process (same as Phase B).

## 18. Remaining security risks

- JWT secret shared between token types (type claim separates them;
  rotating `jwt_secret` invalidates both — acceptable, documented).
- Admin credentials rely on operator password hygiene at provisioning.
- No IP allow-listing or MFA for admins (future hardening).
- Soft-deleted account PII is retained indefinitely pending a future
  retention/hard-delete policy.

## 19. Git status

Initial: 95 porcelain entries. Final: **96** — the only new top-level
entry is `?? ui/owner_accounts.py`; all other Phase C files live inside
already-untracked directories (`backend/`, `core/connected/`,
`docs/connected/`). Tracked modifications: `ui/owner_console.py`,
`locales/en.json`, `locales/nl.json` (plus pre-existing WIP).

## 20. WIP preservation

Confirmed: `experiments/quickdraw-prototype` modifications are
pre-existing and untouched; no files deleted; no unrelated changes made.

## 21. Git operations

**None.** No commit, push, pull, merge, rebase, reset, clean, stash,
branch or tag operations were performed.

## 22. Deployment

**None.** No backend deployment, Docker image, infrastructure, paid
service, real email, or credential publication occurred.

## 23. Phase D

**NOT started.** No Phase D features implemented.
