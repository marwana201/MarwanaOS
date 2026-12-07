# WP-Connected-8 — Hosted Pilot Verification

**Mode:** inspection, testing, reporting only. No code/config/production
changes. Report uncommitted per instructions.

---

## 1. Executive verdict: **PARTIAL — one owner config step + one supervised live smoke test from pilot-ready**

The hosted backend is verified live and ready; the backend test baseline
holds; the **only hard blockers are client-side configuration and the
uncommitted state of the Connected client itself**.

---

## 2. Confirmed hosted infrastructure status (live-verified this WP)

| Check | Result |
|---|---|
| `GET /api/v1/health` | `{"status":"ok"}` — HTTP 200 |
| `GET /api/v1/ready` | `{"status":"ready"}` — Postgres reachable, `users` table present |
| Service URL | `https://marwanaos-connected.onrender.com` responds |

Read-only GETs only; no accounts, messages, uploads or mutations
performed or attempted.

## 3. Client configuration findings

**Resolution chain** (`core/connected/config.py`, verified):

1. `base_url` argument (explicit)
2. `MARWANA_CONNECTED_BASE_URL` env var
3. `connected.base_url` in `config.json`
4. default `http://localhost:8000`

Effective URL = `base_url + /api/v1`. **Nothing needs to change in
code** — the safest supported hosted configuration is either:

- env: `MARWANA_CONNECTED_BASE_URL=https://marwanaos-connected.onrender.com`, or
- `config.json`: `"connected": {"base_url": "https://marwanaos-connected.onrender.com"}`

Recommendation: **config.json entry** — persistent, no shell env needed,
visible/auditable. Do NOT change the compiled default (would break local
dev and mask misconfiguration).

**Git tracking status of the Connected client — significant finding:**

| Path | Status |
|---|---|
| `core/connected/__init__.py`, `admin_*.py`, `client.py`… | partially tracked (older rev) |
| `core/connected/chat.py`, `client.py`, `http.py`, `status.py` | **modified, uncommitted** |
| `core/connected/directory.py` | **untracked** |
| `ui/connected_window.py` | **untracked** |
| `test/test_connected_shell.py` | **untracked** |

⇒ The Connected desktop client **cannot ship in any release yet** —
its core files are working-tree WIP. A client commit WP is required
before the pilot can use a clean build (or the pilot runs from the
current working tree, which is acceptable for a supervised local test).

## 4. Supabase Storage verification

Implementation audit (unchanged from WP-7O, re-verified):

- `SupabaseShareStorage` — full `ShareStorage` protocol over Storage
  REST; `apikey`+`Bearer` headers (sb_secret_-compatible); lazy httpx.
- `validate_key` regex on **every** operation + local provider's
  resolve-under-root defense → traversal impossible.
- Service-role key server-side env only; bucket `share-documents`
  private; permission checks remain in Share service **before** any
  storage call.
- `put` upsert / `get` 404→StorageError / `exists` / `delete`; errors
  raise `StorageError` without leaking URLs.
- Public share links require HTTPS `share_public_base_url`
  (`production_warnings()` flags violations).

**Live storage roundtrip: NOT VERIFIED** — requires authenticated
upload; deferred to supervised smoke test (owner approval needed).
Unit/mock coverage: share suite 26 tests + hosting tests — all pass.

## 5. Test results (this WP, `.venv`)

| Command | Result |
|---|---|
| `pytest test/test_connected_shell.py -q` | **12/12 passed** |
| `pytest backend/tests/test_share.py test_security.py test_readiness_startup.py test_netprobe.py -q` | **64/64 passed** |
| `pytest backend/tests/ -x -q` (WP-7O, same backend tree) | **396/396 passed** |

Baseline holds — no regressions; backend unchanged since (only
whiteboard commits on top).

## 6. Render deployment SHA

**Cannot be confirmed from repository evidence.** Render builds `main`;
presumed latest push but no API/dashboard access from here. Live
behavior (`ready`, diagnostic-era logging) is consistent with ≥`c100045`.
Owner can confirm exact SHA in Render dashboard → Events/Deploys.

## 7. Outstanding owner actions (exact)

1. **Client config:** add `"connected": {"base_url": "https://marwanaos-connected.onrender.com"}` to `config.json` (or set env var) on the test machine.
2. **Confirm Render env policy:** `MARWANA_REGISTRATION_ENABLED` (true only if pilot needs fresh account), `MARWANA_SHARE_PUBLIC_BASE_URL` is `https://…`, CORS if browser flows used.
3. **Supervised smoke test** (see §8) — requires explicit approval per step that mutates production.
4. **Decide client commit strategy** — Connected client files are WIP; either commit them (separate WP) or accept running pilot from working tree.
5. Optional: confirm deployed SHA in Render dashboard.

## 8. Supervised smoke-test plan (owner-approved steps only)

| # | Step | Mutates prod? | Approval |
|---|---|---|---|
| 1 | Client starts → health check hits `/api/v1/health` | No | none |
| 2 | Login with existing authorized test account (no new registration) | No | none |
| 3 | Session restore after client restart | No | none |
| 4 | Colleague search / directory query | No | none |
| 5 | Send one test chat message to self/test convo | **Yes** | required |
| 6 | Upload one small test document via Share | **Yes** | required |
| 7 | Download it back via authorized flow | Reads prod object | required |
| 8. Attempt unauthorized access (second account or revoked share) → expect 403 | No | none |
| 9 | Logout → verify token rejected | No | none |
| 10 | Airplane-mode drill → client offline error UX → reconnect | No | none |

Steps 5–7 are the only production mutations; all use disposable test
data the owner controls.

## 9. Verification-status matrix

- **Live-verified:** health, ready, service reachability.
- **Automated (396+12+64 tests):** auth, sessions, directory, chat, SSE,
  workspaces, share permissions, storage provider (mocked HTTP),
  readiness/netprobe diagnostics, client shell orchestration.
- **Code-inspection only:** Supabase REST call shapes, key handling,
  CORS/env resolution, client→backend request path.
- **Not yet verified:** any authenticated live call, live Supabase
  upload/download, deployed SHA, physical-laptop run, offline recovery
  in the field.

## 10. Recommended next work package

**WP-Connected-9 — Client Commit & Hosted Smoke Test**: (a) scoped commit
of the Connected client file set (separate authorization), (b) owner
configures `base_url`, (c) supervised execution of smoke steps 1–10.

---

*No commits, pushes, deploys, migrations, accounts, uploads or
production mutations performed. All 499 WIP entries preserved.*
