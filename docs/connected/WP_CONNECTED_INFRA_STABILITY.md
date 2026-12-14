# WP-CONNECTED-INFRA-STABILITY — Render & Supabase Reliability Report

Date: 2026-12-12 · Scope: MarwanaOS Connected hosted backend
(`https://marwanaos-connected.onrender.com`) + Supabase. No commits,
no production mutations, no paid changes were made.

---

## 1. Evidence-based root-cause report

### What the evidence shows

| Evidence | Finding |
|---|---|
| Live probe 2026-12-12 | `/health` 200 in 0.17 s, `/ready` 200 `{"status":"ready"}` in 0.22 s — service is **warm and healthy right now** |
| `backend/Dockerfile.render` | Standard Render Docker deploy, `uvicorn` single worker, `$PORT` |
| Prior audits (7G/7O/9B/9D/9F) | Backend LIVE; hosted DB connection fixed earlier (unencoded password in `MARWANA_DATABASE_URL` → `sqlstate=-` transport failure) |
| `core/connected/config.py` (before change) | `DEFAULT_TIMEOUT = 8.0`, `health_timeout = 3.0`, **zero retries** — one timeout = user-facing "offline" |
| `core/connected/http.py` (before change) | Single attempt per request; all GETs, POSTs, SSE connects alike |
| `core/connected/chat.py` `_stream_loop` | SSE already has correct exponential-backoff reconnect (1 s → 30 s cap) |
| Render free tier behaviour (platform fact) | Instances **spin down after ~15 min idle**; cold start takes roughly **30–60 s** |
| Supabase free tier behaviour (platform fact) | Projects **pause after ~7 days of inactivity**; resume on first connection |

### Root cause of the recurring "Connected is unavailable" incidents

**Primary: Render free-instance spin-down vs. an 8-second client timeout.**

The failure chain is deterministic:

1. Teacher opens Connected/Chat/My Account after the backend has been idle >15 min.
2. Render wakes the instance — this takes ~30–60 s before the app accepts requests.
3. The client's first request times out at **8 s** (`DEFAULT_TIMEOUT`) or the health probe at **3 s** (`health_timeout`).
4. `HttpClient` made **exactly one attempt** — no retry, no backoff, no "waking up" distinction.
5. UI surfaces `OfflineError` → user sees "backend onbereikbaar" and assumes the service is down, when it was actually *waking up*.

This matches every observed symptom: intermittent unavailability that "fixes itself" after a minute, worse first-thing-in-the-morning, fine once warm.

**Secondary: Supabase free-tier pause.** Less frequent (needs ~7 days idle), but the same client behaviour applies — and before this change a paused-then-resuming DB produced unhandled 500s on data endpoints rather than a classifiable 503.

**Not supported by evidence:** backend crashes, memory-limit kills, DNS/TLS faults, connection-pool exhaustion as a *recurring* cause. The pool is already bounded (`pool_size=5`, `max_overflow=10`, `pool_recycle=300`, `pool_pre_ping=True`) and the readiness endpoint classifies DB failures safely (WP-7N). `backend_host.log` shows only local-dev noise (`No module named uvicorn` from stray pythonw launches), unrelated to hosted incidents.

### Contributing code-level gaps (now fixed)

- **No retry anywhere in `HttpClient`** — a single transient failure was terminal for the user.
- **DB operational errors → unhandled HTTP 500** — the client could not distinguish "database paused" from a bug; retry policy had nothing safe to key on.
- **No bound on Postgres connect time** — an unreachable pooler could hang a request on the OS TCP timeout (~21 s+ on Linux, longer on some paths).
- **No operational status overview** — incidents could only be diagnosed by hand.

---

## 2. Infrastructure & hosting-plan inventory

### Render (backend)

| Item | State |
|---|---|
| Service | `marwanaos-connected` — Docker deploy from `backend/Dockerfile.render` |
| Plan | **Free** (evidence: spin-down behaviour + prior audit WP-5 recommendation; dashboard not accessible from repo — owner to confirm) |
| Health check | `/api/v1/health` (liveness only — correct: does not touch DB) |
| Readiness | `/api/v1/ready` — `SELECT 1 FROM users`, returns `{"status":"ready"/"not_ready"}` with safe diagnostic logging |
| Process | `uvicorn app.main:app`, 1 worker, graceful SIGTERM on deploy |
| Startup | Lazy engine — app boots even if DB unreachable; `/ready` flips to `not_ready` and recovers automatically via `pool_pre_ping` |
| Migrations | Alembic, 10 revisions, **not** auto-run on boot (by design) |

