# Increment 4 — Taskbar Test Report

## Covered by existing suites (all PASS)
- Pin ordering/persistence: reorder_pins, pin_drop_target,
  reorder_pin_drop (11 tests).
- Density/metrics: taskbar_style 6 tests incl. invalid/corrupt fallback.
- Widget area clamping now reads live footprint — covered indirectly by
  layout engine tests; footprint() itself trivial.

## New this pass
- No new pure functions required (layout is Tk-bound); regression
  protection via existing 24 taskbar + 10 layout + 6 boot + 4 i18n tests.
- Stale layout test aligned (show_date default).

## Manual-only (cannot automate headless)
- Capsule geometry at various widths/scales — GUI matrix T1/T7/T8.
- Minimized-tab legibility — GUI matrix T3.
