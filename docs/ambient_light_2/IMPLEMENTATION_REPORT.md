# AMBIENT LIGHT 2.0 — Implementation Report

Status: **implemented, 652/652 tests green, frozen exe builds and runs
clean**. Visual aesthetic review of the five-state matrix is still
pending — see §7. I do not claim the result looks premium; that needs
eyes on the running exe.

## 1. Old implementation — removed

- `Desktop._aurora_ambient()` — radial glow ellipses + bottom vignette
  **baked into wallpaper pixels** — deleted.
- `Desktop._ambient_rgb()` — deleted.
- `_compose_greeting()` no longer calls any ambient code (greeting text
  burn-in is unchanged existing behaviour, unrelated to lighting).
- Config keys `ambient_enabled`, `ambient_intensity`, `ambient_color`
  removed from `DEFAULT_CONFIG`; legacy values migrate on read.
- Settings UI: old "Ambient glow" switch + Subtle/Balanced/Vivid
  segmented control — replaced.
- The obsolete 6.1 opt-out block in `core/config.py` `load_config()`
  removed; its guard moved into `ambient_light.settings()`.
- `design.py` `aurora_ambient` colour entry left in place (unused
  palette slot, harmless).

## 2. New architecture — separate layer, never baked

- `ui/ambient_light.py` (new): pure renderer + config reader + cache.
- `ui/desktop.py`: new `ambient_label` CTkLabel created immediately
  AFTER `wallpaper_label` → stacks above wallpaper, below every widget
  created later. `_apply_ambient(w,h)` renders the RGBA overlay via
  `PIL.ImageTk.PhotoImage` at the wallpaper's displayed size;
  `apply_ambient()` is the public live-apply hook (no wallpaper
  rebuild). Disabled → label cleared, original wallpaper shown
  untouched. `<Button-3>` forwards to the desktop context menu so the
  full-screen layer doesn't eat right-clicks.
- The wallpaper file and its pixels are never modified — lighting is a
  separate image on its own label.

## 3. The three styles — genuinely different fields

Each style authors a luminance field on a 192px canvas, blurs it,
stretches to screen size (banding-free, cheap), tints it
~72% neutral + ~28% accent, and maps luminance → alpha with a hard
per-style peak (26–34/255 at intensity 1.0 — tasteful by construction,
the slider cannot reproduce the old glow).

- **Soft Horizon** (default): one broad source above the upper edge,
  long directional falloff — light feels like it comes from the room.
- **Architectural**: grazing bands along top + left edges,
  corner-weighted — indirect architectural depth, no light strips.
- **Diffused**: four soft low-contrast sources, gentle overall lift —
  no hotspot, calm even ambience.

This is a rendered desktop-illumination effect, not physical lighting
— stated honestly in the module docstring.

## 4. Configuration & migration

`personalization.ambient_light = {enabled, style, intensity}`.

- Missing → `{enabled:false, style:"horizon", intensity:0.35}`.
- Invalid style → `horizon`; intensity clamped 0–1.
- Legacy `ambient_*` keys migrate on read: `enabled` preserved,
  `intensity` mapped old(0–2)/2 → new(0–1), style → horizon.
- **6.1 guard preserved**: legacy `enabled + intensity 1.0 + no
  ambient_color` (untouched defaults) → stays OFF.

## 5. Settings UI

`Instellingen → Weergave & personalisatie`: "Ambient Light" section =
enable switch + 3-option style segmented control + intensity slider
(0–100 %, live % readout, saves on release). All changes call
`desktop.apply_ambient()` — instant, no desktop rebuild. Works with the
existing accent colour (read live at render; accent is part of the
cache key so changes invalidate correctly). Full nl/en localisation;
old `ambient_*` locale keys removed, new `settings.ambient_*` added.

## 6. Performance

- Fields rendered once per (size, style, intensity-quantised, accent)
  — module-level cache, 10 entries, FIFO.
- `_ambient_shown` key prevents re-render on unrelated resizes.
- Small-canvas authoring + stretch = no full-res Gaussian per change.
- No per-frame work; nothing on the UI thread beyond a cached lookup.
- Resolution/DPI changes flow through the existing `_scale_wallpaper`
  → `_apply_ambient` path.

## 7. Verification status — honest

- Tests: **652/652 pass** (15 new ambient tests: migration, 6.1 guard,
  invalid values, style distinctness, RGBA output, cache, disabled
  transparency, no-baked-ambient source checks).
- Frozen exe: builds clean, boots to ~197 MB, taskbar regression check
  passed (1520×72 physical, ownership + acrylic re-apply intact).
- **NOT done:** the five-state screenshot matrix (disabled / horizon
  low+med / architectural low / diffused low). The screen-capture
  pipeline has been unreliable this session AND the default is OFF —
  enabling requires a config write + restart. The exe is running now;
  enable via Instellingen → Ambient Light and judge Soft Horizon vs
  Architectural vs Diffused yourself. If the look isn't premium,
  iterate on `_PEAK_ALPHA` / field shapes in `ui/ambient_light.py` —
  that file is the single tuning surface.