### Supabase (database + share storage)

| Item | State |
|---|---|
| Plan | **Free** (per WP-5 audit; dashboard to confirm) |
| Engine | Postgres via pooler; `prepare_threshold=None` already set for transaction-mode pooling |
| Limits | 500 MB DB, pauses after ~7 days inactivity, no PITR backups on free |
| Storage | `share_storage_backend=supabase` — share documents in Supabase Storage bucket `share-documents` |
| Connection string | `MARWANA_DATABASE_URL` env var on Render (password must be URL-encoded — WP-7G root cause) |

### Client (desktop)

| Item | State (after this WP) |
|---|---|
| Base URL | `connected.base_url` in config.json / `MARWANA_CONNECTED_BASE_URL` env → `https://marwanaos-connected.onrender.com` |
| Timeout | 8 s default (`timeout_seconds` configurable) |
| Retry | **NEW**: GET/HEAD only, bounded 45 s budget, exponential backoff 2 s→15 s, max 8 attempts |
| Status probe | `ConnectionStatus` (15 s TTL cache) → now rides out cold starts via GET retry |
| SSE streams | chat/collab/notifications — pre-existing reconnect loop, unchanged |
| Error taxonomy | `OfflineError` codes: timeout/offline/dns_failure/connection_refused/tls_error/backend_error |

---

## 3. Recommended long-term architecture

**For MarwanaOS 1.0.0 the honest recommendation is a paid Render instance.**

The free tier's spin-down is not a bug to engineer around — it is the product. Every cold start costs a real teacher 30–60 s of "unavailable" UI, and no client-side retry can make that invisible for write operations (login, send message). The only true fixes are:

1. **Render Starter (~$7/mo)** — always-on, no spin-down, this eliminates the *primary* root cause entirely. Health checks and graceful shutdown already in place.
2. **Keep Supabase free** — acceptable *if* the backend stays warm enough that the DB never idles a full week. With an always-on Render instance making regular queries, the pause risk largely disappears. Upgrade to Pro (~$25/mo) only if 500 MB or backup requirements demand it.

Client-side retry (implemented) remains valuable regardless: it correctly rides out deploys, brief network blips, and the residual Supabase-resume case — without ever duplicating writes.

**Explicitly rejected:** keep-alive ping traffic against the free tier. It circumvents a platform limitation, wastes the free quota unpredictably, and still leaves every deploy/restart exposed. It is not a production answer.

---

## 4. Implemented code-level reliability improvements

### Client — `core/connected/http.py`

- `request()` now wraps `_once()` in a **bounded retry loop for GET/HEAD only**:
  - Retryable codes: `timeout`, `offline`, `dns_failure`, `connection_refused`, `connection_reset`, `backend_error` (covers Render 502/503 during deploys).
  - **Never retried**: `tls_error`, auth errors, rate limits, 4xx, `bad_response`, and **all writes** (POST/PUT/PATCH/DELETE get exactly one attempt → no duplicate writes during recovery, per requirements).
  - Budget: `retry_budget_seconds` (default **45 s**) + `retry_max_attempts` (8), exponential backoff 2 s → 15 s cap.
- `stream_sse` untouched — callers already own reconnect logic.

### Client — `core/connected/config.py`

- New `ConnectedConfig` fields: `retry_budget_seconds`, `retry_initial_delay`, `retry_max_delay`, `retry_max_attempts`.
- `get_config()` reads optional `connected.timeout_seconds` and `connected.retry_budget_seconds` from config.json; `retry_budget_seconds <= 0` disables retry entirely.
- `config/example.json` documents the new `connected` section.

### Backend — `backend/app/db.py` + `app/config.py`

- `database_connect_timeout` setting (env `MARWANA_DATABASE_CONNECT_TIMEOUT`, default **10 s**) → passed as psycopg `connect_timeout`. An unreachable pooler now fails fast instead of hanging requests on the OS TCP timeout.

### Backend — `backend/app/main.py`

