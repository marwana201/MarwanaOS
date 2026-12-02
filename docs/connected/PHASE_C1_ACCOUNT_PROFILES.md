# Phase C.1 — Complete Account Profiles & Registration

Design document for the account-profile extension built on top of the
Phase B (auth foundation) and Phase C (admin lifecycle) work.

## 1. Data model

`users` gained five columns (migration `0003_account_profiles`):

| Column | Type | Notes |
|---|---|---|
| `username` | `varchar(32)`, UNIQUE, nullable | Stored **normalized** (trimmed + lowercased) → case-insensitive uniqueness by construction. NULL for pre-C.1 accounts. |
| `age` | `integer`, nullable | Self-reported age only — never a birth date. |
| `age_confirmed_at` | `timestamptz`, nullable | When the age was last set/confirmed. |
| `pending_email` | `varchar(320)`, nullable | New address awaiting verification during an email change. |
| `profile_completed` | `boolean`, NOT NULL, default false | Recomputed from `username + display_name + age`. |

`email_tokens` gained `new_email varchar(320) NULL` — binds a
`CHANGE_EMAIL` token to exactly one target address so a stale token can
never confirm a different pending change.

New enum values: `EmailTokenPurpose.CHANGE_EMAIL`,
`AuthEventType.PROFILE_UPDATED / USERNAME_CHANGED /
EMAIL_CHANGE_REQUESTED / EMAIL_CHANGE_CONFIRMED`,
`AdminEventType.ACCOUNT_PROFILE_UPDATED`.

## 2. Username rules (`backend/security/usernames.py`)

- 3–24 characters after normalization (trim + lowercase).
- `[a-z0-9]` start/end; interior may contain `_`, `.`, `-`.
- Reserved names rejected: `admin`, `root`, `system`, `owner`,
  `marwana`, `marwanaos`, `support`, `staff`, `moderator`, `api`,
  `noreply`, `test`, `demo`, `guest`, `user`, etc. (~60 entries).
- Validation returns a stable error string; `username_available()`
  powers the public availability probe.

Uniqueness is enforced twice: a pre-check for a clean error, and the
unique index as the final arbiter — a concurrent claim surfaces as
`IntegrityError` → `username_taken` (registration) or
`username_taken` (profile change), never a 500.

## 3. Registration flow

`POST /api/v1/auth/register` now requires `email`, `password`,
`username`, `display_name`, `age`. Server-side validation order:
registration-enabled gate → password policy → display name →
username → age → duplicate email → duplicate username → insert.

- Argon2id hashing, generic duplicate-email error, per-IP rate limit —
  all preserved from Phase B.
- On success a `verify_email` token is queued to the dev outbox
  (`email_verified=false` until confirmed).
- Registration remains disabled unless `MARWANA_REGISTRATION_ENABLED`.

## 4. Age & privacy

- Integer 1–120, validated at schema (`ge/le`) and service level.
- `age_confirmed_at` records last confirmation; users may correct age
  freely (each update re-stamps it).
- **Exposure:** `GET /auth/profile` (`OwnProfile`) returns age to the
  owner only. `GET /auth/me` (`UserProfile`) does **not** include age,
  `pending_email`, or `age_confirmed_at`. Admin account *detail* shows
  age (legitimately needed for administration); the admin account
  *list* does not.

## 5. Email-verification lifecycle

Existing `email_tokens` architecture extended, not replaced:

- `verify_email` (24 h TTL) — registration queues one automatically;
  `POST /auth/verify-email/request|confirm` unchanged.
- `change_email` (24 h TTL) — `POST /auth/email/change-request`
  (authenticated, rate-limited 10/h) stores `pending_email`, issues a
  token bound to the target via `email_tokens.new_email`, and queues a
  dev-outbox message. `POST /auth/email/change-confirm` atomically
  claims the token (`UPDATE … WHERE used_at IS NULL`), verifies
  `pending_email == token.new_email` (stale-token rejection), checks
  the address isn't taken, then swaps `email`, clears `pending_email`
  and sets `email_verified=true`.
- The current verified address is never replaced before the new one is
  proven; an unverified new address cannot silently take over.

