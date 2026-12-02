# Security & Privacy Design

Status: **Proposal.** Governs all MarwanaOS Connected components.
Existing controls (scrypt owner auth, Ed25519 update manifests, safe-zip
updater, atomic storage) are preserved and extended — never weakened.

---

## 1. Assets & threat summary

| Asset | Threats |
|-------|---------|
| Passwords | offline brute force, DB dump, credential stuffing |
| Sessions/tokens | theft, replay, fixation |
| Messages & documents | eavesdropping, unauthorized access, admin overreach |
| Invitations/share links | token leakage, replay, privilege escalation |
| Audit logs | tampering, deletion |
| Update/broadcast channel | forgery, rollback, MITM |
| Local files | other local users/processes reading `%LOCALAPPDATA%` |

## 2. Cryptography standards

| Purpose | Algorithm | Notes |
|---------|-----------|-------|
| Password hashing (platform) | **Argon2id** (m=64 MiB, t=3, p=1) | RFC 9106; upgrade path documented |
| Password hashing (local owner, existing) | scrypt N=16384,r=8,p=1 | keep; consider Argon2id migration in Phase A optional |
| Transport | TLS 1.2+ (1.3 preferred), valid certs | Caddy/managed; HSTS on web surfaces |
| Token hashing at rest | SHA-256 (high-entropy tokens) | refresh/invite/share tokens are random → plain SHA-256 suffices |
| JWT access tokens | EdDSA/ES256, 15 min | never store refresh tokens client-side plaintext |
| Link-share passwords | Argon2id hash server-side | same as account passwords |
| Update manifests | Ed25519 (existing) | embedded pubkey; extend pattern to broadcasts |
| Local credential storage | **Windows DPAPI** (CryptProtectData) | new: protects refresh tokens + future owner secrets |
| Blob integrity | SHA-256 content-addressing | verified client+server side |

## 3. Authentication & session security

- Refresh-token rotation with reuse detection → family revocation.
- Short-lived access tokens; `aud`/`iss` claims enforced.
- Login: uniform errors, rate limits (IP + account), progressive
  lockout, `login_events` recording (IP hashed, UA truncated).
- Optional TOTP MFA reserved in schema (Phase C+).
- Device binding: refresh token tied to device label; "sign out all
  devices" and per-device revoke in Security Center.
- Local owner sessions remain in-memory (restart = re-auth) — acceptable;
  persisted local sessions are a non-goal.

## 4. Authorization model

Single server-side choke point: `authorize(principal, resource, action)`.

- Roles: platform (`owner|admin|user`), workspace (`owner|admin|editor|
  viewer`), conversation (`owner|member`), share grants (rights bitmask).
- Default-deny; every endpoint declares required scope.
- No horizontal privilege: workspace owner ≠ platform admin; local owner
  ≠ anything server-side.
- Object-level checks (can this user read *this* conversation/share)
  always against membership/grant tables — never client-supplied IDs alone.

## 5. Audit integrity

- Server `audit_events`: append-only (no UPDATE/DELETE grants to app
  role), `seq` + `prev_hash` chain per day partition for tamper evidence,
  exported periodically.
- Local `owner_audit.json`: extend with same hash-chain + monthly
  rotation (Phase A); current 200-cap plaintext is a known weakness.
- Audit actions never contain secrets, message bodies, document
  contents, or full tokens (masked/logged-hash only).
- Admin reads of audit log are themselves audited.

## 6. Broadcast & update channel security

Current state: update manifests are Ed25519-signed (good); broadcast
`broadcasts.json` uses a **plain SHA-256 digest — forgeable**. Plan:

- Phase A (local, immediate): document the weakness; add retraction +
  warnings in console when feed signature is only a digest.
- Phase B (connected): broadcasts move to backend with Ed25519-signed
  payloads (reuse updater key infra: `tools/sign_manifest.py` pattern,
  embedded client pubkey). Git feed remains fallback, clearly marked
  "unverified channel" until retired.
- Never auto-execute broadcast content — they are notifications only
  (already true; keep it that way).

## 7. Privacy model

- **Data minimization:** collect handle, display name, email (only if
  provided/needed for recovery), content user chooses to share.
- **Private by default:** profiles `private` unless user opts out;
  conversation messages readable only by participants; owner has **no**
  content access (see CHAT.md §3).
- **Admin visibility:** metadata only — account status, security events,
  share/conversation existence, timestamps. Documented in a public
  privacy notice.
- **Lawful access:** no backdoor. Any future exception requires explicit
  policy, dual-control approval, audit + transparency report.
- **Retention:** notifications 90 d default; messages until deleted/
  account-deleted; audit 12+ months; blobs until share expiry/revocation
  + grace.
- **Deletion:** account deletion anonymizes PII; shared content authored
  by deleted users handled per policy (anonymize author, retain or purge
  content — decision D-9).
- **Backups:** encrypted at rest, access-controlled, tested restore —
  extends existing `core/backup.py` philosophy server-side.

## 8. Rate limiting & abuse

| Endpoint class | Limit (initial) |
|----------------|-----------------|
| auth login/register | 5/min/IP, 20/h/IP; account lockout 5 fails |
| messages send | 30/min/account, burst 10 |
| invitations create | 20/day/account |
| share link access | 60/min/IP + password attempts 5 → 15 min |
| blob upload | size caps + per-account storage quota (e.g. 2 GiB) |
| API global | per-token concurrency cap |

Limits live server-side (Redis/token-bucket or Postgres counters);
client-side limits are UX hints only.

## 9. Local machine security

- `%LOCALAPPDATA%\MarwanaOS\security\` files: recommend NTFS ACL
  hardening (user-only) — Phase A task; DPAPI for new credential files.
- No secrets in `marwanaos.json`, logs, crash dumps, or audit details.
- `core/logger.py` scrubbing: add redact patterns for tokens/passwords
  before Connected logging ships.

## 10. Web surface (Phase J) additions

- Share viewer: sandboxed rendering, CSP headers, no third-party JS,
  content-type sniffing protection, `Content-Disposition` for downloads.
- Invite landing: no PII before auth; token in URL fragment preferred
  over path where feasible.

## 11. Incident handling (design-level)

- Token compromise → revoke family/rotate; audit.
- Suspected admin overreach → suspend account server-side, preserve
  audit, review.
- Feed/signature compromise → kill-switch config disables channel,
  clients honor `min_client_version`/feature flags.
- Breach → rotation runbook: JWT keys, blob KEK, DB creds — documented
  before launch (RISKS §operations).

## 12. Compliance notes (informational, not legal advice)

- GDPR-aware design: data minimization, export (`GET /me/export`),
  deletion, breach notification path. Schools/teachers likely process
  student-adjacent data — workspace owners must be able to delete
  workspace content.
- No cookies beyond strictly-necessary session for web; no tracking.
