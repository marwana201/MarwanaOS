# Signature Boot Analysis

## Timing structure (unchanged code)

`BootController` planned phases:
AWAKENING 1400 + MOMENTUM 2200 + 5×STATUS_STEP 500 +
IDENTITY 1800 + TRANSITION 1600 = **9500ms**.

`prepare_desktop()` (full `create_desktop`) runs DURING the
animation — overlapped, not additive unless it exceeds the
animation window.

Marker (`_write_boot_marker_once`) fires after `start_desktop`
completes + first `<Map>`/after(1200) — i.e., AFTER the
transition phase ends. So measured launch→marker ≈
spawn+imports+init + ~9.5s animation + desktop-build tail +
~1.2s marker delay.

## Measured share

- 5.7 median 11.464s → animation ≈ **83%** of measured startup.
- Non-animation overhead ≈ 1.5–4.0s (includes the ~1.2s
  deliberate marker fallback delay, which is harness-visible
  but not user-visible blocking — desktop is already mapped).

## Does it delay usable desktop?

The desktop is CONSTRUCTED under the overlay during the
animation; users see the boot sequence, then desktop. Whether
that "counts" as slow is a product perception question:
actual readiness ≈ measured number; perceived readiness =
when animation ends ≈ marker − ~1.2s.

## Reduced-motion

`core/config.py` motion settings exist; whether they shorten
BootController phases was not verified this increment —
flagged for follow-up (check `motion.enabled`/`reduce_motion`
consumption in boot_controller before recommending).

## Recommendation (product decision, not implemented)

1. **Preserve** if brand moment is valued — cost is ~9.5s of
   an ~11.5s startup; it IS the startup.
2. **Consider configurable duration** (Settings → startup)
   if classroom/repeat-use contexts want fast boot — cleanest
   compromise, small code change later.
3. **Do NOT shorten blindly**: the animation is deliberate;
   the ~1.5–4s non-animation remainder is already lean.
4. Separate technical question (unmeasured): does desktop
   construction ever exceed the 9.5s window on slower states?
   Only matters if it does — needs per-milestone trace.
