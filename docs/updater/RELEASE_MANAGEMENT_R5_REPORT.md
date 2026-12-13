# MarwanaOS Release Management — Phase R5 Final Report

## Executive summary

R5 delivers the production-readiness foundation: a typed identity model
reusing the Connected account session, an explicit authorization policy,
a memory-only credential boundary, the `installer_assets[]` manifest
schema (compatibility proven, implemented), and a native Release Manager
UI over a shared service layer. **Live publication remains DISABLED —
nothing in R5 can publish, and no production capability is claimed.**

## Initial audit findings (§3)

1. **Verified local identity?** Yes — `core/connected` has a real
   authenticated session (`AccountSession` + DPAPI credential store +
   `account_auth` service). Stable subject ids exist in `session.user`.
2. **Connected identity reusable?** Yes, read-only — subject id +
   auth status + expiry, no token exposure.
3. **Authenticated or display name?** Authenticated (token session);
   display name alone never yields a subject id (test-proven).
4. **Approval ↔ account id?** Now bound via `approver_identity`.
5. **Credential protection?** DPAPI store exists for session tokens;
   release credentials get a separate memory-only abstraction.
6. **GCM reuse?** Read path already uses `GitCredentialManagerProvider`;
   write-scoped acquisition honestly deferred.
7–9. **Manifest unknown-field behavior?** `from_dict` ignores unknown
   keys; signature canonicalization is symmetric → `installer_assets`
   is backward compatible (test-proven incl. signature round-trip).
10–12. **UI architecture?** CTk windows + `register_window` +
   `window.after` worker pattern + `ui.design` tokens + `tr()` i18n —
   Release Manager follows it exactly via a service layer.

## Architecture changes (all additive)

- `core/release_identity.py` — ReleaseIdentity, providers, assurance.
- `core/release_authorization.py` — Permission enum + policy engine.
- `core/release_credentials.py` — scopes, CredentialGrant, providers.
- `core/release_manager_service.py` — typed façade (UI + future CLI).
- `core/release_approval.py` — additive `approver_identity` field.
- `core/release_events.py` — additive `remove_sink`.
- `core/release_manifesting.py` — `installer_assets` builder.
- `updater/manifest.py` — `InstallerAsset` + optional field parsing.
- `ui/release_manager_window.py` + `core/app_registry.py` entry.
- `locales/{nl,en}.json` — 90 `rm.*` keys each.
- `tools/test_release_r5.py` (37 tests), manifest-pipeline test updated
  for the now-known field.

## Identity integration results

Connected provider verified with fake sessions: VERIFIED/FRESH_SESSION
for valid tokens, EXPIRED/STALE for expired, MISSING for signed-out or
subject-less profiles. `require_verified_identity` raises for local
identity. Approval binding stores subject_id + provider + status +
assurance — never tokens.

## Authorization policy

10 distinct permissions; APPROVE/REVOKE are verified-only when
`require_verified_approval=True` (production mode, currently OFF by
default — documented). Preparation ≠ approval. Freshness window 900s.
Two-person rule designed-for but not imposed (single-user model).

## Credential handling

`CredentialGrant` is memory-only: `use()` once, redacted repr, no
serialization, expiry enforced. Default provider reports write creds
UNAVAILABLE — no write token can be acquired in R5. Minimum scopes
documented (UPLOAD_ASSETS, PUBLISH_RELEASE, MANIFEST_WRITE,
READ_METADATA).

## Manifest compatibility results

- Old manifest (no field) → parses, `installer_assets == ()`.
- New manifest (with field) → parses into `InstallerAsset` tuple.
- Old client + new manifest → unknown field ignored, assets selection
  unchanged, signature still verifies (symmetric canonicalization).
- Malformed installer entries (unsafe filename, http URL, bad sha) →
  ManifestError.
- Installer can never enter `assets[]` selection (`asset_for` unaffected).

## UI implementation summary

8 sections + workflow sidebar; LIVE DISABLED badge; approval with
approver-id + digest-echo; simulation via R4 engine (sim-remote only);
read-only recovery assessment; config view shows credential/live status
without secrets. All domain calls through `ReleaseManagerService` on
threads; EventBus-driven refresh; `remove_sink` cleanup on close.

## Test results (all executed)

| Suite | Result |
|---|---|
| tools/test_release_r5.py | 37/37 OK |
| tools/test_manifest_pipeline.py | 28/28 OK |
| test_release_execution.py / _cli.py | 22 + 5 OK |
| test_release_approval.py / candidate / plan / gates / state | all OK |
| test_release_signing.py / update_foundation / update_status / update_engine | all OK |
| test_auto_update_runtime.py | 23 OK (requires PYTHONPATH=. — pre-existing) |

## §16 answers

1. **Approval identity?** `local-unverified` today; Connected verified
   identity bound when available (`approver_identity.subject_id`).
2. **Verification?** Existing Connected session — token validity +
   subject id; freshness via session expiry.
3. **Unverified approve production release?** Not when
   `require_verified_approval=True`; in dev default it is allowed but
   honestly stamped — never represented as verified.
4. **Permissions separated?** Yes — 10 typed permissions; approve ≠
   prepare; verified-only set enforced by policy.
5. **Credentials protected?** Memory-only grants, redacted, no
   persistence/logging/serialization; DPAPI session store untouched.
6. **Future GitHub permissions?** Documented granular scopes —
   release-assets write, release publish, manifest write, metadata read.
7. **Historical manifests tested?** Yes — pipeline suite + new compat
   tests; beta fixtures untouched.
8. **Old clients parse new schema?** Yes — proven by tests.
9. **installer_assets implemented?** YES — optional, validated,
   backward compatible; emission into generated manifests deferred.
10. **UI sections?** Overview, Preparation, Validation, Approval,
    Simulation, History, Recovery, Configuration.
11. **UI uses domain services?** Yes — `ReleaseManagerService` only.
12. **UI bypass gates?** No — service enforces gates + authorization.
13. **UI invoke live?** No — no live path exists anywhere.
14. **Production credentials?** None accessed.
15. **Production private key?** No — temp Ed25519 keys in tests only.
16. **GitHub writes?** None.
17. **R1–R4 contracts preserved?** Yes — all regression suites green;
    one test fixture updated because `installer_assets` became a known
    field (intent preserved, documented).

## Known limitations

- Verified-approval enforcement is OFF by default (policy flag exists).
- No step-up re-auth; freshness = session expiry.
- `installer_assets` parsed but not yet emitted by the transaction's
  manifest stage.
- UI functional but not visually polished beyond glass tokens.

## R6 recommendation

Only after explicit approval: (a) enable verified-approval policy against
a live Connected backend, (b) step-up auth, (c) write-scoped credential
provider + live adapter behind LiveCapability, (d) emit installer_assets
in manifests + installer download UX, (e) first authorized real
publication runbook. **R5 approval ≠ publication permission.**
