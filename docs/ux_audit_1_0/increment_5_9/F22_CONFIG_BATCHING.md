# F-22 — Config Save Batching

## Finding revalidation

`core/app_registry.py::launch` does load_config → mutate
recent_apps(+ts) → save_config on EVERY app launch. The write
is semantically required (recency timestamp changes each
launch) and cheap (~4KB atomic write_json, sub-ms). The audit
concern was redundant writes on the hot path.

## Actual defect found (different, real)

`save_config` wrote unconditionally — ANY read-modify-write
caller paying an atomic disk write even when the merged result
was identical to persisted state (settings round-trips,
no-op saves, repeated flag convergence).

## Fix (minimal, backward-compatible)

`core/config.py::save_config`: merge first, compare against
`_cached_config`; if identical → return without disk write.

- No debounce, no deferred write, no timers.
- Content that differs still persists immediately.
- `_cached_mtime_ns` stays consistent (file unchanged →
  mtime unchanged → cache stays valid).
- Schema/migration/quarantine/atomic-write paths untouched.

## Evidence

- `test_identical_save_skips_write` — mtime unchanged.
- `test_changed_save_writes` — mtime changes + value persists.
- `test_noop_roundtrip_skips` — load→save identical = no-op.

## Honest scope note

Per-launch recent_apps write REMAINS — the timestamp is the
feature. F-22's real win is eliminating *redundant* writes
globally, not the launch write itself. Cost was already
trivial; this is hygiene, not a perf fix.
