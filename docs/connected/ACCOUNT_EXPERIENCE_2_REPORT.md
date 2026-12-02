# MarwanaOS Connected — Account Experience 2.0

Date: 2025 (session) · Scope: persistent login, personalized greeting,
unified account status, UX polish, test coverage.

## Executive summary

The Connected auth architecture (refresh-token rotation, DPAPI credential
storage, shared `SessionManager`/`AccountAuthService` singletons) already
existed and was **preserved** — no second auth system was built. This
increment closed the real gaps:

1. **Startup session restore** — `account_auth.restore_session()` existed
   but was only invoked lazily per-module on first API call. A persisted
   session now restores in the background at desktop start
   (`kickoff_restore`), validating/refreshing the access token before
   account-dependent components need it.
2. **Personalized greeting** — the wallpaper greeting was hardcoded Dutch
   with no name. It now uses display name (fallback: username), follows
the UI language, updates on session change without restart, and keeps the
   existing daypart/date rollover logic.
3. **Restore-state UX** — `is_restoring()` exposes the in-flight restore;
   the My Account window shows "Je sessie wordt hersteld…" and live
   re-renders on auth-state transitions.

## What already existed (verified, unchanged)

- `core/connected/credentials.py` — `DpapiFileStore` (Windows DPAPI,
  per-user scope, atomic write) + `MemoryCredentialStore` fallback.
  Refresh tokens are persisted **only** through this store — never in
  config files or SQLite.
- `core/connected/session.py` — `SessionManager` persists the token pair
  + profile via the credential store; corrupt blobs recover cleanly.
- `backend/services/auth_service.py` — opaque refresh tokens, SHA-256
  hashed server-side, **rotated on every use**; reuse revokes all user
  sessions; Argon2id password hashing.
- `core/connected/auth.py` — `restore_session()` (valid access → profile
  fetch; expired → refresh rotation; revoked → local wipe + notify),
  `logout()` (server logout + logout-all, then secure local clear),
  listener registry.
- `ui/auth_gate.py` — single sign-in gate for all `requires_authentication`
  apps; `ui/account_window.py` — canonical login/register/profile/
  **Uitloggen** surface.
- All Connected components (`chat`, `workspaces`, `share`, `notifications`,
  `collab`, `invitations`, `profile`) share the `account_auth` +
  `session_manager` singletons — verified by inspection; one source of
  truth, no divergent login states.

## Changed files

| File | Change |
|---|---|
| `core/greeting.py` | **New.** Tk-free helpers: `display_name_for` (display_name → username, rejects e-mail/empty), `daypart`, `greeting_text` (localized via `tr()`). |
| `core/connected/auth.py` | Added `_restoring` flag + `is_restoring()`; `kickoff_restore()` — idempotent background worker that ensures the backend, restores the session, and notifies listeners on start/finish; `restore_session()` now notifies after a successful profile fetch so greeting/name updates propagate. |
| `main.py` | `start_desktop()` calls `account_auth.kickoff_restore()` right after the desktop is created — non-blocking, exception-safe. |
| `ui/desktop.py` | `_compose_greeting`/`_tick_greeting` use `_greeting_line()` (daypart + account display name); `_bind_auth_greeting()` registers an auth listener that re-bakes the wallpaper on any session notification; `_greeting_auth_changed` skips the recompose when the greeting key is unchanged. |
| `ui/account_window.py` | `_AccountController` tracks `(signed_in, restoring)` and re-renders on transitions only (token refreshes don't interrupt typing); cached profile resets on account switch; "restoring" label shown during background restore. |
| `locales/nl.json`, `locales/en.json` | `greet.morning/afternoon/evening`, `greet.named` ("{greeting}, {name}"), `acct.restoring`. NL↔EN key parity verified. |
| `tools/test_connected.py` | +13 tests: `TestAccountExperience` (7) and `TestGreeting` (6). |

## Security choices (unchanged architecture, restated)

- **Storage**: refresh + access tokens live only inside the DPAPI blob
  `%LOCALAPPDATA%\MarwanaOS\connected_session.bin` (per-user Windows
  user scope). No plaintext tokens in `config.json` or SQLite.
- **Rotation**: every refresh returns a new pair; the old refresh token
  is dead server-side. Reuse of a rotated token revokes *all* sessions.
- **Revocation**: server-rejected refresh → `sessions.clear()` wipes the
  DPAPI blob → user sees the sign-in gate (no zombie session).
- **Logout**: `client.logout` + `client.logout_all` (best-effort) then
  unconditional local clear — works fully offline.
- **Offline**: unreachable backend → `offline=True`, local session
  untouched; modules retry lazily per call.

## Test results

`python tools/test_connected.py` — **66/66 OK** (was 53 before; +13 new).

| Required scenario | Test | Result |
|---|---|---|
| First login | `test_login_success_stores_session` (existing) | PASS |
| Restart persistence | `test_restart_restores_session_with_name` | PASS |
| Auto session restore at startup | `test_kickoff_restore_runs_once_and_notifies` | PASS |
| Expired access-token refresh | `test_restart_with_expired_access_refreshes_tokens`, `test_restore_refreshes_expired` | PASS |
| Invalid/revoked refresh token | `test_revoked_refresh_token_forces_relogin` | PASS |
| Manual logout wipes session | `test_manual_logout_wipes_persisted_session` | PASS |
| Greeting with name | `test_greeting_with_and_without_name`, `test_display_name_*` | PASS |
| Greeting without login | `test_greeting_with_and_without_name` (bare variants) | PASS |
| Account switching | `test_account_switching` | PASS |
| Offline start + reconnect | `test_offline_start_preserves_session_then_reconnects` | PASS |
| Locale parity | `tools/test_desktop4_i18n.py` — 4/4 | PASS |

Full desktop sweep (`tools/run_tests.py`): **52/54 scripts pass**.
The two failures are unrelated to this change:

- `test_catalog_g351.py::test_free_tier_never_claimed` — expects
  `free_tier == "unknown"`, catalog now reports `"free"`. This is the
  in-flight AI model-catalog WIP (cloud model routing), not account code.
- `test_update_foundation.py` — asserts `binary_architecture() == "x64"`;
  environment/architecture precondition, unrelated to account code.

`tools/test_connected.py` itself: 66/66 OK. `tools/test_desktop4_i18n.py`:
4/4 OK (NL↔EN parity including the 5 new keys).

## Behavior notes / open points

- **No transient signed-out flash**: `is_authenticated` requires both
  tokens, which the persisted blob always contains — `is_signed_in()` is
  true from the first call after restart, before any network I/O. Gates
  therefore never show for a restorable session.
- **Expired access token**: UI stays "signed in"; the first API call (or
  the startup restore) rotates tokens transparently.
- **Revoked refresh while offline**: discovered on next online restore —
  session is wiped and the gate appears at that moment (correct: the
  session is only provably dead once the server answers).
- **Greeting name source**: `session.user` persisted at login/profile
  fetch — display_name preferred, username fallback, e-mail rejected.
- **Admin console** (`admin_auth`, `admin_session`, separate DPAPI blob
  `admin_session.bin`) is a distinct identity by design — untouched.
- Live GUI verification of the wallpaper greeting and gate flow inside a
  running desktop was not performed (no interactive session in this
  environment); coverage is via unit tests + code-path inspection.
