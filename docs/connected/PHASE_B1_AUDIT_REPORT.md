# Phase B.1 — Security, Integration & Reliability Audit Report

Date: 2026-11-28 · Interpreter: `.venv/Scripts/python.exe` (Python 3.13.14, verified)
Scope: the complete Phase B implementation (`backend/`, `core/connected/`,
`docs/connected/`). Read-only audit + confirmed-defect fixes + regression
tests. No Git operations, no deployment, Phase C not started.

---

## 1. Audit scope & method

Every Phase B source file was read in full: `backend/app/{config,db,main}.py`,
`backend/api/{deps.py,v1/*}`, `backend/models/*`, `backend/schemas/*`,
`backend/services/*`, `backend/security/*`, `backend/migrations/*`,
`backend/tests/*`, `backend/{Dockerfile,docker-compose.yml,alembic.ini,
requirements.txt,.env.example}`, `core/connected/*`, root `.gitignore`,
and all Phase B docs. Existing proposal docs (`ACCOUNT_SYSTEM.md`,
`API_CONTRACTS.md`, etc.) were compared against the implementation.

## 2. Environment results

| Check | Result |
|-------|--------|
| Python version | **Verified** 3.13.14 |
| Git status baseline | 94 porcelain entries (pre-existing WIP + Phase B files) |
| Docker / PostgreSQL | **NOT AVAILABLE** — `docker` not on PATH, no Docker Desktop found. PostgreSQL 16 could not be exercised; see §3 |
| Windows DPAPI | **Available & verified** (see §9) |

## 3. PostgreSQL verification — NOT TESTED (environment)

Docker is not installed on this machine, so `docker-compose.yml` and the
PostgreSQL code path **could not be run**. What was verified statically:

- `psycopg[binary]` is in `requirements.txt`; `MARWANA_DATABASE_URL`
  accepts `postgresql+psycopg://...`.
- Migration `0001_initial` uses generic SQLAlchemy types
  (`String`, `DateTime(timezone=True)`, `JSON`, `Boolean`) — no
  SQLite-only constructs; `JSON` maps to `JSONB`-compatible `JSON` on PG.
- The new atomic `UPDATE ... WHERE revoked_at IS NULL` claim and the
  email-token claim are standard SQL — portable to PostgreSQL.
- `pool_pre_ping=True` is set for all engines.

**Not verified:** live PG connection, PG-specific type behavior, PG
concurrency semantics under the new claim logic (the claim pattern is
actually *stronger* on PG due to row locking). This remains an explicit
limitation, not a pass.

## 4. SQLite verification — PASSED

- Alembic `upgrade head → downgrade base → upgrade head` re-verified on a
  fresh file: all 5 tables (`users, sessions, auth_events, email_tokens,
  alembic_version`) created/dropped correctly.
- `pytest backend/tests`: **60 passed** (was 53; +7 new B.1 tests).
- `tools/test_connected.py`: **34 passed** (was 28; +6 new B.1 tests).
- `tools/run_tests.py`: **All 38 test scripts passed** — zero regressions
  in Owner auth, Owner recovery, audit chain, broadcast, update engine,
  release signing, whiteboard, window manager.

## 5. Authentication & session findings

Reviewed: Argon2id hashing (OWASP params, configurable), dummy-hash
timing equalization, JWT gen/validation (HS256, `sub`/`sid`/`type`/`jti`),
refresh rotation, reuse detection, logout/logout-all, password change
(all sessions revoked), suspension, expiry, revocation.

### Defects found & fixed

| # | Severity | Defect | Fix |
|---|----------|--------|-----|
| D1 | **High** | **Refresh race**: `refresh()` did SELECT-then-write. Two concurrent refreshes with the same token could both pass the checks and each create a new session → two valid branches, silently defeating rotation/reuse detection. | Rotation now claims the session via atomic `UPDATE ... WHERE id=? AND revoked_at IS NULL`; `rowcount != 1` or `OperationalError` (SQLite WAL snapshot conflict) → re-read and classify: `rotated` ⇒ `token_reuse` + family revocation, else `invalid_grant`. Exactly one branch can win. |
| D2 | Medium | `get_current_auth` checked `revoked_at` but **not `expires_at`** — an access JWT remained valid against an expired session until JWT expiry. | Session expiry now enforced server-side (401 `Session expired.`). |
| D3 | Medium | `GET /ready` returned `detail: str(exc)[:200]` — driver errors can embed the DB URL **with password** or filesystem paths → information leakage. | Returns only `{"status":"not_ready"}`; no exception text. |
| D4 | Low | `SessionInfo` schema lacked the `active` flag the service computed — clients couldn't distinguish live vs dead sessions. | Added `active: bool` (additive, backward compatible). |
| D5 | Low | Email-token redemption (`confirm_email_verification`, `reset_password`) had the same check-then-set race — two concurrent redeems could both succeed. | `_claim()` atomic `UPDATE ... WHERE used_at IS NULL`; loser gets `False`. |
| D6 | Low | `RateLimiter` kept a deque per key forever — unbounded memory growth under many unique IPs. | Purges fully-expired keys when the map exceeds 10 000 entries. |
| D7 | Low | SQLite engines had no busy timeout — concurrent writers could fail instantly with `database is locked`. | `timeout=30` connect arg (waits up to 30 s). |
| D8 | Low | `.gitignore` did not cover `backend/.env`, `*.db`, `backend/data/` — dev DB/secrets were committable. | Added ignore rules; verified via `git check-ignore`. |
| D9 | Low | `HttpClient` accepted any JSON type; scalar/null payloads would crash callers with `AttributeError` instead of `ConnectedError`. | Payload must be `dict` or `list`; `TokenPair.from_dict`, `me`, `health`, `ready`, `list_sessions` enforce expected shapes → `bad_response`. |

