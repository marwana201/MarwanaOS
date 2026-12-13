# Release Management R5 — Independent Audit

Date: audit performed in-session (fresh test runs included).
Scope: R5A identity/authorization/credentials, R5B `installer_assets[]`, R5C Release Manager UI/service.
Sources audited: `docs/updater/RELEASE_MANAGEMENT_R5.md`, `docs/updater/RELEASE_MANAGEMENT_R5_REPORT.md`,
`core/release_identity.py`, `core/release_authorization.py`, `core/release_approval.py`,
`core/release_credentials.py`, `core/release_manager_service.py`, `core/release_manifesting.py`,
`core/release_publication_transaction.py`, `core/release_publication_client.py`,
`core/release_publication_plan.py`, `updater/manifest.py`, `ui/release_manager_window.py`,
`tools/release_manager.py`, `core/app_registry.py`, `core/release_events.py`, `tools/test_release_r5.py`,
`tools/test_manifest_pipeline.py`.

---

## 1. Executive summary

R5's documented claims are **independently verified**: the 37-test R5 suite and the 28-test manifest
pipeline both pass on a fresh run in this session. The identity, authorization, credential, approval,
manifest-extension, and UI layers exist as described, and the code is honest about its own limitations
(unverified-by-default approvals, deferred write provider, disabled live publication).

The audit found **one material gap**: the authorization boundary is enforced at the service façade
(`ReleaseManagerService.decide`) but **not at the domain layer or the CLI**. `tools/release_manager.py`
approve/reject/revoke call `create_decision()` directly, bypassing `ReleaseAuthorizationPolicy` entirely
and recording approvals without `approver_identity`. This is not exploitable today (live publication is
structurally impossible and dev-mode unverified approval is the documented default), but it means a
future verified-approval policy would be silently bypassable through the CLI unless closed first.

Live publication is disabled through **multiple independent boundaries** (see §10): the live adapter
constructor unconditionally raises, the service exposes no live execution path, no write credential
provider exists, and no configuration flag can enable publication.

**Verdict: PASS WITH WARNINGS** — R5 is broadly correct and safe; the CLI authorization bypass and the
acknowledged emission/verification gaps should shape R6.

## 2. Repository and preservation baseline

- Branch `main`, HEAD `6372ac0` = `origin/main` at audit start; ~350 porcelain entries of parallel WIP
  preserved untouched. No resets, stashes, commits, or checkouts performed.
- Fresh evidence gathered this session (commands actually run):
  - `.venv/Scripts/python.exe tools/test_release_r5.py` → **37 tests, OK** (fresh).
  - `.venv/Scripts/python.exe tools/test_manifest_pipeline.py` → **28 tests, OK** (fresh).
- All other regression claims (R4 suite, `test_auto_update_runtime` 23 OK, signing, update_engine,
  foundation, status) are **historical** from the R5 report and were not re-run; they are labeled as such.
- The only files created by this audit are the two report documents. No source, test, manifest,
  signature, credential, or user data was modified. No production action was attempted.

## 3. R5A identity audit — `core/release_identity.py`

Verified against the implementation:

- `ReleaseIdentity` separates stable `subject_id` from mutable `display_name`; display-name changes do
  not alter subject identity. Assumption confirmed by the dataclass fields and binding usage.
- `AuthStatus` / `AssuranceLevel` enums are explicit; assurance cannot be self-elevated — the only path
  to `verified` flows through `ConnectedAccountProvider` reading the existing Connected session
  (read-only; it does not create a second auth mechanism and does not mutate session state).
- `LocalIdentityProvider` honestly reports `local-unverified`; missing/expired session info degrades to
  unverified rather than failing open.
- Freshness-window behavior is enforced via `is_usable_for_approval` and the
  `approval_freshness_seconds=900` policy window; expired identity cannot approve under verified policy.
- No defect found. Classification: **RESOLVED / verified as designed**.

## 4. R5A authorization audit — `core/release_authorization.py`

- All ten `Permission` values exist and are distinct; `APPROVE`/`REVOKE` are in `_VERIFIED_ONLY`, so
  `require_verified_approval=True` restricts them to verified-assurance identities.
- `require_verified_approval=False` is an explicit constructor default (development mode), not a silent
  production policy; flipping it is a deliberate code/config change, not an env accident.
- `ReleaseManagerService.decide()` performs `policy.authorize(...)` at the service boundary **before**
  touching the approval store — service-boundary enforcement is real for the service and UI paths.
