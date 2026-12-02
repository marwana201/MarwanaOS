# Phase C.1 — Final Report: Complete Account Profiles & Registration

Date: 2026-11-28 · Interpreter: `.venv/Scripts/python.exe` (Python 3.13.14)
Design doc: `docs/connected/PHASE_C1_ACCOUNT_PROFILES.md`

## Verdict: PASSED WITH LIMITATIONS

All acceptance criteria met on both SQLite and PostgreSQL 16.4.
Limitations are the same class as before: no production email provider
(dev outbox only) and no GUI automation (verified via imports +
service-level tests; manual smoke test recommended).

## Changed / added files

**Backend — model & migration**
- `backend/models/user.py` — `username`, `age`, `age_confirmed_at`,
  `pending_email`, `profile_completed`.
- `backend/models/email_token.py` — `EmailTokenPurpose.CHANGE_EMAIL`,
  `new_email` column.
- `backend/models/auth_event.py` — 4 new event types.
- `backend/models/admin_event.py` — `ACCOUNT_PROFILE_UPDATED`.
- `backend/migrations/versions/0003_account_profiles.py` — additive
  migration (62 lines).
- `backend/security/usernames.py` — NEW: normalization, 3–24 char
  rules, reserved-name rejection.
- `backend/services/profile_service.py` — NEW (~240 lines): profile
  get/update helpers, username change, age update, completion flag,
  verify-then-swap email change.

**Backend — API & services**
- `backend/schemas/auth.py` — `RegisterRequest` +username/+age; new
  `OwnProfile`, `ProfileUpdateRequest`, `UsernameCheckResponse`,
  `EmailChangeRequest`.
- `backend/schemas/admin.py` — profile fields on item/detail +
  `AdminProfileUpdateRequest`.
- `backend/api/v1/auth.py` — register call, `_profile`/`_own_profile`,
  6 new endpoints (profile GET/POST, username-availability,
  email change request/confirm).
- `backend/api/v1/admin_accounts.py` — `POST /accounts/{id}/profile`.
- `backend/services/auth_service.py` — `register()` signature +
  username/age validation, duplicate-username handling, verification
  email on signup, IntegrityError now covers flush+issue+commit
  (concurrent-claim fix).
- `backend/services/admin_account_service.py` — username search,
  profile fields in list/detail, `admin_update_profile()`.
- `backend/services/email_tokens.py` — `_CHANGE_TTL`, `db.flush()` in
  `_issue` (autoflush=False fix).
- `backend/services/email_service.py` — `send_email_change` on the
  protocol + dev outbox.

**Desktop**
- `core/connected/client.py` — register signature + 5 profile methods.
- `core/connected/auth.py` — register signature.
- `core/connected/profile.py` — NEW: `AccountProfileService` +
  `account_profile` singleton (token-refresh-once retry).
- `core/connected/admin_client.py`, `admin_accounts.py` —
  `update_profile`.
- `ui/account_window.py` — NEW (~540 lines): My Account window
  (sign-in/register tabs, inline + debounced username-availability
  validation, profile view/edit, email-change flow, sign out).
- `ui/owner_accounts.py` — username in list rows, 4 new detail fields,
  Edit-profile dialog.
- `core/app_registry.py` — "My Account" app entry.
- `locales/en.json` (+57 keys → 521), `locales/nl.json` (+57 → 522).

**Tests**
- `backend/tests/conftest.py` — `register_user` fixture sends
  username+age (derived, sanitized); `client` fixture now
  session-scoped (see "Test infrastructure fix" below).
- `backend/tests/test_profiles.py` — NEW: 37 tests.
- `backend/tests/test_admin.py` — +7 C.1 admin tests; register payloads
  updated.
- `backend/tests/test_auth_api.py`, `test_security.py` — register
  payloads updated.
- `backend/tests/test_migrations.py` — head assertion → 0003.
- `tools/test_connected.py` — register payload assertion updated.

## Database migrations

`0003_account_profiles` (down_revision `0002_admin_lifecycle`):
additive only — 5 user columns, `profile_completed` server_default
false, unique index `ix_users_username`, `email_tokens.new_email`.

- SQLite: upgrade→downgrade→upgrade PASSED (`test_migrations.py`).
- PostgreSQL 16.4: same cycle PASSED on disposable cluster.
- Legacy-account check (both dialects): row inserted at `0002` with no
  profile fields → after upgrade keeps UUID/hash/status/`email_verified`,
  gets `username=NULL`, `age=NULL`, `profile_completed=false` —
  recoverable via the profile-completion flow, never locked/deleted.

