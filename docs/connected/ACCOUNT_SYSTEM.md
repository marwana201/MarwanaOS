# MarwanaOS Accounts

Status: **Proposal.** Depends on backend Identity + Authorization services
(`SYSTEM_ARCHITECTURE.md` §3) and the desktop `core/connected/auth/` layer.

---

## 1. Account types — explicit separation

| Type | Created by | Scope | Privileges |
|------|-----------|-------|------------|
| **Local Owner** | provisioning token on this install | one per install | Owner Console on this device only |
| **MarwanaOS Account** | self-registration or invitation | per user, cross-device | Connected features per grants |
| **Platform Admin/Owner** | granted server-side by existing platform owner | platform-wide | User management, broadcasts, security center |
| **Workspace roles** | workspace owner/admin | per workspace | view/edit/share/manage within workspace |

Hard rules:

- Local Owner ≠ platform admin. The local owner identity is **never** sent
  to the backend as proof of privilege.
- Registration never grants admin roles. Admin is a server-side grant,
  audit-logged, revocable.
- An account can exist with zero workspaces/shares — it still gets
  notifications and can be invited.

## 2. Registration

Fields: `handle` (unique, 3–30 chars `[a-z0-9._-]`), `display_name`,
`email` (optional but required for password recovery), `password`.

Flow:

```
Desktop/web → POST /v1/auth/register {handle, display_name, email?, password}
Server → validate, Argon2id hash, create account (status: pending_verification
        if email given, else active)
      → if email: send verification token (24 h, single-use, hashed at rest)
      → POST /v1/auth/verify {token}
Client → on success: auto-login → device credential issued
```

- Rate-limited per IP and per handle (enumeration resistance: identical
  response for existing handle, generic error).
- No account enumeration via timing-safe comparisons and uniform errors.
- Registration can also be **invite-gated** later (config flag
  `accounts.open_registration`) for a closed beta.

## 3. Authentication

- Passwords: **Argon2id** (RFC 9106 params, e.g. m=64 MiB, t=3, p=1) —
  upgrade path from the desktop's scrypt; never reversible.
- Sessions: short-lived **access JWT** (15 min, signed ES256/EdDSA) +
  **refresh token** (opaque, 30 d sliding, stored hashed server-side,
  rotation on every use, reuse detection → revoke family).
- Desktop stores the refresh token in a **DPAPI-protected** file under
  `%LOCALAPPDATA%\MarwanaOS\security\` (Windows CryptProtectData) —
  addresses the current plaintext-JSON gap for owner files too.
- Login lockout: progressive delay + temporary lock (5 attempts → 15 min),
  server-side and per-account+IP; mirrored client-side UX.
- Optional TOTP MFA in Phase C+ (field reserved in schema; not required v1).

## 4. Profile

`profiles` table: `account_id, handle, display_name, avatar_blob_id?,
bio, status(active|suspended|deleted), created_at, last_login_at`.

- Sensitive fields (email, last_login IP) are private by default.
- Avatar: small image blob via Content service, scanned for type/size.
- Profile visibility levels: `public | contacts | private` per field group.

## 5. Password & account recovery

- `POST /auth/password/forgot` → email token (1 h, single-use) or, without
  email, support/manual flow in early phases.
- `POST /auth/password/reset {token, new_password}` → revokes all sessions.
- Account deletion: `DELETE /me` → grace period (30 d) → anonymize
  (handle → `deleted_<id>`, PII purged, content per retention policy).
  Audit-logged. Local data on devices is the user's responsibility (shown
  in UI copy).

## 6. Desktop integration

- `core/connected/auth/client.py`: `register()`, `login()`, `refresh()`,
  `logout()`, `forgot/reset`, `delete_account()`.
- `core/connected/auth/session.py`: DPAPI credential store, in-memory
  access token, auto-refresh before expiry, `on_auth_error` → re-login UI.
- Sign-in UI: new "MarwanaOS Account" section in Settings (Phase B) —
  deliberately separate from the Owner Console gate.
- Signed-out state: Connected features show sign-in prompts; local apps
  unaffected.

## 7. Data model (logical)

```
accounts(id, handle UNIQUE, email_enc?, password_hash, status,
         mfa_enabled, created_at, updated_at, deleted_at)
credentials(refresh_hash, account_id, device_label, expires_at,
            rotated_from, revoked_at)
profiles(account_id PK/FK, display_name, avatar_blob_id, bio,
         visibility JSONB, updated_at)
email_tokens(id, account_id, kind[verify|reset], token_hash,
             expires_at, used_at)
login_events(id, account_id, ip_hash, user_agent, success, at,
             lockout_until)          -- feeds Security Center
```

`email_enc` = envelope-encrypted email (AES-256-GCM, server KEK) so the DB
dump alone doesn't expose addresses; or store hash + encrypted copy —
decision in `DATABASE_SCHEMA.md`.

## 8. Acceptance criteria (Phase B)

- Register → verify → login → refresh → logout round-trip on desktop.
- Wrong password ×5 → lockout; audit event written.
- Password reset via token works; all sessions revoked.
- Account deletion anonymizes row; login impossible afterwards.
- Full offline: app boots and all local apps work with backend down.
- No password/refresh token ever written to logs or plain JSON.
