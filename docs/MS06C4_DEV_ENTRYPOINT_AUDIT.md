# MS-06c.4 — Development Entrypoint Audit

## `--marwanacraft` (main.py:932-936)

- **What**: launches `apps.marwanacraft.game.run()` — hidden local 2D
  crafting game — BEFORE `_acquire_single_instance()`.
- **Dev-only?**: It's a shipped code path in main.py — reachable in
  release builds via CLI arg, though hidden from UI (hidden=True app).
- **Canonical data access**: YES — writes
  `APP_DATA_DIR/MarwanaCraft/world.json` via `write_json`
  (atomic). Also reads saves on start.
- **Concurrent with main app**: YES possible — bypasses mutex entirely.
- **Risk assessment**: writes ONLY its own `MarwanaCraft/` subdir —
  no shared config/user-data files touched. Data-integrity risk LOW
  (isolated subdir, atomic writes). Security risk LOW (game save
  corruption only affects the game). **Real finding**: it violates the
  N7 "one active process" spirit but the blast radius is one game's
  save file.

## `--marwanai-web` (main.py:937-942)

- **What**: launches `apps.marwanai_web.host.workspace_main()` — the
  spawned WebView2 workspace host for MarwanAI (BETA app).
- **Dev-only?**: It's the FROZEN-BUILD entry for spawned WV2 workspace —
  i.e., a PRODUCTION subprocess path, spawned by the main app itself
  (`python -m apps.marwanai_web.host` equivalent). Not dev-only.
- **Canonical data access**: YES — `_webview_storage()` creates
  `%LOCALAPPDATA%\MarwanaOS\marwanai_webview` (WV2 profile dir).
- **Concurrent with main app**: YES by design — it's a CHILD process
  of the main app (spawned host), so concurrency is intended and
  parent-managed. It does NOT hold the app mutex (children don't need
  to — the parent does).
- **Risk assessment**: this is a legitimate child-process architecture
  (same pattern as whiteboard/geogebra hosts). WV2 profile is its own
  subdir. Risk LOW — provided it's always spawned BY the main app.
  Edge: a user could launch it standalone via CLI → orphaned WV2 host
  with no parent watchdog → MEDIUM-LOW.

## Verdict

| Entrypoint | Bypass real? | Data risk | Store-blocker? |
|---|---|---|---|
| `--marwanacraft` | yes | LOW (own subdir) | NO — but recommend mutex or documented exemption |
| `--marwanai-web` | yes (by design, child host) | LOW (own WV2 subdir) | NO — verify always-parent-spawned in Tier-3 |

Neither writes shared config/user files. N7 mutual exclusion targets
the MAIN app instance; child hosts and the craft game are subordinate
writers with isolated subdirs. Documented, not altered.
