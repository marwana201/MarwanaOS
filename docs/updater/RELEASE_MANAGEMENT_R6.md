# MarwanaOS Release Management — Phase R6

**Final production-readiness engineering. SIMULATED ONLY. Live publication:
DISABLED.**

R6 builds on the R1–R5 architecture without restarting it. It enforces the
security policies R5 designed, completes the installer-asset pipeline R5
only parsed, audits the publication/credential boundary, and produces an
evidence-based readiness verdict.

---

## 1. R6 architecture

```
UI (release_manager_window)  ─┐
CLI (tools/release_manager)  ─┼─► ReleaseManagerService ─► domain modules
Tests / scripts              ─┘        │  (single enforcement boundary)
                                       ▼
   identity ─ authorization(policy) ─ approval ─ candidate/integrity
                                       │
                    publication plan ──┴──► PublicationTransaction (8 stages)
                                       │         │
                                       │    SimulationPublicationClient  (only executable adapter)
                                       │    LivePublicationAdapter        (unconstructable — raises)
                                       ▼
                              append-only journals (workspace)
```

All state-changing operations pass through `ReleaseManagerService`, which
evaluates the typed `ReleasePolicyConfig` + `ReleaseIdentity` before any
domain call. UI and CLI contain no independent security logic.

## 2. Production identity policy

`core/release_identity.py` provides three provider paths, selected by
`identity_provider_for_policy(policy, injected)`:

- **injected provider** — explicit test/embedding seam, always wins.
- **production-readiness mode** — `strict_identity_provider()` uses only
  `ConnectedAccountProvider`; `LocalIdentityProvider` is never selected.
- **development/test mode** — `default_identity_provider()` may fall back
  to `local-unverified`, stamped honestly on every record.

`ConnectedAccountProvider` is read-only over the existing Connected
session; there is no second login system.

## 3. Fail-closed enforcement

In `PRODUCTION_READINESS` mode:

- Identity provider unavailable → `AuthStatus.MISSING` → every permission
  check denied with a typed `AuthorizationDecision` (`allowed=False`).
- Authenticated but lacking permission → denied, never downgraded.
- Expired session (`expires_in <= 0` or stale beyond
  `approval_freshness_seconds`) → denied until fresh verification.
- No code path substitutes `local-unverified` when the strict provider
  returns MISSING.

## 4. Authorization matrix

`ReleaseAuthorizationPolicy.check(identity, permission)`:

| Permission | Dev/Test | Production-readiness |
|---|---|---|
| VIEW_RELEASES | any non-missing identity | verified or local? — **verified-only set applies to APPROVE/REVOKE; view ops still require non-missing identity** |
| PREPARE_RELEASE, RUN_VALIDATION, REJECT_RELEASE, RUN_SIMULATION, INSPECT_RECOVERY, MANAGE_RELEASE_CONFIGURATION | non-missing identity | same (non-missing) |
| APPROVE_RELEASE, REVOKE_APPROVAL | allowed, stamped `local-unverified` | **verified + fresh identity required** |

Enforced at `ReleaseManagerService.decide/require/...` — the domain-service
boundary — so UI, CLI and direct service calls share identical checks.
CLI exposes `--policy-mode` (global flag) selecting the same policy.

## 5. Two-person approval decision

**Deferred — documented limitation.** The approval store is a single
latest-decision model (`create_decision` rejects a second decision for the
same candidate digest), and genuine distinct verified users cannot be
fabricated: there is no live Connected backend issuing two independent
verified subjects in this environment. `ReleasePolicyConfig.required_approvals`
and `ReleaseAuthorizationPolicy.required_approvals` remain in the typed
policy (digest-bound, versioned) so the capability is reserved without a
fake second approver. Scenario F is marked deferred with this evidence.

## 6. Approval lifecycle

Unchanged append-only R3 model, now authorization-bound:

- `create_decision` records `approver_identity` (R5) **and**
  `authorization` binding: permission, policy_version
  (`r6-authorization-v1`), policy_digest, mode,
  require_verified_approval — all secret-free.
- Statuses: NONE → VALID → CONSUMED / REJECTED / REVOKED / INVALIDATED.
- Consumption is single-use via `ConsumptionStore` + execution journal;
  a consumed approval cannot be re-executed after restart (tested in R4
  suite, re-verified in R6).
