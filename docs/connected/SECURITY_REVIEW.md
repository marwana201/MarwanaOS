# Security Review — Phase B (local development)

Threat-model pass over the Phase B implementation. Scope: the backend
(`backend/`) and desktop package (`core/connected/`). This is a
local-development foundation — TLS and production hardening are future
work, noted where relevant.

## Controls implemented

| Threat | Control |
|--------|---------|
| Password disclosure | Argon2id (OWASP params, configurable); plaintext never stored, logged, or returned |
| Token theft (server side) | Refresh tokens stored only as SHA-256; access JWTs are short-lived (15 min) and stateless |
| Refresh-token reuse | Rotation on every use; presenting a rotated/revoked token revokes the whole session family (`token_reuse`) |
| Account enumeration | Uniform `invalid_credentials` on login; dummy Argon2id verify for unknown emails; uniform responses on verify/reset request endpoints |
| Brute force | Per-IP rate limits: login 5/min, register 10/h, refresh 30/min → 429 + `Retry-After` |
| Unauthorized session access | Every authenticated endpoint resolves identity from the verified JWT (`sub`/`sid`); session must be unrevoked & unexpired |
| User-ID manipulation | No user id is ever accepted from the client; `me`, sessions, password change all derive from the token |
| Privilege escalation | No roles/claims are client-supplied; admin surfaces don't exist yet; local Owner is a separate system |
| SQL injection | SQLAlchemy ORM + bound parameters only; no raw SQL in app code |
| Unsafe input | Pydantic schemas validate every request; email normalized; lengths capped (password ≤128) |
| Sensitive logging | Auth events record action/ip_hash/user_agent only — never passwords, tokens, or token hashes of live tokens |
| Token exposure in dev | Dev outbox gated behind `MARWANA_DEV_MODE`; reset/verify tokens never in API responses or prod logs |

## Desktop credential protection

- Refresh/access tokens persist via `CredentialStore` — on Windows,
  DPAPI (`CryptProtectData`) through `DpapiFileStore`; a
  `MemoryCredentialStore` exists for tests/unsupported platforms.
- No tokens in plaintext JSON settings.
- Session restore is best-effort: offline → session preserved, app
  unaffected.

## Honest limitations / remaining risks

1. **Transport**: local dev runs plain HTTP on localhost. TLS is not
   terminated here — production needs HTTPS (documented, not claimed).
2. **JWT algorithm**: HS256 symmetric secret. Fine for single-service
   dev; multi-service/production should move to asymmetric (ES256/EdDSA)
   so verifiers don't need the signing secret.
3. **Rate limiter** is in-memory per process — resets on restart and
   doesn't coordinate across workers. Sufficient for dev; use a shared
   store (Redis) later.
4. **IP hashing** uses SHA-256 of the IP — deterministic, so IPs are
   correlatable across events. Acceptable for dev audit; consider
   keyed hashing later.
5. **Dev outbox** contains live reset/verify tokens by design — never
   enable `MARWANA_DEV_MODE` outside local dev.
6. **No MFA, no device attestation, no anomaly detection** — Phase C+.
7. **Account deletion / GDPR export** not implemented (documented in
   proposal docs; schema already supports `status`/`deleted_at`-style
   extension).
8. **Timing**: login does one Argon2id verify for known users and a
   dummy verify for unknown — equalized. Other endpoints may still leak
   minor timing; low risk locally.
9. **`is_production_like`** warns on insecure defaults but does not
   refuse to start — deliberate for dev ergonomics.

## Data separation

Owner data stays in local files under the desktop profile; account data
stays in the backend DB. No endpoint lets an account read Owner data,
and no Owner credential is ever transmitted. Workspace roles (future)
will be authorized server-side per request.
