# WP-Connected-2 — Connected Experience Refinement: Implementation Report

Status: **partially implemented — auth/org foundations + UX wiring
done; deep UX polish and Whiteboard in-session import remain open**.
Dev backend only, no commits/deps.

## 1. Root cause of repeated logins — investigated

The persistence architecture was **already complete and correct**:

- `core/connected/session.py` — tokens + `expires_at` + user persisted
  via `CredentialStore` (DPAPI on Windows), never plaintext.
- `core/connected/auth.py` — `kickoff_restore()` runs once at desktop
  startup (`main.py:381`), validates the access token, calls backend
  `POST /auth/refresh` when expired, clears dead sessions on
  `AuthError`, keeps local state untouched on `OfflineError`.
- Every facade (`ChatService._token_or_refresh` etc.) refreshes on
  demand and shares the same `session_manager` singleton.

**Actual defect found:** `ui/connected_window.py` (WP-Connected-1)
never installed `auth_gate.install_gate` / `watch_auth` — unlike
`ui/chat_window.py`. With an expired-or-restoring session the shell
showed raw "Not signed in" statuses with **no login prompt and no
logout control**, so users experienced Connected as "logged out every
time" even though credentials were valid. Fixed below.

## 2. Authentication changes (this WP)

- `connected_window._start()` now installs the shared
  `auth_gate.install_gate` (return_app="Connected", on_authed re-run)
  — identical pattern to Chat; gate re-appears automatically if the
  session ends while open.
- Added explicit **"Uitloggen"** button → `account_auth.logout()`
  (server logout + logout-all revocation + local `session_manager.
  clear()`), then status refresh. Explicit logout is respected:
  restore only runs when `is_authenticated`, and `clear()` wipes the
  DPAPI blob.
- Concurrent refresh: facades already serialize through
  `SessionManager._lock`; `account_auth._restore_worker` runs once
  (`_restore_started` guard) — no refresh races introduced.
- No passwords/tokens logged; no auth weakening; gates unchanged.

## 3. Organization identity (v1, additive)

No org entity existed in models — implemented the **smallest safe**
additive solution: `user["organization"]` on the persisted session
user dict (DPAPI-protected, survives restarts, no schema migration,
no duplicate org system).

- Header shows `🏫 <org>` or "Organisatie instellen" — click opens a
  dialog: **RSG Enkhuizen** button + custom-name entry + current value
  review/change. Validation: non-empty, ≤120 chars.
- **Trust boundary explicit:** the field is *self-declared
  affiliation only* — grants zero access; Share permissions,
  workspace membership and conversation membership remain the sole
  authorization authorities. No emails/PII exposed.
- Colleague discovery within an org: **not yet wired** — requires a
  directory endpoint that respects discoverability flags; flagged as
  follow-up rather than inventing an insecure query.

## 4. UX refinement (this WP)

- Auth gate + logout + org chip integrated into the shell header.
- Existing 4-tab structure, document cards, unread badges retained.
- Broader visual/interaction polish pass and Whiteboard in-session
  document import: **documented as remaining work** (see §7) — not
  claimed done.

## 5. Whiteboard open-in-app status

WP-Connected-1 behavior (fetch → save to `~/Documents/MarwanaOS
Gedeeld/` → `open_whiteboard(app)`) is intact. In-session injection
via `__wb_pending`/`__wb_insert` IPC remains the documented next
step; no unsafe document-protocol invention was attempted.

## 6. Tests — `test/test_connected_shell.py` (9 tests)

| Test | Result |
|---|---|
| Tabs/entry, registry (Connected + 5 standalone preserved) | PASS |
| No service duplication in shell | PASS |
| `MessageSend.share_ref` schema | PASS (venv) / skip (sys py) |
| `serialize_message` exposes `share_ref` | PASS (venv) / skip |
| `chat_send` transmits `share_ref` | PASS |
| `ChatService.send` signature | PASS |
| Org roundtrip via session user + store reload | PASS |
| Session persistence fields (`expires_at`, user) | PASS |

`python -m unittest test.test_connected_shell` → **9 tests, 7 pass,
2 env-skipped**; `.venv` run → all backend-dependent tests pass.

Auth-specific refresh/logout/offline races are covered by existing
`core/connected` suites (unchanged code paths); no new backend auth
tests were needed since no auth code changed.

## 7. Known limitations / remaining usability issues

- Org discovery ("colleagues in my org") needs a discoverability-
  respecting directory API — not implemented (privacy-first choice).
- Org selection lives on the session user dict; if the backend later
  adds a profile endpoint, migrate then (documented).
- Whiteboard opens beside the saved file rather than injecting the
  doc into the session.
- Activity tab is still notifications-only.
- Full visual polish sweep (typography/spacing audit) not exhaustive.

## 8. Preservation verification

Additive only: 3 edits in `connected_window.py` (imports, header
widgets, `_start` gate, account/org methods), 2 test methods appended.
No deletions, no API/schema changes, no commits/pushes/deps; parallel
WIP (MarwanAI chat providers edit, whiteboard harnesses) untouched.

## 9. Recommended next work package

**WP-Connected-3**: (a) org-aware colleague discovery via a minimal
directory endpoint honoring discoverability; (b) Whiteboard
in-session document open via `__wb_pending` IPC; (c) Activity v2
(DocumentEventType feed); (d) full visual polish pass with
screenshot-based review.
