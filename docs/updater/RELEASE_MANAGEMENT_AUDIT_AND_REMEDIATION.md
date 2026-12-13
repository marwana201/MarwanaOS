# MarwanaOS Release Management — Gecombineerd Audit- & Remediationrapport R1–R6

**Documenttype:** Samengevoegd eindrapport — Independent Audit +
Audit Remediation. Dit document vervangt geen van beide bronrapporten;
beide blijven als historische basis bewaard:

- Deel I: `RELEASE_MANAGEMENT_INDEPENDENT_AUDIT.md` (read-only audit)
- Deel II: `RELEASE_MANAGEMENT_AUDIT_REMEDIATION.md` (remediationronde)

**Status:** Audit = READY FOR FUTURE RELEASE PREPARATION ·
Remediation = REMEDIATION COMPLETED (F-05/F-08 open owner-beslissingen).

**Belangrijk:** dit rapport geeft GEEN toestemming voor code freeze,
live-publicatie of release. MarwanaOS 1.0.0 blijft één gezamenlijke
release na expliciete toestemming.

---

# DEEL I — Onafhankelijke audit (volledige tekst)

# Release Management — Independent Final Audit R1–R6

Read-only audit of the complete Release Management system (R1 foundations →
R6 production readiness). Claims verified against actual code, fresh local
test runs and repository evidence — not against phase reports. **No code was
modified; no release, build, publish or credential action was performed.**

Audit date context: branch `main` @ `6372ac0485fa0b1f2b8379c560f56a248dfa0957`.

---

## 1. Executive summary

The Release Management system is a coherent, layered, fail-closed pipeline:
config → isolated workspace → read-only source inspection → artifact
discovery/validation → immutable candidate identity → 12 integrity gates →
digest-bound append-only approval → passive publication plan → simulated
8-stage transaction → read-only recovery. Live publication is disabled by
construction at four independent layers and could not be reached through any
audited entry point.

**471 tests pass** (all release + updater suites, one pytest run) plus
**23/23** `test_auto_update_runtime.py` — no failures attributable to the
release system; 1 pre-existing environment-dependent skip.

Findings are all LOW/INFO: one misleading diagnostic string-case mismatch,
one stale user-facing plan string, and documented deferrals (two-person
approval, write credentials, live adapter). **No CRITICAL or HIGH findings.**

**Eindstatus: READY FOR FUTURE RELEASE PREPARATION** — see §19. This is NOT
release readiness, NOT code-freeze permission, NOT publication permission.

## 2. Repository and Git status

- Branch `main`, HEAD `6372ac0` (unchanged during audit).
- `git status --porcelain`: 386 entries — 111 modified tracked files
  (user WIP across apps/core/locales/docs, incl. `core/ai_tools/policy.py`,
  `core/version.py`, `tools/build_installer.ps1`, `locales/*.json`),
  ~275 untracked paths. **All 24 `core/release_*.py` modules, all
  `tools/release_*.py`/`test_release_*.py`, `ui/release_manager_window.py`,
  `tools/test_manifest_pipeline.py` and the entire `docs/updater/` tree are
  untracked** — i.e. the whole R1–R6 deliverable exists only in the working
  tree and has never been committed. This is a process risk worth noting
  (F-08), not a code defect.
- Updater package (`updater/*.py`), `tools/release_manifest.py`,
  `tools/sign_manifest.py`, `tools/test_release_signing.py`,
  `tools/test_update_*.py` are tracked; `tools/test_release_signing.py` was
  also run (inside the 471).
- Git status re-verified identical after the audit — no user changes lost,
  no tracked files touched by this audit (the only write was the new audit
  report file itself, which is untracked documentation as instructed).

## 3. Modules examined

All of the following were read in full or in relevant part:

- **R1:** `core/release_config.py`, `release_workspace.py`,
  `github_client.py`, `artifact_validator.py`, `installer_script.py`,
  `release_manifesting.py`, `tools/release_config.py`,
  `tools/release_manifest.py`, `tools/sign_manifest.py`.
- **R2:** `release_state.py`, `release_plan.py`, `release_preview.py`,
  `release_events.py`, `release_orchestrator.py`, `release_recovery.py`
  (workflow part), `tools/release_manager.py`.
- **R3:** `release_candidate.py`, `release_integrity.py`, `release_gates.py`,
  `release_approval.py`, `release_publication_plan.py`.
