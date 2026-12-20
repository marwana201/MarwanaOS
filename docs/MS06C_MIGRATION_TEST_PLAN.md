# MS-06c — Migration Test Plan

Executor under test: `core/store_migration.py`
(`run_copy_verify_migration`). All data SYNTHETIC until owner
authorizes disposable-real-data testing. Existing installs are NEVER
automatically removed.

## Test cases

| # | Scenario | Procedure | Acceptance | Status |
|---|---|---|---|---|
| M1 | Fresh Store install, no prior data | install package; app creates `%LOCALAPPDATA%\MarwanaOS` | clean first-run, no errors | NOT TESTED |
| M2 | GitHub→Store copy (synthetic) | populate synthetic legacy tree; run executor; verify checksums | `completed`, 0 mismatches | unit PASS (synthetic); packaged NOT TESTED |
| M3 | User files preserved | settings.json, notes, lesson plans in synthetic tree | byte-identical post-migration | unit PASS; packaged NOT TESTED |
| M4 | DPAPI blobs | synthetic DPAPI-protected blob copied byte-for-byte | blob bytes identical; app can unprotect post-migration (same user/machine) | NOT TESTED packaged |
| M5 | WebView2 profiles | copy synthetic WV user-data folder; packaged app reuses | app starts with prior WV state | NOT TESTED — needs packaged run |
| M6 | Interrupted migration | kill process mid-copy; rerun | no partial dst; rerun completes or cleanly refuses | NOT TESTED packaged (executor rollback unit-tested) |
| M7 | Rollback on corruption | induce checksum mismatch | `verify_failed`, dst removed, src intact | unit PASS |
| M8 | Failed install recovery | uninstall mid-migration state; reinstall | app recovers or clean first-run; no data loss | NOT TESTED |
| M9 | Coexistence data | GitHub install + Store install both present | documented behavior: shared `%LOCALAPPDATA%\MarwanaOS` vs separate — DECISION NEEDED | NOT TESTED |
| M10 | Real-data-dir guard | attempt executor on actual `%LOCALAPPDATA%\MarwanaOS` | refused unless explicit flag | unit PASS |

## Open design question (owner decision)

Store and GitHub installs share `%LOCALAPPDATA%\MarwanaOS` today.
Options: (a) shared data dir — both channels see same settings (current
behavior, simplest); (b) per-channel subdirs — isolation but migration
complexity. Affects M9 and first-run behavior. Documented, not decided.

## Explicit non-goals

- No cross-machine DPAPI migration (user/machine-bound by design).
- No automatic removal of the GitHub installation.
- No in-place upgrade over a live running install.
