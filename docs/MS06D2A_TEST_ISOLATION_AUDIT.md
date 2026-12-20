# MS-06D2A — Test-Isolation Audit

READ-ONLY. Verified `tools/test_install_history.py:24-48`.

## Verdict: **PASS**

## Verified

| Requirement | Evidence | Result |
|---|---|---|
| Env restored even when tests fail | `tearDownModule` is invoked by unittest regardless of test outcomes (module teardown is unconditional once setUpModule succeeded) | PASS |
| Test order no longer affects `MARWANAOS_DATA_DIR` | `setUpModule` re-asserts `_TMP` immediately before this module's tests; `tearDownModule` restores the saved value for later modules | PASS |
| 98/98 combined reproducible | Re-ran the exact 11-module command during this audit: **98 tests, OK, 20.7 s** | PASS (executed twice total) |
| No production change for tests | `git diff` shows only the test file changed; `core/config.py` `data_root()` call-time honoring is pre-existing (MS-06b era) | PASS |

## Residual limitations (non-blocking)

- The fix is per-module: OTHER env-binding test modules
  (`test_config_persistence`, `test_broadcast_*`, etc.) still bind env
  at import time. They pass today because their code paths resolve
  paths via import-bound constants (`APP_DATA_DIR`-derived module
  constants), not call-time `data_root()`. If a future module mixes
  call-time resolution with import-time binding, the same collision
  could recur — the pattern is now documented in the test file.
- `tearDownModule` restores the env value captured at `setUpModule`
  time — which is the LAST importer's value in a combined run. This
  preserves the pre-fix status quo for subsequent modules exactly.
- Standalone run (`python tools/test_install_history.py`) unaffected:
  setUpModule sets the same value already bound at import.

## Blocking findings: NONE.