- **R4:** `release_execution.py`, `release_approval_consumption.py`,
  `release_publication_client.py`, `release_simulation_client.py`,
  `release_publication_transaction.py`, `release_recovery.py` (execution part).
- **R5/R6:** `release_identity.py`, `release_authorization.py`,
  `release_credentials.py`, `release_manager_service.py`,
  `ui/release_manager_window.py`.
- **Updater:** `updater/manifest.py`, `integrity.py`, `package.py`,
  `orchestrator.py`, `download_manager.py`, `release_provider.py`,
  `rollback.py`, `update_checker.py`, `installer.py`.
- Docs: all 12 `docs/updater/RELEASE_MANAGEMENT_R*.md` files (existence and
  spot-consistency; see §14).

## 4. Architecture assessment R1–R6

| Phase | Verdict | Evidence |
|---|---|---|
| R1 Foundations | Implemented | Typed `ReleaseConfig.validate()` (semver, channel, arch, HTTPS-only URLs, safe relative notes path, key path never inside repo); workspace isolation with traversal rejection (`_safe_version_dirname`, `resolve_inside`, `subdir` allowlist, conflict-never-overwrite); `GitHubClient` GET-only with typed errors, token in memory only; `ArtifactValidator` reuses `updater.package`/`integrity`; `installer_script` substitutes a template without modifying it; signing self-verifies before emit. |
| R2 Orchestration | Implemented | Explicit `TRANSITIONS` table — terminal states have zero outgoing edges; `DRY_RUN_COMPLETED` is the only success terminal; atomic JSON writes (`mkstemp`+`fsync`+`os.replace`); per-workflow non-blocking locks; deterministic previews with `DRY-RUN ONLY` disclaimer; recovery never auto-resumes. |
| R3 Candidate/Integrity/Approval | Implemented | Canonical-JSON SHA-256 digests; fresh re-hash at every security boundary (`fresh_hashes=True`); 12 gates, all fresh; append-only JSONL approvals; digest echo (TOCTOU) enforced in `create_decision`; INVALIDATED markers appended, never edited. |
| R4 Execution | Implemented | Typed request, single-use consumption state machine (`CONSUMED` terminal, `RESERVED` never silently stolen), execution locks, stable `op_id`s, per-stage journal persistence, `RemoteResultUnknown` handling, reconcile-before-retry, consume-on-side-effect. |
| R5 Identity/AuthZ/UI | Implemented | `ReleaseIdentity` (subject_id ≠ display name), Connected read-only provider, honest `local-unverified`, 10 permissions, memory-only `CredentialGrant`, UI via service only, EventBus `remove_sink` cleanup (WP-R6-2 verified). |
| R6 Enforcement/Pipeline | Implemented | `PolicyMode` + validated `ReleasePolicyConfig` (unweakable prod mode, content digest bound into approvals), strict provider selection, `installers[]`→`installer_assets[]` end-to-end, `CredentialBroker`, adapter boundary, scenario tests A–L. |

Classification per §2 of the assignment: everything claimed is **aantoonbaar
geïmplementeerd**; two-person approval and write credentials are **bewust
uitgesteld** (documented, not gaps); the live adapter is **ontbrekend by
design** (unconstructable).

## 5. Security assessment

- **Live isolation (A): PASS.** No `method="POST|PUT|DELETE|PATCH"`, `.post(`,
  `.put(` or `.delete(` exists in any release/updater module (grep-verified).
  `GitHubClient` issues only `method="GET"` requests. `LivePublicationAdapter`
  requires a `LiveCapability` token AND an `authorize_live()` grant and then
  **unconditionally raises** — verified by `TestLivePublicationGuards`.
  `new_execution_request(mode=LIVE)` refuses unconditionally.
  `validate_api_path` allowlists only `/repos/{o}/{r}/releases…` shapes.
  No env var, config key, CLI flag or UI control constructs a live adapter
  (Scenario L tests + code inspection). `service.live_status()` honestly
  reports `DISABLED`.
- **Identity bypass (B): PASS.** `strict_identity_provider()` returns
  Connected-only; MISSING/EXPIRED fail every permission closed — no local
  fallback on the prod path. `identity_provider_for_policy` honors an
  injected provider, but an injected `LocalIdentityProvider` still fails the
  verified-only `policy.check` — the seam cannot bypass authorization.
  Display names are never used as `subject_id` (`_subject_of` reads
  id/sub/user_id/account_id only). Session staleness enforced via
  `verified_at` + `approval_freshness_seconds`.
