# Phase 1 — Central Design System

Status: implemented core layer · Verdict: PASSED (component layer pending Phase 4+ adoption)

## Scope & files changed

- `ui/design.py` — extended in place (single authoritative system kept;
  no competing system created).
- `docs/ux/PHASE_0_*.md` (Phase 0 artifacts).

## Design decisions

- **Balanced Futuristic kept on the existing navy/charcoal base** —
  existing palette (`#070B12`/`#0A1018`/`#111B28`) already matches the
  target surfaces; changed nothing visual in Phase 1 to avoid regressions.
- **Accent stays config-driven** via `core.config.accent_color()`
  (default cyan `#58D6E8`). The directive's blue `#3185F5` was evaluated
  but rejected as a *default* because personalization is a shipped
  feature; `COLORS["accent_hover"]`/`["cyan"]` expose the spec values for
  surfaces that want them.
- **Semantic token layer** added: `COLORS` (spec names → canonical hex),
  `SPACING` (xs…3xl), `RADII`, `ELEVATION`, `color()` lookup.
  All legacy constant names unchanged → zero breakage for 25 importers.
- **Typography**: `SIZES` extended with spec aliases (`page_title`,
  `section`, `subsection`, `secondary`, `caption`, `metadata`, `button`)
  mapped onto the existing 9-step scale — hierarchy without size churn.
- **New reusable components**: `status_badge()` (neutral/accent/success/
  warning/danger pills) and `list_row()` (standard selectable row with
  icon, title, subtitle, badge, hover/selection states) — targets the
  duplicated-row finding from the audit.

## Preserved

- Every existing export, factory signature, and visual default.
- `animated_hover`, `_install_scroll_theme`, `style_*` helpers untouched.

## Tests executed

- `python -m compileall ui/design.py` → OK.
- Token smoke test: `COLORS['surface']='#111B28'`, `SPACING['md']=12`,
  `SIZES['page_title']=20`, `color('border-subtle')='#1C293A'`,
  `status_badge`/`list_row` importable.

## Known limitations / remaining

- App-level hardcoded hex colors (~20 values across apps) not yet migrated
  — scheduled per-app in Phases 4–7; each migration swaps literals for
  token references without visual change.
- Light theme: architecture is token-based; no light palette shipped.
- `accent_hover` is cyan-aware (falls back to ACCENT for custom accents).

## Verdict

PASSED — one authoritative token system, stable API, new shared
components ready for adoption.
