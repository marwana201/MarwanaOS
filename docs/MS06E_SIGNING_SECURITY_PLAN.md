# MS-06e — Test-Signing Security Plan (Workstream E)

READ-ONLY plan. NO certificates or keys generated or installed.

## What authorization is required (G4)

Owner authorization to:
1. Generate a TEST code-signing certificate (self-signed, test-only).
2. Trust that certificate ONLY inside the isolated test environment.
3. Sign test `.msix` packages for Tier-3 validation.

Explicitly NOT authorized: Store signing, real publisher certs,
trusting anything on the daily device.

## Key generation & storage

| Item | Plan |
|---|---|
| Key type | Self-signed code-signing cert (RSA 2048+, test-only EKU) |
| Generation location | **Inside the CI runner / isolated env ONLY** — never on the daily machine |
| Private key storage | CI runner ephemeral filesystem or GitHub Actions secret (short-lived); NEVER committed, NEVER in repo |
| Public cert | May be committed to `assets/msix/test-cert.cer` for documentation — public half only, no security risk |
| Lifetime | Short (e.g. 30-90 days); regenerated per test cycle; old test certs distrusted+deleted |

## Trust isolation

- `certutil -addstore TrustedPeople` (or `Root`) executed ONLY inside
  the ephemeral runner/VM — the trust dies with the machine.
- Daily device: NEVER runs the trust command. Guard: the workflow
  itself asserts it's on a runner (`$env:GITHUB_ACTIONS`) before any
  cert operation; no local fallback path exists.
- Test cert subject clearly marked: `CN=MarwanaOS TEST SIGNING ONLY -
  NOT FOR DISTRIBUTION`.

## Certificate lifecycle & cleanup

1. Generate in runner → sign package → install → test → job ends.
2. Runner destroyed → cert+trust vanish automatically.
3. For any persistent test VM (if owner later approves one): explicit
   cleanup step removes cert from TrustedPeople + deletes PFX.
4. Accidental-trust prevention: no script may run `certutil -addstore`
   outside `$env:GITHUB_ACTIONS` guard; signing keys never leave the
   ephemeral env; audit log of every signing operation.

## Relationship to Store signing

Store submission packages are signed by MICROSOFT after Partner Center
submission — the test cert is ONLY for pre-submission Tier-3
validation and must never ship. `msix_build.py` should refuse to sign
with a test cert for release artifacts (future guard, documented).

## Blocking findings: NONE — plan is sound; execution awaits G3 path
approval + this G4 authorization.
