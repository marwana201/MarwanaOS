# Phase F — Invitations & Membership Foundation

MarwanaOS Connected — invitation platform enabling users and
administrators to invite people into the ecosystem, bind invitations
to a recipient email, and grant document access through the existing
Phase E Share permission model. This document describes the design,
security model, APIs, UI integrations and known limitations.

## 1. Product design

Invitations are a **typed, purpose-bound credential**, never a
universal access grant. Two types are active:

| Type | Purpose | Actor | Target | Permission |
|---|---|---|---|---|
| `platform` | Invite someone to create a MarwanaOS account | user or admin | none | none (account creation only) |
| `document_share` | Invite an account to a shared document | document owner only | `document:<id>` | `viewer` \| `editor` |

`workspace`, `project` and `group` are reserved for future phases;
`create_invitation` rejects any type outside `SUPPORTED_INVITATION_TYPES`
so reserved types cannot become active by accident. The
`target_type`/`target_id`/`permission` triple keeps every invitation
explicit about what it grants — a platform invitation can never carry
a resource target, and a document invitation is meaningless without one.

### Scenarios covered

- **A — invite someone to MarwanaOS**: platform invitation; recipient
  registers through the normal Phase C/C.1 flow (email verification,
  profile completion, Argon2id) with a narrowly scoped bypass of the
  global `registration_enabled` flag.
- **B — invite an existing account**: same platform or
  `document_share` invitation resolved against an existing account;
  acceptance by the signed-in account applies the grant.
- **C — invite someone to a shared document**: reuses Phase E
  `DocumentShare` — no second permission system. A `document_share`
  invitation creates no access until accepted; acceptance inserts a
  `DocumentShare` row with `source="invitation"` so provenance is
  recorded.
- **D — owner-issued invitations**: admins issue/revoke platform
  invitations through `AdminContext`; metadata only, never tokens.
- **E — future membership**: `Invitation` already carries typed
  `target_type`/`target_id`; future workspace/group phases register
  their types and permission mappers without touching lifecycle code.

## 2. Data model (`backend/models/invitation.py`)

`Invitation` — one row per invitation:

- `id` (32-hex), `invitation_type`, `status`
- `inviter_user_id` / `inviter_admin_id` (mutually exclusive; admin id
  set only for admin-issued invitations)
- `recipient_email` (normalized), `recipient_user_id` (nullable until
  bound/resolved)
- `target_type`, `target_id`, `permission`
- `token_hash` — SHA-256 of the raw token; plaintext is never stored
- `status`, `created_at`, `updated_at`, `expires_at`, `accepted_at`,
  `declined_at`, `revoked_at`, `cancelled_at`
- `accepted_account_id`, `metadata_json` (non-sensitive only)

`InvitationEvent` — append-only audit log
(`created/accepted/declined/revoked/expired/cancelled/registration_completed`,
actor user/admin, result, detail without tokens).

Migration `0006_invitations` adds both tables with indexes on
`token_hash` (unique), `recipient_email`, `(type,status)`, `target`,
`expires_at`, plus FK constraints. Compatible with SQLite and
PostgreSQL 16.

## 3. Token security

- `secrets.token_urlsafe(32)` — 256 bits of CSPRNG entropy.
- Stored as `sha256(token)`; the plaintext is returned **once** at
  creation and never persisted, logged, or placed in audit rows.
- Lookup is always `token_hash == sha256(candidate)` — constant-time
  equality via hash comparison; no token enumeration oracle.
- `public_info` returns the same generic
  `{"status": "unavailable"}` for unknown, expired, revoked,
  declined, cancelled and accepted-out-of-context tokens; closed
  states that are safe to disclose (`accepted`, `declined`, `revoked`)
  still return `200` with a status so the landing page can render a
  meaningful state without leaking *whether* a token was ever valid
  beyond what the holder already knows.
- Acceptance is single-use via an **atomic conditional UPDATE**
  (`status='pending' AND expires_at>now` → `status='accepted'`); two
  concurrent accepts cannot both win, and the loser gets
  `invitation_not_pending` without a duplicate grant.
- Token-guessing on the public endpoint is rate-limited
  (`rate_limit_invitation_view_per_minute`, default 60).

## 4. Email binding

- Emails are normalized with the existing password-policy
  `normalize_email`; invitations store the normalized form.
- When a `recipient_user` is supplied, its email must match —
  `recipient_mismatch` otherwise.
- At acceptance, `_check_recipient_identity` requires the signed-in
  account's email to equal `recipient_email`; a mismatch is rejected
  (`invitation_recipient_mismatch`) — invitations cannot be silently
  transferred.
- `recipient_user_id` is resolved at creation when the email belongs
  to an active/pending account, so sent/received lists are immediate.
