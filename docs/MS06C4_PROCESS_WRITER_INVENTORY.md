# MS-06c.4 — Process Writer Inventory

Every process capable of writing under `%LOCALAPPDATA%\MarwanaOS` or
the install dir. Coordination need assessed post-N7 (mutual exclusion).

| # | Process | Writes where | Coordination needed? | Risk |
|---|---|---|---|---|
| 1 | **Main app** (MarwanaOS.exe, either channel) | data root: config, data/*, logs, secrets, WV2 dirs | PRIMARY writer — holds global mutex | none (single instance enforced) |
| 2 | **GitHub updater** (`MarwanaOS-Updater.exe`) | install dir (Program Files), `%TEMP%` work dirs, `%TEMP%\marwanaos-updater.log` | YES — must run only after main exits (existing hand-off); own mutex `Global\MarwanaOSUpdaterSingleton` | LOW — no user-data writes; install-dir only |
| 3 | **Whiteboard child** (`apps.whiteboard` subprocess) | WV2 user-data under data root | child of main — inherits lifecycle; Job Object containment | LOW (parent-managed) |
| 4 | **Math Studio input server** | loopback IPC + temp | child of main | LOW |
| 5 | **GeoGebra host** (`MarwanaOS-Geogebra.exe`) | its own dirs | child of main; EXCLUDED from Store anyway | LOW |
| 6 | **MarwanAI web host** (`--marwanai-web` → `apps.marwanai_web.host`) | `%LOCALAPPDATA%\MarwanaOS\marwanai_webview` WV2 storage | **YES — bypasses mutex** (see dev-entrypoint audit) | MEDIUM — concurrent WV2 profile access |
| 7 | **MarwanaCraft** (`--marwanacraft`) | `APP_DATA_DIR\MarwanaCraft\world.json` | **YES — bypasses mutex** | MEDIUM — concurrent data-dir writes (own subdir only) |
| 8 | **WebView2 runtime** (msedgewebview2.exe) | WV2 profile dirs under data root | managed by host processes above | LOW-MED |
| 9 | **Owner recovery** | data root (recovery transactions) | holds app mutex during transaction — fail-closed | LOW (already coordinated) |
| 10 | **Release engine** (release_*.py in Owner Console) | release dirs/workspace — mostly repo + release dirs, some under data root | runs inside main app context (mutex held) | LOW |
| 11 | **External tools/scripts** (`tools/*.py`, tests) | data root ONLY when `MARWANAOS_DATA_DIR` unset — dev machines | dev-only; tests use isolated dirs | LOW (not shipped) |
| 12 | **OS/Store updater** (future) | package-managed locations, NOT user data dir | platform-managed | n/a (Tier-4) |

## Coordination summary

- **Already coordinated**: main app (mutex), updater (post-exit
  hand-off + own mutex), owner recovery (mutex), release engine
  (in-process).
- **Gaps**: `--marwanacraft` and `--marwanai-web` bypass the app mutex
  while writing inside the canonical data dir — real but narrow
  (own subdirs / WV2 profile). See dev-entrypoint audit.
- **No coordination needed**: WV2 runtime (managed), external tools
  (dev-only, isolated env vars).
