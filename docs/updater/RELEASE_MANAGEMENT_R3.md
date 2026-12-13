# MarwanaOS Release Management — Phase R3A + R3B

Immutable release-candidate identity, human approval bound to an exact
digest, comprehensive artifact-integrity gates, and a passive publication
plan. **R3 cannot publish anything.** Approval means only: *"a human
reviewed and approved this exact local plan"* — it is not publication
permission, and no code path can act on it.

Builds on R1 (`RELEASE_MANAGEMENT_R1.md`) and R2
(`RELEASE_MANAGEMENT_R2.md`). All R1/R2 contracts are preserved; the only
R2 change is additive (config snapshot + search-dir recording).

---

## 1. Candidate identity (`core/release_candidate.py`)

A `ReleaseCandidate` is identified by `candidate_id = "cand-" +
sha256(payload)[:24]` where the payload canonically binds **every**
relevant input:

| Payload field | Source |
|---|---|
| `schema_version`, `workflow_id`, `version`, `channel` | workflow record |
| `repository`, `source_ref`, `source_commit` | config snapshot + source stage |
| `architectures`, `minimum_version` | config snapshot |
| `config_digest` | semantic config subset (see §2) |
| `release_notes_sha256` | fresh hash of notes file |
| `app_packages[]` | per-package `{role, filename, sha256, size, arch, version}` |
| `installer` | same shape, `null` when absent |
| `supporting[]` | checksum/notes/manifest-candidate entries |
| `manifest_candidate_sha256` | hash of candidate manifest file |
| `validation_digest` | digest of validation *outcomes* (check_id/status/expected/actual — paths & messages stripped) |
| `artifact_inventory_digest` | digest of the full sorted inventory |
| `preview_sha256` | hash of the dry-run preview file |
| `unhashed_artifacts` | explicit list, never silent |

**Excluded by design:** absolute machine paths, timestamps (except
`created_at` outside the payload), tokens, keys, env values.

`build_candidate()` requires `DRY_RUN_COMPLETED` and re-hashes every
artifact *fresh* (`fresh_hashes=True` default) — cached hashes are never
trusted at the boundary.

## 2. Canonicalization contract

Single implementation: `canonical_json_bytes(obj)` =
`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)`
UTF-8. `digest_obj` = SHA-256 over those bytes. Rules: recursive key sort,
lists pre-sorted by callers where order is meaningless, explicit `null`
for absent optionals, no timestamps/paths/secrets in payloads. This is the
only canonicalizer used for R3 digests (the manifest signer keeps its own
`updater.integrity.canonicalize_manifest_payload` — different domain,
unchanged).

`config_digest` covers only semantic fields: version, channel, source_ref,
source_commit, release_notes_path, minimum_version, architectures,
repository_owner/name, manifest_url, assets. `workspace_root` and other
machine-local paths are excluded.

## 3. Approval model (`core/release_approval.py`)

`ApprovalRecord` (schema v1, policy `r3-approval-v1`): approval_id
(`appr-<utc>-<rand6>`), decision, candidate_id, candidate_digest,
workflow_id, preview_sha256, approver, approver_kind
(`local-unverified` — honest label; no authenticated identity exists),
decided_at, validation_digest, artifact_inventory_digest, note,
revokes_approval_id, and the **full candidate payload** (enables field-level
invalidation diffs).

Decisions: `APPROVED`, `REJECTED`, `REVOKED`, `INVALIDATED` (system audit
marker only). Store = append-only `approval/decisions.jsonl` under the
workspace; every line validated on load; corrupt lines raise
`ApprovalError` — never silently reconstructed.

`create_decision()` enforces:
- approver identifier non-empty;
- APPROVED requires `approval_permitted=True` (caller passes the fresh
  gate verdict — gates themselves cannot be forced);
- duplicate APPROVED for the same candidate refused;
- REVOKED requires `revokes_approval_id`;
- **TOCTOU guard:** `confirm_digest` must equal the *freshly recomputed*
  candidate digest — anything displayed for review that has since changed
  is rejected.

