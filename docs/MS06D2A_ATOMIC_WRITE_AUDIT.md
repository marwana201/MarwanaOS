# MS-06D2A — Atomic-Write Contract Audit

READ-ONLY. Verified `core/storage.py:24-61` diff + `tools/test_atomic_write_faults.py`.

## Verdict: **PASS WITH LIMITATIONS**

## Verified

| Requirement | Evidence | Result |
|---|---|---|
| mkdir failure returns `False` | Diff: `target.parent.mkdir` moved inside `try` (storage.py:32-33); test `test_unwritable_target_dir_returns_false` passes post-fix | PASS |
| All FS failures follow same contract | Single `except Exception` → log + temp cleanup + `return False` covers mkdir, temp-create, write, fsync, replace | PASS |
| Target intact on failed replace | `os.replace` is atomic on Windows; failure leaves original untouched — proven by replace/fsync/write-failure tests asserting exact original bytes | PASS |
| Temp cleanup | `temp_file.unlink(missing_ok=True)` in except; all 4 failure tests assert zero `*.tmp` litter | PASS |
| Exceptions don't bypass lock release | `atomic_write` returns `False` (no raise); `data_lock` context manager releases in `finally` regardless — proven by `test_lock_released_after_write_failure` | PASS |
| 7 tests genuinely exercise paths | Mock injection at `os.replace`, `os.fsync`, `NamedTemporaryFile`, `tf.write`, and real mkdir-blocker — each asserts `False` + target integrity + no litter | PASS |
| No regression in storage callers | Success path byte-identical (mkdir relocated, same call order otherwise); `write_json`/`safe_modify_json` unchanged; `test_storage` 4/4 PASS | PASS |

## Untested filesystem conditions (honest scope)

- **ENOSPC (real disk full)** — not injected; follows the identical
  `OSError` → `except` → `False` path as the mocked faults. LOW risk.
- **ACL/permission-denied** — same path; untested.
- **Read-only target file attribute** — `os.replace` would fail →
  `False`; untested but same path.
- **`Path.resolve()` failure** (line 28, before `try`) — can raise on
  exotic paths; pre-existing, out of scope.
- **Crash mid-`os.replace`** — OS-atomic on Windows; cannot leave a
  torn target by design.

## Severity assessment

The fixed defect (mkdir outside try) was **LOW-MEDIUM**: it converted a
contract violation into an unhandled exception at call sites — now
uniform `False`. No blocking findings.