- Candidate/artifact change → new digest → old approval INVALIDATED;
  execution blocked (Scenario G/H tests).
- Old R3 records remain readable; unverified approvals are never
  retroactively upgraded.

## 7. Credential architecture

`core/release_credentials.py`:

- `CredentialGrant` — memory-only frozen dataclass; **no `to_dict`, no
  serialization path**; `repr` redacts the token.
- `CredentialScope`: READ_METADATA, UPLOAD_ASSETS, PUBLISH_RELEASE,
  MANIFEST_WRITE.
- `CredentialBroker(provider)` — `acquire(scope)` returns a grant or
  `None`; `acquire_for_publication()` requires **all** publication scopes
  and raises `InsufficientScopeError` listing `missing-scopes`; unknown
  scope strings rejected.
- `default_credential_provider()` → unavailable write provider (honest).
- `MemoryCredentialProvider` exists for tests only.
- `broker.status()` exposes provider name, granted scopes, expiry,
  availability — never token material.
- Journals, workflow state, decisions and UI strings contain no tokens
  (verified by `TestSecretHygieneAndIsolation`).

## 8. Installer asset pipeline (R6B)

Roles are separated at discovery (`artifact_validator` /
`release_candidate`): `installer` role (`MarwanaOS-Setup-*.exe`, validated
by `validate_installer`) never enters `assets[]` / app packages.

End-to-end flow:

1. **Discovery** → `installers` inventory entries (filename, arch, size,
   sha256) in candidate payload `installers[]`; `installer` kept as first
   entry for backward compatibility.
2. **Candidate identity** — `installers[]` is part of the canonical
   payload → any installer change alters `candidate.digest` and
   `artifact_inventory_digest`.
3. **Integrity gates** — `verify_manifest_candidate` cross-checks emitted
   `installer_assets[]` against the verified inventory (filename + sha256
   + size + arch + https URL).
4. **Manifest generation** — `release_manifesting.installer_asset_for_file`
   builds strict `InstallerAsset` dicts; orchestrator emits
   `installer_assets[]` into `manifest/updater_manifest.candidate.json`.
5. **Plan** — `PublicationPlan.installers` (+ `installer` primary);
   `build_publication_plan` receives them from the candidate.
6. **Transaction** — asset-upload stage uploads app packages **and**
   installers with stable `op_id`s (`execution_id|stage|kind|target`),
   remote size+sha256 verification, and reconciliation on uncertain
   outcomes; installers can never be selected as update packages
   (`ReleaseManifest.asset_for` ignores `installer_assets`).
7. **Manifest publish** — emitted manifest includes `installer_assets[]`
   built from the *verified* remote inventory; signature via existing
   Ed25519 canonical serializer; pinned public key untouched.

Old clients ignore the optional top-level field; signature
canonicalization is symmetric (R5 compatibility test retained).

## 9. Manifest generation

- `installer_assets[]` entries: `filename`, `url` (https), `sha256`
  (64-hex), `size_bytes` (int), `architecture`, `version`.
- Emitted only when installers exist; absent field otherwise → byte-
  compatible old behavior.
- Strict `updater.manifest.ReleaseManifest` validation rejects insecure
  URLs, bad hashes, unsafe filenames, duplicate identities.

## 10. Publication adapter boundaries

- `core/github_client.py` — strictly GET-only, unchanged.
- `SimulationPublicationClient` — the **only** executable adapter;
  models draft release, asset upload (app + installer), publish,
  manifest write, verification.
- `LivePublicationAdapter.__init__` requires a `LiveCapability` token
  **and** an `authorize_live()` grant, then **unconditionally raises** —
  no live implementation exists. `new_execution_request(mode=LIVE)`
  refuses; `LiveCapability` requires an explicit out-of-band token.
- `validate_api_path` allowlists only `/repos/{owner}/{repo}/releases…`
  endpoint shapes for any future adapter.
- No env var, config flag, CLI flag or UI path constructs a live adapter
  (Scenario L tests).

## 11. Transaction stage analysis

`PublicationTransaction` runs 8 stages via `PublicationExecutor`,
persisting after every stage:

