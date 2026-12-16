# Bottleneck Analysis — evidence-based

## Confirmed dominant: deliberate boot animation (~9.5s planned)

`BootController` constants (ui/boot_controller.py):
AWAKENING 1400 + MOMENTUM 2200 + 5×STATUS_STEP 500 +
IDENTITY 1800 + TRANSITION 1600 = **9500ms planned**.
This is brand UX, not a defect — but it IS ~65-79% of measured
startup. Any "faster startup" goal conflicts with this design
decision; shortening it is a product choice, not an optimization.

## Secondary: process spawn + imports + __init__ + desktop build

Residual ≈ 2.5–5.4s (12.0–14.9 total − ~9.5 animation − ~1.2
marker fallback). Contributors (from code, unmeasured on exe):

- PyInstaller onedir extraction/load — one-time per launch.
- Module imports ~0.41s (5.0 code-measure).
- `__init__`: DPI awareness, registry, AI runtime (background),
  hotkey registration, config load ×2.
- `create_desktop`: full widget tree under boot overlay —
  overlaps animation; only adds wall time if >9.5s.

## Explicitly NOT bottlenecks (evidence)

- Config load: 2.8ms (5.0) — negligible.
- `after(3000)` startup checks (update/broadcast): post-marker,
  cannot affect readiness.
- `account_auth.kickoff_restore`, tutorial eval: deferred/bg.
- Whiteboard host: lazy since B1 — not in boot path.

## What remains unmeasured

- True cold start (post-reboot, empty FS cache).
- Per-milestone split M1–M4 on the frozen build (needs
  opt-in trace instrumentation — see INSTRUMENTATION.md).
- Whether desktop construction exceeds animation window on
  slower states.
