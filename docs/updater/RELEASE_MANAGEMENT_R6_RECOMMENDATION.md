# Release Management R6 — Recommendation

Companion to `RELEASE_MANAGEMENT_R5_INDEPENDENT_AUDIT.md` (verdict: PASS WITH WARNINGS).
This is a proposal only — **R6 is not approved and must not be implemented without explicit owner sign-off.**
Live publication remains disabled throughout.

## Recommended work packages

### WP-R6-1 — Close the CLI authorization bypass (F-01) — RECOMMENDED, 1.0.0-relevant

- Route `tools/release_manager.py` `approve`/`reject`/`revoke` through `ReleaseAuthorizationPolicy`
  (via the service or an equivalent policy hook in `create_decision` callers).
- Bind `approver_identity` for CLI approvals using `LocalIdentityProvider` (honest
  `local-unverified`) so CLI records carry the same audit fields as service records.
- Align the free-text `approver` field with the bound identity display name where practical (F-05).
- **Dependencies:** none. **Order:** first — it is the only finding that undermines a stated R5
  boundary claim.

### WP-R6-2 — RM window lifecycle + negative-test hardening (F-02, F-04) — RECOMMENDED, 1.0.0-relevant

- Bind `<Destroy>` (in addition to `WM_DELETE_WINDOW`) so programmatic destroy sets `_closed` and
  releases the EventBus sink — consistent with the S5 lifecycle pattern.
- Add negative tests: `LivePublicationAdapter` construction always raises; approval rejected for
  missing/stale/unverified identity under `require_verified_approval=True`; service-boundary denial
  tests; RM window destroy cleanup test.
- Add a verified-policy end-to-end test using an injected *test-only* verified provider (never shipped
  as a production identity source).
- **Dependencies:** none. **Order:** second; independent of WP-R6-1 but naturally same phase.

### WP-R6-3 — Installer asset transaction emission (F-03) — CONDITIONAL

- Emit `installer_assets[]` in `_stage_manifest_sign` from `plan.installer` metadata (filename,
  sha256, size, arch, URL per existing asset-URL convention); keep strictly separate from `assets[]`.
- Add transaction-level tests; re-run manifest pipeline for old-client compat.
- **Gate:** include only if the owner confirms installer-download metadata belongs in the 1.0.0
  release manifest. Otherwise defer to the publishing milestone.
- **Dependencies:** owner decision on manifest scope. **Order:** third, optional.

## Deferred candidates (explicit non-goals for R6)

| Candidate | Why deferred | Revisit when |
|---|---|---|
| R6-A verified-approval enforcement | No real verified identity source exists; Connected production backend undecided. A mock/local "verified" provider is prohibited. | Owner approves Connected backend + production approval policy. |
| R6-B two-person approval | Meaningless without real distinct identities (R6-A dependency). | Same as R6-A, plus policy defining preparer/approver separation. |
| R6-D write credential provider | No secrets-management infrastructure or authorized credential model in repo; must not be invented. | Infrastructure + security model approved by owner. |
| Any live publication | Structurally disabled; out of scope by mandate. | Separate authorized phase with LiveCapability + credentials + policy. |

## Required implementation order

1. WP-R6-1 (bypass closure) — smallest, highest-value, unblocks future policy work.
2. WP-R6-2 (lifecycle + negative tests) — parallel-safe with WP-R6-1.
3. WP-R6-3 (emission) — only if owner gate passes; additive and independent.

## Acceptance criteria

- **WP-R6-1:** CLI approve/reject/revoke cannot create a decision that the policy would deny; CLI
  approval records contain a non-empty `approver_identity` marked `local-unverified`; new negative
  tests prove denial under enforced policy; all existing release suites still pass.
- **WP-R6-2:** programmatic `destroy()` leaves zero registered sinks and zero pending `after()`
  callbacks; explicit test asserts live-adapter construction raises; verified-policy e2e test passes
  with injected test provider; no regression in `test_release_r5.py` (37) or manifest pipeline (28).
- **WP-R6-3:** signed manifest contains valid `installer_assets[]` entries; `assets[]` unchanged;
  old-schema clients still parse (field ignored); malformed installer metadata fails the stage
  safely; transaction tests pass.

## Required tests (new)

- CLI-path policy enforcement + identity binding tests.
- `LivePublicationAdapter` unconditional-rejection test.
- Verified-policy negative matrix (missing/stale/unverified identity) and positive e2e (test provider).
- RM window destroy-path cleanup test.
- Transaction emission tests for `installer_assets[]` (valid, malformed, absent).

## Independent verification requirements

- Fresh runs of `test_release_r5.py`, `test_manifest_pipeline.py`, plus R1–R4 release suites and
  `test_auto_update_runtime` (with documented `PYTHONPATH`) after R6.
- Re-audit of the authorization boundary: grep for any remaining `create_decision` callers bypassing
  policy.
- Re-verification of the four live-publication boundaries after changes.
- `py_compile` clean on all touched files.

## Stable 1.0.0 vs future publishing classification

- **1.0.0 (Objective A):** WP-R6-1, WP-R6-2 — local release-management correctness and audit-trail
  integrity. WP-R6-3 only if installer metadata ships in the 1.0.0 manifest.
- **Future publishing (Objective B):** R6-A, R6-B, R6-D, live publication — all deferred pending owner
  infrastructure decisions; none block a stable 1.0.0 that keeps live publication disabled.

## Questions requiring explicit owner approval

1. **Approve R6 scope as recommended** (WP-R6-1 + WP-R6-2 mandatory; WP-R6-3 conditional)?
2. **Should `installer_assets[]` be emitted in the 1.0.0 manifest?** (gates WP-R6-3)
3. **Connected production backend decision** — timeline/scope for a real verified identity source
   (unblocks future R6-A/R6-B).
4. **Two-person approval policy** — is it required before the first production publish, or can it
   follow? (informs future R6-B priority)
5. **Credential/secrets infrastructure** — is any authorized model planned, or should write-provider
   work remain frozen? (confirms R6-D stays deferred)

---

*Prepared as audit/planning deliverable only. No implementation authorized. Live publication remains
disabled.*