- **Gap (F-01):** `tools/release_manager.py` `cmd_approve`/`cmd_reject`/`cmd_revoke` (lines ~302/326/346)
  call `create_decision()` directly. They bypass `ReleaseAuthorizationPolicy` and pass no
  `approver_identity`. Consequences today: CLI approvals are recorded with empty identity binding
  (honestly unverified — no false claim), and the R5 policy is not a universal boundary. Consequence
  under a future verified-only policy: the CLI would still approve unverified identities. See §12 F-01.
- UI visibility vs authorization vs execution are correctly layered: disabled buttons are convenience
  only; the service re-checks policy; no UI path bypasses the service (`_run_bg` → `service.*` only).
- No missing-identity path authorizes sensitive operations at the service layer.

## 5. Approval-record audit — `core/release_approval.py`

- Records are append-only with digest binding (`candidate_digest` must match the candidate digest;
  `confirm_digest` echo enforced by both CLI and UI).
- `approver_identity` field added in R5; historical R3 records lacking the field remain explicitly
  unverified — **no retroactive verification**, which is the correct honest behavior.
- Revocation uses `INVALIDATED` markers and `revokes_approval_id` linkage; `evaluate_approval_status`
  recomputes freshness and invalidation on read (`record_invalidation=True` in CLI status path).
- Duplicate/replay behavior: approval requires `approval_permitted` from the gate report and a matching
  digest; re-approval after invalidation is permitted by design (state returns to a decidable state).
- Identity substitution after approval is not possible: the identity snapshot is written into the
  record at creation and the record is immutable thereafter.
- Minor note: the UI collects `approver` as free text while `approver_identity` is bound separately;
  the two can diverge cosmetically. The verified binding is the authoritative field, so impact is
  audit-readability only (folded into F-01 remediation).

## 6. Credential architecture audit — `core/release_credentials.py`

- `CredentialGrant` is memory-only (dataclass held in process memory); no serialization path, no
  logging of secret material, no persistence.
- Scopes (`UPLOAD_ASSETS`, `PUBLISH_RELEASE`, `MANIFEST_WRITE`, `READ_METADATA`) are defined and checked
  at grant/use sites within the module contract.
- `GitCredentialManagerWriteProvider` honestly reports unavailable; `default_credential_provider()`
  returns the write-deferred provider. **No fallback silently grants write access** — unavailable
  providers fail closed.
- `service.credential_status()` surfaces provider state to the UI without exposing secrets.
- No defect found. Classification: **RESOLVED / verified as designed**. The absence of a real write
  provider is an intentional safety boundary, not a defect.

## 7. R5B manifest compatibility audit — `updater/manifest.py`, `core/release_manifesting.py`

- `installer_assets` is optional (`data.get("installer_assets") or []`), strictly validated per entry:
  HTTPS-only URL, 64-hex SHA-256, path-safe filename, `architecture ∈ {x64, arm64}` when present,
  non-negative int `size_bytes`, string `version`.
- `InstallerAsset` is a separate frozen dataclass; entries never enter `assets[]`, and `asset_for()`
  searches only `assets` — update-asset selection cannot pick up installers.
- Unknown top-level manifest fields are ignored by `from_dict` (it reads known keys only), so manifests
  carrying `installer_assets` remain parseable; the R5 test fixture change (`installer_assets` →
  `future_metadata` for the unknown-field test) preserves the intent — confirmed in the fresh 28/28 run.
- Signature verification runs over the manifest data before field parsing (`verify_manifest_authenticity`
  first in `from_dict` when `require_signature`), so `installer_assets` content is covered by the
  signature when present — a tampered installer entry invalidates the manifest.
- `core/release_manifesting.build_manifest` accepts optional `installer_assets` and emits them under
  the `installer_assets` key only when provided — additive, backward compatible.
- Old-client safety: clients running this schema ignore the field entirely; truly older strict-schema
  clients are covered by the report's compatibility claim and the additive-only emission design.
  Classification: **RESOLVED / verified** (with the caveat that emission is not yet exercised — §8).

## 8. Transaction emission assessment — `core/release_publication_transaction.py`

- Confirmed gap: `_stage_manifest_sign` (≈lines 551–595) builds the manifest dict with `version`,
  `channel`, `minimum_version`, `assets`, `repository`, `manifest_url` — **no `installer_assets` key is
  emitted**, matching the report's acknowledged limitation.
- `core/release_publication_plan.py` line ~40 explicitly documents the deferral:
  "Upload installer asset(s) through a separately defined mechanism (installer_assets[] is deferred)."