- **Approval bypass (C): PASS.** Consumption state machine forbids reuse
  (`CONSUMED` has empty allowed-set; `RESERVED` cannot be stolen); preflight
  rebuilds the candidate with fresh hashes and re-evaluates gates+approval;
  digest echo required; policy digest bound into the record — a policy
  change produces a different `policy_digest` recorded for audit (old
  approvals are not silently re-authorized under a new policy because
  validity is recomputed from the *current* candidate, and approval
  consumption requires a VALID status).
- **Asset confusion (D): PASS.** `installer_assets[]` is a separate
  top-level field, strictly validated (`InstallerAsset`: HTTPS, 64-hex,
  safe filename, arch ∈ {x64,arm64}, non-negative int size); `asset_for()`
  only searches `assets[]`; `verify_manifest_candidate` cross-checks both
  directions (installer in assets[] → problem; verified installer missing
  from installer_assets[] → problem); `verify_application_package` rejects
  installer-like filenames as app packages; `verify_installer` rejects
  archives. Old clients ignore the unknown top-level field; signature
  canonicalization is symmetric (R5 test retained).
- **Recovery (E): PASS.** `assess_state_file`/`assess_publication` are
  read-only; recommendations are advisory; UNKNOWN outcomes require manual
  reconciliation; nothing deletes remote objects, reuses approvals or
  auto-resumes.
- **Secrets (F): PASS.** `CredentialGrant` has no `to_dict`, redacted `repr`;
  `GitHubClient` error messages contain status/path only; journal scan test
  asserts no `token|secret|password|Bearer` in executions.jsonl,
  transaction.json, decisions.jsonl; signing key path is resolved but never
  read by config code; tests use ephemeral Ed25519 keys.

## 6. Identity & authorization assessment

- Provider selection is explicit and mode-driven; dev fallback exists only
  in DEVELOPMENT/TEST and is stamped `local-unverified` on every record —
  honest, never upgraded retroactively.
- Authorization is enforced at `ReleaseManagerService.require/decide` —
  the single boundary shared by UI, CLI and direct calls. `create_decision(`
  has exactly one non-test call site (`release_manager_service.py:312`).
  CLI has no decision path bypassing the service (WP-R6-1 regression guard
  test retained).
- The earlier narrow-R6 audit's LOW finding (identity read twice → TOCTOU)
  is **resolved**: `decide()` resolves the identity once (A-01) and passes
  the same object to authorization and record binding.
- `policy_digest` is now populated via `ReleasePolicyConfig.digest` — the
  earlier audit's "incomplete policy layer" observation is resolved.

## 7. Approval & digest assessment

- Approval binds candidate_id + digest + preview_sha256 +
  validation_digest + artifact_inventory_digest + approver_identity +
  authorization (policy version/digest/mode) — exceeds the R6 spec list.
- Validity is always recomputed against a freshly built candidate; stored
  flags are never trusted. Changed config/artifact/notes/manifest/preview/
  installer → new digest → INVALIDATED (tested, incl. installer tamper).
- Append-only JSONL; corrupt lines raise rather than silently skip.
- Duplicate APPROVED for same candidate refused; REVOKED requires explicit
  `revokes_approval_id`; confirm-digest echo enforced.
- Historical R3 records parse (`from_dict` tolerant of absent R5/R6 fields).

## 8. Publication isolation

See §5-A. Additional confirmations: `PublicationPlan` is passive (strings
only, `APPROVED_FOR_FUTURE_REVIEW` is the best readiness, explicit
disclaimer); `FUTURE_OPERATIONS` are descriptive strings, never callables;
the transaction consumes approval on completion **or** remote-side-effect
failure; `LiveCapability` cannot be minted from config/env (constructor
requires an explicit ≥16-char token supplied by an authorized code path —
none exists).

## 9. Installer & manifest compatibility

- `installer_assets[]` optional top-level; absent ⇒ byte-compatible old
  behavior. `InstallerAsset` strict schema; duplicates rejected via
  inventory cross-check; unknown top-level fields tolerated by old parser.
