# MS-06am — Boot Video Resolution Race: Implementation Report

Repair of the MS-06al root cause: Configure-gated `set_target_resolution`
+ 1×1 pre-map seed → every frame cropped to 1×1 → video invisible.

## Files changed (4)

| File | Change |
|---|---|
| `ui/boot_renderer.py` | `_on_configure` now forwards `w,h` to `player.set_target_resolution()` whenever the player object exists — `is_valid` no longer gates the update. `player=None` still safe; `draw()` path unchanged. |
| `ui/boot_controller.py` | `start()` seeds target from `canvas.winfo_screenwidth/height()` (real display geometry, works unmapped — verified: returns 1536×864 while widget reports 1×1) with `winfo_width/height` fallback and `max(...,2)` floor. |
| `ui/boot_video.py` | `set_target_resolution()` ignores degenerate targets (<8 px in either dimension) — a stray 1×1 can never overwrite the last valid target (default 1920×1080 or last real Configure). |
| `tools/test_boot_renderer_lifecycle.py` | `test_on_configure_invalid_player` updated: it asserted the buggy contract (no forwarding while invalid). Now asserts forwarding occurs — this was a test encoding the defect, not a weakening. |

New test file: `tools/test_boot_video_target_resolution.py` (10 tests).

## How the fix works

Three independent layers, any one of which prevents the reported failure:

1. **Ungated Configure** — the map-time `<Configure>` (the only event with
   real dimensions on static fullscreen) now always reaches the player,
   even while `is_valid` is still False during the worker's av probe.
2. **Real seed** — the initial target is screen geometry, not the unmapped
   widget's 1×1, so even pre-Configure frames are plausibly sized.
3. **Degenerate guard** — `<8px` targets are rejected at the setter, so no
   code path can ever shrink the scaler target to a sub-visible size;
   the last valid target persists.

## MS-06af preservation check

- No module-level `import av` — confirmed by `test_lazy_av_import_intact`
  and the unchanged `TestLazyAvImportPurity` suite (4/4 green).
- Decode remains on the worker thread; queue delivery unchanged.
- No changes to animation phases/durations, audio, assets, packaging,
  or dependencies. Diff is +24/−10 lines across 3 source files.

## Test results

| Suite | Result |
|---|---|
| `test_boot_video_target_resolution` (new) | **10/10 pass** |
| `test_lazy_av_boot_video` | 9/9 pass |
| `test_boot_pipeline_trace` | pass (in combined run) |
| `test_boot_renderer_lifecycle` | 7/7 pass (1 updated for corrected contract) |
| `test_boot_smoke` | pass |
| `test_startup_trace` | 9/9 pass |
| **Combined run** | **38 tests, 0 failures** |

New-test coverage vs. required cases:

| Required case | Test |
|---|---|
| Configure before validity | `test_configure_forwards_size_while_invalid` (real Tk canvas, mocked player) |
| Validity later, update effective | `test_configure_before_valid_yields_real_frames` (real decode) |
| Degenerate initial seed | `test_degenerate_target_rejected` + `test_degenerate_seed_cannot_constrain_output` (real decode) |
| Normal geometry → correct frames | `test_valid_target_accepted_and_updated` + e2e `(1920,1080)` assertions |
| End-to-end ordering | `test_degenerate_seed_cannot_constrain_output` — 1×1 seed → worker → Configure-equivalent → real frames |
| Repeated Configure | `test_configure_forwards_size_while_invalid` (1920→1280→1×1 sequence) |
| Missing/corrupt video, fallback, shutdown, lazy import | `TestFallbackAndShutdown` (4 tests) + existing lazy-av suite |

Mocked vs. real decoding is explicit: geometry/plumbing tests use mocks
and a real-but-undecoded `VideoPlayer`; frame-size tests run real PyAV
decode in fresh interpreters.

## Video playback verification evidence

- `test_degenerate_seed_cannot_constrain_output`: 1×1 seed rejected →
  real Configure size → `get_current_frame(2.0)` returns `(1920,1080)`.
- `test_configure_before_valid_yields_real_frames`: `start()` → target
  set while `is_valid` False → probe completes → real-size frames.
- Pre-fix repro (MS-06al): identical setup returned `(1,1)` frames.
- **Packaged execution NOT re-validated** — no MSIX/frozen rebuild was
  authorized; the fix is pure Python logic identical in both contexts,
  and frozen av decode was already proven in MS-06al. Visual on-screen
  confirmation on the owner's device is the remaining manual check.

## Remaining limitations

- If a Configure event delivers a *wrong-but->=8px* size (e.g., 1×1 scaled
  differently), frames would match that size — guarded only against
  degenerate values, by design.
- Multi-monitor/DPI-change Configure sequences now update the target
  mid-decode; worker reads it per-frame, so a mid-stream resize produces
  mixed-size frames briefly — same as pre-regression behavior.
- The 1×1→real transition can leave ≤12 stale small frames in the queue;
  they drain within the first ~0.4 s of playback (pts-ordered),
  imperceptible in the 1.4 s awakening phase.

## Git status

- HEAD: `ab5e62f` (unchanged — no commit, no push).
- Modified by this phase: `ui/boot_renderer.py`, `ui/boot_controller.py`,
  `ui/boot_video.py`, `tools/test_boot_renderer_lifecycle.py`.
- New untracked: `tools/test_boot_video_target_resolution.py`,
  `docs/MS06AM_IMPLEMENTATION_REPORT.md` (+ prior MS-06al docs).
- All other worktree modifications are pre-existing ECLIPSE/release WIP —
  untouched. Nothing staged.
