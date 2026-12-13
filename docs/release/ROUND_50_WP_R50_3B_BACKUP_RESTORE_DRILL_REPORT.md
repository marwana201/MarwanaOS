# ROUND 50 · WP-R50-3b — Isolated Backup-to-Restore Drill Report

**Date:** 2026-12-04 · **Type:** isolated end-to-end validation ·
**Verdict: BACKUP/RESTORE PASS WITH LIMITATIONS (one LOW defect found)**

---

## 1. Executive verdict

A real end-to-end backup→verify→restore drill was executed against
fully disposable synthetic profiles in `%TEMP%`. Backup creation,
SHA-256 manifest verification, and restore all worked; **all 4
restored files were byte-identical** to the source (hash-verified).
Failure handling rejects missing manifests, missing members, and
archive path traversal. **One LOW defect** found: the traversal guard
raises `NameError` (`SecurityError` is not imported in
`core/backup.py`) — the restore still refuses safely via the generic
`except`, so there is **no security impact**, but the intended
exception path is broken.

## 2. Repository and working-tree baseline

- Branch `main`, HEAD `6372ac0` = `origin/main` — unchanged.
- Porcelain: **405 entries** (401 → +4; continued parallel WIP —
  release-gates approval-status normalization, M6-6 chat input,
  math_input_server font-pattern hardening — preserved).

## 3. Isolation strategy and disposable paths

- `BackupManager` accepts explicit `backup_dir` + `source_paths` →
  fully redirected; **no production profile touched**.
- Disposable root: `C:\Users\marwa\AppData\Local\Temp\r503b_*`
  (created and deleted by the drill; verified gone afterward).
- Restore destination was a *second* empty disposable dir — real
  `%LOCALAPPDATA%\MarwanaOS` never referenced.

## 4. Implementation inspected

`core/backup.py` (215 lines): `BackupManager.create_snapshot` →
`.mbak` zip + `manifest.json` (v1.0, per-file sha256/size/relpath);
`verify_snapshot` → manifest presence + per-file hash check;
`restore_snapshot` → verify-then-extract with zip-slip guard;
`_prune_old_backups` retention. `core.config.APP_DATA_DIR` only used
as the *default* backup dir — overridden in the drill.

## 5. Test data and expected baseline

Synthetic profile `profile_src/`:
- `settings.json` — theme/lang/drill-marker
- `notes/les_aantekeningen.json` — synthetic lesson doc
- `whiteboard/bord1.mwb` — synthetic board payload
- `db/chat.sqlite` — synthetic bytes

Expected: 4 files archived under `profile_src/...` arcnames,
manifest `file_count=4`, `total_bytes=333`, version 1.0.

## 6. Actual operations executed

Script `r503b_drill.py` (in `%TEMP%`, not the repo):
1. `create_snapshot([profile_src], label="r503b")` →
   `r503b_20261204_173831.mbak` created.
2. Zip inspection → members = manifest + 4 data files (correct
   relative arcnames).
3. `verify_snapshot` → `True, "Verified OK (4 files)"`.
4. `restore_snapshot(arc, profile_dst)` → `True`.
5. Hash-tree comparison src vs dst → **4/4 files, 0 missing,
   0 mismatched**.
6. Failure cases (below).

Command: `.venv/Scripts/python.exe %TEMP%\r503b_drill.py`

## 7. Backup integrity results

Archive is a standard zip with embedded `manifest.json`; every file
hash-verified on restore-precondition check. Retention pruning works
on label glob (not exercised — `max_retention=3`, single snapshot).

## 8. Restore integrity results

Byte-identical restoration confirmed via SHA-256 tree comparison.
Restore preserves the source directory prefix (`profile_src/...`) —
i.e., it restores the archived *tree*, not a flattened merge; callers
must extract accordingly (documented behavior, not a defect).
Non-manifest members are written verbatim; `manifest.json` itself is
skipped on extract (metadata-only — correct).

## 9. Failure-handling observations

| Case | Result |
|---|---|
| Archive without `manifest.json` | Rejected: "Missing manifest.json" |
| Manifest listing absent member | Rejected: "Missing file in archive" |
| `../escape.txt` traversal member | **Blocked** — restore refused, no escape file written |
| Traversal guard internals | **LOW defect:** `raise SecurityError(...)` → `NameError` (class never imported); generic `except` still returns `(False, ...)` safely |

## 10. Limitations / unexecuted checks

- Corrupted-zip mid-file tamper not tested (member-hash path is
  covered by unit tests + missing-member case).
- Interrupted-restore (partial write then crash) not injected —
  extraction is sequential `write_bytes`; a crash could leave partial
  files (no transactional extract). LOW, documented.
- Retention pruning with >keep snapshots not exercised.
- App-level "open restored profile" GUI path not run (data-level
  verification only — acceptable for this drill).

## 11. Product-defect classification

- **D-R50-3B-1 (LOW):** `core/backup.py:191` references
  `SecurityError` which is **not imported** → `NameError` instead of
  the intended exception. Security outcome unchanged (restore still
  refuses), but the guard's intent is broken and error message is
  confusing. *Remediation:* add `SecurityError` to imports (one line)
  in a future WP; **non-blocking**.

## 12. Real user data confirmation

`%LOCALAPPDATA%\MarwanaOS` and all real profiles were never read or
written; only `%TEMP%\r503b_*` disposable dirs were used and deleted.

## 13. Working-tree preservation check

405 porcelain entries before and after; no repo file modified; the
only artifact created was the temp drill script (deleted with the
temp dir) and this report.

## 14. Recommended next work package

- **WP-R50-3c:** active-workload performance probe on the Book4 Edge
  (app cycles, wb large-doc, WebView2 accumulation) — remaining
  MEDIUM validation gap.
- Optionally fold the one-line `SecurityError` import fix into any
  future backup-touching WP (non-blocking).
- Then: whiteboard JS harness run, Connected offline drill,
  non-Connected lifecycle spot-check → WP-R50-5 re-audit.