- Ed25519 sign/verify uses the single `canonicalize_manifest_payload`;
  `sign_manifest_dict` self-verifies before returning; pinned
  `OFFICIAL_RELEASE_PUBLIC_KEY` unchanged; production private key never
  accessed by code or tests.
- `minimum_version` enforced client-side (`UpdateChecker`); channel match
  enforced; arch selection via `asset_for` + PE-header detection
  (`binary_architecture` reads the actual exe, correct under ARM64
  emulation).
- **F-03 (INFO):** `tools/release_manifest.py` (manual CLI) has no
  `--installer` option — installer_assets can only be emitted through the
  orchestrated Release Manager path. Acceptable for 1.0.0 but should be
  documented before any manual manifest run for stable.

## 10. Recovery & crash safety

- Workflow recovery: verdicts COMPLETED/INCOMPLETE/BLOCKED/FAILED/
  CANCELLED/CORRUPT/MISSING/STALE; hash freshness re-verified; never
  auto-resumes.
- Execution recovery: per-stage journal + stable op_ids → resume via
  `from_stage` skips completed ops; `REMOTE_RESULT_UNKNOWN` halts and
  requires reconciliation; consumption stays RESERVED/CONSUMED — never
  silently released after possible side effects; `assess_publication`
  reports duplicate risk explicitly.
- Crash between arbitrary stages leaves an accurate journal (persist after
  every stage/op) — covered by R4 crash tests.
- Updater-side: directory swap with `.old-<stamp>` + backup +
  boot-marker startup verification + bounded transient-lock retries +
  fail-safe pid-exit checks (never assumes exit on OpenProcess failure).

## 11. End-to-end test results

Executed (all local, no network writes):

```
.venv/Scripts/python.exe -m pytest tools/test_release_config.py \
  tools/test_release_workspace.py tools/test_release_orchestrator.py \
  tools/test_release_preview.py tools/test_release_events.py \
  tools/test_release_state.py tools/test_release_candidate.py \
  tools/test_release_gates.py tools/test_release_integrity.py \
  tools/test_release_approval.py tools/test_release_approval_cli.py \
  tools/test_release_publication_plan.py tools/test_release_execution.py \
  tools/test_release_execution_cli.py tools/test_release_recovery.py \
  tools/test_release_signing.py tools/test_release_cli.py \
  tools/test_manifest_pipeline.py tools/test_release_r5.py \
  tools/test_release_r6.py tools/test_update_engine.py \
  tools/test_update_foundation.py tools/test_update_status.py -q
→ 471 passed, 1 skipped in 73.95s

PYTHONPATH=. .venv/Scripts/python.exe tools/test_auto_update_runtime.py
→ Ran 23 tests — OK
```

The single skip is a pre-existing environment-dependent skip in
`test_release_integrity.py` (baseline, unchanged). Coverage includes:
dry-run, candidate, all 12 gates, approval + invalidation + revocation,
publication plan, simulated execution, single-use approval, repeated
execution, timeout/UNKNOWN, recovery, installer upload+verify, manifest
sign/verify round-trip (temp keys), CLI/UI/service consistency, old-manifest
compat, concurrency (workflow locks), and all R6 security scenarios.

## 12. Updater compatibility

`updater/` is untouched by R6 and fully consistent with the release-side
emitters: strict `ReleaseManifest.from_dict` (signature required by
default), HTTPS-only asset URLs, safe filenames, unique architectures,
`installer_assets` ignored-but-parseable for old clients, SHA-256 + Ed25519
verification, safe ZIP extraction (traversal/absolute/device-name/link
rejection), directory swap + backup + rollback + boot-marker verification,
arch detection via PE header, `minimum_version` and channel gating,
downgrade refusal. `installer_assets[]` does not alter update selection —
`UpdateChecker.check()` only consults `assets[]`/`asset_for()`.

## 13. UI/CLI/service consistency

- UI calls only `ReleaseManagerService` methods (`decide`,
  `simulate_execution`, `build_plan`, `load_context`, inspection) — verified
  by import/call inspection; no direct `create_decision`, no adapter
  construction, no live path.
- CLI routes every decision through the service; `--policy-mode` selects
  the same typed policy; no publish/upload/deploy subcommand exists
  (grep-verified; also asserted by test).
- Service enforces `require(Permission.*)` on every action including reads
  (`VIEW_RELEASES`, `INSPECT_RECOVERY`).
