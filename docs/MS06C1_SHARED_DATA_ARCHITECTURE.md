# MS-06c.1 — Shared Data Architecture (owner decision D1)

**Decision:** GitHub- en Store-installaties gebruiken DEZELFDE canonieke
gebruikersdata. Definitief productbesluit — geen toestemming voor
directe opslagwijzigingen. Dit document ontwerpt de veilige architectuur.

## Current state (verified in code)

- Canonieke datamap: `%LOCALAPPDATA%\MarwanaOS` — `core.config.data_root()`
  (env-override `MARWANAOS_DATA_DIR` voor tests).
- `marwanaos.json` config, `data_store.py` atomic JSON writes.
- WebView2 user-data (whiteboard): `~/AppData/Local/MarwanaOS/...` —
  **binnen de canonieke map** → automatisch gedeeld.
- marwanai_web host data: `LOCALAPPDATA`-gebaseerd → zelfde root.
- DPAPI secrets (`core/ai_providers/secrets.py`,
  `core/connected/credentials.py`): user/machine-bound blobs —
  byte-copy preserves them for same-user migration.

**Consequence:** the shared-data decision is ALREADY the de-facto
architecture — both channels resolve the same `data_root()`. The work
is making coexistence SAFE, not relocating data.

## Architecture

```
%LOCALAPPDATA%\MarwanaOS\          ← ENIGE canonieke gebruikersdatamap
├── marwanaos.json                 ← configuratie (gedeeld)
├── data\                           ← JSON-data (gedeeld)
├── secrets\                        ← DPAPI-blobs (gedeeld, opaque)
├── webview2\                       ← WV-profielen (gedeeld, zie hieronder)
├── logs\                           ← logs (gedeeld)
└── .channel                        ← installatie/kanaal-marker (zie onder)
```

### Gedeelde gegevens (veilig voor beide kanalen)

Config, notes/lessons/calendars, DPAPI blobs (same user+machine),
WebView2 profiles, logs, install history.

### Per-installatie/gescheiden gegevens (MOGEN niet gedeeld worden)

- **Updater state**: GitHub-updater runtime dirs, download caches,
  `install_history` updater-entries — channel-specific.
- **Package identity artifacts**: MSIX-managed state lives under the
  package's own writable locations, NOT in the shared dir.
- **Channel marker**: `.channel` file recording which channel(s)
  installed — used by detection, not user data.
- **Concurrent-process locks**: per-installation runtime locks.

## Required mechanisms (design — NOT implemented in this phase)

1. **Concurrent-process detection**: single-instance check per channel
   + cross-channel lock file (`MarwanaOS\.locks\`) so GitHub and Store
   instances don't corrupt shared JSON simultaneously. Existing
   `data_store` atomic writes reduce but don't eliminate cross-process
   races → recommend a lockfile with PID+timestamp+channel.
2. **Conflicting-write protection**: atomic write-then-rename already
   exists; add lockfile around read-modify-write cycles for config.
3. **Atomic updates**: updater already stages + verifies; Store updates
   are atomic by platform. Shared data untouched by both.
4. **Integrity**: SHA-256 verification on migration (implemented in
   `store_migration.py`); periodic config integrity check optional.
5. **Recoverable migration**: copy→verify→rollback (implemented,
   synthetic-tested). Real-data migration needs separate authorization.
6. **Fail-safe channel**: unknown → no updater (implemented).

## DPAPI / WebView2 / package-isolation findings

- **DPAPI**: blobs decrypt only for same user on same machine — correct
  for channel coexistence (same user). Cross-machine restore impossible
  by design → document, don't work around.
- **WebView2**: user-data folder under canonical dir is writable by
  both channels; packaged WV2 uses the same Evergreen runtime — no
  conflict expected, but file LOCKS during simultaneous use need the
  concurrency mechanism above.
- **Package isolation**: MSIX `runFullTrust` + broadFileSystemAccess
  (or explicit capability) must permit `%LOCALAPPDATA%\MarwanaOS`
  access — the package's own virtualized view redirects SOME writes;
  MUST be verified in Tier-3 (package file-access breadth was an MS-03
  open item). This is the #1 packaged risk for D1.
- **File rights**: canonical dir is user-writable; packaged process
  runs as same user → ACL-compatible. Verify no package virtualized
  redirect (`%LOCALAPPDATA%` is NOT virtualized for full-trust desktop
  apps — but MUST be proven, not assumed).

## What this phase did NOT do

No data moved, no locks added, no code changed. Design only.
