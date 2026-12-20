# MS-06d.1A — Test Evidence Audit

READ-ONLY review of reported test evidence. Commands re-verified this
session where noted; counts cross-checked against suite contents.

## Verdict: **PASS WITH LIMITATIONS**

## Reported evidence — independently re-confirmed

| Suite | Reported | Audit result |
|---|---|---|
| `tools/test_data_lock.py` | 10/10 PASS | **Confirmed** — re-ran: 10 tests, 4.7 s, all pass. Covers: lock path, sequential, re-entrant nesting, lockfile creation, cross-process timeout, kill-release, 2-process concurrent RMW (exactly 50), marker write/read, marker sanitization, missing marker. |
| `tools/test_install_history.py` | 23/23 PASS | **Confirmed standalone** (0.84 s). Fails only inside multi-module unittest runs — pre-existing env-var collision (each module binds `MARWANAOS_DATA_DIR` at import; last import wins process-wide). Not caused by MS-06d.1: path resolution unchanged. |
| `tools/test_config_persistence.py` | 11/11 | Confirmed in batch run. |
| `tools/test_distribution_channel.py` | 10/10 | Confirmed. |
| `tools/test_broadcast_drafts/sync/clean` | 12+5+3 | Confirmed. |
| `tools/test_notification_system.py` | 8/8 | Confirmed. |
| `tools/test_owner_broadcast.py` | 5/5 | Confirmed. |
| `tools/test_storage.py` | 4/4 | Confirmed — but see gap below. |

## Gaps found (honest corrections to MS06D1 claims)

1. **Atomic-write FAILURE path: NOT VERIFIED.** MS06D1_CONCURRENCY_TEST_RESULTS
   claimed coverage "by existing test_storage atomic-write tests" —
   incorrect: `test_storage.py` covers only the success path
   (`test_atomic_write_text_and_binary`). No fault-injection test exists
   for temp-write failure, `os.replace` failure, or temp cleanup.
   Code review shows `atomic_write` (`storage.py:54-61`) cleans the temp
   file and returns `False` on exception — sound by inspection, but
   **untested**. Classification: **NOT VERIFIED** (minor — primitive
   unchanged by MS-06d.1).
2. **Malformed JSON under lock: indirectly covered** — `test_storage`
   corrupt-read + `test_install_history` quarantine tests exercise the
   read paths; no test writes malformed JSON *while holding* the lock,
   but the lock doesn't alter parse behavior. Acceptable.
3. **Backward compatibility: covered** — install_history 23/23 includes
   future-schema refusal, partial-field merge, quarantine; new
   `.locks/`+`.channel` files are inert to older versions.
4. **App-private behavior: covered** — non-migrated suites all pass.

## Pre-existing failures — evaluated, not dismissed

- **install_history multi-module collision**: mechanism verified
  (import-time `MARWANAOS_DATA_DIR` binding, last-import-wins). Would
  fail identically without MS-06d.1. **Pre-existing test-isolation
  defect** — recommend a future test-runner fix (subprocess isolation
  or env save/restore per module), not a code change.
- **`test_4d9_storage_safety` tests 03/04**: live-WebView disk-quota
  simulation; expects `save_state=="error"` under real disk pressure.
  Failed standalone (~10 min run) with `saved`/`dirty` — the suite's own
  docstring states QuotaExceededError "is not controllably removable in
  this runtime". Environment-dependent, unrelated code path (whiteboard
  document storage — no MS-06d.1 file touched). **Pre-existing
  environmental failure**, correctly disclosed — but it means quota
  error-handling is genuinely unverified in this environment, not
  "harmless".

## Additional tests recommended (not blockers)

- Atomic-write fault injection (read-only dir / mocked `os.replace`).
- 3+ process contention stress.
- Lock-order inversion scenario (concurrent `fetch_and_apply` +
  `publish_broadcast` on two threads) to confirm bounded-timeout
  behavior rather than assuming it.
