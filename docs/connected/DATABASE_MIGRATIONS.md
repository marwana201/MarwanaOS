# Database Migrations — MarwanaOS Connected

Alembic manages the backend schema. Engine: SQLAlchemy 2. Works on both
SQLite (dev default) and PostgreSQL 16 (compose).

## Layout

```
backend/
  alembic.ini                  # script_location = migrations
  migrations/
    env.py                     # reads MARWANA_DATABASE_URL via app.config
    script.py.mako
    versions/
      0001_initial.py          # users, sessions, auth_events, email_tokens
```

## Commands (run from `backend/`)

```powershell
..\.venv\Scripts\python -m alembic upgrade head
..\.venv\Scripts\python -m alembic downgrade base
..\.venv\Scripts\python -m alembic current
..\.venv\Scripts\python -m alembic history --verbose
..\.venv\Scripts\python -m alembic revision --autogenerate -m "describe change"
```

`env.py` builds the URL from `get_settings().database_url`, so the same
commands work against SQLite or Postgres depending on `MARWANA_DATABASE_URL`.

## Schema overview (revision 0001)

| Table | Purpose | Key constraints |
|-------|---------|-----------------|
| `users` | account identity | `email` UNIQUE; `status` active/suspended |
| `sessions` | refresh-token sessions | `refresh_hash` UNIQUE; `user_id` FK → users |
| `auth_events` | security audit log | append-only; indexes on user_id, created_at |
| `email_tokens` | verify/reset tokens | `token_hash` UNIQUE; `user_id` FK; `used_at` |

No plaintext passwords or tokens anywhere — only Argon2id password
hashes and SHA-256 token hashes.

## Recovery procedures

- **Bad migration:** `alembic downgrade -1` then fix and re-upgrade.
  Always test upgrade+downgrade on a scratch DB first.
- **Corrupt dev DB:** delete `backend/marwanaos_dev.db` (or the compose
  volume `docker compose down -v`) and `alembic upgrade head` again.
  Dev data is disposable; there is no production data.
- **Schema drift:** models are the source of truth; regenerate with
  `--autogenerate` and review the diff before committing.

## Verified

`tools`-level checks in `backend/tests/test_migrations.py` exercise
upgrade → downgrade → re-upgrade on a fresh SQLite file and assert all
four tables exist with expected constraints.
