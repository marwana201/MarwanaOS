# MS-06d.1 — Final Report

**Status:** implementation complete, regression-tested, awaiting owner
acceptance. No commits, no MSIX, no real user data touched.

## Delivered

- **P1** — `core/data_lock.py`: one canonical `.locks/data.lock`
  (`msvcrt.locking` / `fcntl.flock`), 3 s bounded timeout,
  `DataLockTimeout` fail-closed, thread-reentrant, OS-released on
  process death. Atomic-write primitive untouched.
- **P2** — 12 shared RMW sites migrated (config, install history ×2,
  notifications save+load, broadcast publish/retract/drafts×3/consume/
  fetch-apply, broadcast sync, TOFU key pinning). ~20 app-private and
  release-subsystem sites classified and deliberately NOT migrated.
- **P3b** — `.channel` marker written by primary instance post-mutex;
  second-launch message adds a sanitized channel suffix only when the
  marker is `github`/`store`; unknown → no claim. Mutex untouched.
- **Tests** — `tools/test_data_lock.py` (10 tests) + regression runs.

## Test summary

New suite 10/10 PASS. Affected-module suites all PASS standalone
(install_history 23/23, config 11/11, channel 10/10, broadcasts
12+5+3, notifications 8, owner_broadcast 5, storage 4).

Two unrelated pre-existing issues documented in
`MS06D1_CONCURRENCY_TEST_RESULTS.md`: multi-module unittest env
collision (install_history — passes standalone) and the live-quota
4D.9 WebView test (environment-dependent).

## Performance

Lock overhead P50 0.38 ms / P95 0.74 ms uncontended; contention waits
accurate to ~50 ms poll; all holds bounded by 3 s timeout. G5 packaged
thresholds remain NOT TESTED (Tier-3 gate unchanged).

## Hard gates — unchanged

All five MS-06c gates remain open: publisher identity, store config,
isolated test environment, test-signing authorization, performance
threshold confirmation. This phase touched none of them.

## Rollback instructions

All changes are additive wrappers + one new module + one new test file
+ one new doc set. To revert:

```
git checkout -- core/config.py core/install_history.py \
  core/notification_service.py core/broadcast_service.py \
  core/broadcast_sync.py core/broadcast_keys.py \
  core/distribution_channel.py main.py
# then delete: core/data_lock.py tools/test_data_lock.py docs/MS06D1_*.md
# and remove any stray <profile>/.locks/data.lock + .channel files
```

No schema, config-key, or file-format changes exist, so rollback needs
no data migration. `.locks/` and `.channel` are inert artifacts safe to
delete.

## Unresolved risks

- Lockfile-deletion lock-domain split (same-user attacker) — post-release
  hardening note.
- owner_auth/tutorial/audit-chain remain mutex-only single-writer —
  revisit if the single-instance contract ever weakens.
- `.channel` marker staleness window between crash and next launch —
  cosmetic only.

## Boundary compliance

No commits/pushes/tags; no MSIX build/install; no certificates or
signing; no Partner Center; no real `%LOCALAPPDATA%\MarwanaOS` access
(all tests synthetic); no changes to 1.0.0 Stable, the canonical 16, or
GeoGebra/Classroom decisions; single-instance policy untouched.

**Awaiting owner acceptance.**
