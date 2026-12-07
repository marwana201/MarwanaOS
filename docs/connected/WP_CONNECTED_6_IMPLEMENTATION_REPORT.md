# WP-Connected-6 — Render + Supabase Preparation: Implementation Report

Local preparation only — **no external accounts, credentials, deploys,
or remote DB connections were made or requested.** All WIP preserved.

## 1. Changes made

### `backend/app/config.py`
- New settings (all `MARWANA_` env-prefixed, safe defaults):
  - `share_storage_backend` = `"local"` | `"supabase"`
  - `supabase_url`, `supabase_service_key`, `share_storage_bucket`
    (`"share-documents"`)
  - `database_pool_size` = 5, `database_max_overflow` = 10
- `supabase_configured()` helper.
- `production_warnings()` — actionable list when running
  production-like: SQLite dev DB still set, supabase backend without
  creds, non-HTTPS public base URL.

### `backend/services/share_storage.py`
- **`SupabaseShareStorage`** — implements the existing `ShareStorage`
  protocol (`put/get/exists/delete`) over the Supabase Storage REST
  API using `httpx` (already a dependency). Service-role key sent only
  in server-side `apikey`/`Authorization` headers — never to clients.
  Reuses `validate_key()` (no path traversal); private bucket assumed;
  permission enforcement stays in the Share service layer, unchanged.
- `get_storage()` selects backend via `share_storage_backend`;
  `LocalShareStorage` fully preserved as default.
- Missing config → `StorageError` with an actionable message at
  construction, not a silent fallback.

### `backend/app/db.py`
- Postgres URLs get bounded pool (`pool_size`/`max_overflow`/
  `pool_recycle=300`) + existing `pool_pre_ping`; SQLite path and
  pragmas untouched.

### `backend/app/main.py`
- Startup logs every `production_warnings()` entry as `CONFIG:`
  errors — visible in Render logs, never crashes dev startup.

## 2. Environment variables (placeholders only — owner fills)

```env
MARWANA_DATABASE_URL=postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
MARWANA_JWT_SECRET=<64+ random chars>
MARWANA_SHARE_STORAGE_BACKEND=supabase
MARWANA_SUPABASE_URL=https://<ref>.supabase.co
MARWANA_SUPABASE_SERVICE_KEY=<service-role-key — SERVER ONLY>
MARWANA_SHARE_STORAGE_BUCKET=share-documents
MARWANA_SHARE_PUBLIC_BASE_URL=https://<service>.onrender.com
MARWANA_INVITATION_PUBLIC_BASE_URL=https://<service>.onrender.com
MARWANA_DEV_MODE=false
```

Existing vars (`MARWANA_CORS_ORIGINS`, rate limits, chat/workspace
flags) keep working unchanged.

## 3. Tests — exact results

| Command | Result |
|---|---|
| `.venv/Scripts/python.exe -m unittest test.test_hosting_prep` | **9/9 OK** |
| `.venv/Scripts/python.exe -m unittest test.test_connected_shell test.test_wb_doc_ipc test.test_hosting_prep` | **31/31 OK** |
| `cd backend && ../.venv/Scripts/python.exe -m pytest tests/test_share.py -x -q` | **26 passed** |

Coverage: SQLite defaults preserved, env→Settings mapping,
production warnings on/off, backend switch local↔supabase, adapter
put/get/exists/delete via mocked httpx, missing-config error, key
traversal rejection, provider-error → `StorageError`, Share suite
regression (permissions unchanged).

## 4. Owner handoff — exact steps

**Supabase (supabase.com, free):**
1. New project → region **EU** (GDPR review still owner-side).
2. Project Settings → Database → connection string → use the
   **pooler** URI (port 6543, transaction mode) for
   `MARWANA_DATABASE_URL`.
3. Project Settings → API → copy **service_role** key →
   `MARWANA_SUPABASE_SERVICE_KEY` (server-side only, never in the
   desktop app or git).
4. Storage → New bucket `share-documents` → **Private** (no public
   policies; all access via the backend).
5. Run migrations: `cd backend && alembic upgrade head` with
   `MARWANA_DATABASE_URL` pointing at Supabase — from a machine with
   the repo + `.venv` (owner runs this; agent did not).

**Render (render.com, free):**
1. New → Web Service → connect repo → root `backend/`.
2. Build: Docker (repo has `backend/Dockerfile`) or native Python
   (`pip install -r requirements.txt`, start `uvicorn app.main:app`).
3. Env vars: paste the block above (real values).
4. Health check path: `/api/v1/health` (verify exact route on deploy;
   `/health` and `/ready` exist under the v1 router).
5. Note free-tier limits: 15-min sleep → ~1 min cold start.

**Desktop clients:** set `connected.base_url` in config.json or
`MARWANA_CONNECTED_BASE_URL=https://<service>.onrender.com` per
install. Local dev keeps `localhost:8000` default.

## 5. Remaining provider-dependent steps (owner)

- Create accounts, enter secrets, run Alembic on Supabase, create
  bucket, deploy on Render, verify `/health` + auth roundtrip + SSE.
- Email provider decision for invites/verification (separate).
- GDPR/DPA review (EU region selected mitigates, not proves).

## 6. Rollback & local dev

- `share_storage_backend` unset/`local` → identical old behavior;
  `set_storage()` test hook unchanged.
- All changes are additive; reverting the 4 files restores prior
  state. Local dev workflow (`localhost:8000`, SQLite, local storage)
  is byte-for-byte preserved.

## 7. Next logical step

Owner executes §4 (accounts + secrets + migrations + deploy) →
**WP-Connected-7**: pilot verification on the physical test laptop
(session restore over HTTPS, share upload/download through Supabase
Storage, SSE across sleep cycles, cold-start UX).
