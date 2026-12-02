# AMBIENT LIGHT 2.1 — Visual Quality Review

**Verdict: BLOCKED — the feature cannot be aesthetically reviewed in
its current build.** Enabling Ambient Light visibly degrades the
desktop instead of subtly illuminating it. Details below; no code was
changed (per §5, awaiting approval).

## 1. Capture set — DONE

Frozen exe, identical wallpaper/layout/DPI, `docs/ambient_light_2/review/`:

| File | State | Result |
|---|---|---|
| `01_off.png` | Ambient OFF | Normal dark desktop — mean lum 28.8, **19 294 unique colours** |
| `02_horizon_25.png` | Horizon 25% | **Near-black screen** — mean 12.7, ~231 colours |
| `03_horizon_35.png` | Horizon 35% | Dimmed, partial content — mean 28.0, 3 350 colours (first capture was contaminated by a foreign white window; recaptured) |
| `04_architectural_25.png` | Architectural 25% | Near-black — mean 12.7, ~233 colours |
| `05_diffused_25.png` | Diffused 25% | Near-black — mean 12.8, ~454 colours |

Harness: `tools/ambient_review_capture.py` (patches
`personalization.ambient_light`, boots exe per state, mss capture).
User config restored afterwards (architectural, 1.0, enabled).

## 2. Visual inspection method — LIMITATION

**I could not visually inspect the screenshots.** The reviewing model
in this environment does not support image input (`read` returned
"Images not shown since the current model does not support them").
All findings below are from quantitative pixel analysis, which the
spec explicitly says is not a substitute for aesthetic judgement.
The PNGs are saved for human review.

## 3. What the numbers show (supporting evidence only)

- OFF vs enabled is not "wallpaper + subtle light" — enabled states
  lose ~98% of colour diversity (19k → ~230 unique colours). The
  overlay is acting as an **opaque dark layer** covering the desktop,
  not a translucent illumination.
- The three 25% styles produced statistically identical dark frames —
  **the styles are not distinguishable** in the current build; the
  failure mode masks whatever field differences exist.
- Likely mechanism (hypothesis, not yet proven): the RGBA
  `ImageTk.PhotoImage` alpha is not honoured on this Tk/CustomTkinter
  path, so the dark RGB field renders opaque. `CTkLabel.fg_color`
  is "transparent" by theme, ruling out the label background.
- This is a **display-path bug**, not a renderer-design problem —
  `ui/ambient_light.py` field generation is probably fine.

## 4. Recommendations (no changes made — awaiting approval)

1. **Fix the overlay display path before any aesthetic review.**
   Candidate approaches, cheapest first:
   a. Verify whether `ImageTk.PhotoImage` RGBA alpha reaches Tk on this
      stack (minimal tk test); if not, create the photo via
      `tk.PhotoImage` + `put` RGBA or `image create photo -format rgba`.
   b. If CTkLabel interferes, use a plain `tk.Label`/`tk.Canvas`
      `create_image` for the overlay instead.
   c. Fallback: composite lighting **premultiplied onto a copy shown
      on a second label** — still a separate layer, wallpaper file
      untouched (spec-compliant), but loses per-pixel wallpaper
      independence.
2. **After the fix**, re-run this capture harness — it is reusable
   as-is — then do the real aesthetic pass (by user or an
   image-capable reviewer).
3. Provisional tuning notes for later: `_PEAK_ALPHA` (26–34) and the
   72/28 neutral/accent tint mix are reasonable starting points but
   unverifiable until the overlay renders correctly.

## 5. Remaining limitations

- No aesthetic judgement possible from my side (no image input).
- The exact alpha-failure mechanism is hypothesised, not proven.
- `03_horizon_35` first capture was contaminated by a foreign window;
  recapture is clean but still shows the darkening bug.