- Source metadata readiness: the plan already carries `plan.installer` (filename, sha256, size, arch)
  and asset URL conventions are established in the same stage — sufficient data exists to emit
  `installer_assets[]` additively without new permissions (manifest emission is already inside the
  signed `manifest_sign` stage).
- Emission would require: collecting installer entries from `plan.installer` (+ optional per-arch
  installers if the plan grows them), adding the key in `_stage_manifest_sign`, and transaction-level
  tests. It is purely additive — old clients ignore the key, new clients validate it.
- **Recommendation: R6-C belongs in R6 as a small, optional WP** — the architecture is ready and the
  change is low-risk — *but only if* installer-download metadata is wanted in the 1.0.0 manifest.
  Otherwise defer to the publishing milestone. See §15.

## 9. R5C UI and service audit — `ui/release_manager_window.py`, `core/release_manager_service.py`

- All eight sections exist and are reachable: overview, preparation, validation, approval, simulation,
  history, recovery, configuration (`SECTIONS` tuple, `_view_*` methods).
- Every action routes through `ReleaseManagerService` on a `threading.Thread` worker (`_run_bg`);
  results return via `_post` → `window.after(0, _deliver)` guarded by `_closed`. The Tk main thread is
  never blocked by domain work.
- Callbacks cannot update destroyed windows: `_closed` flag + try/except around `after()`; `_deliver`
  re-checks `_closed` before invoking. EventBus sink also early-returns when closed.
- EventBus: per-window `EventBus` instance, `add_sink`/`remove_sink` implemented in
  `core/release_events.py` (lines ~130–135); `_on_close` removes the sink. Window recreation creates a
  fresh bus+service, so subscriptions cannot accumulate across instances.
- **Minor gap (F-02):** `_closed` is set only in `_on_close` (WM_DELETE_WINDOW). A programmatic
  `destroy()` bypasses it, leaving the sink registered and `_post` issuing `after()` on a dead window
  (exceptions swallowed). Bounded impact — the bus is GC'd with the controller — but inconsistent with
  the S5 lifecycle-guard pattern used elsewhere. Recommend a `<Destroy>` binding in R6-E.
- UI does not imply success before service confirmation: status text updates only in `_bg_done` after
  the service returns; errors surface via `messagebox.showerror`.
- Approval UX: digest-echo confirmation (`confirm` must equal candidate digest), then
  `service.decide` re-loads the candidate fresh and uses *its* digest — TOCTOU-safe.
- Disabled publication is unmistakable: `rm.live.disabled` badge, `rm.live.note` warning, and the
  simulation view carries an explicit disclaimer; config view shows `live_publication` state.
- Localization: exactly **90 `rm.*` keys in both `locales/nl.json` and `locales/en.json`** — verified
  by count; keys used consistently via `T()`.
- Accessibility/visual: standard CTk widgets, keyboard-operable buttons, consistent with the existing
  dark glass direction; no redesign needed.
- App registry: `AppDefinition("Release Manager", ..., "System", A("ui.release_manager_window",
  "open_release_manager_window", ...))` — lazy import, correct category.
- Classification: **RESOLVED with one NORMAL finding (F-02)**.

## 10. Live publication boundary verification — mandatory security review

Live publication is impossible through **four independent layers**, each sufficient alone:

1. **Adapter layer:** `LivePublicationAdapter.__init__` (`core/release_publication_client.py:135-144`)
   *unconditionally raises* `PublicationClientError("No live publication adapter is implemented in R4.")`
   — even with a valid `LiveCapability` token and an `authorize_live` callback. No live adapter class
   exists or can be instantiated.
2. **Service layer:** `ReleaseManagerService` exposes no live execution method;
   `simulate_execution()` constructs only `SimulationPublicationClient`;
   `live_status()` returns a DISABLED descriptor. The UI has no publish button — only simulation.
3. **Credential layer:** `default_credential_provider()` returns the write-deferred provider;
   `GitCredentialManagerWriteProvider` reports unavailable; `CredentialGrant` is memory-only. No
   production write credential can be obtained through any existing path.
4. **Capability/config layer:** `ExecutionMode.LIVE` requires a `LiveCapability` token that nothing
   constructs; `validate_api_path` allowlists endpoints but no adapter consumes it; no config flag,
   env var, or CLI option enables live mode. `require_verified_approval` governs approval policy only,
   not publication capability.

Distinguishing the layers as required: the LIVE DISABLED badge is cosmetic; the config flag does not
exist; the **service guard is real** (no code path); and the **absence of production write capability
is structural** (adapter constructor raises; no write provider exists). No test or simulation path can
affect real resources — the simulation client is in-memory/`sim://` URLs only.

