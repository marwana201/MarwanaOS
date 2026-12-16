# Test Results

## `tools/test_startup_benchmark_57.py` — 8/8 OK

| Test | Status |
|---|---|
| test_diag_exe_is_pe_x64 | PASS (post-build) |
| test_diag_isolated_from_dist | PASS |
| test_dist_exe_untouched_timestamp | PASS |
| test_malformed_marker_ignored | PASS |
| test_duplicate_marker_same_content | PASS |
| test_56_report_format_compatible | PASS |
| test_no_user_config_paths_touched_by_harness | PASS |
| test_diag_dirs_do_not_collide_with_dist | PASS |

(Pre-build run showed 2 skips on missing diag exe — expected
guard behavior; all pass now that build exists.)

## `tools/test_startup_benchmark_56.py` — 10/10 OK (re-run)

## Real measurement

- Diagnostic exe: 3/3 successful warm runs, marker version
  beta.5 confirmed each run.
- No anomalies during diag runs (unlike 5.6 first attempt).

## Levels

- ✅ Static provenance (PE header, git, version.json)
- ✅ Harness unit tests
- ✅ Real x64-emulated GUI launches on ARM64 host
- ⚠️ Warm cache only; n=3; dirty-tree build
- ❌ No cold-start; no per-milestone M1–M4 split
