# MS-06ae — Startup Trace Implementation

Baseline `f59c3a6` + Phase-A instrumentation (uncommitted).

## Mechanism

`core/startup_trace.py` — dependency-free tracer:

- **Enable**: `MARWANAOS_STARTUP_TRACE=1` (or `true/yes/on`), or set
  `MARWANAOS_STARTUP_TRACE_FILE=<path>` alone (file override implies
  enabled). Disabled by default; env read once per process (cached).
- **Output**: JSONL, one object per mark —
  `{"name": <literal>, "t_rel_ms": <ms since first mark>, "pid": <pid>}`.
- **Default location**: `%TEMP%\marwanaos-startup-<pid>.jsonl`; override via
  `MARWANAOS_STARTUP_TRACE_FILE`. Isolated temp location only.
- **Safety**: every public call wrapped in try/except; writer failure
  degrades to no-op; `close()` is best-effort. No paths, config values,
  credentials or user data are ever written — `name` is a caller-chosen
  literal; tests enforce `^[a-z0-9_]+$`.
- **Cost when disabled**: one cached boolean check per `mark()` call.

## Marks instrumented

| Mark | Location | Phase |
|---|---|---|
| `python_entry` | `main.py:4` (first import) | Python entry into main module |
| `imports_done` | `main.py` after ui.* imports | Module import block complete |
| `mutex_done` | `main.py` in `main()` after `_acquire_single_instance` | Single-instance mutex |
| `channel_marker_done` | `main.py` after `write_channel_marker` | Channel init |
| `app_construct_start/done` | `main.py` around `MarwanaOS()` | App object construction |
| `ctk_root_created` | `MarwanaOS.__init__` after `super().__init__()` | Tk/CTk root exists |
| `boot_screen_created` | after `create_boot_screen` | Boot overlay + controller live |
| `window_shown` | `_show_fullscreen` after `deiconify()` | First visible window |
| `desktop_build_start/done`... `desktop_created` | `start_desktop` around `create_desktop` | Desktop construction (during boot animation) |
| `boot_overlay_destroyed` | `ui/boot.py` `transition_to_desktop` | Boot animation complete |
| `boot_marker_written` | `_write_boot_marker_once` after `write_boot_marker` | Boot-marker completion |
| `mainloop_enter` | before `app.mainloop()` | Event loop entry |

## Instrumentation boundaries (what is NOT measured)

- **Bootloader → PYZ load → Python init**: occurs before `main.py`'s first
  line; `python_entry` is the earliest reachable point. This gap is
  estimated via the minimal-baseline executable instead.
- Per-import detail inside the import block: covered by `-X importtime`
  census (dev venv) — see MS06AE_IMPORTTIME_RESULTS.md.
- `window_shown` marks `deiconify()` call time, ~equivalent to the smoke
  harness's visible-window detection (± poll granularity ~250 ms).
- Early-return paths (`--marwanacraft`, `--marwanai-web`, second-instance
  dialog) emit only the marks they reach — sparse traces are valid.

## Local verification

`MARWANAOS_STARTUP_TRACE=1 python -c "import main"` produced
`python_entry @0ms`, `imports_done @753ms` (venv, warm cache) — end-to-end
write path confirmed. Full GUI marks (`window_shown` … `boot_marker_written`)
exercise only inside a real launch; covered by unit tests + future CI run.
