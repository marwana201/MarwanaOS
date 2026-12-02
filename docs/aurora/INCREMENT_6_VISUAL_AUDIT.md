# INCREMENT 6 — Visual Audit

Date: 2026-11-29 · Verdict: PASSED WITH LIMITATIONS

## Method (honest)

Real GUI execution WAS possible on this machine. `tools/aurora_capture.py`
launches the actual `create_desktop()` path in an isolated temp profile
(`MARWANAOS_DATA_DIR`), pumps Tk events, and captures only the app window
via `PIL.ImageGrab` at native resolution (1920×1044 visible region,
125% DPI). 9 screenshots live in `docs/aurora/screenshots/`.

The reviewing model cannot render images, so inspection was **algorithmic**:
luminance ASCII maps, per-region pixel statistics, and before/after
diffs — not human visual judgment. The PNGs are saved for the user to
inspect; treat aesthetic verdicts as provisional.

## Defects found and fixed during capture bring-up

| # | Defect | Evidence | Fix |
|---|--------|----------|-----|
| 1 | Quick Settings crashed on open (`PANEL_ACTIVE` not imported) | exception in `ui/quick_settings.py` | import added (previous session) |
| 2 | Wallpaper never rendered in harness — `time.sleep()` starved Tk `after()` callbacks; wallpaper scaling is event-driven | 98% flat BG in shot 01 | `pump()` helper processes events during waits |
| 3 | `ImageGrab.all_screens` captured OTHER windows/monitors — evidence invalid | dominant colors were IDE-greens, not MarwanaOS palette | grab bbox = app window rect only, DPI-scaled |
| 4 | Fixed 1600×900 geometry DPI-scaled to 1924×1055 > screen; taskbar clipped off bottom | window bottom exceeded 1080px | `state("zoomed")` — real maximized desktop |
| 5 | Ambient lighting not configurable | spec §48–50 | `ambient_enabled` / `ambient_intensity` / `ambient_color` config + Settings UI |
| 6 | **HiDPI double-scaling**: `_px` computed physical px but CTk `place()`/ctor dims multiply by widget scaling (1.25 @125% DPI) → widgets 25% oversized, shifted right; `system` widget rendered fully OFF-SCREEN (x=1967 > 1920) | widget rect probe: place x=1967 vs intended 1574 | `DesktopSurface._ctk_scale()`; WidgetFrame divides x/y/w/h by scale before ctor+place; drag/resize paths converted too; pin-drag indicator fixed |
| 7 | **CTkFrame propagation**: frames shrink to content size, silently defeating layout w/h fractions — favorites/recents rendered ~85px tall instead of ~330px | empty 500×400 frame → 625×500; with small child → 62×62 | `pack_propagate(False)` on WidgetFrame — layout engine owns size |

Post-fix verification (headless geometry probe): all 6 starter widgets
render at intended physical rects ±1px, all on-screen; screenshot
pixel-check confirms 80% panel coverage inside expected rects vs 8%
outside.

## Quantitative audit results (final captures)

- Wallpaper fills the whole desktop; ambient glow visible top-left
  (region mean ≈ (49,50,44) vs center ≈ (21,21,18)).
- Widgets render in three column groups (x≈100–400, 700–1000, 1300–1500),
  upper two-thirds; large intentional negative space in the middle.
- All panels verified open at capture time (`is_open()` logged): start
  menu bottom-left, quick settings bottom-right, notification center
  top-right, window overview center.
- Density presets produce measurably different taskbar geometry
  (compact vs spacious diff bboxes differ at bottom edge).
- Editor mode shows selection chrome and toolbar differences.

## Prioritized remaining weaknesses

1. **Murky mid-tones** — the default wallpaper is very dark (mean lum
   ≈25); the desktop can read as near-empty on dim displays. Mitigated
   by glow + vignette, but a brighter default wallpaper or stronger
   default glow is a user-taste decision → deferred.
2. **Widget art direction** — cards share one glass treatment; per-type
   visual identity is only partially differentiated → deferred scope.
3. **Aesthetic judgment** — requires human eyes on the PNGs.
