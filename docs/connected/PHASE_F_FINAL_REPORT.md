# Phase F — Final Report: Invitations & Membership Foundation

## Verdict

**PASSED WITH LIMITATIONS** — complete invitation platform across
backend, desktop, browser landing and Owner Console; 231 backend tests
green on SQLite and PostgreSQL 16.4; all desktop suites pass.
Design doc: `docs/connected/PHASE_F_INVITATIONS.md`.

## Changed / added files

### Backend — new
- `backend/models/invitation.py` — `Invitation`, `InvitationEvent`,
  enums (`InvitationType`, `InvitationStatus`, `InvitationEventType`,
  `InvitationTargetType`), `SUPPORTED_INVITATION_TYPES`.
- `backend/migrations/versions/0006_invitations.py` — additive
  migration (SQLite + PG16 compatible).
- `backend/services/invitation_service.py` — ~830 lines: create /
  accept / decline / revoke / expire, atomic claim, pre-check +
  apply grant, registration hook, admin overview/list/detail,
  notification helpers, dev-email event.
- `backend/api/v1/invitations.py` — authenticated user API.
- `backend/api/v1/public_invitations.py` — rate-limited public
  landing API.
- `backend/api/v1/admin_invitations.py` — admin overview/list/detail/
  revoke (platform pending only).
- `backend/schemas/invitation.py` (or inline schemas) — request/
  response models.
- `backend/app/static/invite.html` — self-contained landing page.
- `backend/tests/test_invitations.py` — 30 tests.

### Backend — modified
- `backend/app/main.py` — `/i/{token}` page route; router wiring.
- `backend/api/v1/auth.py` — passes `invitation_token` to register.
- `backend/schemas/auth.py` — `RegisterRequest.invitation_token`.
- `backend/services/auth_service.py` — narrow invited-registration
  bypass when `registration_enabled` is off.
- `backend/services/share_service.py` / models — `DocumentShare`
  `source` provenance for invitation grants.
- `backend/core/config.py` — `invitations_enabled`, TTL settings,
  public base URL, rate limits.
- `backend/tests/test_migrations.py` — head assertion → `0006`.

### Desktop — new
- `core/connected/invitations.py` — service facade.
- `ui/invitations_window.py` — Invitations app (Received / Sent /
  Create tabs).
- `core/connected/admin_invitations.py` — admin service.
- `ui/owner_invitations.py` — Owner Console Invitations tab.

### Desktop — modified
- `core/connected/client.py` — invitation endpoints.
- `core/connected/admin_client.py` — admin invitation endpoints.
- `core/app_registry.py` — Invitations app registration.
- `ui/owner_console.py` — new `invitations` tab.
- `locales/en.json`, `locales/nl.json` — ~120 new keys (EN+NL).

## Database migrations

`0006_invitations` — `invitations` + `invitation_events` tables,
indexes on `token_hash` (unique), `recipient_email`,
`(invitation_type,status)`, `target`, `expires_at`; FKs to users,
admins, accepted account. Verified upgrade → downgrade → re-upgrade
on both SQLite and PostgreSQL 16.4.

## API implementation

See design doc §8. Highlights: create returns the invite URL exactly
once; public endpoint returns masked landing info with generic
unavailable errors; admin endpoints expose metadata + audit events
only.

## Invitation lifecycle

pending → accepted / declined / revoked / expired / cancelled with
explicit server-side transitions, lazy expiry enforcement, bounded
`expire_due` sweep, and an append-only `InvitationEvent` audit trail.

## Registration integration

`invitation_token` on register; when open registration is disabled a
pending unexpired **platform** invitation bound to the submitted
normalized email unlocks registration for that request only. All
Phase C/C.1 rules (username, display name, age, Argon2id, email
verification, profile completion) unchanged. Acceptance recorded as
`registration_completed`.

## Document sharing integration

Owner-only creation, viewer/editor permissions, re-validation of
document existence/status/ownership at acceptance, grant via Phase E
`DocumentShare` with `source='invitation'`. Accepted invitations do
not auto-revoke shares — Share API remains the access authority.

## Notification integration

Phase D `account` notifications on created/accepted/declined/revoked;
token-free bodies with `invitation_id` navigation reference; account
isolation enforced by recipient/inviter checks on every lookup.

## Security verification (test-asserted)

- Token stored hashed only; no token in API responses, logs, audit or
  outbox.
- Wrong-email account cannot accept (`invitation_recipient_mismatch`).
- Single-use + atomic claim; concurrent accept cannot double-grant.
- Expired/revoked cannot be accepted.
- Viewer cannot invite; only document owner can create
  `document_share` invitations; lost ownership blocks acceptance.
- Suspended/deleted recipients rejected at create and accept.
- Admin/user token separation; no admin accept path.
- Cross-account isolation on received/sent/detail endpoints.
- Duplicate pending prevention; self-invite rejected; unsupported
  types rejected.
- Rate limits on creation and public lookup.

## Test results

| Suite | SQLite | PG 16.4 |
|---|---|---|
| `pytest backend/tests` | **231 passed** | **231 passed** |
| `tools/test_connected.py` | 53/53 OK | — |
| `tools/run_tests.py` | all scripts OK | — |
| Alembic up/down/up | PASSED | PASSED |

New coverage: `tests/test_invitations.py` — 30 tests covering
lifecycle, email binding, registration bypass, document integration,
notifications, admin isolation, token security, rate limits,
concurrency.

## GUI / browser verification status

- Desktop Invitations window and Owner Console tab: import-clean,
  service-layer tested via client mocks; **manual GUI smoke not yet
  performed** — recommended before release.
- Browser `/i/{token}` page: markup/JS reviewed; backend endpoints
  fully tested; manual browser check recommended.

## Remaining limitations

- No real email delivery (dev outbox only; invite URL intentionally
  not persisted in outbox).
- `expire_due` sweep exists but is not scheduled; expiry is enforced
  lazily so correctness is unaffected.
- Browser page supports register/sign-in/accept; decline is
  desktop/API only.
- No per-IP rate limiting; no CAPTCHA (by design).
- Reserved types (`workspace`, `project`, `group`) are rejected until
  their authorization systems exist.

## Git / WIP preservation

No commits, pushes, branches or destructive git operations performed.
All pre-existing uncommitted WIP and QuickDraw untouched; Phase F
changes are additive on top of the working tree.

## Remaining production requirements

- Real invitation email delivery + decision on link-vs-code in email.
- Scheduled expiry sweeps / cleanup job.
- Optional per-IP throttling and abuse monitoring.
- Manual GUI/browser smoke test sign-off.
