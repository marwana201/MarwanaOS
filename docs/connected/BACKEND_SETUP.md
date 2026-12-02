# Backend Setup — MarwanaOS Connected (Windows dev)

Local development only. No production deployment, no external hosting,
no paid services.

## Prerequisites

- Python 3.13 (project `.venv`)
- Docker Desktop **optional** — only needed for the PostgreSQL stack.
  The backend also runs on SQLite with zero extra services.

## Install

```powershell
cd "C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS"
.venv\Scripts\python -m pip install -r backend\requirements.txt
```

## Configuration

```powershell
copy backend\.env.example backend\.env
```

Key variables (all `MARWANA_`-prefixed; see `.env.example` for the full
list — never commit real secrets):

| Variable | Default | Purpose |
|----------|---------|---------|
| `MARWANA_DATABASE_URL` | `sqlite:///./marwanaos_dev.db` | DB. Use `postgresql+psycopg://marwana:marwana@localhost:5432/marwanaos` for compose PG. |
| `MARWANA_JWT_SECRET` | insecure dev value | **Change** for anything beyond local dev. |
| `MARWANA_REGISTRATION_ENABLED` | `false` | Open registration — off by default. |
| `MARWANA_DEV_MODE` | `false` | Enables `/api/v1/dev/outbox`. Dev only. |
| `MARWANA_DEV_OUTBOX_PATH` | empty | Optional JSONL file for the dev email outbox. |
| `MARWANA_CORS_ORIGINS` | empty | Comma-separated browser origins; desktop needs none. |
| `MARWANA_ACCESS_TOKEN_TTL_SECONDS` | `900` | Access JWT lifetime. |
| `MARWANA_REFRESH_TOKEN_TTL_SECONDS` | `2592000` | Refresh token lifetime (30 d). |
| `MARWANA_ARGON2_*` | OWASP baseline | Argon2id cost parameters. |
| `MARWANA_RATE_LIMIT_*` | see config.py | Per-IP rate limits. |

Generate a real JWT secret:

```powershell
.venv\Scripts\python -c "import secrets;print(secrets.token_hex(32))"
```

## Run — SQLite (simplest)

```powershell
cd backend
..\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

API: `http://localhost:8000/api/v1` · Docs: `http://localhost:8000/api/docs`

## Run — PostgreSQL via Docker Compose

```powershell
cd backend
docker compose up --build
```

This starts `db` (postgres:16) and `api` (built from `backend/Dockerfile`).
Compose sets `MARWANA_REGISTRATION_ENABLED=true` and `MARWANA_DEV_MODE=true`
for local convenience — override in `backend/.env` if needed.

Stop: `Ctrl+C` or `docker compose down` (add `-v` to also drop the PG volume).

## Migrations

```powershell
cd backend
..\.venv\Scripts\python -m alembic upgrade head      # apply
..\.venv\Scripts\python -m alembic downgrade -1      # rollback one
..\.venv\Scripts\python -m alembic current           # show revision
..\.venv\Scripts\python -m alembic history
```

`alembic.ini` + `migrations/env.py` read `MARWANA_DATABASE_URL` from the
environment / `.env`. See `DATABASE_MIGRATIONS.md`.

## Tests

```powershell
cd backend
..\.venv\Scripts\python -m pytest tests -q
```

53 tests: auth API, security controls, email flows, database, migrations.
The suite uses SQLite in-memory and never touches the dev database.

## Desktop client configuration

The desktop reads `MARWANA_CONNECTED_BASE_URL` (default
`http://localhost:8000/api/v1`). With the backend down, the app keeps
working — see `DESKTOP_INTEGRATION.md`.

## Registration policy

Registration is **disabled by default** (`MARWANA_REGISTRATION_ENABLED=false`).
To enable for local development set it to `true` in `backend/.env` and
restart. The endpoint is still rate-limited and uses uniform errors.

## Administrator provisioning (Phase C)

Online administrators are created **only** via the local CLI — there is
no registration endpoint:

```powershell
cd backend
..\.venv\Scripts\python scripts\provision_admin.py --email owner@example.com
# prompts for the password; add --add for additional admins
```

Run `alembic upgrade head` first. The first provisioning creates the
owner administrator; subsequent runs are refused unless `--add` is given.
Admins sign in through the Owner Console **Accounts** tab or
`POST /api/v1/admin/auth/login`.
