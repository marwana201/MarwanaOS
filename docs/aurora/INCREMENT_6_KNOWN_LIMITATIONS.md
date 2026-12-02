# INCREMENT 6 — Known Limitations

1. **No human visual inspection.** Screenshots exist and are real, but
   aesthetic judgment (does it look *premium*?) still requires the
   user to open `docs/aurora/screenshots/*.png`.
2. **Algorithmic audit only.** Luminance maps/diffs catch structural
   defects, not taste-level issues (e.g. whether the glow is *too*
   strong or *too* weak).
3. **Single display configuration tested.** 1920×1044 @125% DPI only;
   narrow screens, 100%/150% scaling, multi-monitor untested in GUI.
4. **Default wallpaper is very dark.** Desktop can read murky on dim
   panels; user can raise `ambient_intensity` (now exposed in
   Settings → Appearance) or pick a brighter wallpaper.
5. **Per-widget art direction deferred** — cards are consistent but
   not structurally differentiated per type.
6. **Window Overview captured in empty state** — no managed windows in
   the harness; populated state unverified visually.
7. **Capture harness ≠ full app.** Boot animation, auth gate, global
   hotkeys and real user config are stubbed/isolated by design.
8. **Constant place() offsets are CTk-scaled** — small literal offsets
   (start menu x=18, QS x=-16, editor panel x=-14) render ~25% larger
   on HiDPI (a few px drift). Cosmetic only; absolute computed-px
   paths (the ones that mattered) are fixed.
