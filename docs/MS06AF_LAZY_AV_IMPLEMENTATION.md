# MS-06af — O1 Lazy PyAV Implementation

Baseline `f59c3a6` (+ uncommitted MS-06ae instrumentation). Single-file
change: `ui/boot_video.py`.

## What changed

**Before**: module level `try: import av / except: av=None`; `__init__`
called `_init_video()` which ran `av.open()` probe **on the UI thread
before first window**; decoder worker re-opened the container for decode.

**After**:

- Module level: no `av` import at all — `ui.boot_video` imports only
  `pathlib/queue/threading/time/PIL`.
- `__init__`: probe removed entirely; `is_valid` stays `False` until the
  worker confirms the stream.
- `start()` (called by `BootController.start()`, `boot_controller.py:124`):
  the existing daemon decoder thread now does, in order —
  1. `video_path.is_file()` check (no av needed),
  2. `import av` **inside the worker** (ImportError → return, fallback),
  3. single `av.open()` + metadata probe (`fps`, `total_frames`,
     `duration`, `is_valid=True`) — replaces the old `_init_video`,
  4. unchanged decode loop → bounded frame queue.
- `stop()`, `get_current_frame()`, `_scale_frame()`, `set_target_resolution`
  unchanged.

## Behavior preservation

- **Video plays when av present**: probe+decode on worker; first frames
  arrive a few hundred ms into the 10.5 s animation — `is_valid` flips
  mid-animation and `BootRenderer._player_is_valid()` (checked every draw
  tick) picks frames up automatically. No timing-contract change.
- **Fallback when av missing/broken**: `is_valid` stays False → renderer
  hides the video image and shows the existing typography-on-obsidian
  path — identical to the old `av=None`/probe-failure behavior.
- **Decoder exceptions**: all inside worker try/except; cannot reach the
  UI thread or block startup.
- **No Tk access from worker**: worker only touches queue/attrs/PIL —
  same threading contract as before.
- **Boot marker contract**: untouched.
- `av` remains in the PyInstaller bundle (collection unchanged) — only
  the *import timing* moved.

## Net effect on import graph

`ui.boot → boot_renderer → boot_video` no longer reaches `av` at import
time. `import av` now occurs only inside `_decoder_worker`, i.e. only
when the boot animation actually starts the decoder — and even then on a
background thread, off the first-window critical path.