- Deleted and suspended accounts are rejected at creation
  (`recipient_ineligible`) and again at acceptance.
- Duplicate *pending, unexpired* invitations for the same
  (type, recipient email, target) are rejected with
  `duplicate_pending`.

## 5. Lifecycle (`services/invitation_service.py`)

```
pending ──accept──▶ accepted        (atomic claim, then grant)
pending ──decline─▶ declined        (recipient only)
pending ──revoke──▶ revoked         (inviter or admin for platform)
pending ──expire──▶ expired         (lazy on read + expire_due sweep)
any     ──cancel──▶ cancelled       (inviter cancels before send? — reserved)
```

- `effective_status` computes `expired` on the fly for pending rows
  past `expires_at`; `_pending_or_expire` persists the transition.
- `expire_due` is a bounded sweep (default 200 rows) preserving audit
  history — safe to call periodically; not wired to a scheduler yet.
- Every transition writes an `InvitationEvent` with actor, action,
  result and a token-free detail payload.
- Repeated accept/decline/revoke on a closed invitation returns the
  appropriate `*_not_pending` / already-closed error; no state
  regression is possible because transitions are guarded by the
  conditional UPDATE.

## 6. Registration integration

`RegisterRequest` gained an optional `invitation_token`. In
`auth_service.register`:

- If `registration_enabled` is false, registration is allowed **only**
  when `invitation_service.registration_invitation_valid(token)`
  returns true — i.e. a pending, unexpired `platform` invitation whose
  `recipient_email` matches the submitted (normalized) email.
- This is a narrow, per-invitation exception; open registration stays
  closed. Document invitations do not unlock registration.
- After a successful register, the API layer accepts the invitation
  atomically (`accept_registration_invitation`) which marks it
  accepted and records `registration_completed`. Email verification,
  profile completion and all Phase C.1 rules are unchanged; Argon2id
  hashing is untouched.
- Admin-issued platform invitations (`inviter_admin_id` set) flow
  through the same path — they grant account creation, never admin
  rights.

## 7. Document Share integration

- `create_invitation(document_share, target_id=doc.id,
  permission='viewer'|'editor')` validates that the inviter **owns**
  the `SharedDocument` (owner-only — viewers/editors cannot invite,
  matching the existing Share model where only the owner manages
  shares).
- `_precheck_grant` re-validates at acceptance time: document still
  exists, still `active`, inviter still owner. If ownership changed,
  acceptance fails closed — an inviter who loses the document cannot
  keep granting access through stale invitations.
- `_apply_grant` calls the Phase E share service path to create a
  `DocumentShare` with `source='invitation'` and records the granted
  permission in `invitation_events`.
- Revoking a *pending* invitation removes nothing (no grant existed);
  revoking an *accepted* one does **not** silently delete the
  `DocumentShare` — the Share API remains the single authority for
  revoking granted access.
- If the document is deleted/archived, pending invitations fail at
  acceptance via `_precheck_grant`.

## 8. APIs

Authenticated (`api/v1/invitations.py`, `get_current_auth`):

- `GET /invitations/received`, `GET /invitations/sent` — paginated,
  effective-status filtered.
- `POST /invitations` — create (type-specific validation; returns
  `invitation_url` **once**).
- `GET /invitations/{id}` — detail for inviter or bound recipient.
- `POST /invitations/{id}/accept|decline|revoke` — recipient /
  inviter actions respectively; all server-authorized.

Public (`api/v1/public_invitations.py`, rate-limited):

- `GET /public/invitations/{token}` — landing info: masked inviter
  display name, type, purpose, status. No emails, IDs of accounts,
  or document titles beyond what the inviter chose to disclose.

Admin (`api/v1/admin_invitations.py`, `get_current_admin`):

- `GET /admin/invitations/overview` — counts by status + type.
- `GET /admin/invitations` — filters: type, status, query (email/id
  substring), pagination.
- `GET /admin/invitations/{id}` — detail + recent audit events.
- `POST /admin/invitations/{id}/revoke` — pending platform only;
  audited. Admins cannot accept on behalf of users.

All errors use the `{"error":{"code","message","details"}}` envelope.

## 9. Notifications (Phase D)

`notify_invitation_*` helpers emit `account` notifications:

- created → recipient account (when bound)
- accepted → inviter
- declined → inviter
- revoked → recipient (when bound)

Bodies contain type/target labels and an `invitation_id`
navigation reference — **never** the token. Users cannot use
notification metadata to reach another account's invitations because
every lookup re-checks `recipient_user_id`/`inviter_user_id`.

## 10. Development email

Invitation creation enqueues a development outbox event
(`invitation.created`) with recipient email, type and expiry — the
invitation URL is deliberately **not** persisted in the outbox so a
leaked outbox cannot mint access. Production delivery needs a real
provider plus a decision on whether to include the link (or a
short-lived redeem code) in the email body.

