# Safety & Limitations

## Safety

- No existing MarwanaOS process was running; mutex guard
  enforced by harness (`app_running` → refuse).
- Only harness-spawned pid trees terminated (taskkill /PID /T).
- User WIP fully preserved — build READ the tree, changed
  nothing; no stash/checkout performed.
- `dist/` distribution artifacts byte-identical (mtime check).
- No release/tag/publish actions; diag exe stays local.
- GUI benchmark executed under the same approval pattern as
  5.6 (fullscreen ~12-14s ×3).

## Limitations

1. **x64 under Prism**: both builds are x64-emulated; numbers
   include emulation overhead. No native ARM64 Python exists
   on this machine → true native measurement impossible
   without installing ARM64 Python + ARM64 wheels (av, pygame
   wheel availability uncertain) — out of scope, documented.
2. **Dirty tree**: exe = working tree (beta.5 + 461 uncommitted
   entries incl. user WIP). Provenance = "current development
   state", not a clean commit.
3. **n=3 warm**: small sample; run-1 of diag likely AV-scan
   cold-ish effect on new binary.
4. **Marker contract**: first `<Map>` = desktop-ready proxy,
   not full interaction readiness.
5. **--out parent-dir**: harness doesn't create missing dirs
   (minor UX bug, worked around; not fixed — benchmark tool
   only).
6. Comparison cannot isolate which changes drove the ~2.7s
   delta.
