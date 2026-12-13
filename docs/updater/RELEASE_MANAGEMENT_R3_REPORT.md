# MarwanaOS Release Management — Phase R3A + R3B Final Report

## Executive summary

R3 adds the layer that makes a future publication provably identical to what
was verified: an immutable release-candidate digest, human approval records
bound to that digest, a 12-gate artifact-integrity evaluator, and a passive
publication plan. **Nothing can be published.** No writes to GitHub, no
signing, no builds, no tags — verified by inspection and test.

## Architecture changes (all additive)

- `core/release_candidate.py` — canonical candidate identity (`cand-<24 hex>` +
  SHA-256 digest) over all release inputs.
- `core/release_integrity.py` — artifact inventory + fresh re-verification
  (paths, symlinks, SHA-256, ZIP structure, PE arch, manifest, notes).
- `core/release_gates.py` — single evaluator, 12 gates, statuses
  PASS/WARNING/FAIL/SKIPPED/STALE; `approval_permitted` derived, never settable.
- `core/release_approval.py` — typed decisions (APPROVED/REJECTED/REVOKED/
  INVALIDATED), append-only JSONL store, digest-bound invalidation.
- `core/release_publication_plan.py` — passive plan, readiness
  BLOCKED/NEEDS_APPROVAL/APPROVED_FOR_FUTURE_REVIEW, no executable surface.
- `core/release_orchestrator.py` — additive: config snapshot + search dirs in
  stage data (required for config/workspace gates).
- `core/release_events.py` — additive: 14 new EventType values.
- `tools/release_manager.py` — 7 new commands; R2 commands unchanged.

## Live verification (real workspace, real dry-run artifacts)

```
dry-run   -> DRY_RUN_COMPLETED
candidate -> cand-13cd7ea3c4758e7928a2196a
             digest 13cd7ea3c4758e7928a2196a47624e22995525aa0da08b8582430a2874dc0586
integrity -> 12 gates: 11 PASS, APPROVAL_GATE WARNING -> "Approval permitted: YES"
approve   -> APPROVED recorded (approver "marwa", local-unverified)
status    -> VALID (fresh recompute matched)
plan      -> plan-2c49f8f77601, readiness APPROVED_FOR_FUTURE_REVIEW,
             "APPROVED LOCAL PLAN - NO PUBLICATION HAS OCCURRED."
```

## Required answers (§17)

1. **Candidate identity:** `cand-<sha256[:24]>` of a canonical payload binding
   version, channel, repo, source ref+commit, architectures, min version,
   config digest, notes hash, every artifact hash/size/role, manifest-candidate
   hash, validation-outcome digest, inventory digest, preview hash.
2. **Invalidation triggers:** any payload-field change — version/channel,
   source ref/commit, archs, min version, config semantics, notes content,
   any artifact SHA-256/size/role, installer, manifest candidate, preview,
   validation outcomes, inventory composition. Detection: fresh recompute at
   every check; diff via `diff_payloads` reports changed input paths.
3. **TOCTOU:** no stored flag is ever trusted. Approval requires
   `--confirm-digest` == fresh recomputed digest at write time; approval
   status and plan generation both rebuild the candidate (fresh hashes) and
   compare. A change between display and confirm is rejected.
4. **Artifact re-verification:** every gate evaluation re-hashes all
   inventoried files (chunked SHA-256 via `updater.integrity.sha256_file`),
   re-checks resolved-path containment, ZIP readability/structure, PE arch,
   and manifest/notes consistency — fresh, not cached.
5. **Approval records:** append-only `decisions.jsonl`, schema-validated on
   load, corrupt → hard error (never reconstructed). Full candidate payload
   embedded for field-level diffs. INVALIDATED markers appended, never
   overwriting history. Approver labeled `local-unverified`.
6. **Plan binding:** plan stores candidate_id + candidate_digest +
   approval_id; `binding_errors` force BLOCKED on any digest mismatch.
7. **Can the plan execute?** No. Pure data + descriptive strings; no
   callables, commands, or execute method (test-asserted).
8. **Can R3 publish?** No. No publish/upload/deploy code exists; GitHub
   client remains GET-only; signing keys untouched; no builds/commits/tags.
9. **Credentials/keys accessed?** None. Test keys only in tests; production
   Ed25519 key never read.
10. **GitHub writes?** None — zero POST/PATCH/PUT/DELETE anywhere in R3.
11. **R1/R2 contracts preserved?** Yes — all R1+R2 tests green; only additive
    changes (stage-data fields, event types); CLI exit codes unchanged.

## Test results (all executed this session)

| Suite | Result |
|---|---|
| test_release_candidate.py | 16/16 OK |
| test_release_integrity.py | 18/18 OK (1 skip: symlink privilege) |
| test_release_gates.py | 13/13 OK |
| test_release_approval.py | 20/20 OK |
| test_release_publication_plan.py | 13/13 OK |
| test_release_approval_cli.py | 10/10 OK |
| R2 regression (7 files, 86 tests) | all OK |
| R1 regression (config/workspace/manifesting/validator/installer/cli + github_client) | all OK |

Command pattern: `.venv/Scripts/python.exe tools/test_<name>.py`

## Known limitations

- Approver identity is `local-unverified` (no app auth exists).
- Workflows predating R3 lack config snapshots → CONFIGURATION SKIP →
  approval blocked until a fresh dry-run (intentional).
- `installer_assets[]` schema migration still deferred.
- SHA256SUMS inventoried but not cross-verified yet.
- Gate evaluation re-hashes everything each run (correctness over speed).

## R4 recommendation

Only after explicit approval: authenticated approver identity, checksum-file
cross-verification gate, `installer_assets[]` schema design, then — in a
separately approved phase — the first write-capable draft-release upload
consuming `publication-plan` output. **R3 approval ≠ publication permission.**
