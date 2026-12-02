# Phase B.2 — PostgreSQL 16 Compatibility & Integration Report

Date: 2026-11-28 · Interpreter: `.venv/Scripts/python.exe` (Python 3.13.14)
Closes the single outstanding limitation from `PHASE_B1_AUDIT_REPORT.md`.

---

## 1. Test environment

| Item | Value |
|------|-------|
| PostgreSQL | **16.4** (EnterpriseDB Windows x64 binaries, `postgresql-16.4-1-windows-x64-binaries.zip`) |
| Install method | **Portable/extracted to `%TEMP%\pg16test`** — no system install, no service, no admin rights, fully disposable |
| Auth | `trust` on localhost only (disposable test cluster) |
| Port | `55432` (non-standard, localhost only — nothing published) |
| Databases | `marwanaos_test` (pytest suite), `marwanaos_mig` (Alembic) |
| Driver | `psycopg` 3.3.9 (`psycopg[binary]`, declared in `backend/requirements.txt`; installed into `.venv` — it was declared but missing) |
| URL form | `postgresql+psycopg://postgres@localhost:55432/<db>` |

Docker remained unavailable (`docker: command not found`), so the
compose file itself was not exercised — the same `MARWANA_DATABASE_URL`
mechanism compose uses was verified directly.

## 2. Connection & configuration verification

- `app/db.py`: `create_engine(url, pool_pre_ping=True)`; SQLite-only
  pragmas (`foreign_keys`, `WAL`, busy `timeout=30`) correctly gated on
  `sqlite` backend — **not** applied to PG.
- `get_db()` yields a scoped `Session`, always closed; rollback on
  exception is implicit via `close()`.
- URL parsing via SQLAlchemy `postgresql+psycopg://` — verified live.
- SQLite and PG configs coexist: `MARWANA_DATABASE_URL` selects the
  backend; no code path assumes one dialect.
- **No credentials in logs/API**: `/ready` returns only
  `{"status":"ready"|"not_ready"}`; a dead-DB login returns plain
  `500 Internal Server Error` (verified with an unreachable port —
  no DSN, password, or traceback in the response body).

## 3. Alembic migrations on PostgreSQL 16.4 — PASSED

`alembic upgrade head → downgrade base → upgrade head` on `marwanaos_mig`:
all steps succeeded (`PostgresqlImpl`, transactional DDL).

Schema inspection (`psql \d`) confirmed:

- Tables: `users`, `sessions`, `auth_events`, `email_tokens`,
  `alembic_version`.
- `users`: PK `id`, UNIQUE `ix_users_email`, `ix_users_status`,
  `status` default `'pending_verification'`, `email_verified` default
  `false`, `metadata` → `json`, timestamps → `timestamp with time zone`.
- `sessions`: PK, UNIQUE `ix_sessions_refresh_hash`, `ix_sessions_user_id`,
  FK `user_id → users.id ON DELETE CASCADE`, all `timestamptz`.
- `auth_events`: PK, indexes on `user_id`/`event_type`/`created_at`,
  FK `ON DELETE SET NULL`, `detail` → `json`.
- `email_tokens`: PK, UNIQUE `ix_email_tokens_token_hash`,
  `ix_email_tokens_user_id`, FK `ON DELETE CASCADE`.
- UUIDs are stored as `varchar(36)` strings (by design — documented
  deviation from proposal UUIDv7); no PG-native uuid type needed.

**No migration defects found; no migration changes made.**

## 4. Authentication integration on PostgreSQL — PASSED

The **entire backend pytest suite ran against live PG**:

```
MARWANA_DATABASE_URL="postgresql+psycopg://postgres@localhost:55432/marwanaos_test" \
  .venv/Scripts/python.exe -m pytest backend/tests -q
→ 60 passed, 1 warning in 9.85s
```

This covers register/login/me/refresh-rotate/reuse→family-revoke/
logout/logout-all/sessions/revoke/password-change/suspended/expired —
all against real PostgreSQL, including `test_database.py` transaction
and constraint tests.

To enable this, `backend/tests/conftest.py` now uses
`os.environ.setdefault` instead of unconditional assignment — an
explicit `MARWANA_DATABASE_URL` overrides the SQLite default; all other
test settings still default correctly. **This is the only source change
in B.2.**

## 5. PostgreSQL concurrency verification — PASSED

`backend/tests/test_concurrency.py` executed against live PG, **3
consecutive runs, all green**:

- `test_concurrent_refresh_single_winner` — two threads, same refresh
  token: exactly one `ok`, one `token_reuse`/`invalid_grant`; on reuse
  the whole family is revoked (zero active sessions asserted).
- `test_refresh_reuse_still_revokes_family_sequentially` — baseline.
- `test_concurrent_email_token_single_use` — two threads redeeming one
  reset token: exactly `[False, True]`.

The B.1 atomic claim (`UPDATE ... WHERE revoked_at IS NULL`) behaves
correctly under PG read-committed isolation: the loser's UPDATE blocks
on the row lock until the winner commits, then sees `revoked_at` set →
`rowcount 0` → re-read → `rotated` → reuse path. No `OperationalError`
path was needed on PG (that branch exists for SQLite WAL snapshot
conflicts); behavior is consistent across both dialects.

## 6. PostgreSQL-specific findings

- `sa.JSON()` → `json` (not `jsonb`) — works; `jsonb` is a future
  optimization, not a defect.
- `DateTime(timezone=True)` → `timestamptz` — timezone-aware round-trips
  verified through the full auth suite.
- String-based UUIDs (`varchar(36)`) — portable, indexed, no issues.
- Unique constraints enforced at DB level (duplicate-email 409 test
  passed on PG).
- FK `ON DELETE` actions verified in `\d` output.
- `pool_pre_ping` works with psycopg3.

## 7. Regression results

| Suite | Result |
|-------|--------|
| `pytest backend/tests` (SQLite default) | **60 passed** — SQLite intact |
| `pytest backend/tests` (PG 16.4) | **60 passed** |
| `pytest backend/tests/test_concurrency.py` ×3 on PG | **3/3 each run** |
| `tools/test_connected.py` | **34/34 OK** |
| `tools/run_tests.py` | **All 38 scripts passed** (see final run below) |
| Dead-DB behavior (PG driver) | `/ready`→`not_ready` no leak; login→500 plain |

## 8. Files changed in B.2

- `backend/tests/conftest.py` — `setdefault` env overrides (test infra only)
- `docs/connected/PHASE_B2_POSTGRESQL_REPORT.md` — this report
- `docs/connected/PHASE_B1_AUDIT_REPORT.md` — addendum pointer (below)
- `.venv` gained `psycopg 3.3.9` + `psycopg-binary` + `tzdata`
  (declared dependency, previously missing — environment change, not
  a repo file change)

**No application code was changed** — zero PG compatibility defects
were found.

## 9. Environment cleanup

The disposable cluster was stopped (`pg_ctl stop`) and `%TEMP%\pg16test`
removed after verification. No databases, volumes, or services persist.

## 10. Remaining limitations

- `docker-compose.yml` itself not executed (no Docker) — but it only
  wraps the same `MARWANA_DATABASE_URL` + uvicorn path now verified.
- PG tested on Windows localhost; Linux/container networking untested
  (compose targets that later).
- `trust` auth used for the disposable cluster — production auth is a
  deployment concern, out of scope.

## 11. Git / WIP status

Baseline 95 porcelain entries → final status recorded at end of run.
Only intended additions: the two docs + conftest edit. All WIP preserved;
`experiments/quickdraw-prototype` untouched. **No Git operations, no
deployment, no paid services, Phase C not started.**
