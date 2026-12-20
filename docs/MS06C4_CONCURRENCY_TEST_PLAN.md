# MS-06c.4 — Concurrency Test Plan (all synthetic data)

Proposed tests for a future authorized phase. All use isolated
`MARWANAOS_DATA_DIR` temp trees — never real user data. All NOT TESTED.

| # | Scenario | Method | Expected | Status |
|---|---|---|---|---|
| T1 | Two concurrent main launches | start app A; launch app B same channel | B exits with clear message; A unaffected | NOT TESTED |
| T2 | GitHub then Store launch | GitHub instance running; launch Store pkg | Store instance blocked by mutex; message identifies github (if marker works) | NOT TESTED |
| T3 | Store then GitHub launch | reverse order | GitHub blocked; message identifies store | NOT TESTED |
| T4 | Crash recovery | kill -9 app mid-write; relaunch | mutex released; atomic files intact; temp orphans cleaned or harmless | NOT TESTED |
| T5 | Simultaneous JSON modification | two threads/processes write same shared file (config) | with lockfile: serialized, no lost update; without: document lost-update repro | NOT TESTED |
| T6 | Updater + app interaction | updater runs while app restarts | updater own mutex + post-exit hand-off; no data-dir writes by updater | NOT TESTED |
| T7 | Dev entrypoint bypass | `--marwanacraft` while main runs | game launches (documented exemption) OR blocked — verify save integrity either way | NOT TESTED |
| T8 | `--marwanai-web` standalone | launch host without parent | WV2 host starts; verify watchdog/orphan behavior | NOT TESTED |
| T9 | Unknown channel behavior | packaged with unconfigured family | channel=unknown → updater denied; mutex unaffected | logic PASS; packaged NOT TESTED |
| T10 | Lock acquisition timeout | hold data.lock; second writer attempts | non-blocking lock fails fast; caller retries or reports — no hang | NOT TESTED (post-implementation) |
| T11 | Stale lockfile after crash | kill holder; new writer acquires | OS releases byte-range lock on death; new writer proceeds; stale FILE harmless | NOT TESTED |
| T12 | `.channel` marker correctness | each channel first-run writes marker | marker matches actual channel; second-launch message suffix correct | NOT TESTED |

## Test data rules

- All JSON trees synthetic under temp dirs.
- DPAPI tests use throwaway blobs only.
- No real `%LOCALAPPDATA%\MarwanaOS` access — env override mandatory.
- Process-kill tests on spawned test processes only.