**Development limitation (unchanged):** no production email provider
exists. `DevOutboxEmailService` records messages in memory (+ optional
file) and the `/api/v1/dev/outbox` endpoint exposes them only under
`MARWANA_DEV_MODE`. Nothing claims an email was actually sent. Before
public registration is production-ready: a real provider implementing
the `EmailService` protocol, delivery of the three message kinds, and a
decision on whether `email_verified` should gate any features.

## 6. Profile API (`/api/v1/auth/*`)

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET /profile` | user | `OwnProfile` — incl. age, pending_email (self only) |
| `POST /profile` | user | Partial update: username / display_name / age; rate-limited 30/min; identity from token only |
| `GET /username-availability?username=` | public | `{available, reason}` — rate-limited 30/min |
| `POST /email/change-request` | user | Queue verification for new address |
| `POST /email/change-confirm` | public(token) | Redeem change token |

There is no endpoint that accepts a user id — cross-account edits are
impossible by construction. Suspended/deleted accounts fail
`get_current_auth` before reaching any of these.

## 7. Administration

- `GET /admin/accounts` search `q` now matches username too; items
  include `username` + `profile_completed`.
- `GET /admin/accounts/{id}` detail adds `username`, `age`,
  `age_confirmed_at`, `pending_email`, `profile_completed`.
- `POST /admin/accounts/{id}/profile` — body `{username?,
  display_name?, age?}`; same validators as self-service; result in the
  standard `ok/code` envelope; audited as `account_profile_updated`
  (admin id, target, changed field names — never values that are
  secrets; field names only).
- Existing suspend/reactivate/delete/session flows untouched.

## 8. Desktop integration

- `core/connected/client.py` — `register()` takes username+age; new
  `get_profile`, `update_profile`, `username_availability`,
  `email_change_request`, `email_change_confirm`.
- `core/connected/profile.py` — `AccountProfileService` /
  `account_profile`: token-or-refresh-once retry identical to the admin
  facade; all calls worker-thread only.
- `ui/account_window.py` — new **My Account** app (registered in
  `core/app_registry.py`): sign-in/register tabs (inline validation,
  password-visibility toggle, debounced username-availability check,
  Enter-to-submit), profile view with incomplete-profile banner, edit
  form, email-change request + dev-token confirm, sign out. EN/NL.
- `ui/owner_accounts.py` — list rows show `Display name · @username`;
  detail card adds username/age/profile-complete/pending-email rows;
  new **Edit profile** action (dialog → `admin_accounts.update_profile`).

## 9. Migration behavior

`0003_account_profiles` upgrade is purely additive: new nullable
columns + `profile_completed` default false + unique index on
`username` + `email_tokens.new_email`. Existing rows keep UUIDs,
password hashes, sessions, statuses and audit history; they get
`username=NULL`, `age=NULL`, `profile_completed=false` — recoverable,
never locked or deleted. Multiple NULL usernames coexist (both SQLite
and PostgreSQL treat NULLs as distinct in unique indexes).

Verified: upgrade→downgrade→upgrade on SQLite and PG16; legacy-row
insert at `0002` → upgrade → NULLs + `profile_completed=false`
preserved on both dialects.

## 10. Security decisions

- Username stored normalized → case-insensitive uniqueness without
  functional indexes (portable across SQLite/PG).
- `username-availability` returns only `available`/`reason`, never the
  owning account; rate-limited.
- Email-change tokens are purpose-scoped (`CHANGE_EMAIL` rejected by
  verify/reset endpoints and vice versa — tested), single-use,
  hash-stored, expiring, and bound to one target address.
- Age appears only in `OwnProfile` (owner) and admin detail — never in
  `UserProfile`/`/me`, never in admin list items.
- Audit events record field *names* changed, not values; no passwords,
  tokens or hashes anywhere in events or API payloads.
- No local-Owner → backend-admin privilege path was added; admin
  profile edits require `type=admin_access` JWTs.

## 11. Remaining production limitations

1. No real email provider — verification/change/reset are dev-outbox
   only (see §5).
2. Username changes are unlimited in count (rate-limited 30/min per
   IP); a per-account cooldown could be added if abuse appears.
3. `profile_completed` gates nothing yet — no feature currently
   *requires* a complete profile, so incomplete accounts keep full
   access (by design: nothing was silently locked).
4. Age is self-reported with no verification — documented, not
   enforced; no legal-age logic was invented.
5. GUI verified by import + service-level tests only (no display in
   CI) — recommend a manual smoke test of My Account and the Accounts
   tab.