## 4. Approval invalidation

Validity is **always recomputed**: `evaluate_approval_status()` rebuilds
the candidate (fresh hashes) and compares digests. A stored APPROVED is
proof only that *that digest* was approved *at that time*.

- Same workflow, different digest → `INVALIDATED` with
  `changed_inputs` (dotted payload paths via `diff_payloads`) and an
  appended INVALIDATED audit record — history is never edited.
- Statuses: `VALID`, `INVALIDATED`, `REJECTED`, `REVOKED`, `NONE`.
- Invalidation triggers = any payload change: version, channel, source
  ref/commit, architectures, minimum_version, config semantics, notes
  hash, any artifact SHA-256/size, installer, manifest candidate, preview,
  validation outcomes, inventory composition.

## 5. Artifact inventory (`core/release_integrity.py`)

`ArtifactRole`: APPLICATION_PACKAGE, INSTALLER, RELEASE_NOTES,
MANIFEST_CANDIDATE, SUPPORTING_FILE — mapped from R2 discovery roles;
installers can never be app packages (double-guarded in
`verify_application_package` and `verify_manifest_candidate`).

`InventoryEntry`: artifact_id, role, filename, path, size, sha256
(fresh), architecture, version, validation_status, expected_status
(required/optional), discovery_source, verified_at, recorded_sha256.

Verification per entry: resolved-path safety (`resolve_safe` — must stay
inside workspace/artifact dirs/repo; symlink escapes rejected), existence,
regular-file, fresh SHA-256 via `updater.integrity.sha256_file`, compare
vs recorded digest. Deep checks reuse `ArtifactValidator` +
`updater.package` (safe extraction to temp only) + `binary_architecture`
(native PE arch — no Prism/alias confusion) + `package_version`.
`detect_unexpected_files()` scans recorded search dirs for
artifact-pattern files absent from the inventory.

## 6. Integrity gates (`core/release_gates.py`)

`evaluate_gates()` — one evaluator, fresh verification everywhere:

| Gate | FAIL/STALE condition |
|---|---|
| CONFIGURATION | config snapshot missing→SKIPPED; validate() errors→FAIL |
| SOURCE | no resolved commit → FAIL |
| WORKSPACE | dir/metadata missing or version mismatch → FAIL |
| ARTIFACT_INVENTORY | missing required roles, no packages, unexpected files → FAIL |
| ARTIFACT_HASH | unreadable/missing → FAIL; hash ≠ recorded → **STALE** |
| PACKAGE_STRUCTURE | zip/installer deep-verify problems → FAIL |
| ARCHITECTURE | native PE arch ≠ expected → FAIL |
| VERSION_CONSISTENCY | validator version-consistency failures → FAIL |
| MANIFEST_CONSISTENCY | version/min/assets/hashes/arch/URL/installer-in-assets → FAIL |
| RELEASE_NOTES | missing/empty/unreadable → FAIL; hash ≠ candidate → **STALE** |
| PREVIEW_INTEGRITY | unreadable → FAIL; artifact/preview hash drift → **STALE** |
| APPROVAL | informational: VALID→PASS, none→WARNING, invalidated→STALE, rejected/revoked→WARNING |

`GateReport.ok` = no FAIL, no STALE, and no SKIPPED on any gate except
APPROVAL. `approval_permitted` = `ok`. Gates cannot be forced by callers.

## 7. Publication plan (`core/release_publication_plan.py`)

Passive dataclass → JSON. Fields: plan schema/id, candidate id+digest,
workflow id, version/channel/repo/source ref+commit/architectures/min
version, app-package + installer inventories with hashes, notes/manifest/
preview hashes, per-gate summary, bound approval record, readiness,
binding_errors, `future_operations` (7 descriptive strings — draft
release, upload packages, installer mechanism, remote verify, publish,
signed manifest, live verification — **descriptions only, no callables,
no commands, no execute method**), disclaimer, timestamp.