### Verified clean (no defect)

- Uniform `invalid_credentials` for unknown email / wrong password;
  suspended accounts get a distinct `account_suspended` (deliberate —
  documented decision, not changed).
- `register` duplicate-email returns 409 `email_taken` — reveals
  existence, but unavoidable for UX; rate-limited; documented.
- Password change requires current password; revokes all sessions.
- `revoke_session` returns identical `not_found` for missing vs foreign
  sessions (no enumeration).
- Refresh of a `logout`/`logout_all`/`password_*`-revoked session →
  `invalid_grant`, not `token_reuse` — correct classification.
- **Unverified accounts CAN log in** — intentional Phase B decision
  (verification flow exists; enforcement deferred). Documented, not changed.

## 6. Concurrency findings — PASSED after fix

- New `backend/tests/test_concurrency.py`:
  - `test_concurrent_refresh_single_winner` — two threads, same refresh
    token: exactly one `ok`, one `token_reuse`/`invalid_grant`; on reuse
    the whole family is revoked (asserted: zero active sessions).
  - `test_refresh_reuse_still_revokes_family_sequentially` — baseline.
  - `test_concurrent_email_token_single_use` — two threads redeeming one
    reset token: exactly `[False, True]`.
- All pass deterministically on SQLite (WAL + busy timeout + atomic claim).

## 7. Registration & email findings — PASSED

- Registration disabled by default (`MARWANA_REGISTRATION_ENABLED=false`);
  403 `registration_disabled` otherwise. Enabled only via explicit config.
- Emails normalized (trim+lowercase); `EmailStr` validation; duplicate
  check case-insensitive (tested).
- Passwords Argon2id-only; never plaintext anywhere.
- Verify/reset tokens: opaque, SHA-256 at rest, single-use (now atomic),
  purpose-scoped (verify ≠ reset), TTL 24 h / 1 h, expired/reused
  rejected.
- Public responses uniform on request endpoints (no enumeration).
- Dev outbox only reachable when `MARWANA_DEV_MODE=true`; contains live
  tokens by design — dev-only, documented.
- **Decision documented:** unverified accounts can log in (Phase B
  policy; enforcement is a product decision for a later phase).

## 8. Rate limiting — PASSED with documented limits

- Login 5/min, register 10/h, refresh 30/min per IP → 429 +
  `Retry-After` (verified in tests).
- Thread-safe (lock-guarded deque), sliding window, consistent for
  invalid requests (limit checked before credential verification).
- `client_ip` uses the direct peer only — does **not** trust
  `X-Forwarded-For` (correct for dev; must be revisited behind a proxy).
- **Limitation (documented, unchanged):** in-memory, per-process —
  resets on restart, no cross-worker coordination. Redis is the noted
  upgrade path; not introduced per scope.

## 9. Desktop integration & DPAPI — PASSED

- `core/connected/` is Tkinter-free; all calls synchronous → callers
  must use worker threads (documented); nothing blocks the GUI.
- Offline: every path degrades to `OfflineError`/`AuthOutcome(offline)`;
  persisted sessions survive outages; no retry loops.
- Malformed responses now rejected as `bad_response` (D9) — scalar,
  null, wrong-shape payloads covered by 6 new tests.
- Corrupt session blob → clean session (tested); corrupt DPAPI file →
  `load()=None` (verified live, see below).
- **DPAPI practical verification (Windows, this machine):** save→load
  roundtrip, ciphertext-on-disk assertion (no plaintext), corrupt-file
  → None, missing-file → None, idempotent clear, re-save after clear —
  **all passed**. `CryptProtectData`/`CryptUnprotectData` per-user scope;
  atomic write via tmp+`os.replace`.
