# WP-Connected-7O — Hosted Backend, Supabase Storage & GitHub Beta.5 Audit

**Mode:** audit only — no code/config/deploy changes. Report file created
as the sole deliverable; not committed.

---

## 0. Executive verdict

**The hosted backend is LIVE and database-READY.** Both safe read-only
checks against production succeeded during this audit:

- `GET /api/v1/health` → `{"status":"ok"}` (HTTP 200)
- `GET /api/v1/ready` → `{"status":"ready"}` (HTTP 200) — Postgres
  reachable **and** `users` table present ⇒ migrations effective on the
  live database.

The earlier `not_ready` condition is **resolved** (owner-side env fix;
the WP-7N classifier was not needed to identify it — consistent with a
pooler/tenant or URL-content issue corrected in Render env).

**Beta.5 does NOT contain any of the Connected hosting work.** Every
hosting feature post-dates the `v1.0.0-beta.5` tag (`a77732d`).

---

## 1. Repository & release baseline

| Item | Value |
|---|---|
| Branch / HEAD | `main` @ `54ef421` (user's whiteboard commit on top of `18d5795`) |
| Remote sync | `main...origin/main` — in sync |
| Beta.5 tag | `v1.0.0-beta.5` → commit `a77732d` |
| Render deployed rev | **Unverified exactly** — Render builds `main`; presumed latest push (`54ef421` or `18d5795`), but Render deploy SHA cannot be confirmed without dashboard access. Live behavior (ready=ok, NETPROBE-era code present) is consistent with ≥`c100045`. |
| WIP | 498 porcelain entries preserved |

### Beta.5 vs main — Connected hosting delta

`git log v1.0.0-beta.5..HEAD -- backend/` shows **7 Connected commits**,
all post-beta5:

| Commit | Content | In beta.5? |
|---|---|---|
| `c2bb215` | Render Dockerfile, Supabase storage, org directory, share_ref, config/db hardening | **No** |
| `34cdc0c` | `backend/security/` package (passwords/rate_limit/usernames) | **No** — absent from tag |
| `8fbc989`→`18d5795` | readiness + transport + driver + NETPROBE + startup-failure diagnostics | **No** |

Beta.5 **does** contain the base backend (auth, chat, share, workspaces,
admin routers, `share_storage.py` local provider) — but an **older
revision** without org directory, share_ref cards, Supabase storage,
Render Dockerfile, or the `security` package. Client-side Connected
shell (`ui/connected_window.py`) is also uncommitted WIP — **not in any
release**.

---

## 2. Hosted backend verification

| Area | Status | Evidence |
|---|---|---|
| Container starts, binds `$PORT` | PASS (live) | Uvicorn up, `/health` 200 |
| Liveness `/api/v1/health` | PASS (live) | `{"status":"ok"}` |
| Readiness `/api/v1/ready` | **PASS (live)** | `{"status":"ready"}` — DB + schema verified |
| Postgres connectivity | PASS (live) | readiness probe succeeded |
| Schema migrated to 0009 | PASS (live, inferred) | `users` table exists ⇒ 0001+ applied; `alembic current`=head locally |
| Render health-check path | PASS | `/api/v1/health` appropriate (liveness-only) |
| Startup config warnings | PARTIAL | `CONFIG:`/`NETPROBE:`/`READINESS:` logging in place; actual Render log contents not re-inspected this audit |
| Registration default | PASS (config) | `registration_enabled=False` default; Dockerfile pins `MARWANA_REGISTRATION_ENABLED=false` — owner must confirm Render env doesn't override to true for pilot |
| `dev_mode` | PASS (config) | defaults false; Dockerfile pins false |
| JWT secret | PASS (config) | env-driven; `is_production_like` warns on dev default — cannot verify Render value (correctly secret) |
| CORS | PARTIAL | `cors_origins` env-driven, empty default = no CORS (API is bearer-token, not browser) — acceptable; verify Render value if browser clients planned |
| Session/token security | PASS (tests) | 396 backend tests incl. session expiry, token-type separation, admin auth |
| Error handling / offline UX | PARTIAL | `_classify_net_error` (dns/refused/timeout/tls/offline Dutch messages) implemented client-side; live offline-recovery not exercised |

## 3. Supabase Storage audit

| Check | Status | Evidence |
|---|---|---|
| Provider implementation | PASS (code) | `SupabaseShareStorage` — full `ShareStorage` protocol via Storage REST API, lazy httpx client, `apikey`+`Bearer` headers (compatible with `sb_secret_` keys) |
| Key validation / traversal | PASS (code+tests) | `validate_key` regex `^[A-Za-z0-9_\-]{1,64}/v[0-9]{1,9}\.[a-z0-9]{1,8}$` on every op; local provider adds resolve-under-root check |
| Server-side-only secret | PASS | service key lives only in `MARWANA_SUPABASE_SERVICE_KEY` env; never in client |
| Private bucket / authz | PASS (design) | bucket `share-documents` private; all permission checks remain in Share service layer before storage calls |
| Upload/download/delete | PASS (code) | `put`(upsert)/`get`(404→StorageError)/`exists`/`delete` implemented; error paths raise `StorageError`, no URL leakage |
| Live storage roundtrip | **NOT VERIFIED** | requires authenticated share upload — not exercised (no test data allowed in prod) |
| `share_public_base_url` HTTPS | PARTIAL | `production_warnings()` flags non-HTTPS; Render env value not inspected |

## 4. End-to-end functionality assessment

| Workflow | Live | Tests | Code-only | Unverified |
|---|---|---|---|---|
| Registration/login | — | ✅ auth_api suite | ✅ | live register/login roundtrip |
| Session restore/logout | — | ✅ | ✅ | — |
| Colleague discovery/org filter | — | ✅ directory tests | ✅ | live directory query |
| Chat send/receive + SSE | — | ✅ chat tests | ✅ | live SSE stream |
| Notifications/activity | — | ✅ | ✅ | — |
| Teams/workspaces | — | ✅ | ✅ | — |
| Share upload/download | — | ✅ share suite (26) | ✅ Supabase provider | **live Supabase storage roundtrip** |
| share_ref doc cards | — | ✅ | ✅ | live card render |
| Client→hosted connectivity | — | — | ✅ config chain | **client `base_url` still defaults `localhost:8000`** |
| Offline recovery | — | partial | ✅ error classes | real network-failure drill |

**Backend test evidence:** `pytest backend/tests/` → **396 passed**
(full suite, 55s) including all Connected, security, admin, share,
workspace, collaboration suites.

## 5. Physical client readiness (Galaxy Book4 Edge)

Client is **not deployment-ready by default**: `core/connected/config.py`
resolves base URL via env → `config.json connected.base_url` →
`http://localhost:8000`. For the hosted pilot the owner must either:

- set env `MARWANA_CONNECTED_BASE_URL=https://marwanaos-connected.onrender.com`, or
- add `"connected": {"base_url": "https://marwanaos-connected.onrender.com"}` to config.json.

Manual steps still required on the laptop: install/run desktop build →
point config → register/login → colleague discovery → chat → share
upload/download → offline drill. None performed (no physical access).

## 6. Findings & priorities

**PASS:** live health+ready, Postgres+migrations, Dockerfile prod image,
storage provider design, key validation, auth/session security,
registration/dev-mode defaults, 396-test backend suite.

**PARTIAL:** CORS/share_public_base_url/JWT values (env-side, unverifiable
without secrets — correctly so); NETPROBE/CONFIG log contents; client
error UX under real network failure.

**FAIL/GAPS:**
1. **Client not pointed at hosted backend** — pilot blocked until
   `base_url` configured.
2. **Live share upload/download unverified** — Supabase storage path
   exercised only via mocks/unit tests.
3. **Deployed SHA unverifiable** from repo alone.
4. Beta.5 predates ALL hosting work — any beta.5-based client build
   lacks Connected entirely.

**Security/privacy:** no secrets found in committed files; service key
server-side only; readiness/NETPROBE logs emit only safe categories;
share permissions enforced pre-storage. No concerns found.

## 7. Answers to required questions

1. **Live hosted backend:** up, DB-ready, migrated; health/ready verified
   live; everything else proven by tests/code only.
2. **Tests only:** full auth/chat/share/workspace/admin flows (396 tests).
3. **Unverified:** live register/login, live chat/SSE, live share
   roundtrip through Supabase Storage, deployed SHA, client connectivity.
4. **In beta.5:** base backend only (older rev) — auth/chat/share/
   workspaces/admin, local share storage.
5. **Only in main (post-beta5):** Render Dockerfile, Supabase storage
   provider, org directory, share_ref cards, hosting config hardening,
   security package, all readiness/network diagnostics, and the
   (uncommitted) Connected desktop client.
6. **Safe pilot requires:** client `base_url` → onrender URL; owner
   confirms Render env (`REGISTRATION_ENABLED` policy, `SHARE_PUBLIC_BASE_URL`
   HTTPS, CORS); one live auth roundtrip; one share upload/download;
   then physical-laptop checklist.

## Verdict

**PARTIAL — backend hosting is live and verified to readiness; the pilot
is blocked on client configuration and one live storage roundtrip, not
on backend code.** Recommended next WP: **WP-Connected-8 — Hosted Pilot
Verification** (client base_url config + live auth/share smoke test with
isolated test account, owner-supervised).
