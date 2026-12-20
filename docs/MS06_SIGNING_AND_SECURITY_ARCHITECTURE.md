# MS-06 — Signing & Security Architecture

Design only. No keys generated, no signing performed.

## Signing domains — keep strictly separated

| Domain | Mechanism | Key custody | Status |
|---|---|---|---|
| GitHub release integrity | Ed25519 manifest signature | offline owner machine only (`tools/sign_manifest.py`) | PROVEN design |
| GitHub artifact checksums | SHA256 per artifact | CI-generated | PROVEN |
| MSIX package identity | Store signing (Microsoft-managed cert) | Partner Center — no local private key | future |
| MSIX test signing | self-signed test cert | isolated test env only, destroyed after | MS-04 practice |
| Executable Authenticode | code-signing cert (optional) | TBD — owner decision | NOT PRESENT |

## GitHub path (existing — preserve)

- Private Ed25519 key: offline, owner-held, never in repo/CI/artifacts.
- Public key embedded: `updater/integrity.py::OFFICIAL_RELEASE_PUBLIC_KEY`.
- Rotation procedure documented in `docs/release_pipeline.md`:
  rotate keypair → update embedded pubkey → ship build → then sign
  manifests with new key. Order matters; document in runbook.
- CI (`release.yml`) has `contents: read` only, zero secrets — correct.

## MSIX / Store path

- **Store signing:** Microsoft re-signs the MSIX with a Store-managed
  certificate at ingestion — developer does NOT need (and cannot use)
  a private signing key for Store packages. VERIFIED via official docs
  (Store submission flow).
- **Package identity:** manifest `Publisher` must equal the Partner
  Center publisher identity string — obtain from account [OWNER].
- **Test signing:** only inside authorized isolated environment;
  cert lifecycle per `MS042_CERTIFICATE_LIFECYCLE.md`; destroy after.
- Never reuse the Ed25519 release key for Authenticode or vice versa.

## Authenticode (optional, owner decision)

- Current state: no exe/installer signing → SmartScreen warnings for
  GitHub installs.
- Options: (a) accept warnings (free); (b) buy OV/EV cert (~€200–400/yr,
  EV gives instant SmartScreen reputation); (c) Azure Trusted Signing
  service (~$9.99/mo-ish, needs identity validation).
- Store packages don't need Authenticode (Store signature covers).
- DECISION NEEDED: whether GitHub-channel SmartScreen friction is
  acceptable for v1.

## CI identity & credentials

- GitHub Actions: keep `contents: read`; any future publish step uses
  minimal `contents: write` scoped to release job only.
- Store automation (future): `msstore` CLI auth via Entra app
  registration — client secret or certificate; store in GitHub
  **environment secrets** with required reviewers; NEVER in repo.
  Scope: Manager role minimum (per official GitHub Actions doc).
- Principle: automation identity ≠ owner identity; publish actions
  remain owner-gated (see MS06_OWNER_CONSOLE_RELEASE_GATES).

## Key management rules (binding)

- No private keys in repo, CI secrets beyond scoped tokens, chat, or
  artifacts.
- No long-lived broad tokens when narrower auth exists (Entra
  certificate auth preferred over client secret where supported).
- Compromise procedure: revoke Entra secret/cert → rotate Ed25519
  (full procedure above) → audit `release_events` log → notify.
- Recovery: manifests are append-only history; a bad signed manifest
  is superseded by a new signed version — never edit history.

## Verified vs to-verify

- VERIFIED: Ed25519 flow, offline signing, HTTPS enforcement,
  no-secrets CI, Store re-signing model.
- TO VERIFY at implementation: exact Entra permission set for
  msstore CLI in CI; whether GitHub environment protection rules
  suffice for owner-gate; Authenticode option costs.