- EventBus sinks removed on window destroy (all destruction paths);
  background completion after destroy is dropped (tested).
- **F-01 (LOW):** `evaluate_gates` expects lowercase status strings
  (`"valid"`, `"invalidated"`, …) but `ReleaseManagerService.load_context`
  (`release_manager_service.py:195`) and `tools/release_manager.py:454`
  pass `ApprovalStatus.VALID.value` = `"VALID"`. Result: the APPROVAL_GATE
  always falls through to `WARNING "no approval recorded yet"` in
  service/CLI-produced gate reports even when a valid approval exists.
  `run_preflight` correctly lowercases (`release_execution.py:271`), so
  execution is unaffected — this is a **diagnostic inconsistency only**;
  `approval_permitted` does not depend on it. Recommend normalizing
  (`str(status).lower()`) at the two call sites.

## 14. Documentation check

All 12 R1–R6 docs exist. Consistency spot-checks:

- R6 docs accurately describe the implemented policy modes, strict
  provider, credential broker, installer pipeline and deferred items.
- **F-02 (LOW):** `core/release_publication_plan.py:40` — the user-facing
  `FUTURE_OPERATIONS` string still says *"installer_assets[] is deferred"*,
  contradicting completed R6B. Cosmetic but visible in plan output.
- Older phase reports describe their phase scope accurately; the earlier
  narrow-scope `RELEASE_MANAGEMENT_R6_INDEPENDENT_AUDIT.md` was superseded
  by this document (its two LOW observations are both resolved — see §6).
- No doc claims live publication capability, production credentials, or
  two-person approval as implemented.

## 15. Findings

| ID | Severity | Module | Observation | Impact | Recommendation | Blocks release prep? |
|---|---|---|---|---|---|---|
| F-01 | LOW | `release_gates.py` vs `release_manager_service.py:195`, `tools/release_manager.py:454` | Approval-status case mismatch → APPROVAL_GATE reports WARNING "no approval recorded yet" despite VALID approval | Misleading diagnostic in UI/CLI gate reports; no security impact | Pass `.value.lower()` (or normalize inside `evaluate_gates`) | No |
| F-02 | LOW | `release_publication_plan.py:40` | `FUTURE_OPERATIONS` text still claims installer_assets deferred | Stale user-facing plan text | Update string | No |
| F-03 | INFO | `tools/release_manifest.py` | Manual manifest CLI cannot emit installer_assets | Manual path lacks R6B feature; orchestrated path has it | Document or add flag before stable manual run | No |
| F-04 | INFO | `release_approval.py` / policy | Two-person approval deferred (`required_approvals` reserved) | Single-approver model for 1.0.0 | Explicit product decision before stable | No (documented deferral) |
| F-05 | INFO | journals/stores | Audit trail is append-only application logic, not cryptographic WORM | Tampering possible with filesystem access | Document guarantee honestly (already done) | No |
| F-06 | LOW | `release_integrity.py:497` | `detect_unexpected_files` scans only top level of search dirs | Artifact-pattern files in subdirectories not flagged | Recurse or document scope | No |
| F-07 | LOW | `release_approval_consumption.py` | Consumption store is single-writer per process; cross-process reserve race possible (load-modify-save not inter-process locked) | Two simultaneous CLI processes could race a reservation | File lock or document single-operator assumption | No |
| F-08 | INFO | repo hygiene | Entire R1–R6 deliverable (24 core modules, tests, docs, UI) is untracked; never committed | Work exists only in working tree | Commit strategy decision (user-owned) | No |

No CRITICAL or HIGH findings.

## 16. Checks not performed / limitations

- No real GitHub interaction of any kind (by rule); remote behavior is
  evidenced by the simulation adapter and mocked-transport unit tests.
- No live Connected session existed; verified-identity paths tested with
  fake session objects only.
- UI verified by code inspection + service-level tests; no interactive
  GUI session was driven (headless environment).
- `test_auto_update_runtime.py` requires `PYTHONPATH=.` (pre-existing
  environment note, passes when set).
- Performance under load not benchmarked (not required for this audit).

## 17. Remaining technical risks

- Verified approval cannot be exercised against a real Connected backend —
  the production-readiness path is proven structurally, not against live
  identity infrastructure.
- Write credentials do not exist; the future live adapter is unimplemented
  by design.