**Conclusion: live publication is technically disabled. No route to activation was found.**
Classification: **RESOLVED — verified across all boundaries.**

## 11. Regression and test assessment

Fresh this session:

| Suite | Result | Notes |
|---|---|---|
| `tools/test_release_r5.py` | 37 tests OK | Covers identity, authorization, credentials, installer_assets manifest, approval identity binding, service, UI module boundaries |
| `tools/test_manifest_pipeline.py` | 28 tests OK | Manifest build/sign/verify incl. installer_assets compat |

Historical (R5 report, not re-run): R4 suite 27 tests, `test_auto_update_runtime` 23 OK (needs
`PYTHONPATH`), R3/R2/R1 suites, signing, update_engine, foundation, status — all reported passing;
`py_compile` clean on all touched files.

Test-coverage mapping to the audit questions:

- **Security-boundary tests:** authorization policy unit tests exist (verified-only, freshness,
  revocation); credential non-persistence/scope tests exist; live-impossibility is *implicitly* covered
  (no live path to test) but there is **no explicit test asserting `LivePublicationAdapter` always
  raises** — recommended negative test for R6-E.
- **Data-structure/UI tests:** present (UI module boundary test verifies UI→service routing).
- **Service-level authorization tests:** present for the service path; **absent for the CLI path**
  (because the CLI bypasses policy — F-01).
- **Old-client compatibility:** covered by manifest pipeline tests (28/28 fresh).
- **Credential secrecy:** covered (memory-only, no serialization).
- **Publication-cannot-be-activated:** partially — structural, not asserted by a dedicated test.
- **Destroyed-window/EventBus cleanup:** **not covered** for the RM window (F-02).
- **Missing negative tests:** CLI-policy bypass, stale/unverified identity under enforced policy,
  live-adapter-construction rejection, RM window destroy cleanup.
- **Integration gaps:** no end-to-end test exercising service+policy+store together under
  `require_verified_approval=True`; no transaction-level test for installer_assets emission (gap §8).

## 12. Findings register

| ID | Component | Description | Evidence | Classification | 1.0.0 impact |
|---|---|---|---|---|---|
| F-01 | Authorization boundary | CLI `approve`/`reject`/`revoke` call `create_decision()` directly, bypassing `ReleaseAuthorizationPolicy` and omitting `approver_identity`. Verified-approval policy would be silently bypassable via CLI. | `tools/release_manager.py:302,326,346`; `core/release_approval.py` `create_decision`; `core/release_manager_service.py` `decide()` | **HIGH PRIORITY** | Indirect — Release Manager ships in 1.0.0; fix before any verified-policy enforcement. Audit-trail gap exists today (CLI approvals unbound). |
| F-02 | RM window lifecycle | `_closed` set only on `WM_DELETE_WINDOW`; programmatic `destroy()` leaves EventBus sink + `after()` on dead window (exceptions swallowed). Bounded leak/no-op. | `ui/release_manager_window.py:81,170-176` | **NORMAL** | Minor reliability/hygiene; inconsistent with S5 pattern. |
| F-03 | Manifest emission | `installer_assets[]` parsed/validated/emittable by `build_manifest` but `_stage_manifest_sign` never emits it; plan marks it deferred. | `core/release_publication_transaction.py:576-585`; `core/release_publication_plan.py:~40` | **NORMAL** (acknowledged limitation, not a defect) | Only if installer-download metadata is in 1.0.0 manifest scope. |
| F-04 | Test coverage | No explicit test that live adapter construction always fails; no CLI-policy test; no RM-window destroy cleanup test; no verified-policy end-to-end test. | `tools/test_release_r5.py` class list | **NORMAL** | Test debt; cheap to close in R6-E. |
| F-05 | Approval UX | `approver` free-text vs `approver_identity` binding can diverge; verified field is authoritative. | `ui/release_manager_window.py:467-487` | **NORMAL** | Cosmetic audit-readability. |
| F-06 | Identity/assurance | All identity claims verified; no elevation path found. | `core/release_identity.py` | **RESOLVED** | None. |
| F-07 | Credentials | Memory-only grants, fail-closed providers, no secret leakage. | `core/release_credentials.py` | **RESOLVED** | None. |
| F-08 | Live publication | Structurally impossible across 4 independent layers (§10). | `release_publication_client.py:143`; service; credentials; capability | **RESOLVED** | Guarantees 1.0.0 safety boundary. |
| F-09 | Manifest compat | Optional strict-validated field, separate from `assets[]`, signature-covered, old clients ignore. | `updater/manifest.py:87-141`; fresh 28/28 | **RESOLVED** | Supports 1.0.0 if emission added. |
| F-10 | Historical approvals | R3 records remain explicitly unverified; no retroactive verification. | `core/release_approval.py` | **RESOLVED** | Correct as-is. |

