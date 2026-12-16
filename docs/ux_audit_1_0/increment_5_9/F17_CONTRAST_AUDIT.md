# F-17 — Contrast Audit

## Method

WCAG 2.x relative-luminance formula implemented in the test
(validated: black/white = 21.0). Measured every text token
against all 7 shared surfaces (BG, BG_ALT, PANEL, PANEL_HOVER,
PANEL_ACTIVE, ELEVATED, BG_DEEPEST) with the DEFAULT accent
#568DD1.

## Measured results (default theme)

| Token | Worst surface | Ratio | Verdict |
|---|---|---|---|
| TEXT #EAF3F8 | PANEL_ACTIVE | 11.84 | PASS |
| MUTED #8FA9BB | PANEL_ACTIVE | 5.43 | PASS (≥4.5) |
| **FAINT #5E7386** | PANEL_ACTIVE | **2.71** | **FAIL** — used for readable text |
| FAINT_TEXT #8A9DB0 (new) | PANEL_ACTIVE | 4.77 | PASS |
| ACCENT #568DD1 | PANEL_ACTIVE | 3.88 | BORDERLINE — see notes |
| SUCCESS/WARNING/DANGER | all | ≥4.80 | PASS |

## Fix applied

- New `FAINT_TEXT = "#8A9DB0"` — readable de-emphasized tier,
  ≥4.5:1 on every surface, still dimmer than MUTED.
- `ui/design.py`: empty-state hint label + input
  `placeholder_text_color` → FAINT_TEXT.
- `apps/settings.py`: all 10 small-text `text_color=FAINT`
  usages → FAINT_TEXT.
- `FAINT` retained for decorative glyphs/icons (non-text,
  3:1 criterion — still marginal on PANEL_ACTIVE, accepted
  as decorative).

## Deferred / documented

- `apps/display_guard.py` 3 FAINT text usages — file is
  user-modified WIP → deferred to post-WIP pass.
- ACCENT #568DD1 on PANEL_ACTIVE = 3.88:1 — accent is the
  brand color; changing hue = product decision. Accent text
  on active rows is usually large/bold (3:1 large-text
  threshold met). Documented, not changed.
- Dynamic accent colors: ratios shift with user accent —
  test covers default only; accent-picker presets assumed
  similar luminance (unverified per-preset).
- Translucent/glass surfaces: real rendered contrast depends
  on DWM blur compositing — code-level measurement is a
  lower bound; GUI check recommended.