| Stage | Preconditions | Side effects | Idempotency / recovery |
|---|---|---|---|
| preflight | valid request+approval binding | none | re-runnable |
| draft | preflight ok | `create_draft` (simulated remote) | reconcile by tag before retry |
| asset_upload | draft has release_id | upload each planned asset (app+installer), verify size+sha256 | per-asset `op_id`; completed ops skipped; unknown → reconcile |
| draft_verify | upload complete | read remote release+assets, compare inventory incl. installers | fails closed on mismatch |
| publish_release | draft verified | publish draft | reconcile published flag |
| manifest_sign | verified inventory | build+sign manifest (temp/provided signer) | deterministic payload |
| manifest_publish | signed manifest | write manifest remotely | reconcile before retry |
| final_verify | manifest published | re-read remote, verify manifest+assets+installers | fail → transaction FAILED |

A manifest is only emitted **after** `draft_verify` confirms the remote
inventory — it can never claim an unverified asset.

## 12. Failure handling

- Crash before/within stages → journal + `executions.jsonl` resume via
  `from_stage`; completed `op_id`s are never repeated.
- `RemoteResultUnknown` → operation marked UNKNOWN, transaction halts,
  `assess_publication` (recovery) reports the uncertain operation;
  **no blind retry** — reconciliation required first.
- Approval consumed on completion **or** remote-side-effect failure
  (single-use guarantee).
- Tampered artifact → `resolve_path` re-hashes before upload →
  `PublicationTransactionError`, execution blocked (Scenario H).

## 13. Recovery behavior

`core/release_recovery.assess_publication` is strictly read-only:
inspects journal + remote state, classifies each operation
(COMPLETED/FAILED/UNKNOWN/PENDING), recommends human action. It never
publishes, uploads, deletes, resumes, recreates or reuses approvals.

## 14. Audit trail guarantees

Append-only JSONL/file journals per workspace: workflow stages,
decisions (`decisions.jsonl`), executions (`executions.jsonl`),
transaction (`transaction.json` + per-op records), consumption store.
Records carry workflow/candidate/execution IDs, actor identity,
authorization decision + policy digest, op IDs, timestamps, state
transitions, error classes — **no secrets** (tested). Guarantee:
application-level append-only with hash-bound digests; **not** claimed
cryptographically immutable.

## 15. UI changes (R6)

`ui/release_manager_window.py` — minimal delta on R5:

- Candidate card now lists **all** `installers[]` (previously only the
  first `installer` entry).
- Identity status already renders `verified/unverified/missing/expired`
  via `ident.status.value` + color; approval status renders all
  ApprovalStatus values.
- Credential section shows provider/scopes/expiry/availability only.
- `SIMULATED — NO GITHUB CHANGES HAVE OCCURRED` and
  `LIVE PUBLICATION DISABLED` badges unchanged; no publish control added.

## 16. Test architecture

`tools/test_release_r6.py` — 56 tests:

- `TestPolicyModes` (6): mode resolution, weakening rejection, strict
  provider selection.
- `TestProductionReadinessEnforcement` (6): scenarios B/C/D/E — missing
  session, expired session, verified approval with policy binding,
  per-permission denial, CLI `--policy-mode` end-to-end.
- `TestInstallerPipeline` (6): candidate binding, digest invalidation,
  manifest emission + strict parse, simulated upload/verify of installer,
  tamper blocking, plan exposure.
- `TestCredentialBroker` (4): fail-closed default, scope completeness,
  unknown scope, token-free status.
- `TestSecretHygieneAndIsolation` (5): journal secret scan, grant repr
  redaction, env-var live isolation, no publish CLI command,
  post-approval invalidation blocking simulation.
- Pre-existing R6 WP tests (window lifecycle, live guards, CLI decision
  boundary, service authorization, single-read identity) — 33 tests —
  retained and green.

## 17. Security assumptions

- Connected session provider is the only verified-identity source;
  freshness window 900 s default.
- Signing keys: tests use ephemeral Ed25519 keys; production private key
  is never touched by code or tests.
- Simulation adapter is in-memory/remote-fake; no network writes exist
  in the codebase path.

## 18. Known limitations

- No live Connected backend → verified approval cannot be exercised
  against a real account in this environment (simulated sessions only).
- Write credential provider unavailable by design.
- Two-person approval deferred (single-decision store + no genuine
  second verified subject).
- Recovery is read-only; no automated remediation.
- Audit trail is append-only application logic, not a WORM store.

## 19. Deferred capabilities

- Live publication adapter (requires separate explicit authorization).
- Two-person approval (`required_approvals=2` reserved in policy).
- Production write-credential provider.
- Automated recovery actions.
