# Backend Connectivity & Auth Fix — Root Cause & Resolution

## Root cause

**The backend process simply was not running, and nothing in the
desktop app started it.**

Traced path: `account_window` → `AccountAuthService.login/register` →
`AccountClient` → `HttpClient` → `http://localhost:8000/api/v1/...`.
`core/connected/config.py` defaults to `http://localhost:8000`
(documented dev backend). `urllib` raised `URLError` (connection
refused) → `OfflineError` → UI showed "MarwanaOS backend is
unreachable…" (`acct.err.offline`). The message was *accurate* — the
API was down. Confirmed: `curl /api/v1/health` → `000` before the fix.

Secondary issue: `backend/.env` did not exist, so even with the
backend up, registration would have been refused
(`MARWANA_REGISTRATION_ENABLED` defaults to `false`).

## Backend lifecycle (as discovered)

- Backend = separate local process: `uvicorn app.main:app --port 8000`
  from `backend/` (SQLite default) or `docker compose up` (PG16).
- **No lifecycle manager existed** — docs assumed manual startup.
- Desktop never spawned it; packaged builds have no `backend/` tree.

## Changes implemented

1. **`core/connected/backend_host.py` (new)** — local backend
   supervisor:
   - `ensure_ready(timeout=30)`: probes `/api/v1/health`; if down and
     the base URL is local (`localhost`/`127.0.0.1`/`::1`, http) and
     `backend/app/main.py` exists, spawns one
     `sys.executable -m uvicorn app.main:app --host 127.0.0.1 --port
     <port>` child (cwd=`backend/`, `PYTHONPATH` set, output →
     `backend/backend_host.log`, `CREATE_NO_WINDOW` on Windows).
   - Single-flight via lock + recorded `Popen`; re-checks health inside
     the lock so concurrent callers never double-spawn. If the user
     already runs uvicorn manually, health is green → no spawn.
   - Returns `online` / `starting` / `unavailable` / `remote` /
     `disabled` (pytest guard). Never raises; worker-thread only.
   - `warm_start()`: background ensure at desktop boot.
2. **`core/connected/auth.py`** — `login()`/`register()` call
   `_ensure_backend()` first (bounded wait; no-op for remote URLs,
   missing backend tree, test runs).
3. **`main.py`** — `warm_start()` daemon thread after app creation.
4. **`backend/.env` (new, gitignored)** — local dev config: SQLite dev
   DB, generated random JWT secret (not the insecure default),
   `MARWANA_REGISTRATION_ENABLED=true` (documented dev convenience,
   same as docker-compose).
5. **`ui/account_window.py`** — `_offline_message()` distinguishes
   "backend is starting" (`acct.err.starting`) from unreachable;
   applied to all four auth error paths.
6. **i18n** — `acct.err.starting` added (EN+NL).

## Verification (real, not mocked)

- `ensure_ready()` spawned uvicorn → health green in **12.1 s**;
  backend survived the spawning process exiting (PID 6384 still
  listening on 127.0.0.1:8000).
- Second `ensure_ready()` → `online` in 1.5 s, **no duplicate spawn**.
- `POST /api/v1/auth/register` → **201** (real account created).
- `POST /api/v1/auth/login` → **200** with tokens.
- Wrong password → `AuthError invalid_credentials` (not offline).
- Duplicate email → `ConnectedError email_taken` (409).
- `GET /api/v1/health` → `{"status":"ok"}`; `/ready` → `ready`.

## Tests

- `tools/test_backend_host.py` — 10 tests (local-target parsing,
  online short-circuit, remote rejection, missing tree, spawn-once,
  dead process, starting state, pytest guard). All pass.
- Regression: `test_auth_gate` + `test_connected` + `test_chat_ai` +
  `test_backend_host` = **87 desktop tests pass**. Backend suite was
  311/311 before this change; this change touches no backend code.

## Packaged mode

`backend_dir()` also probes `<exe_dir>/backend`; frozen builds without
the tree get `unavailable` and the accurate offline message — no fake
success. A packaged build *with* `backend/` bundled next to the exe
would auto-start the same way. Not verified with an actual packaged
build (no build run in this session).

## Known limitations

- Auto-start is dev/local only by design; a production remote URL
  needs `MARWANA_CONNECTED_BASE_URL`/`connected.base_url` config.
- The spawned backend is not reaped on desktop exit (deliberate —
  backend outlives the GUI; stop it via Task Manager or
  `taskkill /PID <pid>`). `backend/backend_host.log` has its output.
- Registration enablement is a local-dev policy choice in
  `backend/.env`; production must keep it disabled or use invitations.
- Full GUI login click-through not manually performed; the exact
  service path (`AccountClient.register/login`) was exercised
  end-to-end against the real spawned backend.
