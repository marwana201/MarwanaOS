# Phase B Test Report

All commands run with `.venv\Scripts\python.exe` (Python 3.13.14)
from the repo root unless noted.

## Backend — pytest (`backend/tests/`)

```
.venv\Scripts\python -m pytest backend/tests -q
→ 53 passed, 1 warning in ~18s
```

| Module | Covers |
|--------|--------|
| `test_auth_api.py` | register (disabled/enabled, duplicate email), login ok/fail/suspended, /me, sessions list, refresh rotation, reuse → `token_reuse` + family revocation, logout, logout-all, password change + session revocation, input validation, error envelope |
| `test_security.py` | enumeration resistance (uniform errors), rate limiting (429 + Retry-After), unauthorized access, user-id manipulation, no plaintext password/token storage, sensitive data absent from auth events |
| `test_email_flows.py` | verify-email request/confirm, password-reset request/confirm, token single-use/expiry, uniform responses, dev outbox contents |
| `test_database.py` | constraints, unique email, invalid data, transaction rollback |
| `test_migrations.py` | Alembic upgrade → downgrade → re-upgrade on fresh SQLite; all 4 tables present |

Warning (non-fatal): Starlette deprecation about `httpx` vs `httpx2`
for TestClient — upstream notice, tests unaffected.

## Desktop — `tools/test_connected.py`

```
.venv\Scripts\python tools\test_connected.py
→ Ran 28 tests — OK
```

Covers: config/env override, HttpClient URL/header/error mapping
(incl. 429 Retry-After), credential stores (memory roundtrip, DPAPI
roundtrip on Windows asserting ciphertext on disk, safe fallback),
SessionManager persistence/corrupt-blob recovery/expiry, AccountClient
wrappers, AccountAuthService login/restore/refresh/logout incl.
offline-preserves-session, ConnectionStatus online/offline/never-raises.

## Full regression — `tools/run_tests.py`

```
.venv\Scripts\python tools\run_tests.py
→ All 38 test scripts passed
```

Includes all pre-existing suites (owner auth, owner recovery, audit
chain, broadcast service/drafts/sync, update engine, release signing,
whiteboard, window manager, boot smoke, etc.) plus the new
`test_connected.py`. **Zero failures, zero skips.**

## Manual smoke (backend)

TestClient end-to-end verified: register 201 → login 200 → /me 200 →
sessions 2 → refresh 200 → reuse → 401 `token_reuse` → /me 401.
Alembic upgrade/downgrade/re-upgrade verified on SQLite (4 tables).

## Skipped / known gaps

- No GUI interaction test for a future sign-in UI (none exists yet).
- DPAPI test is Windows-only (`skipUnless sys.platform == "win32"`) —
  it ran and passed on this machine.
- PostgreSQL path verified via migration SQL compatibility; live
  docker-compose run not exercised in this session (Docker optional).
