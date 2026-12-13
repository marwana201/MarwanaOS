# MarwanaOS Release Management — Phase R4

Controlled publication execution architecture: typed execution requests,
one-time approval consumption, a narrow publication-adapter boundary, an
8-stage idempotent transaction, honest partial-failure modeling, and
read-only recovery. **During R4 the only executable mode is SIMULATED —
no real GitHub write is possible from any shipped code path.**

Builds on R1–R3 (`RELEASE_MANAGEMENT_R1.md` … `RELEASE_MANAGEMENT_R3.md`).
All prior contracts preserved; changes are additive.

---

## 1. Execution architecture

```
release_manager.py (CLI, SIMULATED only)
    └─ core/release_execution.py      request, modes, preflight, locks, store
        └─ core/release_publication_transaction.py   8-stage engine + journal
            └─ PublicationAdapter (Protocol)
                ├─ core/release_simulation_client.py   ← only R4 implementation
                └─ core/release_publication_client.py  boundary + LIVE stub
```

`run_execution()` orchestrates: persist REQUESTED → `run_preflight()`
(fresh candidate rebuild + all 12 gates + approval re-evaluation) →
`ConsumptionStore.reserve()` → `PublicationEngine.run()` → on any state
that may have remote side effects, `consume()` the approval permanently.

## 2. Execution request (`ExecutionRequest`)

Frozen dataclass: execution_id, workflow_id, plan_id, candidate_id,
candidate_digest, approval_id, version, repository, mode, requested_at,
schema_version. `new_execution_request()` refuses `LIVE` outright.

`ExecutionMode`: `SIMULATED` | `LIVE`. `LiveCapability` exists but has no
constructor path from config/env/CLI and requires a ≥16-char explicit
token plus an `authorize_live()` grant — and even then
`LivePublicationAdapter.__init__` raises "not implemented in R4".

## 3. Approval consumption (`core/release_approval_consumption.py`)

Separate append-safe store at `<ws>/approval/consumptions.json`
(schema-validated, atomic writes, history per record). States:

```
AVAILABLE → RESERVED → CONSUMED   (terminal, single-use)
                └→ RELEASED        (reservation cancelled pre-side-effects)
AVAILABLE/RESERVED/RELEASED → INVALIDATED | REVOKED | EXPIRED
```

`reserve()` fails on CONSUMED, on RESERVED-by-another-execution (no silent
stealing — recovery must reconcile), and on terminal states. `consume()`
requires the reservation to belong to the same execution_id. `release()`
is only legal from RESERVED and is used solely when provably no remote
side effect occurred (preflight failure path never reaches it because
reservation happens after preflight).

## 4. Publication adapter boundary

`PublicationAdapter` Protocol: `create_draft_release`, `upload_asset`,
`list_assets`, `download_asset`, `publish_release`, `publish_manifest`,
`get_release`, `get_manifest`. Typed `RemoteRelease`/`RemoteAsset` results.
No arbitrary HTTP, no arbitrary URLs.

`validate_api_path()` enforces an endpoint allowlist
(`/repos/{owner}/{repo}/releases[...]` shapes only) and repository
identity match — defense-in-depth for any future live adapter.

`core/github_client.py` is **unchanged and still GET-only** — verified by
`test_get_only_client_unchanged`.

## 5. Simulation adapter

`SimulationPublicationClient` persists fake remote state under a caller-
chosen dir (default temp): releases, assets (content blobs on disk),
manifests. All ids `sim-` prefixed. Supports `fail_plan` injection and
`inspect_release_by_tag`/`all_releases` for reconciliation. Idempotency:
`idempotency_key` on draft creation and asset upload prevents duplicates.
`download_asset` returns raw bytes so callers re-hash locally — metadata
digests are never trusted alone.

## 6. Publication transaction (`core/release_publication_transaction.py`)

`PublicationTransaction` — persisted journal at
`<ws>/publication-execution/<execution_id>.json`, saved after EVERY stage.

Stages (fixed order): `preflight → draft → asset_upload → draft_verify →
publish_release → manifest_sign → manifest_publish → final_verify`.

Every operation gets a deterministic `op_id = sha256(execution_id|stage|
kind|target)[:16]` plus a `request_fingerprint`. Before any remote call the
engine reconciles: COMPLETED ops are skipped, `REMOTE_RESULT_UNKNOWN` ops
are reconciled against remote state (draft by tag, asset by name, manifest
by URL, published flag) — never blindly repeated.

