# MS-06a — Implementation Map

Pre-implementation audit completed against the actual repository.

## Verified existing system (larger than MS-06 estimate)

- **24 `core/release_*.py` modules, ~9,800 LOC** — not 19.
- **233 `tools/test_*.py` files**, of which ~25 target release management.
- `core/release_state.py` — WorkflowState machine (dry-run only, by
  design: "no publication concepts", terminal `DRY_RUN_COMPLETED`),
  atomic JSON persistence, per-workflow locks.
- `core/release_gates.py` — 12-gate evaluator, fresh re-verification,
  FAIL/STALE/SKIPPED block, APPROVAL_GATE.
- `core/release_approval.py` + `_consumption.py` — append-only,
  TOCTOU-safe, digest-bound approvals.
- `core/release_publication_transaction.py` — idempotent staged ops,
  REMOTE_RESULT_UNKNOWN reconciliation.
- `core/release_config.py` — ReleaseConfig validation; **canonical
  owner already `marwana201`** (comment: repo renamed from marwana20).
- `core/release_integrity.py` — artifact inventory/hash/structure
  verification reused by gates.
- `core/release_orchestrator.py`, `release_pipeline.py`,
  `release_manager_service.py` — dry-run orchestration + UI façade.
- CI: `release.yml` (build+tests+smoke gate), `whiteboard-x64-smoke.yml`,
  `ai-tests.yml`.
- Signing: offline Ed25519 (`tools/sign_manifest.py`), pubkey in
  `updater/integrity.py`; SHA256SUMS per artifact.
- `ms04-prototype/tier1_tests.py` + `ms03-prototype/channel_probe.py` —
  proven Tier-2 probes (prototype location, must be ported to `tools/`).
- `core/app_status.py` — canonical STABLE(16)/BETA(1)/IN_DEVELOPMENT(6);
  `status_for` defaults unknown → beta (fail-safe).
- `core/app_registry.py` — 24 AppDefinitions (incl. hidden/beta-default
  apps: Owner Console, Invitations, AHK Center, Classroom Mode,
  GeoGebra Studio, MarwanaCraft → all classify beta via status_for).

## Implementation map

| Requirement | Decision | Files |
|---|---|---|
| A. Release record | NEW `core/release_record.py` — ReleaseRecord dataclass + schema v1 + evidence digest immutability + ReleaseRecordStore under `_releases/`. Reuses `atomic_write_json`, `utc_now`, ConfigIssue style. Does NOT touch WorkflowRecord (different concern: workflow vs release evidence). | new file |
| B. Static checks | NEW `core/release_static_checks.py` — pure functions returning findings; covers version/channel/arch/manifest-structure/inventory/checksum/metadata consistency + INCONSISTENCY_REGISTER for the 3 named drift items. Reuses `core.version`, `release_config` constants, XML parsing. | new file |
| C. Inventory gate | NEW `core/release_inventory_gate.py` — canonical vs proposed vs verified inventories; fail-closed on unclassified names; evidence dict for release record. | new file |
| D. Tier-2 probes | NEW `tools/tier2_probes.py` — port of ms04-prototype probes (DPAPI, Job Object, loopback, channel, migration) with arch/environment reporting + JSON results; channel probe vendored (ms03-prototype is prototype, not a dependency). NEW `.github/workflows/tier2-probes.yml`. | new files |
| E. State machine | EXTEND `core/release_state.py` — add `ReleaseLifecycle` (10 spec states) + transition table + `assert_publish_allowed()` gate/approval guard. Existing WorkflowState machine UNTOUCHED (its no-publication design is intentional; a separate lifecycle enum in the same module extends, not duplicates). | edit release_state.py |
| F. Audit | ReleaseRecord.gate_results/audit_refs + existing release_events; transitions recorded in lifecycle history. No secrets logged. | covered by A+E |

## Files expected to change

- NEW: `core/release_record.py`, `core/release_static_checks.py`,
  `core/release_inventory_gate.py`, `tools/tier2_probes.py`,
  `.github/workflows/tier2-probes.yml`,
  `tools/test_release_record.py`, `tools/test_release_static_checks.py`,
  `tools/test_release_inventory_gate.py`, `tools/test_release_lifecycle.py`,
  `tools/test_tier2_probes.py`
- EDIT: `core/release_state.py` (append lifecycle section only)
- DOCS: 9 MS06A reports under `docs/`

## Existing tests protecting behavior

`tools/test_release_state.py`, `test_release_gates.py`,
`test_release_approval*.py`, `test_release_orchestrator.py`,
`test_release_config.py`, `test_release_integrity.py`,
`test_release_pipeline.py`, `test_release_publication*.py`,
`test_release_recovery.py`, `test_release_owner_console.py`,
`test_manifest_pipeline.py` — all must still pass (regression run).

## Inconsistency accounting (pre-registered)

| # | Item | Authoritative source | Status |
|---|---|---|---|
| 1 | owner slug marwana201 vs marwana20 | `release_config.CANONICAL_OWNER` + code comment (repo renamed) | RESOLVED in code; stale signed `updater_manifest.json` URLs → intentionally deferred to next signing (old URLs redirect) |
| 2 | arm64 asset → x64 zip in signed manifest | `docs/release_pipeline.md` (x64-only) + `SUPPORTED_ARCHITECTURES` | BLOCKING for any arm64 claim; deferred fix at next manifest signing — cannot edit signed artifact |
| 3 | version.json 1.0.0 vs manifest 1.0.0-beta.5 | `version.json` for builds; manifest = last published beta | Documented drift, not a defect; release record must capture both — classified DEFERRED |

## Stop-condition check

None triggered: existing architecture supports extension; no keys,
credentials, destructive ops, or owner decisions needed to proceed.
