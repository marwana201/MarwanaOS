# MS-06b — Migration Implementation

## Module: `core/store_migration.py`

`run_copy_verify_migration(src_root, dst_root, *, allow_user_data_dir=False, preserve_empty_dirs=True)`

### Phases

1. **Preflight** — source exists & non-empty; destination must NOT
   exist (no merge/overwrite); real-user-data guard.
2. **Inventory** — SHA-256 of every source file (relative paths).
3. **Copy** — file-by-file `copy2` (metadata preserved), empty dirs
   optionally preserved.
4. **Verify** — recompute destination checksums; ANY mismatch →
   `verify_failed` + destination tree deleted (rollback); source
   reported intact.
5. **Result** — `MigrationResult` with counts, mismatches, blockers,
   rollback flag.

### Safety properties (tested)

| Property | Test |
|---|---|
| Byte-identical copy incl. binary blobs | `test_completed_copies_and_verifies` |
| Empty dirs preserved | same |
| Source never modified | same |
| Missing source → preflight_failed | `test_missing_source_fails_preflight` |
| Existing destination refused, untouched | `test_existing_destination_refused` |
| Real `%LOCALAPPDATA%\MarwanaOS` refused | `test_real_user_data_dir_refused` |
| Verify failure → dst deleted, src intact | `test_verify_failure_rolls_back` |
| Empty source refused | `test_empty_source_refused` |

### What is deliberately NOT handled yet

- **DPAPI secrets**: copied as opaque bytes — correct for same-user
  same-machine migration; cross-machine DPAPI migration is out of scope
  and documented as such.
- **WebView2 profiles**: file locks and path remapping need a real
  packaged run (Tier-3).
- **In-place upgrade over a live install**: explicitly not attempted.
- **Autostart/Run-key carry-over**: not tested; StartupTask is disabled.
- **Production invocation path**: no caller wires this to a real
  migration yet — it is a tested, safe building block awaiting the
  packaged-validation phase.

## Relationship to MS-03 findings

Implements exactly the copy-then-verify pattern the MS-03 spike
validated on synthetic data, now as deterministic reusable code with
preflight refusals and rollback. The spike's open items (DPAPI, WebView2,
packaged file access) remain open — honestly carried forward.
