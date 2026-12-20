# MS-06d.2 — Test-Isolation Repair (Fase 3)

## Verdict: **PASS — fixed without production changes**

## Root cause (confirmed)

`MARWANAOS_DATA_DIR` is process-global. `tools/test_install_history.py`
sets it at MODULE IMPORT time (line ~21), but `core.config.data_root()`
honors it at CALL time. In a combined `python -m unittest a b c ...`
run, unittest imports ALL modules before running any test — so the
LAST-imported env-setting module wins for the entire session, and
install-history tests read another module's temp profile (observed:
`profile_class 'existing'` instead of `'new'`, boot counts ~164 from a
shared file).

This is a TEST defect, not production: production never changes the
variable at runtime.

## Fix — `tools/test_install_history.py` only

Added `setUpModule()`/`tearDownModule()`:

- `setUpModule` re-asserts `MARWANAOS_DATA_DIR = _TMP` immediately
  before this module's tests run — correct regardless of which module
  imported last.
- `tearDownModule` restores the previous env value so modules running
  after us see exactly what they saw before.

No production code touched; no test semantics changed; standalone runs
(`python tools/test_install_history.py`) unaffected — setUpModule sets
the same value already bound at import.

## Verification

| Run | Result |
|---|---|
| `python tools/test_install_history.py` (standalone) | 23/23 PASS |
| Combined: data_lock + distribution_channel + storage + install_history + config_persistence + broadcast_drafts + broadcast_sync + broadcasts_clean + notification_system + owner_broadcast + atomic_write_faults | **98/98 PASS** — install_history now passes inside the combined run that previously produced 16 failures + 1 error |

Reproducibility: deterministic — setUpModule runs once per module
load; env save/restore is symmetric. Other env-binding test modules
could adopt the same pattern if they ever collide; only
install_history was affected because it is the only suite whose code
path resolves the data root at call time (`data_dir()`/`data_root()`)
rather than binding `APP_DATA_DIR` constants at import.
