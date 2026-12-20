# MS-06d.2 — Atomic-Write Fault Injection (Fase 1)

## Verdict: **PASS — plus one real defect found and fixed**

## Defect discovered

`core/storage.py::atomic_write` called `target.parent.mkdir(...)` BEFORE
the `try` block. A mkdir failure (e.g. target parent is an existing
file) raised `FileExistsError`/`PermissionError` instead of returning
`False` — violating the function's bool contract and bypassing every
caller's `if not atomic_write(...)` handling.

**Fix applied** (`core/storage.py:32-33`): `mkdir` moved inside the
`try`, so ALL failure modes now uniformly log + return `False`.
Minimal, contract-aligning change; no behavior change on success paths.

## New tests — `tools/test_atomic_write_faults.py` (7/7 PASS, 0.5 s)

| Test | Scenario | Verified |
|---|---|---|
| `test_replace_failure_preserves_target_and_cleans_temp` | `os.replace` raises mid-replace | returns `False`; target bytes unchanged; zero `*.tmp` litter |
| `test_fsync_failure_preserves_target` | `os.fsync` raises | `False`; target intact; temp cleaned |
| `test_temp_create_failure_returns_false` | `NamedTemporaryFile` raises | `False`; target intact |
| `test_unwritable_target_dir_returns_false` | parent path is a file (mkdir failure — the defect) | `False` after fix; blocker untouched |
| `test_write_failure_mid_stream_preserves_target` | `tf.write` raises inside temp file | `False`; target intact; temp cleaned |
| `test_lock_released_after_write_failure` | failed write inside `data_lock()` | lock re-acquirable immediately; `.locks/data.lock` exists |
| `test_success_still_replaces_atomically` | control: normal write | `True`; content replaced; no litter |

All tests use `tempfile.TemporaryDirectory` + `unittest.mock` fault
injection — no real user data, no disk filling, no system changes.

## Coverage honesty

Tested: temp-create, mid-stream write, fsync, and replace failures —
the four real fault points of the primitive — plus mkdir (the found
defect) and lock-release interaction. NOT tested: actual disk-full
(ENOSPC) — cannot be induced safely; `OSError` handling is uniform so
ENOSPC follows the same path as the injected `OSError`s. Permission
errors (ACL) similarly untested but same code path. No claim of
exhaustive coverage is made.