## 11. Desktop — Invitations app

`core/connected/invitations.py` facade + ~60 lines of typed client
methods; `ui/invitations_window.py` registered in `app_registry`:

- **Received**: pending list with inviter/purpose/expiry; Accept /
  Decline with confirmation dialogs.
- **Sent**: own invitations with status + expiry; Revoke for pending.
- **Create**: type picker (platform / document_share), recipient
  email, optional existing-account binding, owned-document picker
  (from Share service), viewer/editor permission, expiry date;
  created URL shown once and copied to clipboard.
- Offline: `OfflineError` mapped to the standard offline message; the
  app remains usable — all calls run on worker threads and marshal
  results via `window.after(0, ...)`.

## 12. Browser landing — `/i/{token}`

`backend/app/static/invite.html` — self-contained page (same visual
language as `share.html`): fetches `GET /api/v1/public/invitations/{token}`,
renders state-specific views (valid / expired / revoked / accepted /
declined / invalid / sign-in required / register). For `platform`
invites it embeds the registration form (username, display name, age,
password, email prefilled+locked to the bound address) posting to the
normal `/api/v1/auth/register` with `invitation_token`; for existing
accounts it offers sign-in then accept. Mobile-friendly single-column
layout. No framework, no build step.

## 13. Owner Console — Invitations tab

`ui/owner_invitations.py` + `admin_invitations` service: overview
cards (total/pending/accepted/declined/expired/revoked), type+status
filters, email/ID search, paginated list, detail dialog with masked
recipient, inviter name, target reference, requested permission and
the last audit events. Pending **platform** invitations can be revoked
after confirmation; every action is audit-logged server-side. A
privacy note reminds admins that tokens are never exposed and admins
cannot accept on behalf of users.

## 14. Abuse prevention

| Control | Implementation |
|---|---|
| Per-account creation rate | `rate_limit_invitation_create_per_minute` (default 10) on POST /invitations |
| Token-guess rate | `rate_limit_invitation_view_per_minute` (default 60) on public endpoint |
| Duplicate pending | unique logical check at creation (`duplicate_pending`) |
| Expiry bounds | `invitation_default_ttl_hours` (168) / `invitation_max_ttl_hours` (720); past/future rejected |
| Self-invite | rejected (`invalid_recipient`) |
| Suspended/deleted recipient | rejected at create and accept |
| Suspended inviter | `suspended` accounts blocked by `get_current_auth` upstream |
| Global kill-switch | `invitations_enabled` setting disables creation |
| Registration bypass | per-token, email-bound, platform-type only |

## 15. Membership extension points

- `InvitationType` is a controlled enum — add a value + a branch in
  `create_invitation`/`_precheck_grant`/`_apply_grant` to support a new
  resource without touching lifecycle, API or UI scaffolding.
- `target_type`/`target_id` are typed strings (`document`, future
  `workspace`, `project`, `group`) with `InvitationTargetType`.
- `metadata_json` carries non-sensitive context per type.
- `InvitationEvent` is generic — new grant types reuse the same audit
  stream.
- `DocumentShare.source='invitation'` shows the provenance pattern to
  copy for future membership grants.

## 16. Security model summary

- All authorization server-side; no client-supplied IDs trusted.
- Admin and user tokens remain mutually exclusive (`AdminContext` vs
  `AuthContext` deps, separate secrets).
- Admin cannot bypass recipient identity — admin endpoints expose no
  accept path at all.
- Raw tokens never appear in responses (except the one-time create
  payload), logs, outbox records, notifications or audit events.
- Atomic claim prevents double-accept; conditional UPDATE prevents
  concurrent duplicate grants.
- Generic public errors prevent account/resource enumeration.

## 17. Operational limitations

- `expire_due` exists but no scheduler invokes it; expiry is enforced
  lazily on every read/mutation, so correctness does not depend on the
  sweep.
- Development outbox only — no real email delivery.
- Browser landing supports registration + sign-in + accept; no
  decline-from-browser in v1 (decline is available in the desktop app
  and API).
- GUI windows are import/service-tested; manual smoke recommended.
- No per-IP rate limiting beyond the per-token view limiter.

## 18. Configuration

| Setting | Default | Purpose |
|---|---|---|
| `invitations_enabled` | true | global kill-switch |
| `invitation_default_ttl_hours` | 168 | default expiry |
| `invitation_max_ttl_hours` | 720 | maximum allowed expiry |
| `invitation_public_base_url` | derived | base for `/i/{token}` links |
| `rate_limit_invitation_create_per_minute` | 10 | creation limit |
| `rate_limit_invitation_view_per_minute` | 60 | public lookup limit |
