# INCREMENT 6 — Final Report

## Verdict: PASSED WITH LIMITATIONS

Real GUI execution achieved — the first increment where MarwanaOS was
actually launched, screenshotted, audited, fixed and re-captured.

## GUI execution status

`tools/aurora_capture.py` runs the production `create_desktop()` path
in an isolated profile. 4 capture runs; final run: 9/9 screenshots,
all panels confirmed open, densities verified distinct.

## Most important defects discovered

1. **Widgets were broken on HiDPI displays (the big one).** `_px`
   computed physical pixels, but CustomTkinter multiplies `place()`
   coords and ctor `width`/`height` by widget scaling (×1.25 @125%
   DPI) → every widget 25% oversized and shifted right; the `system`
   widget rendered completely off-screen. Fixed via `_ctk_scale()`
   division at every absolute-place call site (init, drag, resize,
   pin indicator).
2. **Widget frames propagated to content size** — `favorites`/
   `recents` rendered ~85px tall vs intended ~330px. Fixed with
   `pack_propagate(False)`.
3. Evidence pipeline captured WRONG WINDOWS (all_screens grab leaked
   IDE pixels) — fixed with window-bbox + DPI-scaled grab.
4. Window geometry DPI-scaled past screen, clipping taskbar — fixed
   with `state("zoomed")`.
5. `time.sleep()` starved Tk `after()` — wallpaper never rendered in
   early captures — fixed with event-pumping `pump()`.
6. Ambient lighting was hardcoded — now fully configurable.

## Visual changes made

- Widget placement/sizing now honors layout fractions on HiDPI —
  the single biggest visual correctness fix of the project.
- Glow coverage 50%→55% of frame, base alpha 30→40.
- `personalization.ambient_enabled` / `ambient_intensity` /
  `ambient_color` (falls back to accent color) + Settings UI
  (switch + Subtle/Balanced/Vivid) + nl/en strings.

## Before/after

Before: invalid evidence (wrong windows on screen). After: 9 real
1920×1044 captures of the actual desktop, widgets, all four panels,
both density extremes and the editor.

## Files changed

`tools/aurora_capture.py` (new harness), `ui/desktop_widgets.py`
(HiDPI scale fix + propagate fix — the major defect), `ui/desktop.py`
(ambient config, glow tuning, pin-indicator scale), `core/config.py`
(defaults), `apps/settings.py` (ambient controls),
`locales/{nl,en}.json` (5 keys each), `docs/aurora/INCREMENT_6_*.md`
(9 docs) + screenshots.

## Tests

65/65 unittest PASS · compileall clean.

## Performance impact

Ambient config is read once per wallpaper-scale composite (cached) —
zero per-frame cost. No new timers, no redraw loops.

## Remaining problems / deferred

See KNOWN_LIMITATIONS — chiefly: human aesthetic review of the PNGs,
non-125% DPI and narrow-screen GUI passes, per-widget art direction,
brighter default wallpaper decision.
