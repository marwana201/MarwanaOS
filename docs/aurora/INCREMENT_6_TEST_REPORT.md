# INCREMENT 6 — Test Report

## Automated tests

`python -m unittest tools.test_desktop4_taskbar tools.test_desktop_layout
tools.test_boot_renderer_lifecycle tools.test_desktop4_i18n
tools.test_config_persistence` → **65 tests, all OK** (0.38s).

`python -m compileall` on all touched files → clean.

## New behavior covered indirectly

- `ambient_enabled` / `ambient_intensity` / `ambient_color` config keys
  merge into `personalization` (unknown-key preservation test passes).
- `_aurora_ambient` early-outs on disabled, clamps intensity 0–2,
  parses hex colors with fallback — exercised via wallpaper reload in
  every capture run (9/9 successful).
- i18n parity: 5 new `settings.ambient_*` keys added to BOTH nl.json
  and en.json; parity test passes.

## GUI verification

Real application launched 4× during this increment; 9 screenshots per
run captured; final run fully clean (all panels `is_open()`, density
diff verified, editor chrome visible).
