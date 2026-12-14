# WP-Connected-9B — Supervised Hosted Pilot Smoke Test

**Date:** 2026-10-07 (re-verified same day) · **Client commit:** `66e10c9`
**Repo baseline at re-check:** HEAD `4f760f3` (owner's whiteboard commit,
pushed), 468 porcelain entries.
**Backend:** `https://marwanaos-connected.onrender.com`

---

## 1. Configuration (Phase 1) — DONE

- **Active config file:** `C:\Users\marwa\AppData\Local\MarwanaOS\marwanaos.json`
  (resolved via `core.config.config_file()` → `APP_DATA_DIR/marwanaos.json`;
  `MARWANAOS_DATA_DIR` unset → default Local AppData profile).
- Note: `core/connected/config.py` docstring says "config.json" but the real
  file is `marwanaos.json` — documentation drift only, behavior correct.
- **Change made:** added `"connected": {"base_url": "https://marwanaos-connected.onrender.com"}`
  as a new top-level key. All 22 existing keys preserved (verified programmatically).
- **Precedence verified live:** `get_config()` resolves
  `https://marwanaos-connected.onrender.com` → `api_base …/api/v1`.
  (arg → `MARWANA_CONNECTED_BASE_URL` env → config → localhost default;
  env var not set on this machine.)
- Config cache is mtime-based → the already-running instance picks up the
  new value without restart.
- No tracked source file modified for configuration.

## 2. Client startup & connectivity (Phase 2)

- **MarwanaOS already running:** PID 16036 (`main.py`), started before the
  config change. No duplicate instance launched, per WP rules. The mtime
  config cache means the Connected window resolves the hosted URL on open.
- **Live read-only verification via the client's own `HttpClient`:**
  - `GET /api/v1/health` → `{'status': 'ok'}`
  - `GET /api/v1/ready` → `{'status': 'ready'}`
- **Re-verification (second pass):** config still resolves the hosted URL;
  curl health/ready both 200; instance PID 16036 still running; session
  file still absent.
- First attempt showed `OfflineError` during Render cold start (>8 s client
  timeout); warm requests succeed. **Operational note:** free-tier cold
  starts can exceed the 8 s default timeout — the Connected UI should show
  its offline/retry state rather than crash (covered by WP-4 resilience).

## 3. Ten-step smoke test (Phases 3–4)

| # | Step | Status |
|---|------|--------|
| 1 | Desktop startup | ✅ MarwanaOS running (PID 16036); Connected window open = owner GUI action |
| 2 | Hosted backend connection | ✅ Verified read-only via client HttpClient (health+ready) |
| 3 | Test account availability | ⚠️ **No Connected session exists** — `connected_session.bin` absent, `SessionManager` unauthenticated |
| 4 | Authentication | ⛔ **GATED** — needs owner-approved credentials/login |
| 5 | Session restoration | ⛔ N/A — no prior session to restore |
| 6 | Chat connectivity | ⛔ GATED — requires authenticated session; sending = separate approval |
| 7 | Colleague discovery | ⛔ GATED — requires auth token |
| 8 | Teams/workspaces | ⛔ GATED — requires auth token |
| 9 | Share upload/download | ⛔ GATED — production mutation, explicit approval required |
| 10 | Logout/session revocation | ⛔ GATED — owner approval required |

## 4. Storage verification (Phase 5) — local/mocked only

- Backend suite re-run: `pytest tests -k "share or storage or directory or chat"`
  → **69/69 passed** (52.6 s).
- Prior audits stand: private bucket, server-side service key, key regex
  `^[A-Za-z0-9_\-]{1,64}/v[0-9]{1,9}\.[a-z0-9]{1,8}$`, traversal protection,
  permission checks before storage access.
- **Live Supabase roundtrip remains unverified** — requires approved test account.

## 5. Blockers & required owner approvals

1. **Test account:** owner must either log in with an existing authorized
   account inside the running MarwanaOS Connected window, or explicitly
   approve creating a disposable pilot account (production write).
2. **Message send / share upload / logout:** each needs separate approval
   per Phase-4 gates once a session exists.
3. Optional: consider raising client timeout or documenting cold-start
   behavior for pilot users (not changed — no code edits authorized).

## 6. Verdict: **PARTIAL**

Client config ✅, hosted connectivity ✅ (read-only, via real client code
path), backend/storage tests ✅. Pilot execution blocked solely on an
authenticated session — everything downstream of login is gated.

**Recommended next step (WP-Connected-9C):** owner logs in via the running
app's Connected window (or approves test-account creation), then the
remaining gated steps 4–10 can run under supervision.

*No commits, pushes, deployments, or production mutations performed.
467 unrelated WIP entries preserved.*
