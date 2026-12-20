# MS-06 — Cost & Operational Model

Honest accounting; no invented free tiers. Prices indicative — verify
at purchase time.

## Options compared

| Option | One-time | Recurring | Accounts needed | Arch limits | Security risk |
|---|---|---|---|---|---|
| GitHub-hosted runners (`windows-latest` x64) | €0 | €0 within free minutes (public repo unlimited-ish; private = 2,000 min/mo free) | GitHub (exists) | x64 only; ARM64 runner = `windows-11-arm` preview | low — ephemeral VMs |
| Self-hosted runner on x64 test laptop | €0 hardware (already owned) | €0 | GitHub + machine dedication | native x64 | medium — persistent machine, needs hardening; also solves MS-04 packaged tests |
| Self-hosted on daily ARM64 laptop | €0 | €0 | same | ARM64 host; can run x64-under-Prism only | higher — daily machine, cert-trust prohibited anyway |
| Windows 11 Pro upgrade (daily laptop) | ~€145–259 | €0 | none | enables Sandbox | changes daily OS — previously rejected |
| Cloud Windows VM (Azure Win11 x64) | €0 | ~$0.20/h + disk ~$6–15/mo | Azure + **license eligibility gate** | x64 | medium — data leaves device |
| Microsoft Store tooling (msstore CLI, submission API) | €0 | €0 | Partner Center (free for individual; company terms vary) | n/a | creds in CI secrets |
| Ed25519 signing | €0 | €0 | none (existing) | n/a | key custody = owner machine |
| Authenticode cert (optional) | €0 | ~€200–400/yr (OV/EV) or ~$10/mo Azure Trusted Signing | CA account | n/a | private key in HSM/service |

## Recommended model (≈€0 recurring)

1. **CI builds/tests:** GitHub-hosted `windows-latest` — already in use,
   free within quota. Covers Tier-1 + Tier-2.
2. **Tier-3 packaged tests + optional self-hosted runner:** the
   dedicated x64 laptop (MS-04.2) — €0, solves both problems at once.
   Requires owner authorization (currently NOT authorized).
3. **Store automation:** msstore CLI on GitHub-hosted runner with
   Entra cert auth in environment secrets — €0.
4. **Signing:** existing offline Ed25519 — €0. Authenticode = optional
   paid upgrade; recommend deferring (SmartScreen friction acceptable
   for free app v1) — OWNER DECISION.
5. **Partner Center:** individual account — free (verify current terms;
   company accounts may differ).

## Operational costs beyond money

- Owner time: first manual Store submission (~hours), IARC questionnaire,
  legal entity setup, offline signing per release (~minutes).
- Maintenance: runner image drift, PyInstaller/Inno version pinning,
  key rotation cadence (annual recommended).

## What is NOT free (be honest)

- Native ARM64 validation later — needs ARM64 runner or device time.
- Store certification delays are a time cost, not money.
- If GitHub private-repo minutes exhaust → paid overage or self-host.

## Status

**GO** — €0 recurring achievable with GitHub-hosted CI + existing
offline signing; the only real dependency is authorizing the x64
test laptop for Tier-3/self-hosted duties.
