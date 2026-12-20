# MS-06aq — Boot Audio Resilience Implementation (MS-06ak Strategy C)

Implements the approved MS-06ak recommendation: **single-owner background
worker for all pygame/SDL mixer operations**, so `pygame.mixer.init()` —
which blocks ~8 s on hosts without an audio endpoint (MS-06ai) — can never
sit on the startup UI path.

## Files changed

| File | Change |
|---|---|
| `ui/boot_audio.py` | Rewritten: `BootAudioPlayer` is now a non-blocking UI façade; inner daemon worker (`marwanaos-boot-audio`) owns every pygame/mixer call via a bounded `queue.Queue` (maxsize 32). Commands: `init`, `play(fade)`, `fadeout(ms)`, `stop`, `shutdown`. |
| `ui/boot_controller.py` | `cancel()` now calls `audio.end_session()` — covers `MarwanaOS.destroy()` when `finish()` never ran (previously the worker/mixer could linger until process exit). `finish()` still calls `audio.cleanup()` for the bounded join. |
| `tools/test_boot_pipeline_trace.py` | `test_audio_init_emits_phase_marks` waits on `player.init_done` (bounded) + `cleanup()` — async contract update, assertions unchanged. |
| `tools/test_boot_audio_worker.py` | NEW — 10 focused tests (9 simulated-pygame + 1 real-init smoke). |

## Architecture

```
UI thread (unchanged call sites)         Worker thread (sole pygame owner)
BootAudioPlayer()          ──spawn+init──▶  loop: cmd_q.get() → dispatch
  .play(400)               ──enqueue────▶   init: is_file → import pygame
                                             → mixer.init → is_available
                                           play: music.load/set_volume/play
controller.finish()        ──enqueue────▶   fadeout/stop/unload → mixer.quit
  .cleanup()               ──join(≤0.5s)─▶   exit
controller.cancel()        ──end_session─▶  (same shutdown path, no join)
```

- **Single owner:** every `pygame.mixer.*` call (init, get_init, music.*,
  quit) executes inside `_worker_loop` handlers. The UI thread contains
  zero pygame references — verified by test asserting all logged mixer
  calls carry the worker thread ident.
- **Bounded queue:** `maxsize=32`; `put_nowait` + drop-on-full (commands
  are few and idempotent); worker loop wrapped so no command exception can
  kill it.
- **Daemon thread:** justified — boot audio is optional cosmetic; process
  exit reclaims it even if `mixer.init` is still blocked (~8 s worst case).
  Cleanup never waits on an in-flight init (`join(timeout=0.5)`).

## Session lifecycle

`_session_active` starts True; `end_session()`/`cleanup()` flip it False
and enqueue terminal `shutdown` (idempotent). Worker checks it:

- **Init completes while active** → `is_available=True` → queued `play`
  executes normally (same fade-in/volume as before).
- **Init completes after session end** → `_release_mixer()` immediately
  (`mixer.quit()` iff `_mixer_initialized_here`) → `is_available` stays
  False → **no late playback, ever**.
- **Init fails/raises** → `is_available=False`, `init_done` still set,
  all subsequent play/fadeout/stop no-op — identical fallback semantics.
- **play/fadeout after shutdown** → worker already exited; commands sit
  in the queue unread (verified: zero mixer calls post-shutdown).
- **Foreign mixer protection preserved:** `get_init()==True` → skip init,
  `_mixer_initialized_here` stays False → `cleanup()` never quits a mixer
  we didn't start.
- **Duplicate init impossible:** exactly one `init` command per player;
  verified `mixer.init` call count == 1 under repeated play/cleanup.

## Trace contract

All MS-06ai marks preserved verbatim, now emitted from the worker:
`audio_init_enter`, `audio_pygame_import_begin/done`,
`audio_mixer_init_begin/done`, `audio_init_done`, `audio_play_enter`,
`audio_music_load_begin/done`, `audio_play_done`. `startup_trace.mark` is
thread-safe (single handle, GIL-serialized). Ordering within the worker is
sequential → benchmark attribution still works; marks may now land
after `window_shown`, which is the intended improvement.

## Test results — 48/48 PASS

| Suite | Result |
|---|---|
| `test_boot_audio_worker` (new) | **10/10** |
| `test_boot_pipeline_trace` | pass (audio test updated for async) |
| `test_boot_renderer_lifecycle` | 7/7 |
| `test_boot_smoke` | pass |
| `test_lazy_av_boot_video` | 9/9 |
| `test_boot_video_target_resolution` | 10/10 |
| `test_startup_trace` | 9/9 |

New-test coverage vs. required cases: worker-only mixer calls (thread-id
assertion on every logged call), non-blocking constructor (1.5 s gated
init → ctor 0.9 ms), queued play ordering (load→volume→play), init
failure fallback, finish-during-blocked-init (cleanup <2 s, mixer quit,
zero playback), cancel-before-init, duplicate/foreign-mixer protection,
post-shutdown inertness, worker exception containment, missing-file
never-imports-pygame, real-pygame init smoke (no playback).

Simulated vs. real: all failure/timing cases use the injected fake
pygame; the single real-device test performs `mixer.init`+`quit` only —
no audible output.

## Tier-3 probe recommendations (for a later authorized dispatch)

Current `tools/msix_tier3_smoke.py` supports: isolated `MARWANAOS_DATA_DIR`,
window/boot-marker/RSS/crash sampling, `.channel` marker, env passthrough.

| Probe | Feasible now? | Method |
|---|---|---|
| Audio init non-blocking | **YES** | Pass `MARWANAOS_STARTUP_TRACE_FILE` to the packaged exe; assert `window_shown` precedes `audio_mixer_init_begin/done` and window P50 stays <5 s on the endpoint-less runner |
| Boot completes while init delayed | YES (same trace) | On runner, `audio_init_done` arrives ~8 s post-window via fallback — boot marker still ~12 s |
| No late playback / worker cleanup | Partial | Trace shows `audio_play_*` marks absent on runner; process exit code 0 implies clean teardown |
| Shutdown during init | Hard | Needs a mid-boot kill probe — harness has none; would need new step |
| WebView2 / StartupTask / Job Objects / DPAPI / migration rollback | NO | Require dedicated probes/instrumentation not in the harness — separate workstream |

## Remaining limitations

- `mixer.init` itself is uninterruptible: on endpoint-less hosts the
  worker still spends ~8 s inside SDL before failing — off the UI path,
  daemon-reclaimed. An optional worker-side device pre-check could skip
  it entirely but no reliable pygame-native probe exists (MS-06ak §B).
- `is_available`/`_playing` are plain attributes (GIL-atomic); no lock —
  consistent with the codebase's threading style and sufficient here.
- Commands submitted after worker exit accumulate unread in the bounded
  queue — harmless (≤32, GC'd with the player).
- Real-device audio playback UX (fade timing) verified by code-path
  equivalence + real-init smoke; an on-screen audible check on the owner's
  device is the remaining manual validation.
- Packaged/frozen validation pending — requires authorized CI dispatch.

## Git status

HEAD `6b34b26` = origin/main. Modified: `ui/boot_audio.py`,
`ui/boot_controller.py`, `tools/test_boot_pipeline_trace.py`. New:
`tools/test_boot_audio_worker.py`, this report. No commit/push/staging.
ECLIPSE/release WIP untouched; no video, animation, asset, or dependency
changes.
