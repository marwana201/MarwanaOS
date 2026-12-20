# MS-06ai — Boot Pipeline Trace Instrumentation

Fine-grained marks added on top of MS-06ae tracing (same
`core/startup_trace.py`, same env gate, same JSONL format, all names
`^[a-z0-9_]+$` literals, all exception-safe).

## New marks

### `main.py` — `MarwanaOS.__init__`

| Mark | Position |
|---|---|
| `app_init_enter` | first line of `__init__` |
| `registry_ready` | after `AppRegistry(self)` |
| `app_lifecycle_done` | after `register_app_instance` try-block |
| `tutorials_launcher_done` | after `set_app_launcher` try-block |
| `animation_engine_ready` | after `AnimationEngine(...)` |
| `ai_runtime_constructed` | after `AIRuntimeManager()` |
| `ai_runtime_background_started` | after `ensure_running_background()` |
| `hotkeys_ready` | after `ShortcutManager(...)` |

(existing: `ctk_root_created`, `boot_screen_created`)

### `ui/boot.py` — `create_boot_screen`

`boot_screen_frame_enter` → `boot_renderer_ready` (post `BootRenderer`) →
`boot_controller_constructed` → `boot_controller_started` (post
`controller.start()`).

### `ui/boot_controller.py`

`boot_controller_init_enter` → `boot_audio_player_constructed` (after
`BootAudioPlayer()` — captures the whole pygame/mixer init inside) →
`boot_controller_init_done`. In `start()`:
`boot_controller_start_enter` → `boot_controller_start_done` (both exit
paths: instant-verify and animated tween schedule).

### `ui/boot_audio.py`

- `_init_audio`: `audio_init_enter` → `audio_pygame_import_begin/done` →
  `audio_mixer_init_begin/done` → `audio_init_done` (done fires on all
  exits incl. missing-file early return; import/mixer brackets only when
  reached — a missing `*_done` mark documents which stage failed).
- `play`: `audio_play_enter` → `audio_music_load_begin/done` →
  `audio_play_done` (only on the real playback path; early returns emit
  nothing).

## Phase mapping for the benchmark report

- Process→python entry: NOT measurable in-process (bounded by baseline
  exe ≈0.26 s).
- python_entry→imports_done, →ctk_root_created: existing marks.
- ctk_root→boot pipeline: `app_init_enter`…`hotkeys_ready` sub-phases.
- BootController construction: `boot_controller_init_enter/done` with
  `boot_audio_player_constructed` isolating the audio block.
- Audio init detail: `audio_*` marks (pygame import vs mixer.init).
- Boot screen creation: `boot_screen_frame_enter`…`boot_controller_started`.
- First visible window: `window_shown`.
- Boot-marker: `boot_marker_written` (+ `boot_overlay_destroyed`).

## Boundaries / non-measurable phases

- "First scheduled UI callback" / "first completed UI callback": no
  distinct product boundary exists — `window_shown` (deiconify) and
  `mainloop_enter` are the closest honest proxies.
- PyInstaller bootloader→`python_entry`: outside Python; baseline exe
  bounds it.
- Marks inside `except` paths may be absent — sparse traces are valid
  and self-documenting.
