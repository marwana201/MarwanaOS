# DESIGN BLUEPRINT 5.0 — Elegant Floating Glass — Implementation Report

Date: 2026-11-29 · Verdict: PASSED WITH LIMITATIONS

MarwanaOS already implements the Aurora Glass direction (deep navy,
floating capsule taskbar, glass widgets/panels, baked ambient
lighting). This pass aligned the concrete spec deltas that were
verifiably missing, using the real-GUI capture harness
(`tools/aurora_capture.py`, isolated profile, window-bbox grabs).

## Implemented spec deltas

| Spec item | Before | After |
|---|---|---|
| §2.1 default accent "Subtle Blue" | `#58D6E8` (cyan) | `#568DD1` — config default + `accent_color()` fallback + `ACCENT_SOFT`/`aurora_ambient`/`accent_hover` tokens re-hued |
| §4.3 restrained greeting (13–15px, must not compete with clock) | 30px bold baked into wallpaper | 15px semibold + 11px muted context line |
| §5 clock focal widget (time 44–56px, date 11–13px) | 30px display font | 44px bold time, 11px date |
| §12.1 Quick Settings width 340–400px | 300px | 360px |
| §11.1 Start Menu ~520–620px wide | 840×580 | 620×640 |
| §6.2 agenda two-part event rows (time + title, no nested cards) | single combined label | muted mono time column + primary title |
| §2.2 accent propagation | accent pick saved only; wallpaper kept old glow | `pick_accent` now calls `reload_wallpaper()` → ambient glow re-bakes in the new accent live |

## Verified via real captures (`docs/glass_desktop/screenshots/`)

9 genuine 1920×1044 screenshots: empty desktop, starter widgets, all
four panels (`is_open()` confirmed), compact/spacious densities,
editor. Blue accent present but restrained (0.19% of sampled pixels —
accent is not sprayed everywhere, per spec).

## Honest gaps (spec vs reality)

- **Accent is import-time frozen** for widget/panel chrome
  (`from ui.design import ACCENT`). Live accent updates reach the
  wallpaper ambient only; full propagation needs a design-system
  refactor (documented in KNOWN_LIMITATIONS, settings still warns
  "restart required").
- **Palette hexes**: current navy family (#070B12/#111B28…) is close
  to spec targets (#0B1220/#111B2B…) but not identical — deliberately
  not churned; semantic `COLORS`/`glass_*` tokens already provide the
  surface hierarchy.
- **Per-widget bespoke art direction** remains typographic, not
  structural (carried over from Increment 6).
- **Surface C/D classes** exist as tokens, not enforced layout
  contracts.
- Start Menu 620px may feel tight with the 132px nav sidebar —
  needs human eyeball check.
- Human aesthetic review of PNGs still pending (algorithmic audit
  only, as documented in Increment 6).

## Tests

65/65 unittest PASS · compileall clean.