`draft_verify` and `final_verify` download every asset and re-hash against
the approved SHA-256 inventory; tag/commit/repo/asset-set mismatches fail
the stage. Manifest is generated from the *verified* inventory only after
release publication; an injected `signer` (test keys only) signs it;
publication is a separate stage; final verification re-reads everything.

`TransactionState`: NOT_STARTED, PREFLIGHT_FAILED, DRAFT_CREATED,
ASSET_UPLOAD_IN_PARTIAL variants, DRAFT_VERIFICATION_FAILED,
RELEASE_PUBLISHED, MANIFEST_PENDING, MANIFEST_PUBLISHED,
FINAL_VERIFICATION_PENDING, COMPLETED, REMOTE_RESULT_UNKNOWN,
RECOVERY_REQUIRED, FAILED. `may_have_remote_side_effects()` marks every
state where a remote resource may exist — those consume the approval.

## 7. Idempotency & unknown outcomes

- Stable op_ids + fingerprints persisted per attempt.
- Timeout/lost-response → `RemoteResultUnknown` → op marked
  `REMOTE_RESULT_UNKNOWN`, tx state `REMOTE_RESULT_UNKNOWN`, approval
  consumed (side effects possible), recovery required.
- Retry path reconciles remote state first; unreconcilable unknowns raise
  for human review.
- HTTP errors are `FAILED` (definitive), distinct from unknown.

## 8. Recovery (`assess_publication` in `core/release_recovery.py`)

Read-only assessment of a transaction journal + optional adapter remote
inspection. Verdicts mirror transaction states plus CORRUPT/MISSING.
Reports: remote-side-effects-possible, approval-consumed, duplicate-risk
list (completed ops with remote ids, unknown ops), conservative
recommendations. **Never resumes, publishes, deletes, or releases an
approval.** R2 `assess_state_file` untouched.

## 9. State machine

`WorkflowState` is deliberately NOT extended: the dry-run workflow stays
terminal at `DRY_RUN_COMPLETED`; publication lifecycle lives in the
separate `PublicationTransaction` journal, which has its own explicit
state set. This preserves every R2 transition guarantee — a workflow can
never jump to "published" because no such workflow state exists.

## 10. Authentication & permissions

No credentials are used in R4. The simulation needs none. A future live
adapter needs a fine-grained token scoped to the single repository with
`contents:write` + `issues:write`-equivalent release permissions — to be
defined in the separately authorized live phase. R3's
`local-unverified` approver identity must be replaced by an authenticated
identity before any real execution.

## 11. Security boundaries

- GitHub client: GET-only, unmodified.
- Live adapter: unimplemented; construction always raises.
- CLI: no `--live`, no `--force`, no publish/upload/deploy commands.
- Signing: only via injected signer; production key never touched.
- Credentials: none read, stored, logged, or emitted in events.
- Artifact re-hash at upload time (fresh SHA-256 vs approved digest) —
  a changed file aborts execution.
- API path allowlist + repository binding for any future adapter.

## 12. CLI

```
execution-preview   --workflow-id ID --root DIR [--plan-id ID]
execution-simulate  ... [--remote-dir DIR]
execution-status    ... --execution-id ID
execution-recover   (via execution-verify) ... --execution-id ID [--remote-dir DIR]
```

Exit codes preserved: 0 ok · 1 I/O · 2 blocked/refused/failed · 5 corrupt.
All simulate output ends with `SIMULATED — NO GITHUB CHANGES HAVE OCCURRED.`

## 13. Test commands

```
.venv/Scripts/python.exe tools/test_release_execution.py          # 22
.venv/Scripts/python.exe tools/test_release_execution_cli.py      # 5
```

## 14. Known limitations

- Simulation fidelity is behavioral, not wire-level (no HTTP shapes).
- `installer_assets[]` manifest schema still deferred — installers upload
  as release assets but are not yet manifest-declared.
- In-process execution lock + persisted journal; cross-process locking is
  single-writer-by-convention (one operator).
- No retry-with-backoff loop; retries are manual/idempotent-resume.
- Rate limiting/timeouts are modeled, not exercised against real API.

## 15. Deferred decisions

- Live adapter implementation + credential management (separate approval).
- `installer_assets[]` schema + old-client compatibility proof.
- Authenticated approver identity for production execution.
- Release Manager UI consuming the new event types.