- New exception handlers mapping `OperationalError`, `InterfaceError`, `sqlalchemy.exc.TimeoutError` → **HTTP 503 `{"error":{"code":"database_unavailable"}}`**. The client classifies this as retryable `backend_error` for GETs. Logs contain only exception class + route — never messages (which can embed credentials/hostnames).
- **Deliberately not mapped**: `IntegrityError`, `DataError`, `ProgrammingError` — data errors are not availability problems and must not trigger retries.

### Ops — `backend/scripts/infra_status.py` (new)

On-demand infrastructure status overview:

```
python backend/scripts/infra_status.py [--url URL] [--json] [--watch 60]
```

Reports: API reachability + latency (Render), `/ready` result (backend + DB), overall ONLINE/DEGRADED/UNREACHABLE, last successful check, and recent incidents with resolution timestamps — persisted in `backend/data/infra_status.json` (public data only, no secrets). Verified live: `ONLINE — Backend en database ready` (231 ms).

---

## 5. Tests and results

| Suite | Result |
|---|---|
| `tools/test_http_retry.py` (new, 8 tests) | **8/8 pass** — GET retry-then-succeed, POST/PUT/PATCH/DELETE single-attempt, 503 retry, TLS/4xx no-retry, budget exhaustion, disabled-budget |
| `backend/tests/test_db_unavailable.py` (new, 2 tests) | **2/2 pass** — OperationalError → 503 `database_unavailable` without leaks; IntegrityError provably unmapped |
| `backend/tests` full suite | **406 passed** (was 396 + 2 new + suite growth), 0 regressions |
| `tools/test_connected.py` | **72/72 pass** — config/session/client contracts intact |
| Live probe `/health` + `/ready` | 200/200, `ready`, ~0.2 s |

Not tested live (requires production action, out of bounds): actual Render spin-down wake timing, Supabase pause/resume, deploy restart. These are covered by design (retry budget 45 s ≈ cold start) and should be verified during the first paid-tier decision or a maintenance window.

---

## 6. Cost comparison

| Configuration | Monthly cost | Render availability | Supabase availability | Fit for 1.0.0 |
|---|---|---|---|---|
| **Current: Render Free + Supabase Free** | $0 | Spins down after 15 min idle; 30–60 s cold starts | Pauses after ~7 days idle; 500 MB; no backups | Works, but "intermittent unavailable" is inherent — client retry softens reads only |
| **Render Starter + Supabase Free** ⭐ | ~$7 | **Always on**, no spin-down | Effectively never idles (warm backend queries keep it active); 500 MB; no backups | **Recommended** — eliminates the primary root cause at minimal cost |
| Render Starter + Supabase Pro | ~$32 | Always on | No pause, daily backups, PITR, 8 GB | Only if data durability/backup requirements grow |
| Alternatives (Fly.io/Railway/Hetzner) | $0–15 | Always-on possible on free/cheap tiers | n/a — would still need Supabase or self-hosted PG | Migration cost + ops burden not justified for 1.0.0 |

---

## 7. Explicit list of remaining owner decisions

1. **Render plan upgrade to Starter (~$7/mo)** — *requires owner action in the Render dashboard; I stopped before any billing change.* This is the single highest-impact decision; it removes the spin-down root cause entirely.
2. **Confirm actual current plans** in Render + Supabase dashboards (repo evidence indicates Free; I could not verify billing state).
3. **Supabase Pro (~$25/mo)** — decide only if 500 MB limit or absence of backups is unacceptable for pilot/1.0.0 data.
4. **Migrations on deploy** — currently manual; decide whether the deploy pipeline should run `alembic upgrade head` (safe, idempotent) or keep manual control.
5. **Monitoring cadence** — optionally schedule `infra_status.py --watch` or point an external uptime check (e.g. BetterStack/UptimeRobot free tier) at `/api/v1/health` for incident visibility.
6. **Client config rollout** — `connected.retry_budget_seconds` is on by default (45 s); confirm teachers on slow connections find the longer worst-case GET latency acceptable, or lower it via config.

---

## Boundary compliance

- No commits, pushes, tags, or publishes made.
- No production hosting, billing, or account-level changes made.
- No credentials in code, logs, tests, or this report.
- Existing architecture, endpoints, and user data untouched; all changes are additive resilience.
