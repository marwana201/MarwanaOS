# WP-Connected-9D — Controlled First Account Bootstrap

**Date:** 2026-10-07 · **Status:** awaiting owner dashboard action
**Service:** `marwanaos-connected` on Render
**Env var:** `MARWANA_REGISTRATION_ENABLED`

---

## 1. Pre-flight verification

- No Render API/CLI access from this environment → **owner dashboard
  action required** (instructions below).
- Baseline probe (safe — weak password fails validation before any DB
  write; `registration_disabled` is checked first in
  `auth_service.register`):
  `POST /api/v1/auth/register` → `{"code":"registration_disabled"}`
  ✅ registration currently **closed**.
- Health/ready previously verified `ok`/`ready`.

## 2. Owner instructions — enable registration (Render dashboard)

1. Open Render dashboard → service **`marwanaos-connected`** →
   **Environment**.
2. Add/update: `MARWANA_REGISTRATION_ENABLED` = `true`.
3. Save — Render redeploys automatically on env change. Wait for deploy
   to go live (~1–3 min; free tier may cold-start).
4. **Tell me when done** — I will verify registration is open using a
   safe probe (invalid password → expect `weak_password`, never
   `registration_disabled`, and no account is created).

## 3. Owner instructions — create exactly ONE account

Supported interface: the **desktop app** (running instance picks up the
hosted URL automatically) → Connected/My Account window → Register tab.
Fill in:

- a dedicated pilot email you control,
- a strong password (**never share it in chat**),
- a username + display name of your choice,
- any valid age.

Do **not** create a second account. Do not send invitations.

Alternative if the desktop register UI is awkward: the public web
registration is the same `POST /api/v1/auth/register` — but prefer the
app.

## 4. Owner instructions — disable registration again

As soon as the account exists:

1. Render dashboard → `marwanaos-connected` → Environment →
   `MARWANA_REGISTRATION_ENABLED` = `false` → Save (auto-redeploy).
2. Tell me — I verify `registration_disabled` is back, plus
   health/ready, and record timestamps here.

## 5. Security notes

- Window exposure is bounded by rate limit (10 registrations/hour/IP)
  and the short enable→disable interval.
- I will **not** probe `/register` with valid data while enabled —
  verification uses an intentionally weak password that cannot create
  an account.
- After closure, the pilot continues via WP-Connected-9B steps 4–10
  using this account (login → chat → discovery → share → logout).

## 6. State transition log

| Time (local) | Event | Evidence |
|---|---|---|
| 2026-10-07 (pre) | registration_enabled = false | probe → `registration_disabled` |
| 2026-10-07 | owner sets `MARWANA_REGISTRATION_ENABLED=true`, deploy Live | owner confirmation |
| 2026-10-07 | registration verified **OPEN** | probe (weak pw, fake email) → HTTP 422 `weak_password` — validation reached, gate passed, **no account created** |
| — | owner creates exactly ONE test account | **awaiting owner** |
| — | registration_enabled = false | pending |
| — | closed-state re-verified | pending |

*No credentials, tokens or passwords recorded. No commits/pushes.*

---

# WP-Connected-9E — Registration Closure & Pilot Readiness (2026-10-07)

Verification-only; no code/config/production changes.

## Hosted endpoint checks (live)

| Check | Result | Classification |
|---|---|---|
| `POST /api/v1/auth/register` (synthetic weak-password probe) | HTTP **403** `registration_disabled` | **PASS** — gate closed, probe cannot create an account (rejected before validation/DB) |
| `GET /api/v1/health` | HTTP 200 `{"status":"ok"}` | **PASS** |
| `GET /api/v1/ready` | HTTP 200 `{"status":"ready"}` | **PASS** |

## Desktop client readiness

- `connected.base_url` resolves to `https://marwanaos-connected.onrender.com` — **PASS**
- Client `HttpClient` reaches hosted backend (verified in 9B; reconfirmed via session check below) — **PASS**
- **Session state: an authenticated session now EXISTS** —
  `SessionManager`: `authenticated=True`, `access_valid=True`,
  `user_set=True`; `connected_session.bin` present.
- Read-only `GET /api/v1/auth/me` with the stored token → HTTP 200,
  account fields returned (`username` present, `email_verified=False`
  — expected; no production mailer exists, and verification is not
  required for login/chat/directory).
- ⇒ **Owner's first login + session restoration already verified
  end-to-end** (steps 4–5 of the smoke plan, performed manually).
- Login UI state appropriate: registration closed → Register tab will
  show `registration_disabled`; Login tab unaffected.
- No logout/session deletion/credential reset performed.

## Repo state

HEAD `b4e36f4` (owner's whiteboard commit), 470 porcelain entries —
all unrelated WIP preserved; nothing staged or committed.

## Remaining owner actions

- Smoke steps 6–10 (chat send, colleague discovery, teams/workspaces,
  share upload/download, logout) — each still needs explicit approval
  per WP-9B Phase-4 gates.
- Optional: set `organization` (+ `discoverable`) on the pilot account's
  profile when a second account exists, to exercise colleague discovery.

## Confirmations

- No passwords, tokens, session cookies or secrets requested, logged or
  exposed (token used in-memory only, never printed).
- No production data modified; the only live calls were the three
  read-only/safe probes above.
- No commits, pushes, tags, releases or deployments performed.

**Overall verdict: PASS** — registration securely closed, service
healthy/ready, first authenticated session live and verified.

---

# WP-Connected-9F — Read-only directory and workspace pilot (2026-10-07)

Read-only GETs only, using the existing stored session (token used
in-memory, never printed/exported). No mutations of any kind.

## Colleague discovery — `GET /api/v1/directory/colleagues`

- **Status: PASS** — HTTP 200, `{"colleagues": [], "count": 0}`.
- Empty result is honest and expected: this is the only account on the
  service; no same-organization peers exist yet.
- Boundary/privacy enforcement is **code+test verified**, not live-tested
  (impossible with a single account): `directory_service` filters by
  normalized `organization` match + `discoverable != False` + active
  status; response fields limited to public profile fields (backend
  suite 69/69 incl. directory tests). Cross-org leakage **assumed safe
  by implementation, not proven live** — needs a second account.

## Workspace visibility — `GET /api/v1/workspaces`

- **Status: PASS** — HTTP 200, `{"items": []}` — zero workspaces.
- Empty list ≠ failure: account simply belongs to none. Authorization
  scoping is enforced server-side (workspace_service membership checks,
  covered by backend tests); live boundary test needs ≥2 accounts.

## Session integrity

- Session remained valid throughout; no refresh/revoke/logout performed.
- `email_verified=False` unchanged; no settings touched.

## Confirmations

- All operations read-only; zero production mutations.
- No personal data, emails, workspace names or tokens recorded.
- No commits, pushes, tags, releases or deployments.
- Repo: HEAD `b4e36f4`, ~470 WIP entries preserved.

**Next separately-gated action:** chat connectivity (send one test
message between two pilot accounts) — requires a second account and
explicit owner approval.


