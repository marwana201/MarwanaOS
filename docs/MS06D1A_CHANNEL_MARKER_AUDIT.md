# MS-06d.1A — Channel Marker & Launch Behavior Audit (P3b)

READ-ONLY. Verified against `main.py:909-983`,
`core/distribution_channel.py:33-38,157-193`.

## Verdict: **PASS WITH LIMITATIONS**

## Verified

| Requirement | Evidence | Result |
|---|---|---|
| Marker written only after mutex acquisition | `main.py:949` acquires `_INSTANCE_MUTEX`; second-instance branch `950-974` returns BEFORE `write_channel_marker()` at `976-981`. Dev entrypoints (`--marwanacraft`, `--marwanai-web`) return at `938-947`, before both — they can never write the marker. | PASS |
| Marker contents validated | `read_channel_marker()` (`distribution_channel.py:184-193`) whitelists `github|store|unknown`, else `""`; write path only emits `detect_distribution_channel()` output ∈ CHANNELS. | PASS |
| Unknown channel → no claim | `_suffix` map (`main.py:960-963`) has only `github`/`store`; `""`, `"unknown"`, or any garbage → no suffix. Fail-safe confirmed. | PASS |
| Crash safety | Marker written via `storage.atomic_write` (temp+fsync+`os.replace`) — no torn reads; worst case is a stale-but-valid channel name. | PASS |
| No internal identifiers/paths | Message contains only the two fixed Dutch suffix strings + generic explanation; no paths, mutex name, PID, or version. | PASS |
| Mutual exclusion unchanged | `_acquire_single_instance` untouched; mutex still acquired before everything; second launch still exits after the message. | PASS |
| Two distinct markers not confused | `.channel` (P3b UX, data root) vs `channel.marker` (MS-06b installer marker used by `detect_distribution_channel`) — different names, different purposes; `.channel` is never read by security/updater logic. | PASS |

## Limitations / findings

1. **Microsecond stale-marker window**: the primary instance acquires the mutex, then writes `.channel` a few bytecodes later. A second launch landing inside that window reads the PREVIOUS instance's marker and could show a wrong channel suffix. Cosmetic only; self-corrects on next launch. **PASS WITH LIMITATIONS.**
2. **Non-Windows / mutex-undetermined path**: `_acquire_single_instance` returns `True` (not a handle) when the mutex can't be determined (`main.py:926-933`) — marker is still written and mutual exclusion is already best-effort there (pre-existing platform limitation, Windows-targeted product). Noted, not a regression.
3. **Marker reflects last mutex-holder**, which under N7 mutual exclusion IS the running instance — claim verified, with the window caveat above.
4. `write_channel_marker` swallows all exceptions (advisory-only design) — a failed write degrades to "no suffix", the safe direction. **PASS.**

## Not verified

- Actual second-launch UX on a real packaged/GitHub install pair — requires two live installs; NOT TESTED (Tier-3 scope). Code path verified statically + `test_distribution_channel`/`test_data_lock` marker tests pass.