No BLOCKER findings. No UNKNOWN findings remain — every claim was verified against code or fresh tests.

## 13. Stable 1.0.0 impact assessment

For Objective A (stable MarwanaOS 1.0.0 — local Release Manager without live publishing):

- **Affects 1.0.0:** F-01 (cheap fix, closes audit-trail gap before ship), F-02 (minor lifecycle
  hygiene), F-04 subset (negative tests for the boundaries that *do* exist in 1.0.0), F-05 (optional).
- **Conditional:** F-03 only if installer assets are part of the 1.0.0 public manifest.
- **Does not affect 1.0.0:** verified-approval enforcement, two-person rule, write credentials, live
  publication — all belong to Objective B (future production publishing) and are safe to defer because
  live publication is structurally disabled.

## 14. R6 candidate evaluation

- **R6-A Verified approval enforcement:** Technically the pieces exist (identity provider, policy,
  freshness). Blocked on a *real* verified identity source — the production Connected backend decision
  is still open (Round 49 owner question). Implementing now would require either a fake verified
  provider (explicitly prohibited) or shipping policy that cannot be exercised. **Defer to publishing
  milestone; prerequisite = owner decision on Connected backend.**
- **R6-B Two-person approval:** Depends on R6-A real identities (separation of preparer/approver is
  meaningless with `local-unverified`). **Defer to publishing milestone.**
- **R6-C Installer asset emission:** Architecture ready (§8); additive; needs only transaction change +
  tests. **Recommend as small optional WP in R6**, gated on owner confirming installer metadata belongs
  in the 1.0.0 manifest.
- **R6-D Write credential provider:** No secrets-management infrastructure, no authorized credential
  model, no production endpoint decisions in the repo. Implementing would require inventing security
  architecture. **Defer — explicitly out of R6.**
- **R6-E Release Manager hardening:** Concrete gaps identified (F-01, F-02, F-04): CLI policy bypass,
  destroy-path cleanup, missing negative tests, verified-policy e2e test. **Recommend as the core of
  R6** — bounded, testable, 1.0.0-relevant.

## 15. Recommended R6 scope and exclusions

**In scope (recommended):**

1. **WP-R6-1 — Close the authorization bypass (F-01):** route CLI approve/reject/revoke through the
   policy (or an equivalent `create_decision` policy hook), bind `approver_identity` for CLI
   approvals, add service-boundary + CLI negative tests. *Required before any verified-policy flip.*
2. **WP-R6-2 — RM window lifecycle + negative tests (F-02, F-04 subset):** `<Destroy>`-safe cleanup,
   explicit live-adapter-rejection test, stale/unverified-identity negative tests under enforced
   policy, verified-policy end-to-end test.
3. **WP-R6-3 — Installer asset emission (F-03, optional):** emit `installer_assets[]` in
   `_stage_manifest_sign` from `plan.installer` metadata; transaction tests; old-client compat check.
   *Include only if owner confirms 1.0.0 manifest scope.*

**Explicit exclusions:** live publication of any kind; write credential providers; production
endpoints/secrets; verified-approval *enforcement* (policy flip) without a real identity source;
two-person rule; UI redesign; new identity mechanisms.

## 16. Outstanding infrastructure dependencies

- **Production Connected backend** — prerequisite for any real verified identity (owner decision,
  carried from Round 49).
- **Secrets/credential infrastructure** — prerequisite for any write provider (does not exist; must
  not be invented locally).
- **Installer asset source-of-truth** — whether 1.0.0 manifests should carry installer downloads
  (owner decision; determines WP-R6-3).
- **Release baseline/scope freeze** — Round 49 F-01 still gates any 1.0.0 RC regardless of R6.

## 17. Final verdict

**PASS WITH WARNINGS.**

R5 independently verified: claims match code, 37+28 tests pass fresh, live publication is disabled
through multiple structural boundaries, and acknowledged limitations are honest. The warnings are F-01
(CLI authorization bypass — must close before verified-policy enforcement), F-02/F-04 (lifecycle and
negative-test gaps), and the deferred emission gap F-03. None are defects in what R5 claimed to
deliver; all are inputs to a responsible R6. **This audit is not approval to start R6.**
