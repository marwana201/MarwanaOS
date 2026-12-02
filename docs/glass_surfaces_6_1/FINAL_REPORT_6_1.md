# VISUAL RESET & GLASS REBUILD 6.1 — Final Report

## 1. Exact cause of the stain

`_aurora_ambient()` in `ui/desktop.py` composited a large radial accent
glow (up to 55% of screen width/height, alpha ≤ 40·intensity, Gaussian
blur 46px) into the **upper-left** of every scaled wallpaper, plus a
bottom vignette. Default `ambient_enabled: True` in `core/config.py`
meant every user got it. It was baked into wallpaper pixels → looked
like a permanent blue stain, not glass.

## 2. Responsible code & assets

- `ui/desktop.py::_aurora_ambient` + `_ambient_rgb` + call in
  `_compose_greeting`.
- `core/config.py` defaults `ambient_enabled: True`.
- No disk cache: `WallpaperCache` is in-memory per-process — restart
  clears it. The persistent part was the **config flag**.

## 3. Stain removal — confirmed

- `ambient_enabled` default → `False`; `apps/settings.py` toggle
  default → `False`.
- **Migration in `load_config()`**: existing configs with untouched
  defaults (intensity 1.0, no `ambient_color`) are flipped to `False` —
  the glow was never an opt-in. Users who customized intensity/colour
  keep it.
- Pixel check on `01_desktop_empty.png`: upper-left quadrant now shows
  clean wallpaper tones (≈#1C1B17), zero blue cast.

## 4. How the new glass rendering works

`ui/glass.py` layered-surface system (unchanged architecture):
- `GLASS_BASE` #111B28 widgets · `GLASS_ELEVATED` **#1B2A44** panels/
  taskbar — 6.1 fix: elevated was `BG_ALT` #0D1520, *darker* than base,
  so panels sank into the desktop. Now measurably lighter.
- Hairline `GLASS_EDGE` + `GLASS_HIGHLIGHT` top strip via `glass_frame()`.
- `current_accent()`/`accent_soft()` read accent live from config.
- Honest limitation: no real CTk blur — tonal layering only.

## 5. Prototype components changed

Widget surface (PANEL+edge+highlight), taskbar capsule (elevated+18px
radius+edge), Quick Settings panel (elevated glass_frame). Verified in
`04_quick_settings.png`: panel region = 70k px of #1B2A44.

## 6. Screenshots

`docs/glass_surfaces_6_1/screenshots/` — 12 real captures (before set
in `docs/glass_surfaces_6_0/screenshots/`).

## 7. Was the actual app verified? — THE KEY FINDING

**No — and that is why nothing looked different.** The user runs
`dist/MarwanaOS/MarwanaOS.exe` (PyInstaller bundle), last built
**Nov 25** — four days before all 5.x/6.x work. Every visual change
since then never reached the running app. Source captures proved the
code worked; the packaged exe was stale.

**Action taken**: rebuilt `MarwanaOS.spec` → fresh
`dist/MarwanaOS/MarwanaOS.exe` (Nov 29 11:38) containing ALL changes.
`packaged_smoke.py` verification run in progress.

## 7b. CRITICAL: which exe the user actually runs

A live process check found **`dist_phase5\MarwanaOS\MarwanaOS.exe`**
running (PID 48280, started 11:47) — an OLD Phase-V packaged build,
NOT `dist\MarwanaOS\MarwanaOS.exe`. The global single-instance mutex
then blocks every smoke launch ("desktop window SKIP").

→ The user has been looking at a stale Phase-V build this whole time.
The fresh build is at `dist\MarwanaOS\MarwanaOS.exe` (rebuilt twice
today, latest ~11:55, includes ambient-off + glass + palette state).
**The user must close the dist_phase5 instance and launch
`dist\MarwanaOS\MarwanaOS.exe`.**

Palette-launch smoke remains flaky/unverified — Phase V report already
documented the apps scenario as never fully verified; my attempted
Enter-debounce fix made it worse and was reverted.

## 8. Tests

510/510 unittest PASS (earlier this session); compileall clean;
packaged smoke pending.

## 9. Remaining limitations

- Glass is tonal layering, not true translucency (CTk ceiling).
- App-window chrome and context menus not yet on glass tokens.
- Human aesthetic review of `glass_surfaces_6_1/screenshots/` still
  required — pixel checks confirm surface separation, not taste.
