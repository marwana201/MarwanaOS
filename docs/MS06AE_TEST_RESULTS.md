# MS-06ae — Test Results

## New tests: `tools/test_startup_trace.py` — 9/9 PASS

| Test | Covers |
|---|---|
| `test_disabled_by_default` | env unset ⇒ `enabled()` False, no file written |
| `test_disabled_mark_is_noop` | marks with tracing off produce zero output, no exceptions |
| `test_enabled_via_env_flag` | `MARWANAOS_STARTUP_TRACE=1` enables |
| `test_enabled_via_file_override_alone` | `MARWANAOS_STARTUP_TRACE_FILE` alone enables |
| `test_marks_write_ordered_jsonl` | phase order preserved, `t_rel_ms` monotonic, schema exactly `{name,t_rel_ms,pid}`, first mark = 0.0 |
| `test_missing_optional_phases_ok` | sparse phase sets (minimized start, early returns) stay ordered |
| `test_write_failure_never_raises` | broken writer path / open() failure swallowed |
| `test_no_sensitive_content` | output contains no paths/env values; names match `^[a-z0-9_]+$` |
| `test_enabled_cache_stable` | env read once per process (cached) |

## Regression checks

- `python -c "import ast; ast.parse(...)"` on `main.py`, `ui/boot.py`,
  `core/startup_trace.py` — clean.
- `python -c "import main"` with trace enabled — wrote expected marks;
  module import path unchanged otherwise.
- Disabled-path cost: single cached boolean per `mark()`; marks sit inside
  existing try/except regions or are themselves exception-safe — startup
  behavior identical when env unset.
- Existing suites not re-run in full for this phase (instrumentation is
  additive and env-gated); recommend running the standard set
  (`test_msix_*`, `test_startup_benchmark_*`, UI smoke) before any commit —
  flagged as pre-commit checklist, not yet executed.

## Baseline executable validation

- `MarwanaOS-Baseline.spec` builds clean (PyInstaller 6.22.3, ~33 s).
- `msix_tier3_smoke.py --runs 3` against `dist-baseline` exe: window P50
  0.517 s, marker P50 1.02 s, RSS max 49.8 MB, 0 crashes, markers+isolation
  contract verified — harness-compatible.

## Not yet validated (requires authorization)

- Full GUI launch with trace on CI runner (needs workflow env passthrough
  or manual run).
- Frozen-import census (`-X importtime` does not apply to PyInstaller
  frozen apps; trace marks bound it instead).