- Single-operator assumptions (F-07) and untracked deliverable (F-08) are
  process risks, not code defects.
- Two-person approval absent — acceptable only if explicitly accepted for
  1.0.0.

## 18. Recommended improvements (optional, non-blocking)

1. Fix F-01 case normalization (2-line change).
2. Update F-02 plan string.
3. Decide F-03: add `--installer` to `tools/release_manifest.py` or document
   the orchestrated path as canonical for 1.0.0.
4. Make `detect_unexpected_files` recursive (F-06).
5. Add an inter-process lock around consumption reserve (F-07) or document
   the single-operator model.
6. Commit the release-management tree under an explicit user decision
   (F-08).

## 19. Final assessment

| Category | Status |
|---|---|
| Security | PASS |
| Identity | PASS |
| Authorization | PASS |
| Approval lifecycle | PASS |
| Candidate integrity | PASS |
| Publication isolation | PASS |
| Installer pipeline | PASS |
| Manifest compatibility | PASS |
| Recovery | PASS |
| Updater compatibility | PASS |
| UI/CLI/service consistency | PASS (F-01 diagnostic caveat) |
| Test coverage | PASS |
| Documentation | PASS (F-02 stale string) |

### EINDSTATUS: **READY FOR FUTURE RELEASE PREPARATION**

Explicitly distinguished:

- **Release Management technisch gereed:** Ja — voor verdere voorbereiding
  in simulatiemodus, met de documented deferrals (two-person approval,
  write credentials, live adapter) als expliciete productbeslissingen.
- **Volledige MarwanaOS stabiel:** Niet aangetoond door deze audit — die
 valt buiten scope.
- **Code freeze toegestaan:** Nee — geen freeze is afgeleid van deze audit.
- **Publicatie toegestaan:** Nee — live publicatie blijft disabled en
  vereist een aparte, expliciete autorisatie.

**Bevestiging:** geen gebruikerswijzigingen verloren, geen tracked bestanden
aangepast, geen productiekeys gebruikt, geen publicatie effectué, geen
commits/pushes/tags/releases gemaakt. De enige schrijfactie was dit
auditrapport (untracked documentatie, zoals opdracht).


---

# Release Management — Audit Remediation R1–R6

Beperkte remediationronde op basis van
`docs/updater/RELEASE_MANAGEMENT_INDEPENDENT_AUDIT.md` (baseline: audit
status **READY FOR FUTURE RELEASE PREPARATION**, geen HIGH/CRITICAL).

**Dit is geen release, geen code freeze en geen live-publicatie-toestemming.**
Live publicatie blijft disabled; er zijn geen commits, pushes, builds of
publicaties uitgevoerd.

---

## 1. Status per bevinding

| ID | Ernst | Status | Samenvatting |
|---|---|---|---|
| F-01 | LOW | **Opgelost** | Centralized `approval_status_token()` in `release_gates.py`; enum/`.value`/any-case unified; unknown → WARNING, nooit PASS. Latente `**details`-botsing (`"status"`-key) ook verholpen. |
| F-02 | LOW | **Opgelost** | `FUTURE_OPERATIONS`-string describeert nu de geïmplementeerde R6B-pipeline; live publicatie blijft expliciet disabled. Geen andere verouderde code- of doc-referenties gevonden. |
| F-03 | LOW | **Opgelost** | `ConsumptionStore` heeft nu een cross-process OS-lock (`consumptions.json.lock`, msvcrt/fcntl) rond elke mutatie; verse reload onder lock. 2-proces-race test: exact één winnaar. |
| F-04 | LOW | **Opgelost** | `detect_unexpected_files` is recursief (`rglob`, symlink-safe); discovery blijft top-level (detector ≠ inventory). Nested stray artifacts falen nu de ARTIFACT_INVENTORY-gate. |
| F-05 | INFO | **Bewust uitgesteld** | Two-person approval: architectuuranalyse + aanbeveling (§4). Geen productbeslissing genomen, `required_approvals` ongewijzigd. |
| F-06 | INFO | **Opgelost** | `tools/release_manifest.py` heeft `--installer`/`--installer-architecture` via dezelfde `installer_asset_for_file`-pipeline; strict `InstallerAsset`-schema geverifieerd. |
| F-07 | LOW | **Opgelost (zelfde fix als F-03)** | De gemelde cross-process reserve-race ís de F-03 race; verholpen door dezelfde lock. |
| F-08 | INFO | **Gerapporteerd** | Untracked inventaris in §6; geen Git-acties undertaken. |

