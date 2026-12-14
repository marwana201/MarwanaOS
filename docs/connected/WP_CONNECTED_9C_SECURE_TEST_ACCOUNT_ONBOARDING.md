# WP-Connected-9C — Secure Test Account Onboarding

**Date:** 2026-10-07 · **Audit only** — no accounts created, no mutations.

---

## 1. Executive verdict: **PARTIAL — one owner decision required**

A supported onboarding path exists end-to-end, but it has a **bootstrap
dependency**: creating the *first* user account on the hosted backend
requires either an existing account or a temporary registration window.
Everything after that first account is fully supported by committed code.

## 2. Existing registration & invitation behavior (verified in code)

| Mechanism | State | Evidence |
|---|---|---|
| Public registration | **Disabled by config** — `registration_enabled: bool = False` (`app/config.py`, env `MARWANA_REGISTRATION_ENABLED`) | live probe: `POST /auth/register` → `registration_disabled` |
| Invitation exception | `POST /auth/register` accepts `invitation_token`; a live **platform** invitation bound to the registrant's exact email is the ONLY bypass (`auth_service.register` → `registration_invitation_valid`) | `services/auth_service.py:110-121`, `services/invitation_service.py:703` |
| Invitation types | `platform`, `document_share`, `workspace` (`SUPPORTED_INVITATION_TYPES`) | `models/invitation.py:38` |
| Invitation creation | `POST /api/v1/invitations` — any **authenticated user**; rate-limited 20/day/inviter; token shown once, stored hashed; single-use; email-bound | `api/v1/invitations.py:90`, `test_invitations.py` |
| Admin invitation API | `admin_invitations` router = overview/list/detail/**revoke only — NO create endpoint** | `api/v1/admin_invitations.py` |
| Admin user creation | **None** — `admin_accounts` = stats/list/get/suspend/reactivate/delete/profile/revoke-sessions/audit | `api/v1/admin_accounts.py` |
| Admin bootstrap | `scripts/provision_admin.py` — local CLI, creates **Admin** (not a user account); refuses if admin exists without `--add` | `backend/scripts/provision_admin.py` |
| Web invite landing | Backend serves `/i/<token>` page with a registration form that **does** send `invitation_token` | `app/main.py:146`, `app/static/invite.html` |
| Desktop client register | `client.register()` does **NOT** send `invitation_token` → desktop register fails while registration is closed; **login works fine** after web registration | `core/connected/client.py:54` |
| Email verification | Required **only** for invitation accept (`email_unverified` 403). `get_current_auth` does NOT check it → login/chat/directory usable unverified | `api/deps.py:25`, `test_invitations.py` |
| Colleague discovery | Same self-declared `organization` (normalized) + `discoverable != False`; set via `POST /auth/profile` — client supports `organization`/`discoverable` fields | `services/directory_service.py`, `client.py:94` |

## 3. Security findings

- ✅ Registration closed for anonymous users (live-verified).
- ✅ Invite tokens: hashed at rest, single-use, email-bound, expiring,
  rate-limited; `/public/invitations/{token}` returns uniform 404 (no oracle).
- ✅ Argon2id password hashing; JWT access 15 min + refresh 30 d;
  session revocation checked per request.
- ⚠️ **GAP (medium, by design):** any authenticated user can mint
  `platform` invitations → closed registration is bypassable by any
  existing account (bounded by 20/day rate limit + email binding).
  Acceptable for pilot; recommend a future WP restricting platform
  invites to admins if tighter control is wanted.
- ⚠️ **GAP (operational):** `email_service` is **DevOutboxEmailService
  only** — no SMTP/production mailer exists. Verification, password-reset
  and invite emails are never actually delivered. `/dev/outbox` exists
  only under `MARWANA_DEV_MODE`. Consequence: invited users cannot
  self-verify email; acceptable for a supervised pilot (verification is
  not required for login/chat/directory) but a real gap for production.
- ⚠️ Admin cannot verify user emails or create users — no supported
  "admin marks email verified" path except direct DB access.

## 4. Recommended procedure

**Option A — existing account (preferred, zero config change):**
If the owner already has an account on the hosted backend:
1. Owner logs into the desktop Connected window.
2. Owner creates a **platform** invitation for the test email via the
   Invitations UI (`invitation_create` — client supported).
3. Owner opens the returned `/i/<token>` URL **on this machine**
   (token is a bearer secret — do not paste it into chat; open it
   directly or transfer privately).
4. Test user completes the web registration form (sends
   `invitation_token`), chooses their own password.
5. Test user logs into the **desktop client** with those credentials.
6. Both accounts set the same `organization` (+ `discoverable` default)
   via profile → colleague discovery works.
7. Invitation "accept" can be skipped (bookkeeping only) or done later
   if email verification is ever solved.

**Option B — no account exists (requires Render change, owner approval):**
1. Owner sets `MARWANA_REGISTRATION_ENABLED=true` in Render env,
   redeploys/restarts.
2. Owner registers the pilot-owner account via desktop client or API.
3. Owner sets `MARWANA_REGISTRATION_ENABLED=false`, redeploys.
   (Brief exposure window; register endpoint is rate-limited 10/hr.)
4. Continue with Option A steps 2–7.

**Not recommended:** direct DB manipulation via Render Shell —
undocumented, bypasses password policy/event logging.

## 5. Exact owner actions needed (one at a time)

1. **Decision:** does an authorized account already exist on
   `marwanaos-connected.onrender.com`? (Yes → Option A; No → approve
   Option B's temporary env change.)
2. If Option A: log in via the running app's Connected window, then
   create the platform invitation — I can guide the exact clicks.
3. Open the `/i/<token>` link locally and complete the test registration
   form (test user chooses their own password — never share it in chat).
4. Confirm when the test account exists → I re-run WP-9B steps 4–10.

## 6. Deployed-version compatibility

All required endpoints are in committed `main` (presumed deployed):
`/auth/register` (invite-token path), `/auth/login`, `/invitations`,
`/public/invitations/{token}`, `/i/{token}` page, `/directory/colleagues`,
`/auth/profile`. Live-verified read-only: health/ready OK,
`registration_disabled` response correct. Cannot verify Render env flags
(`MARWANA_REGISTRATION_ENABLED`, `MARWANA_DEV_MODE`) without dashboard
access — owner can confirm.

## 7. Remaining blockers for WP-Connected-9B

- Steps 4–10 still need an authenticated session → blocked on §5.
- Email verification unavailable (no mailer) — only affects invitation
  *accept* bookkeeping, not pilot functionality.
- Optional future work: restrict platform invites to admins; real
  email provider; desktop `register()` invitation_token support.

## 8. Recommended next step

**WP-Connected-9D:** owner answers §5.1 (existing account?) → execute
Option A or B → supervised completion of smoke steps 4–10.

*No code/config/production changes made; all WIP preserved.*