- `MemoryCredentialStore` is memory-only and never presented as
  encrypted persistence (docs state this).
- No unrelated desktop app gained network dependencies — only
  `core/connected/` imports urllib for this purpose.

## 10. API consistency & info leakage — PASSED after fix

- Uniform `{"error":{"code","message","details"}}` envelope; correct
  status mapping; Pydantic 422 → `validation_error`.
- No SQL, stack traces, filesystem paths, password hashes or token
  values in responses (tested: `test_no_secrets_in_application_logs`,
  error-envelope tests).
- `/ready` leak fixed (D3).
- Dev outbox endpoint mounted **only** when `MARWANA_DEV_MODE=true` —
  cannot appear in production config unless explicitly enabled (and
  `is_production_like` warns on insecure defaults).
- OpenAPI generated at `/api/docs` + `/api/openapi.json`.

## 11. Configuration & production safety — PASSED after fix

- `pydantic-settings` env-driven config; insecure JWT default flagged by
  `is_production_like`; registration/dev-mode default off.
- `.env.example` documents every variable, no real secrets.
- **Fixed:** `.gitignore` now covers `.env`, `*.db`, `*.sqlite*`,
  `backend/data/`, `backend/outbox*.jsonl` (D8). No secrets or DB files
  were ever tracked.
- Dockerfile/compose are dev-only; compose credentials are the
  documented throwaway `marwana/marwana` pair.

## 12. Tests executed — exact results

| Suite | Command | Result |
|-------|---------|--------|
| Backend | `pytest backend/tests -q` | **60 passed**, 1 upstream warning |
| Desktop | `tools/test_connected.py` | **34/34 OK** |
| Regression | `tools/run_tests.py` | **All 38 scripts passed** |
| Migrations | alembic upgrade/downgrade/re-upgrade (SQLite) | PASS, 5 tables |
| DPAPI edge cases | live script (7 scenarios) | ALL OK |
| py_compile | all changed modules | OK |
| PostgreSQL | — | **NOT TESTED — Docker unavailable** |

New regression tests: `backend/tests/test_concurrency.py` (3),
+4 in `test_security.py`, +6 in `tools/test_connected.py`.

## 13. Files changed in B.1

- `backend/services/auth_service.py` — atomic refresh claim (D1)
- `backend/services/email_tokens.py` — atomic token claim (D5)
- `backend/api/deps.py` — session expiry enforcement (D2)
- `backend/api/v1/health.py` — `/ready` leak fix (D3)
- `backend/schemas/auth.py` — `SessionInfo.active` (D4)
- `backend/security/rate_limit.py` — key purge (D6)
- `backend/app/db.py` — SQLite busy timeout (D7)
- `core/connected/http.py`, `core/connected/client.py` — payload guards (D9)
- `.gitignore` — backend dev artifacts (D8)
- `backend/tests/test_concurrency.py` — new
- `backend/tests/test_security.py`, `tools/test_connected.py` — extended
- `docs/connected/{PHASE_B_IMPLEMENTATION,DESKTOP_INTEGRATION}.md` — updated

## 14. Remaining limitations & risks

- **PostgreSQL unverified** (no Docker) — highest residual risk; the
  new claim SQL is standard and *more* robust on PG, but unproven here.
- In-memory rate limiter (documented).
- HTTP localhost only — no TLS (documented).
- HS256 symmetric JWT (documented upgrade path).
- IPs stored unhashed in sessions/auth_events (dev-acceptable).
- Unverified-email login allowed (intentional, documented).
- `is_production_like` warns but does not refuse to boot (deliberate).
- Starlette `httpx`→`httpx2` deprecation warning (upstream, cosmetic).

## 15. Git / WIP preservation

- Baseline: 94 porcelain entries → final: **95** (sole delta: ` M .gitignore`).
- All Phase B files and pre-existing WIP preserved; `experiments/quickdraw-prototype`
  untouched; no tracked file reverted.
- **No Git operations performed** (no commit/push/pull/merge/rebase/tag/
  reset/clean/stash/checkout). No deployment, no paid services, no external
  email. **Phase C not started.**

## 16. Verdict

**PASSED WITH LIMITATIONS** — all in-scope defects fixed and regression-
tested; SQLite auth/session/concurrency fully verified; DPAPI practically
verified. The single limitation is environmental: PostgreSQL 16 could not
be exercised because Docker is unavailable on this machine. That path is
statically reviewed and uses portable SQL, but remains formally untested.

> **Update (Phase B.2):** the PostgreSQL limitation is now **closed** —
> verified against a real PostgreSQL 16.4 instance (portable binaries,
> localhost:55432). All 60 backend tests pass on PG, migrations verified,
> concurrent refresh/email-token tests pass repeatedly. See
> `PHASE_B2_POSTGRESQL_REPORT.md`.
