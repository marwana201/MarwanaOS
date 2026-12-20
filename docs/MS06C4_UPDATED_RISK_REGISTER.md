# MS-06c.4 — Updated Risk Register (supersedes MS06C3 where changed)

## Changes vs MS06C3 register

- **MR-8 (TOCTOU)** refined: production `safe_modify_json` has ZERO call
  sites — the real surface is ad-hoc read→modify→write at ~30 sites on
  SHARED files only. Severity MEDIUM, exploitability LOW (single-user),
  data-loss = lost updates not corruption. Fix = one lockfile (F1).
- **MR-9 (channel-ID message)** → F4, UX proposal delivered.
- **LR-5 (dev entrypoints)** → split into F2 (marwanacraft, LOW) and
  F3 (marwanai-web, LOW-MED orphan risk) + F8 (release-build exposure).
- New INFO items F6/F7 close as non-risks post-N7.

## Current register (condensed — full detail in remediation plan)

| Sev | Count | Items |
|---|---|---|
| HIGH open | 3 | HR-1 test env, HR-2 publisher CN, HR-3 MSIX file-access proof |
| MEDIUM open | 8 | MR-1 arm64 asset, MR-3 StartupTask impl, MR-4 schema_version, MR-5 x64 env, MR-6 pre-existing tests, MR-7 website, F1 lockfile, MR-10 inventory-change control |
| LOW open | 6 | MR-9/F4 UX message, F2 craft bypass, F3 web orphan, F8 release exposure, LR-4 name availability, + carried |
| CLOSED by decisions | 3 | HR-4 concurrency (N7), HR-5 GeoGebra (N8), + Classroom (N9) |
| ACCEPTED/INFO | 4 | DPAPI cross-machine, env publisher override, F6 updater, F7 WV2 |

## Store-release blockers (explicit)

NONE of the MS-06c.4 findings are Store-release blockers. All hard
gates remain the original five (publisher identity, store config,
isolated env, test-signing auth, performance thresholds).
