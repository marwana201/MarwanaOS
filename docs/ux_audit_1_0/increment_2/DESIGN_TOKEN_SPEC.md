# VLOEIENDHEID INCREMENT 2.0 — DESIGN TOKEN SPEC

Single source of truth: `ui/design.py`. Dit document is de
normatieve beschrijving van de token-laag na Increment 2.0.

---

## 1. Oppervlakte-kleuren (ongewijzigd)

| Token | Waarde | Gebruik |
|---|---|---|
| `BG_DEEPEST` | #070B12 | window/desktop base |
| `BG` | #0A1018 | app window background |
| `BG_ALT` | #0D1520 | side panels, taskbar |
| `PANEL` | #111B28 | cards, list rows |
| `PANEL_HOVER` | #182636 | hover/elevated |
| `PANEL_ACTIVE` | #1D3145 | selected/active |
| `ELEVATED` | #1A2735 | popovers, inputs |
| `BORDER` | #20303F | hairline borders |
| `BORDER_STRONG` | #2C4054 | emphasized borders |

**Nieuw (Increment 2.0) — interactive-state tokens:**

| Token | Waarde | Gebruik |
|---|---|---|
| `PANEL_ACTIVE_HOVER` | #28536F | hover op PANEL_ACTIVE surfaces (primary buttons, segmented selected) |
| `DANGER_HOVER` | #4A242E | hover op DANGER_SOFT surfaces |
| `DANGER_HOVER_STRONG` | #5A2B36 | hover op transparent danger buttons |
| `SUCCESS_SOFT` | #17352A | success-tinted badge surface |
| `WARNING_SOFT` | #3D3320 | warning-tinted badge surface |

## 2. Tekst-kleuren (ongewijzigd)

`TEXT #EAF3F8` · `MUTED #8FA9BB` · `FAINT #5E7386`

## 3. Semantische/status-kleuren

`SUCCESS #4CC38A` · `WARNING #FFB454` · `DANGER #FF6B6B` ·
`DANGER_SOFT #3A1E24` (+ SUCCESS_SOFT/WARNING_SOFT hierboven)

## 4. Accent-systeem (F-06)

| Functie/const | Contract |
|---|---|
| `accent_color()` (core.config) | Geconfigureerde accent, default #568DD1 |
| `ACCENT`/`CYAN` | Import-time alias = accent_color() |
| `accent_soft()` | **Nieuw** — `_mix_hex(BG_ALT, accent, 0.20)`; accent-tinted surface, volgt accent |
| `accent_soft_hover()` | **Nieuw** — mix 0.32; hover op soft surfaces |
| `ACCENT_SOFT` | Import-time alias = accent_soft() — backward compatible |
| `COLORS["accent_subtle"]` | = accent_soft() (import-time snapshot) |
| `color("accent_subtle")` | **Live** — resolved per call |

**Lifecycle:** constant-imports (ACCENT, ACCENT_SOFT, COLORS) zijn
import-time → accent-wijziging applyt bij herstart (bestaand
accent_color() contract). Functie-calls (accent_soft(),
accent_soft_hover(), color("accent_subtle"), factories
icon_badge/status_badge/style_button) resolven **live** bij widget-
creatie → nieuwe widgets in dezelfde sessie krijgen de nieuwe accent.
Bestaande widgets caches hun kleur (CTk-gedrag) — consistent met
bestaande accent-propagatie.

## 5. Layout-tokens (ongewijzigd)

`SPACING` {xs4 sm8 md12 lg16 xl24 2xl32 3xl48} ·
`RADII` {sm6 md8 lg12 xl18} · `SIZES` (display30 title20 heading15
body13 secondary12 small11 caption10 micro9) · `FONT_UI` Segoe UI ·
`FONT_MONO` Cascadia Mono · `ELEVATION` ramp · `GLASS_HIGHLIGHT`.

## 6. Component factories (F-07 contract)

Bestaand en_normatief: `card`, `panel`, `section_label`,
`icon_badge`, `empty_state`, `status_badge`, `list_row`,
`style_button`, `primary`, `menu_button`, `icon_button`,
`style_segmented`, `style_entry`, `style_scroll`, `animated_hover`,
`font`.

**Nieuwe internconsistentie:** factories resolven accent-tokens live
(icon_badge→accent_soft(), status_badge→accent_soft(),
style_button accent→accent_soft()+accent_soft_hover()).

## 7. Wat is géén token (intentional exceptions)

- Chat `scientific_dark` theme literals (bubbles, syntax colors)
- Math Studio status tones (#7EE2A8/#E8C97A — WIP, deferred)
- Settings accent-picker swatches (#FF9800/#EC407A/#7C3AED — de
  keuzes zélf)
- App-specifieke data-viz/accent colors
