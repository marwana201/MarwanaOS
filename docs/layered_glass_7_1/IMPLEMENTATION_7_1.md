# LAYERED GLASS 7.1 — Prototype Implementation

Direction C approved. Prototype scope: tonal ladder + two-tone rim on
widget surface, taskbar, Quick Settings (panels inherit via glass_frame).

## Changes

- `ui/glass.py` — new measured tonal ladder:
  base `#1B2740` (lum≈41) · elevated `#243452` (≈54) · interactive
  `#2C3F63` (≈65) · hover `#34496F` · edge `#3D5278` ·
  highlight `#4A6A96` · rim `#0B1119` · divider `#2A3A55`.
  Replaces the compressed PANEL→#1B2A44→BG_ALT ladder (~15 lum span).
- Two-tone rim: packed 1–2px rows — `GLASS_HIGHLIGHT` top,
  `GLASS_RIM` bottom — in `glass_frame()`, `WidgetFrame`, taskbar.
- `ui/desktop_widgets.py` — WidgetFrame on new base + rim rows.
- `ui/desktop.py` — taskbar on new elevated + rim rows.
- `ui/quick_settings.py` — inherits via `glass_frame(elevated)`
  (user's popup_window toplevel architecture kept).

## Measured results (same regions, before→after)

| Surface | Before lum | After lum | Delta |
|---|---:|---:|---:|
| Widget left | 34 | 39 | +5 |
| Widget right | 27 | 37 | +10 |
| Taskbar | 41 | 51 | +10 |
| QS panel area | 21 | 29 | +8 |
| Wallpaper | 26 | 26 | 0 (clean) |

Surface-vs-wallpaper separation roughly doubled (widget +8→+13,
taskbar +15→+25 luminance). Accent coverage unchanged (~0.3%)
— perceptibility experiment deferred.

## Honest status of the rim

The packed rim rows exist and map correctly in isolation tests, but
pixel scans of real captures show the 1–2px strips are **sub-visible
at 125% DPI** — they render at ~1–2 device px and blend into the
border/surface. Kept in code (harmless, may read on other DPIs) but
the *measurable* 7.1 win is the tonal ladder. A stronger rim would
need 3–4px or a different mechanism — flagged for review.

## Evidence

- Before: `docs/design_review/screenshots/` (pre-7.1, user config)
- After: `docs/layered_glass_7_1/screenshots/` — 12 real captures,
  same seeded profile (accent #4A90E2, ambient off)
- Panels verified open: sm=1 qs=1 nc=True
- 65/65 targeted tests PASS; compileall clean

## Popup architecture note (spec §5)

User's `popup_window()`+`SetWindowRgn` already delivers real rounded
transparent corners — adopted for QS. Start Menu/NC still place()-
based; migration assessed as medium-risk (dismiss/focus/stacking)
— deferred to next stage, not mass-migrated.

## Not done (per staged approval)

App-window chrome pass, accent coverage raise, Start Menu/NC toplevel
migration, internal widget row hierarchy, full-system rollout.
