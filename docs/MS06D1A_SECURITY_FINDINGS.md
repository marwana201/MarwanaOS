# MS-06d.1A — Security Findings

READ-ONLY audit of P1/P2/P3b security posture.

## Verdict: **PASS WITH LIMITATIONS** — no new vulnerabilities; two
bounded findings and one test-coverage gap.

## Findings

### F1 — Lock-order inversion between `data_lock` and service locks — LOW, bounded

`broadcast_service.fetch_and_apply_new_broadcasts` acquires
`data_lock` → then `broadcast_service._lock`/`notification_service._lock`
(via `get_published_broadcasts`, `notify`). The reverse order exists in
`publish_broadcast`, `save_draft`, `retract_broadcast`, `_save_history`
(`self._lock` → `data_lock`).

Two threads in opposing states wait on each other, but the OS lock has
a hard 3 s timeout → the waiter gets `DataLockTimeout`, releases its
service lock, and the other proceeds. **No permanent deadlock, no
corruption** (atomic writes intact). Residual: a concurrent
publish/notify can fail with an exception under rare timing —
availability nit, not integrity. Recommend documenting the canonical
order (service lock → data_lock) or narrowing `fetch_and_apply`'s hold
in post-release hardening.

### F2 — Lockfile-deletion lock-domain split — LOW (previously disclosed)

A same-user process that deletes/replaces
`<data>/.locks/data.lock` creates a second lock domain; two processes
could then hold "the lock" on different inodes. Requires write access
to the user profile (same privilege as deleting user data); impact is
lost updates only — atomic rename still prevents torn files. Fix would
require a stable lock identity (e.g. lock on a directory handle or a
well-known name that is never deleted). Post-release hardening note.

### F3 — `.channel` marker is spoofable cosmetic metadata — INFORMATIONAL

Any same-user process can write `.channel`; worst case is a wrong
channel suffix in the second-instance dialog. Sanitized to a 3-value
whitelist; never read by updater/security/channel-detection logic
(which uses package identity + `channel.marker`). By design.

### F4 — Atomic-write failure path untested — LOW (test gap)

`atomic_write` failure handling (temp cleanup, `False` return) is
code-reviewed but has no fault-injection test. Combined with F1's
exception-propagation path, a persistent write failure surfaces as
`False`/exception depending on call site — pre-existing behavior,
unchanged by MS-06d.1.

## Confirmed secure properties

- No silent unlocked writes anywhere in migrated paths.
- Timeout/exception paths always release the OS lock (`finally`).
- TOFU re-load inside lock closes the pin race.
- No secrets/paths/PII in lock or marker diagnostics.
- `.locks/` and `.channel` contain no sensitive data.
- Dev entrypoints cannot write `.channel` (return before marker code).
- `push_local_broadcasts` writes only repo files (`broadcasts.json`),
  never user-data files — its unlocked `_read_store` cannot corrupt.

## Out-of-scope observation

`release_state.WorkflowStore` per-workflow locks are in-process only;
concurrent CLI + in-app release managers on the same `release-work/`
could interleave. Separate subsystem, pre-existing, flagged to the
release workstream — not an MS-06d.1 defect.
