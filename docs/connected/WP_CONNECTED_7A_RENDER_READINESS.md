# WP-Connected-7A — Render Production Deployment Readiness

**Preparation only — nothing was deployed, no remote DB touched, no
credentials requested or stored.** All WIP preserved.

## Verdict: **READY FOR OWNER DEPLOYMENT** (with the manual steps below)

## 1. What was inspected & changed

| File | Change |
|---|---|
| `backend/Dockerfile.render` | **NEW** — production image (see §2) |
| `backend/app/db.py` | Postgres `connect_args={"prepare_threshold": None}` — disables psycopg3 server-side prepared statements for transaction-mode poolers (Supabase Shared Pooler / pgbouncer). SQLite path untouched. |
| `test/test_hosting_prep.py` | +4 Render-readiness tests (Dockerfile safety, engine args both dialects) |

Dev `backend/Dockerfile` and `docker-compose.yml` **unchanged** —
local dev workflow preserved exactly.

## 2. `Dockerfile.render` vs dev `Dockerfile`

| Aspect | Dev `Dockerfile` | `Dockerfile.render` |
|---|---|---|
| `MARWANA_DATABASE_URL` | defaults SQLite `/data/...` | **no default** — must come from env |
| `MARWANA_DEV_MODE` | `true` baked | `false` |
| `MARWANA_REGISTRATION_ENABLED` | `true` baked | `false` |
| Secrets | none baked | none baked |
| Migrations | `alembic upgrade head &&` on every boot | **not run** — manual step |
| Port | hardcoded 8000 | `${PORT:-8000}` (Render injects `PORT`) |
| User | root | `marwana` (uid 10001) |

`registration_enabled` already defaults `False` in `config.py`;
`is_production_like` + `production_warnings()` (WP-6) log `CONFIG:`
errors at startup if prod-like config is missing — never silently
falls back.

## 3. Render settings (exact)

- **Service:** New → Web Service → repo `marwana201/MarwanaOS`.
- **Root Directory:** `backend/`
- **Runtime:** Docker
- **Dockerfile Path:** `Dockerfile.render`  *(Render setting — the
  file lives at `backend/Dockerfile.render`, i.e. service-root
  relative)*
- **Region:** Frankfurt (EU Central)
- **Plan:** Free
- **Health Check Path:** `/api/v1/health`
- **Start command:** none needed — image `CMD` already runs
  `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.

## 4. Environment variables for Render (names verified in code)

Secrets — enter **only** in Render dashboard, never in git/client:

| Var | Secret? | Example (non-secret shape) |
|---|---|---|
| `MARWANA_DATABASE_URL` | **YES** (contains password) | `postgresql+psycopg://postgres.<ref>:<pwd>@aws-0-eu-west-1.pooler.supabase.com:6543/postgres` |
| `MARWANA_JWT_SECRET` | **YES** | 64+ random chars |
| `MARWANA_SUPABASE_SERVICE_KEY` | **YES** — the `sb_secret_…` key | `sb_secret_…` (value stays in Render only) |

Non-secret config:

| Var | Example |
|---|---|
| `MARWANA_SUPABASE_URL` | `https://<ref>.supabase.co` |
| `MARWANA_SHARE_STORAGE_BACKEND` | `supabase` |
| `MARWANA_SHARE_STORAGE_BUCKET` | `share-documents` |
| `MARWANA_SHARE_PUBLIC_BASE_URL` | `https://<service>.onrender.com` |
| `MARWANA_INVITATION_PUBLIC_BASE_URL` | `https://<service>.onrender.com` |
| `MARWANA_DEV_MODE` | `false` (image default; optional to set) |
| `MARWANA_REGISTRATION_ENABLED` | `false` (or `true` if owner wants open signup — decision) |
| `MARWANA_CORS_ORIGINS` | optional — desktop client uses httpx, not browser CORS |

## 5. Verified compatibility points

- **Supabase Shared Transaction Pooler (6543):** psycopg3 prepared
  statements are now disabled via `prepare_threshold=None`; pool is
  bounded (5+10) with `pool_pre_ping` + `pool_recycle=300` — correct
  for pgbouncer transaction mode. Session-mode pooler (5432) also
  works; transaction mode recommended for serverless.
- **`sb_secret_` key:** `SupabaseShareStorage` sends `apikey` +
  `Authorization: Bearer` headers — the exact auth scheme Supabase's
  modern secret keys require for the Storage REST API. No code change
  needed; key value never touched by agent.
- **Private bucket `share-documents`:** adapter uses server-side
  service auth only; no public URLs generated; `share_max_bytes`
  25 MiB/doc is the only size constraint (Render request body limit
  is fine at this size; Supabase Storage free allows it).
- **Migrations:** `backend/migrations/versions/` has 0001–0007;
  Alembic is explicit — owner runs `alembic upgrade head` once against
  the pooler URI from a machine with the repo + venv. Not auto-run on
  boot (avoids migration races on restart/autoscale).
- **CORS:** irrelevant for the desktop client (Python httpx); leave
  unset unless a browser client appears.
- **Health:** `/api/v1/health` + `/api/v1/ready` (DB check) exist.

## 6. Safe migration procedure (owner, one-time)

```bash
cd backend
MARWANA_DATABASE_URL="postgresql+psycopg://postgres.<ref>:<pwd>@aws-0-eu-west-1.pooler.supabase.com:6543/postgres" \
  ../.venv/Scripts/python -m alembic upgrade head
```
Verify with `alembic current` → `0007_chat (head)`.

## 7. Deployment verification checklist

1. Render deploys green; logs show no `CONFIG:` errors.
2. `GET https://<service>.onrender.com/api/v1/health` → ok.
3. `/api/v1/ready` → ready (DB reachable through pooler).
4. Register/login roundtrip; chat send; SSE `/chat/events` connects.
5. Share: upload doc → bytes land in private bucket (Supabase
   dashboard); download + permission-denied cases.
6. Cold-start: first request after idle takes ~1 min (Free tier).

## 8. Known Free-tier limitations

- Render Free: 15-min inactivity sleep → ~1 min cold start; 512 MB
  RAM; no always-on guarantee; ephemeral disk (share docs are safe —
  they live in Supabase Storage, not the container).
- Supabase Free: 500 MB DB, 1 GB storage, 5 GB egress, pauses after
  1 week *total* inactivity (daily use prevents).
- SQLite fallback exists only to surface `CONFIG:` warnings — never
  use it as the prod DB.

## 9. Tests

`test_hosting_prep` **13/13 OK** (incl. 4 new Render tests);
combined focused suite **31/31**; `backend/tests/test_share.py`
**26/26**. No assertions weakened.

## 10. Next step

Owner deploys per §3–§7 → **WP-Connected-7B**: live pilot
verification on the physical test laptop (HTTPS session restore,
share roundtrip, SSE across sleep, cold-start UX).
