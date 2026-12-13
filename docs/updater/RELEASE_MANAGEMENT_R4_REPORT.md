# MarwanaOS Release Management — Phase R4 Final Report

## Executive summary

R4 builds the controlled publication-execution architecture: typed
execution requests, mandatory fresh preflight, one-time approval
consumption, a narrow adapter boundary, an 8-stage idempotent transaction
with per-operation journals, honest unknown-outcome handling, and
read-only recovery. **Everything executed during R4 was SIMULATED — no
real GitHub write was performed or is possible from shipped code.**

## Architecture changes (all additive)

- `core/release_execution.py` — `ExecutionRequest`, `ExecutionMode`
  (SIMULATED/LIVE), `LiveCapability` (unusable without explicit grant),
  `run_preflight()` (fresh candidate + 12 gates + approval re-eval),
  execution locks, append-only `executions.jsonl`.
- `core/release_approval_consumption.py` — consumption lifecycle
  (AVAILABLE→RESERVED→CONSUMED/RELEASED/INVALIDATED/REVOKED/EXPIRED),
  atomic single-writer store, illegal-transition rejection.
- `core/release_publication_client.py` — `PublicationAdapter` protocol,
  typed RemoteRelease/RemoteAsset, `RemoteResultUnknown`, API-path
  allowlist + repository binding, `LivePublicationAdapter` stub that
  always raises (unimplemented).
- `core/release_simulation_client.py` — disk-persisted simulated remote,
  idempotency keys, failure injection, controlled asset download.
- `core/release_publication_transaction.py` — `PublicationTransaction`
  journal, `PublicationEngine` (8 stages), `run_execution()` orchestrator,
  artifact re-hash at upload, manifest-from-verified-inventory.
- `core/release_recovery.py` — additive `assess_publication()` (read-only).
- `core/release_events.py` — 24 new R4 event types on the existing bus.
- `tools/release_manager.py` — `execution-preview`, `execution-simulate`,
  `execution-status`, `execution-verify`. No live/force/publish commands.

`core/release_state.py` intentionally unchanged: publication lifecycle
lives in the transaction journal, not the dry-run workflow.

## Approval lifecycle (executed)

APPROVED (R3) → preflight re-validates → RESERVED → transaction runs →
side effects possible → CONSUMED (permanent). A second execution against
the same approval is refused (`ConsumptionError` → CLI exit 2). A
reservation is only RELEASED when provably no remote side effect occurred.

## Simulation results (real fixture, real dry-run artifacts)

`execution-simulate` on a live R3-approved workspace: preflight passed →
draft `sim-rel-1` created → assets uploaded → draft verified (remote
re-download + SHA-256 re-hash vs approved inventory) → release published →
manifest generated → manifest published → final verification PASSED →
state `COMPLETED`, approval CONSUMED. Verified via `execution-status` and
`execution-verify` (verdict COMPLETED, approval_consumed=True).

## Failure-injection results

- Upload timeout after remote side effect → op `REMOTE_RESULT_UNKNOWN`,
  tx `REMOTE_RESULT_UNKNOWN`, approval consumed, recovery verdict
  REMOTE_RESULT_UNKNOWN with "reconcile" recommendation.
- Publish timeout → same unknown-state handling; recovery reports
  `remote_side_effects_possible=True` and duplicate-risk entries.
- Second simulate after consumption → REFUSED (exit 2).
- Draft re-call with same idempotency key → same release, no duplicate.
- Asset re-upload same key → no duplicate asset.

## Remote verification results

`draft_verify` and `final_verify` check: tag `v<version>`, target commit,
repository identity, expected-vs-remote asset set (missing AND unexpected
detected), per-asset SHA-256 via controlled download, manifest
availability + version + per-asset hash consistency. Any mismatch fails
the stage and blocks publication.

## Security review

- `GitHubClient` unchanged; `test_get_only_client_unchanged` asserts no
  write methods exist.
- `test_no_real_network_guard` asserts the simulation module contains no
  HTTP imports and all remote ids are `sim-` prefixed.
- `LivePublicationAdapter(...)` always raises — proven by test.
- `new_execution_request(mode=LIVE)` raises — proven by test.
- `--live` CLI flag does not exist — argparse rejects it (test).
- API-path allowlist rejects arbitrary paths/repos (tests).
- No credentials, tokens, or keys read/written/logged anywhere in R4.
- Artifact files re-hashed at upload time; post-approval modification
  aborts execution.

## Test results (all executed)

| Suite | Result |
|---|---|
| tools/test_release_execution.py | 22/22 OK |
| tools/test_release_execution_cli.py | 5/5 OK |
| R3 regression (6 files, 90 tests) | all OK |
| R2 regression (state/orchestrator/preview/events/recovery) | all OK |

## §19 answers

1. **Execute without approval?** No — preflight requires VALID approval
   bound to the exact candidate+plan digests; consumption requires a
   successful reservation.
2. **Approval reusable?** No — CONSUMED is terminal; RESERVED blocks
   concurrent use; single-use enforced in the consumption store.
3. **Crash during execution?** Journal persisted after every stage;
   recovery reports the exact state, remote-side-effect possibility, and
   duplicate risks. Nothing auto-resumes.
4. **Remote timeout?** `RemoteResultUnknown` — op flagged unknown, tx
   state UNKNOWN, approval consumed, manual reconciliation required.
   Never treated as failure or success.
5. **Duplicate releases?** Deterministic op_ids + idempotency keys +
   remote reconciliation before retry; simulated proof: second draft call
   returns the same release.
6. **Asset verification?** Remote re-download + local SHA-256 vs approved
   inventory at draft_verify AND final_verify; metadata digests never
   trusted alone.
7. **Manifest sequencing?** Generated only after release publication,
   from the verified inventory; publish is a separate stage; final
   verification re-reads it remotely.
8. **Partial publication?** Explicit TransactionState values
   (ASSET_UPLOAD_PARTIAL, MANIFEST_PENDING, FINAL_VERIFICATION_PENDING,
   etc.) + persisted ops distinguish local/remote/unknown outcomes.
9. **Recovery publish automatically?** No — assessment is read-only;
   recommendations require human action.
10. **Recovery delete automatically?** No — nothing deletes remote or
    local resources anywhere in R4.
11. **GET-only client still GET-only?** Yes — unmodified; test-asserted.
12. **Real GitHub writes?** None — zero; simulation only.
13. **Production credentials accessed?** None.
14. **Production private key accessed?** No — no signing key is read;
    tests use no keys at all (manifest generated unsigned in simulation).
15. **Releases/tags created?** No — only `sim-` resources in a temp dir.
16. **R1/R2/R3 contracts preserved?** Yes — all regression suites green;
    only additive changes (events, recovery function, CLI commands).

## Known limitations

- Simulation is behavioral, not HTTP-wire-faithful.
- `installer_assets[]` still deferred; installers upload as assets but
  aren't manifest-declared.
- Cross-process execution locking is by convention (single operator).
- No automated retry/backoff; resume is manual via idempotent ops.
- Live path is a defined boundary, not an implementation — by design.

## R5 recommendation

Only after explicit approval: (a) `installer_assets[]` schema design with
old-client compatibility proof, (b) authenticated approver identity,
(c) live adapter implementation behind `LiveCapability` + `authorize_live`
with a fine-grained token, (d) Release Manager UI on the EventBus,
(e) a separately authorized first real publication runbook. **R4 approval
≠ publication permission.**