## 2. Gewijzigde bestanden

Code:
- `core/release_gates.py` — `approval_status_token()` + sanitized details;
  APPROVAL_GATE gebruikt centrale token.
- `core/release_manager_service.py` — passed `ApprovalStatus`-enum i.p.v. `.value`.
- `tools/release_manager.py` — idem voor `plan`-commando.
- `core/release_publication_plan.py` — `FUTURE_OPERATIONS`-tekst (F-02).
- `core/release_approval_consumption.py` — `_locked()` contextmanager +
  alle mutaties (`reserve`/`consume`/`release`/`mark`) eronder.
- `core/release_integrity.py` — recursieve `detect_unexpected_files`.
- `tools/release_manifest.py` — `--installer`, `--installer-architecture`.

Tests:
- `tools/test_release_gates.py` — `TestApprovalStatusNormalization` (9 tests).
- `tools/test_release_r6.py` — `TestCrossProcessConsumption` (2 subprocess tests).
- `tools/test_release_integrity.py` — 2 nested-directory tests.
- `tools/test_manifest_pipeline.py` — 2 CLI `--installer` tests.

Documentatie: dit bestand. Audit-baseline ongewijzigd bewaard.

## 3. Technische keuzes

**F-01.** De normalisatie zit op één plek (`approval_status_token`) die
`ApprovalStatus`-leden, `.value`-strings, `str(enum)`-vormen en willekeurige
hoofdlettervarianten accepteert; `""`/`"none"` → `"none"`, al het onbekende
→ `"unknown"` (WARNING "unrecognized approval status", nooit PASS). De
gate-`add()`-helper blijft onaangeroerd; de `**details`-botsing is verholpen
 door `approval_details` vóór unpacken te sanitizen (gereserveerde keys
`gate`/`status`/`message` worden weggelaten) — dit was een latente crash die
de case-bug maskeerde.

**F-03/F-07.** Byte-range lock (`msvcrt.locking` op Windows,
`fcntl.flock` elders) op `consumptions.json.lock`; lockfile blijft bestaan
(geen stale-lock na crash). Binnen de lock wordt de cache geforceerd
ververst — een tweede proces read ná de commit van het eerste en faalt
fail-closed ("already RESERVED/CONSUMED"). Geen ændring aan
state-machine, digest- of policycontroles; history blijft append-only in
de records. Reads (`get`/`state_of`) blijven unlocked (single-use
garantie hangt aan de mutaties).

**F-04.** `rglob("*")` met `recurse_symlinks=False` (default) +
`is_symlink()`-skip: de scan kan de search-root niet ontsnappen. Discovery
(`_stage_discovery`) blijft bewust top-level: het -file-check is
een detector voor "patronen die niemand had moeten neerzetten", geen
inventory-bron —-valid assets worden dus niet per ongeluk meegepikt.

**F-06.** De handmatige CLI is een ondersteunde workflow (manifest+sign
offline-flow uit R1); `--installer` hergebruikt `installer_asset_for_file`
+ `manifest_for_files` — identieke schema-validatie als de
Release-Manager-route. Installers blijven strikt buiten `assets[]`.

## 4. F-05 — Two-person approval: analyse (geen implementatie)

**Huidige architectuur:** `ApprovalStore` is append-only JSONL; elk record
draagt `approver_identity.subject_id` (subject ≠ display name) en
`authorization` (policy-digest-binding). `evaluate_approval_status`
berekent VALID uit de *laatste* decision voor de candidate-digest;
`create_decision` weigert een tweede APPROVED voor dezelfde candidate.
`ReleasePolicyConfig.required_approvals` bestaat als gereserveerd veld
(default 1) maar wordt nergens afgedwongen.

**Wat two-person vereist:**
- `ApprovalStore`/`evaluate_approval_status`: tellen van distinct
  `approver_identity.subject_id`s met geldige digest-binding i.p.v. "latest
  wins" — storage-schema kan ongewijzigd blijven (history is er al).
- `service.decide`: bij `required_approvals=2` een tweede APPROVED van een
  *andere* verified subject accepteren i.p.v. "duplicate approval"-weigering;
  pending-state tot quorum.