Readiness: `BLOCKED` | `NEEDS_APPROVAL` | `APPROVED_FOR_FUTURE_REVIEW`.
Binding enforced: gate-report digest, approval digest and candidate_id
must all match — any mismatch → `binding_errors` + BLOCKED. Approved
plans carry `APPROVED LOCAL PLAN — NO PUBLICATION HAS OCCURRED.`

## 8. Persistence & audit

- `<ws>/approval/decisions.jsonl` — append-only, schema-validated, corrupt → `ApprovalError`.
- `<ws>/approval/candidate.json` — latest computed candidate (derived cache).
- `<ws>/integrity/gate-report.json` — latest gate report.
- `<ws>/publication-plan/plan-<id>.json` — unique per plan, never overwritten.
- All writes atomic (`atomic_write_json`); approval appends are single-write append mode.
- R3 events on the existing `EventBus`: CANDIDATE_CREATED,
  INTEGRITY_CHECK_STARTED/COMPLETED/FAILED, GATE_PASSED/GATE_FAILED,
  APPROVAL_REQUESTED/CREATED/REJECTED/REVOKED/INVALIDATED/REVALIDATED,
  PUBLICATION_PLAN_CREATED/BLOCKED. No secrets in events.

## 9. CLI (`tools/release_manager.py`)

```
candidate         --workflow-id ID --root DIR
integrity         --workflow-id ID --root DIR
approve           --workflow-id ID --root DIR --approver NAME \
                   --confirm-digest HEX [--note TXT]
reject            ... same args
revoke            ... + --revokes APPROVAL_ID
approval-status   --workflow-id ID --root DIR
publication-plan  --workflow-id ID --root DIR
```

`--root` = workspace root containing `_workflows/` and `<version>/`.
Approve prints the full review summary (version, repo, source, candidate
id+digest, every ZIP/installer hash, notes/manifest hashes, approver)
before recording; `--confirm-digest` must equal the fresh digest.
Exit codes preserved: 0 success · 1 usage/IO · 2 blocked/refused ·
3 FAILED · 4 CANCELLED · 5 corrupt state. `approval-status` returns 0 only
for VALID, 2 otherwise.

## 10. Security boundaries

- GitHub: untouched — still strictly GET-only; R3 adds no client calls.
- Signing: no keys read; candidate manifest remains unsigned.
- Approver identity honestly labeled `local-unverified`.
- No builds, installs, commits, tags, pushes, uploads — nothing executable
  exists in plan/approval/candidate modules.
- Path safety: resolved-path containment, symlink-escape rejection, safe
  archive extraction to temp dirs only, no deletes.
- TOCTOU: approval and plan consumption always recompute; stored flags
  are never trusted.

## 11. Test commands

```
.venv/Scripts/python.exe tools/test_release_candidate.py          # 16
.venv/Scripts/python.exe tools/test_release_integrity.py          # 18 (1 skip: symlink privs)
.venv/Scripts/python.exe tools/test_release_gates.py              # 13
.venv/Scripts/python.exe tools/test_release_approval.py           # 20
.venv/Scripts/python.exe tools/test_release_publication_plan.py   # 13
.venv/Scripts/python.exe tools/test_release_approval_cli.py       # 10
```

## 12. Known limitations

- `local-unverified` approver identity — no authenticated user concept yet.
- `--remote` still limited to `get_ref`; no release listing wired.
- SHA256SUMS files inventoried but not yet cross-verified against hashes.
- `installer_assets[]` schema migration still deferred.
- Gate evaluation re-hashes everything (correct at security boundary;
  large artifacts cost one pass per command).
- Workflows created before R3 lack `release-config.snapshot.json` →
  CONFIGURATION gate SKIPs → approval blocked (by design; re-run dry-run).

## 13. Deferred decisions

- Authenticated approver identity (needs app-level auth integration).
- `installer_assets[]` manifest schema + client compatibility.
- Checksum-file cross-verification gate.
- Recovery→resume, Release Manager UI, and any write-capable phase —
  all require separate explicit approval.
