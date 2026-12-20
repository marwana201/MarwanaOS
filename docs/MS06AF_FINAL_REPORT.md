# MS-06af — O1 Final Report: Lazy PyAV on Boot Video Path

Baseline `f59c3a6` (+ MS-06ae instrumentation, all uncommitted). Single
production file changed: `ui/boot_video.py`.

## Delivered

- `av` removed from module level; imported only inside the decoder
  worker thread in `VideoPlayer.start()` — off the UI thread, off the
  first-window path, only when the boot animation actually starts.
- Container probe (`_init_video`) moved from `__init__` (UI thread,
  pre-window) into the same worker; single `av.open()` now serves
  probe+decode (one fewer container open than before).
- Fallback preserved: missing av / missing file / decode errors ⇒
  `is_valid=False` ⇒ existing typography-only boot rendering.
- Boot animation duration, appearance contract, marker contract,
  threading model (worker→queue→UI) all unchanged. `av`/`pygame` remain
  in the PyInstaller bundle — collection untouched.

## Measured

- `import main` (venv importtime): **4.61 s → 0.57 s (−87.7%)**;
  `av` records: 3.52 s → **0**.
- Trace `imports_done`: 753 ms → 411 ms.
- Remaining top imports: customtkinter ~0.30 s, ui.desktop ~0.08 s,
  core.ai_runtime ~0.08 s — no other heavy optional dep on path.

## Tests

9 new subprocess-isolated tests + existing boot suites: **15/15 pass**.
Covers: import purity (main/ui.boot/boot_video/construct), worker-only
av load, real-video validation, missing-av fallback, missing/corrupt
file safety, marker contract.

## File inventory (uncommitted)

- `ui/boot_video.py` — lazy av (only production change this phase)
- `tools/test_lazy_av_boot_video.py` — NEW
- `docs/MS06AF_*.md` — 4 reports
- (MS-06ae files from prior phase remain uncommitted alongside)

## Risks / unresolved

- **On-runner window P50 unproven** — importtime is venv-only; the frozen
  bootloader/DLL/PYZ share is bounded by the baseline exe, and the app
  share by the trace marks. Whether P50 < 5 s needs the authorized
  runner comparison (trace env + baseline exe through the same workflow).
- First video frame may appear ~100-300 ms later than before (probe now
  on worker) — imperceptible inside a 10.5 s animation; flagged as the
  only user-visible delta, deemed within contract.
- `is_valid` flips asynchronously — renderer already polls it per draw
  tick; no new race (bool write is atomic under GIL).
- If runner P50 still >5 s after O1, next candidates per MS-06ad:
  O3 collection trim, O2 deferred ui.* imports, O6 baseline attribution.

**No commit, no push, no dispatch, no collection changes. Awaiting owner
approval for runner measurement or Phase B continuation.**