- Freshness per approver; revoked/invalidated van één approver invalideert
  de quorum-state.
- Policy: `required_approvals` uit `ReleasePolicyConfig` doorvoeren naar
  `policy.check`/`decide`.
- Tests: twee identiteiten, zelf-decisie weigeren, gemengde
  verified/unverified, quorum-invalidatie.

**Inzet:** matig — grotendeels service/store-logica; geen schema-break.
**Noodzakelijk voor 1.0.0?** Productbeslissing. Argumenten voor: een enkele
gecompromitteerde ofvergissing kan één signing-ready approval suscce
edaan. Argumenten tegen:MarwanaOS 1.0.0 is een single-operator desktop-
product; de audit-status staat de deferral expliciet toe. **Aanbeveling:**
vastleggen als expliciete owner-beslissing vóór code freeze; de
architectuur ondersteunt het zonder migratie.

## 5. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_release_gates.py` | 22/22 OK (was 13; +9 F-01) |
| `test_release_r6.py` | 58/58 OK (was 56; +2 F-03 subprocess) |
| `test_release_integrity.py` | 20 tests, 19 pass + 1 pre-existing env-skip (was 18; +2 F-04) |
| `test_manifest_pipeline.py` | 30/30 OK (was 28; +2 F-06) |
| **Volledige release+updater batch** | **486 passed, 1 skipped** in 74.6s (baseline audit: 471+1) |
| `test_auto_update_runtime.py` (PYTHONPATH=.) | 23/23 OK |
| `py_compile` op alle gewijzigde modules | OK |

De skip is de pre-existing environment-afhankelijke skip uit de audit
(baseline ongewijzigd). Geen test is verzwakt of verwijderd; de nieuwe
tests zijn additioneel.

## 6. F-08 — Untracked inventaris (gerapporteerd, geen actie)

`git status --porcelain`: 396 entries (was 386 bij auditstart; delta =
gebruikers-WIP + dit rapport). De volledige R1–R6-levering is **untracked**:

- `core/`: 23× `release_*.py` + `artifact_validator.py`,
  `github_client.py`, `installer_script.py`
- `tools/`: `release_config.py`, `release_manager.py`,
  `test_manifest_pipeline.py`, 16× `test_release_*.py`,
  `test_artifact_validator.py`, `test_github_client.py`
- `ui/release_manager_window.py`
- `docs/updater/` (gehele map, inclusief dit rapport)

Tracked maarmodified (bestaande WIP, niet door deze opdracht):
`tools/release_manifest.py`, `tools/sign_manifest.py`,
`.github/workflows/release.yml`, plus ~250 andere gebruikersbestanden.

**Benodigde toestemming voor latere versiebeheer:** een expliciete
beslissing om de release-management-tree al dan niet te committen
(bijv. als eigen commit(s) los van de Apps-WIP). Geen `.gitignore`- of
reset-acties verricht.

## 7. Resterende risico's en openstaande beslispunten

- **Open:** two-person approval (F-05) — owner-beslissing vereist.
- **Open:** untracked deliverable (F-08) — commit-strategie vereist
  expliciete toestemming.
- **Ongewijzigd uit audit:** geen live Connected-backend, geen
  write-credentials, live adapter onconstructeerbaar — by design.
- Lock-timeout (30s) is een bewuste afweging; een vastgelopen proces blokkeert
  andere transitions maximaal 30s voordat fail-closed.

## 8. Eindbevestiging

- Geen commits, pushes, merges, tags of releases.
- Geen builds/installers/publicaties; geen productiekeys of credentials.
- Geen destructieve acties; alle untracked WIP intact.
- Gewijzigde tracked bestanden: alleen `tools/release_manifest.py`,
  `tools/release_manager.py` (beide reeds modified WIP uit R1–R6,nu verder
  aangepast); alle `core/release_*.py` zijn untracked.
- Gebruikers-WIP (o.a. `apps/marwana_chat*.py`, `core/config.py`,
  `ui/glass.py`, docs) onaangeroerd.

**EINDSTATUS: REMEDIATION COMPLETED** — alle uitvoerbare bevindingen
verwerkt en getest; F-05 (two-person) en F-08 (untracked tree) zijn
bewust openstaande owner-beslissingen, geen technische blokkades.
MarwanaOS is damit **niet** klaar voor code freeze of publicatie.
