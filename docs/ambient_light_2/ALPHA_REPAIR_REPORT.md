# AMBIENT LIGHT 2.2 — Alpha Compositing & Display Path Repair

## Proven root cause (two separate defects)

### 1. Stale EXE — the actual "black screen" cause
`ui/desktop.py` was last modified **2026-12-01 09:53**, but
`dist/MarwanaOS/MarwanaOS.exe` was built **2026-11-30 11:21**.
The 2.1 review captures ran against an exe containing the **older
widget-based overlay** (a full-size label that could not be truly
transparent over the wallpaper sibling — Tk/CTk labels always paint a
solid background). That produced the near-black "opaque layer" reads.

The current source already uses the correct architecture:
`_compose_wallpaper()` alpha-composites the lighting **into the
wallpaper pixels at display time** via `Image.alpha_composite()` —
no transparent widget is involved at all, so the ImageTk/CTkLabel
alpha question is moot on this path. The wallpaper file on disk is
never touched; lighting is recomputed on every personalization change.

### 2. Field luminance starvation — why enabled states looked identical
`ui/ambient_light.py` authored each style on a 192px canvas and applied
a heavy Gaussian blur. The blur spread the energy and capped the field
peak at ~115/255 instead of 255. Since `_PEAK_ALPHA` (26–34) assumes a
full-range field, the real peak alpha reached only ~15/255 (~6%) even
at intensity 1.0 — the lighting was effectively invisible, which is why
all enabled captures measured statistically identical to OFF.

**Fix (renderer preserved):** linear rescale of the blurred field to
peak 255 before stretching (`field.point(v*255//peak)`). Falloff shape
is unchanged; the designed alpha ceiling is now actually reached.
Alpha ceilings, styles, intensity math, tint blending, config and UI
were NOT modified.

## Verification — fresh frozen EXE

Capture harness `tools/ambient_review_capture.py` now calls
`SetThreadExecutionState(ES_CONTINUOUS|ES_DISPLAY_REQUIRED)` during
grabs — earlier "black screen" reads were compounded by mss returning
black frames while the panel slept.

Five states re-captured under identical conditions
(`docs/ambient_light_2/review/*.png`, new build):

| State | Result |
|---|---|
| 01_off | baseline, mean lum 107.0 |
| 02_horizon_25 | subtle lift concentrated upper half (y 255–536), px>12: 1373 |
| 03_horizon_35 | same region, stronger (px>12: 3716) |
| 04_architectural_25 | edge-weighted top/left signal; large bottom diff = unrelated window contamination |
| 05_diffused_25 | broad low-level lift across frame (px>12: 4080) |

Enabled states are now measurably distinct from OFF and from each
other in spatial distribution — horizon lights the upper area,
architectural grazes top+left edges, diffused lifts broadly. Deltas are
small by design (restrained premium look, alpha ceiling ≤34/255).

## Files changed
- `ui/ambient_light.py` — field peak normalization (12 lines)
- `tools/ambient_review_capture.py` — display-awake guard during grabs
- Rebuilt `dist/MarwanaOS/` frozen exe

## Tests
- `tools/test_ambient_light.py`: 15/15 OK
- `tools/test_taskbar_83.py`: 15/15 OK (taskbar unaffected)

## Limitations (honest)
- I cannot visually inspect screenshots (no image input). All findings
  are quantitative pixel analysis; the PNGs are in
  `docs/ambient_light_2/review/` for human aesthetic review.
- At intensity ≤0.35 the effect is intentionally subtle; at the user's
  restored setting (architectural, 1.0) it is ~3× stronger.
- One capture (04) contained an unrelated window; its ambient signal
  was still isolable in the top/left quadrants.

## Status
Ambient Light 2.0 display path repaired and verified in the frozen
exe. **Not declared visually successful** — awaiting human review of
the captures and the running app (exe is running, pid 21632).
