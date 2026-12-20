# MS-06a — Release Record Design

Implementation: `core/release_record.py` (new, ~390 LOC).

## Purpose

Canonical, durable, inspectable evidence record for ONE release
candidate across distribution channels (github / store). Complements —
never replaces — `WorkflowRecord` (per-run dry-run state) and the
approval/publication machinery.

## Schema v1 fields

| Field | Type | Notes |
|---|---|---|
| release_id | str | safe-id regex, unique per store path |
| version | str | required, semver enforced downstream |
| channel | str | `stable` \| `beta` |
| distribution | str | `github` \| `store` |
| target_architecture | str | `x64` \| `arm64` |
| source_ref / source_commit | str | provenance |
| app_inventory | tuple[str] | proposed package snapshot |
| canonical_inventory_digest | str | digest of canonical set at creation |
| build_status | str | pending/running/succeeded/failed |
| test_status | str | pending/running/passed/failed/blocked |
| gate_results | dict | gate → PASS/WARNING/FAIL/SKIPPED/STALE/BLOCKED |
| artifacts | ArtifactMetadata[] | filename, sha256, size, arch, role |
| integrity | dict | checksums/manifest refs — secrets rejected |
| approval_state | str | none/requested/granted/rejected/revoked |
| audit_refs | tuple[str] | workflow ids, gate reports, event ids |
| evidence_digest | str | SHA-256 over canonical evidence payload |
| finalized | bool | seals evidence |
| created_at / updated_at | str | UTC ISO-8601 |

## Key design decisions

1. **Evidence vs lifecycle separation.** The evidence digest covers
   identity/inventory/gates/artifacts/audit-refs — NOT build_status,
   test_status, approval_state, updated_at. Those are process state and
   may advance after finalize (a build finishing must not invalidate
   sealed evidence).
2. **Finalize-once sealing.** `finalize()` validates, digests and sets
   `finalized`. `__setattr__` rejects mutation of evidence fields after
   sealing (`RecordFinalizedError`); `record_gate_result` is likewise
   blocked — late gate results require a new record version.
3. **TOCTOU honesty.** `verify_evidence()` recomputes the digest —
   tampering is detectable, mirroring the approval model's fresh
   re-verification philosophy.
4. **No secrets.** Recursive key scan rejects any field named like
   secret/private_key/password/token/api_key.
5. **Never implies publication.** No field named or valued "published";
   publication is a lifecycle concern (`ReleasePhase`), gated separately.
6. **Deterministic.** Sorted-key JSON digest; atomic writes via existing
   `atomic_write_json`; store under `<workspace>/_releases/`.

## Inspection without privileges

`ReleaseRecordStore.load()` + `to_dict()` are pure reads — the Owner
Console (or any diagnostics view) can render records without publication
rights. `publish_blockers()` produces owner-readable explanations.