## API changes (summary)

New: `GET/POST /auth/profile`, `GET /auth/username-availability`,
`POST /auth/email/change-request`, `POST /auth/email/change-confirm`,
`POST /admin/accounts/{id}/profile`.
Changed: `POST /auth/register` requires `username` + `age`;
`GET /auth/me` and admin list items expose `username` +
`profile_completed` (no age); admin detail exposes `age`,
`age_confirmed_at`, `pending_email`, `profile_completed`.

## Security checks — verified by tests

- User `type=access` ↔ admin `type=admin_access` mutual rejection
  (Phase C tests still green).
- No cross-account profile edits possible (no user-id parameter
  anywhere in self-service endpoints).
- Duplicate username rejected sequentially AND concurrently (unique
  index final arbiter; loser gets `username_taken`, tested with 2
  racing threads on both dialects).
- Username comparison case-insensitive (normalized storage; tested).
- Email-change tokens: single-use, purpose-isolated (cannot verify
  email or reset password), bound to one target, stale-token rejected.
- Expired/used tokens rejected (`_find_valid` + atomic `_claim`).
- Suspended users get 401 on profile endpoints (active-only dep).
- Deleted accounts cannot authenticate (Phase C gate intact).
- Age absent from `/auth/me`, admin list; present only in own-profile
  and admin-detail payloads.
- Audit events contain action/admin/target/field-names only — no
  passwords, tokens or secret values (asserted in tests).
- Register/login/refresh/profile-update/username-check/email-change
  rate limits in place.
- No DB credentials or internal paths in error responses (Phase B/C
  tests still green).

## Exact test results

| Suite | SQLite | PostgreSQL 16.4 |
|---|---|---|
| `pytest backend/tests` | **139 passed** | **139 passed** |
| `tools/test_connected.py` | **53/53 OK** | — |
| `tools/run_tests.py` | **All 38 scripts passed** | — |
| Alembic up/down/up | PASSED | PASSED |
| Legacy-row migration (both dialects) | PASSED | PASSED |

New test coverage: 37 profile/registration tests + 7 admin C.1 tests +
concurrent duplicate-username race (service-level, both dialects).

## Test infrastructure fix (worth noting)

The suite grew past ~110 tests; one `TestClient` per test exhausted
anyio portal threads on Windows → deterministic `RecursionError` at
fixture setup from test ~114 onward. Fixed by making the `client`
fixture **session-scoped** (the app is stateless per request — DB
session per request — so this is safe; verified: full suite green).
Also fixed a real bug this exposed: `auth_service.register()` flushed
the user row *outside* its `IntegrityError` guard, so a concurrent
username claim escaped as an unhandled `IntegrityError` instead of a
clean `username_taken`. Flush + token issuance + commit are now all
inside the guard.

## Remaining limitations

1. **No production email provider** — verification, email-change and
   password-reset flows are dev-outbox only (`MARWANA_DEV_MODE`).
   Required before public registration: real `EmailService`
   implementation, delivery, and a decision on gating features behind
   `email_verified`.
2. **GUI not automation-tested** — no display in this environment.
   `ui/account_window.py` and the Accounts-tab changes verified via
   imports, i18n key coverage and service-level tests. Recommend a
   manual smoke test.
3. `profile_completed` currently gates nothing (by design — no account
   was silently locked); wire it to features when they exist.
4. Age is self-reported, unverified — documented; no legal logic
   invented.
5. Username changes have no per-account cooldown (30/min/IP rate limit
   only).

## Git / WIP preservation

- No git operations performed: no commits, pushes, merges, tags,
  branches or checkouts.
- All pre-existing uncommitted work preserved; changes are additive or
  surgical edits inside already-untracked `backend/`, `core/`, `ui/`,
  `docs/`, `locales/` paths.
- `experiments/quickdraw-prototype` untouched.
- No deployment, no Phase D work (no notifications/chat/invitations).
- New top-level additions: `ui/account_window.py`,
  `core/connected/profile.py`, `backend/tests/test_profiles.py`,
  `backend/security/usernames.py`,
  `backend/services/profile_service.py`,
  `backend/migrations/versions/0003_account_profiles.py`,
  `docs/connected/PHASE_C1_*.md`.

**Awaiting explicit approval before any further phase.**
