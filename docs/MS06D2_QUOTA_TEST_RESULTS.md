# MS-06d.2 — Quota Test 4D.9 Investigation & Results (Fase 4)

## Verdict: **PASS — error path now verified deterministically**

## Why the original test was environment-dependent

`test_4d9_storage_safety` tests 03/04 push ~0.8 MB incompressible
batches until the WebView2 storage quota fails. Investigation of
`whiteboard/app/src/persistence.js` shows the document backend is
**IndexedDB** (`createPersistentBackend`, line 283) — its quota is a
fraction of FREE DISK (typically tens of % of the drive), not the
~5 MiB localStorage quota that only applies to the legacy fallback.
Reaching it would require writing gigabytes to the temp profile —
infeasible and inappropriate on the daily laptop (and a system-risk
to actually fill the disk). The suite's own docstring already noted
QuotaExceededError "is not controllably removable in this runtime".

## Deterministic alternative found — NO environment change needed

The whiteboard host exposes `POST /__wb_eval` (localhost-only,
`apps/whiteboard_window.py:700`) which evaluates JS in the WebView2,
and `window.__wb.docStore` exposes the live DocumentStore
(`whiteboard/app/src/main.js:4366`). New test
`tools/test_4d9_quota_injection.py` wraps
`docStore.backend.save` so it rejects with
`DOMException('The quota has been exceeded.', 'QuotaExceededError')`
on demand — exercising the REAL flush → catch → `state='error'` →
`/__wb_state_report` path, including UI-visible state fields.

## Executed results — 3/3 PASS in 11.1 s

Isolated `MARWANAOS_DATA_DIR` temp dir; visible WebView2 host; no
system quota, registry, or user-data changes.

| Test | Result | Evidence |
|---|---|---|
| `test_01_patch_backend` | PASS | `/__wb_eval` patch applied (`PATCHED`) |
| `test_02_quota_error_state` | PASS | `save_state='error'`, `has_unsaved_changes=true`, `last_save_error` = "QuotaExceededError: The quota has been exceeded." (<400 chars, named, sanitized) |
| `test_03_recovery_after_fault` | PASS | fault removed → next autosave → `save_state='saved'`, `has_unsaved_changes=false`, `last_save_error=null` — **the live error→saved transition (4D.9 scenario F) that was previously only code-verified is now EXECUTED and PASS** |

## Honest scope notes

- This verifies the error-STATE machine and recovery, not the real
  Chromium/IndexedDB quota detection itself. Real-quota behavior
  remains environment-bound (would need a constrained VM/disk —
  still blocked by the same G3 test-environment gate).
- `storage_warning` was not asserted: it tracks doc/origin SIZE
  (≥4 MiB / origin bytes), not error state — small test docs
  correctly show `storage_warning=false` even in error state.
- The original `test_4d9_storage_safety.py` is unchanged; its
  quota-dependent tests 03/04 remain environment-limited. The new
  suite covers the same assertions deterministically.
