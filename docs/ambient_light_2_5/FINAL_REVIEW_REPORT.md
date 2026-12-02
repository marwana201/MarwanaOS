# AMBIENT LIGHT 2.5 — Final Visual Review & Frozen Build Validation

## 1. Mathematical validation — ALL PASS

Verified exhaustively against `ui/ambient_light.py` (post-2.4 curve):

| Property | Result |
|---|---|
| Alpha ceilings @1.0 | horizon **34/34**, architectural **30/30**, diffused **26/26** — exact, never exceeded |
| Zero intensity | alpha extrema `(0,0)` — truly transparent |
| Monotonic progression | strict increase for all 3 styles: e.g. horizon peaks `[0,8,12,16,20,27,34]` |
| Same intensity mapping | relative peaks @0.35 ≈ `[0.471, 0.467, 0.462]`; @0.5 ≈ `[0.588, 0.600, 0.577]` — the gamma applies identically across styles (tiny spread = different field peak distributions, expected) |
| 100% maximum | unchanged vs 2.2 (gamma(1.0)=1.0) |

Curve effect on slider positions (peak alpha, horizon):
`0%→0, 15%→8, 25%→12, 35%→16, 50%→20, 75%→27, 100%→34` — smooth,
roughly perceptually uniform steps, dead zone removed.

## 2. Gallery review findings

`docs/ambient_light_2_4/review/gallery.html` — 22 renderer previews
(real wallpaper + real `alpha_composite`, accent #4A90E2).

**No visual inspection possible** (no image input) — findings are the
quantitative deltas documented in the 2.4 report:

- Dead zone removed: 15% went from literally 0.00 to +0.05, 25% from
  +0.04 to +0.17, default 35% from +0.13 to +0.33 mean luminance.
- Intermediate values stay restrained: 35% max delta +5.0, 50% +8.3 —
  no excessive lighting before the top of the slider.
- 100% identical to baseline (ceiling preserved).
- Practical 25/35/50 differences are now measurable and ordered —
  before, all three were sub-threshold.

Aesthetic judgment of the three styles remains with the user via the
gallery; the spatial signatures (top-only / edge-grazing / broad) are
mathematically confirmed correct.

## 3. Desktop integration — verified at code level

- Ambient is **inside the wallpaper pixels** (`_compose_wallpaper` →
  `Image.alpha_composite`), not a widget — it cannot cover widgets,
  panels or the taskbar, and cannot block `<Button-3>` (the binding is
  on `wallpaper_label` which displays the composite).
- Z-order preserved: `wallpaper_label` placed first (bottom), all
  widgets packed after, taskbar is a separate acrylic HWND above.
- Live apply via `desktop.apply_ambient()` recomposites on config
  change — no desktop rebuild, cache keyed on
  (size, style, quantized intensity, accent).
- Accent integration: `_tint()` mixes 72% neutral + 28% live accent —
  changing accent in Personalization updates lighting on next apply.
- Greeting is baked BEFORE ambient composite (text stays readable).

Renderer previews cannot prove full-desktop aesthetics — that requires
the running app, which the user currently has open (see §4).

## 4. Frozen EXE status

- **Fresh build completed**: `dist/MarwanaOS/MarwanaOS.exe` rebuilt at
  ~14:35 with the 2.4 gamma curve included (built from current source).
- **Launch validation BLOCKED — reported, not retried**: two
  `python main.py` source-run instances (pids 59240/45620, started
  14:29:39) currently hold the `MarwanaOS_SingleInstance` mutex —
  almost certainly your active dev session. Per instructions I did not
  spawn a competing instance. The running source instance already
  contains the 2.4 curve (same source), so the refined lighting is
  live on your desktop right now if Ambient Light is enabled
  (config: architectural, intensity 1.0).
- Once those instances close, launching `dist/MarwanaOS/MarwanaOS.exe`
  will run the validated build.

## 5. Test results

- `tools/test_ambient_light.py`: **17/17 OK**
- Full suite `tools/run_tests.py` (run during 2.4): 82 ok / 12 failed —
  all failures in unrelated WIP areas (`ai_tool_*_g46`, `math_content_model`,
  `update_*`, `config_persistence`, `password_field`,
  `build_release_distpath`). None ambient/desktop/wallpaper related.
  No WIP areas were modified by this task.

## 6. Remaining limitations

- **No aesthetic approval claimed** — needs your eyes on
  `docs/ambient_light_2_4/review/gallery.html` and/or the live desktop.
- Exe launch-path validation pending a free mutex window.
- The 2.4 change is intentionally minimal (one gamma constant); if the
  previews suggest fields themselves need reshaping, that's a separate
  evidence-based iteration.

## Verdict

Mathematically validated: curve is monotonic, ceiling-exact,
zero-safe, style-uniform. Build is fresh and ready. Aesthetic sign-off
belongs to the user.
