# VLOEIENDHEID INCREMENT 2.0 — IMPLEMENTATION PLAN

Scope: F-05 (hardcoded colors/tokens), F-06 (ACCENT_SOFT accent),
F-07 (shared visual components), F-08 (app migration).
Bron: `docs/ux_audit_1_0/PRIORITIZED_FINDINGS.md` + Increment 1 report.

## Geverifieerde state (pre-implementatie)

- **design.py** was al de token-single-source (colors, spacing,
  radii, sizes, fonts + component factories). Ontbrekende piece:
  accent-derivatie en diverse hover/soft literals.
- **Eerdere migratie** (`tools/_ux_token_migrate.py`) had al ~meeste
  surface/text literals vervangen → werkelijke literal-count was
  lager dan audit-schatting (~30 restanten i.p.v. ~85).
- **ACCENT_SOFT** `#1B2A45` hardcoded blue — gebruikt in design.py
  (icon_badge, status_badge, style_button, COLORS) + apps
  (calculator, lesson_assistant) + glass.py (GLASS_SELECTED + fallback).
- **Duplicated hover-literals:** `#28536F` (PANEL_ACTIVE-hover) in
  design.py + 6 apps; `#4A242E`/`#235066`/`#5A2B36` in design presets
  + apps; `#3D3320`/`#17352A` warning/success softs in status_badge
  + math_studio.
- **marwana_chat** literals bleken overheersend app-specifiek
  (eigen `scientific_dark` chat-theme: bubbles, syntax-highlight,
  grays) — decorative/language colors = intentional exceptions;
  alleen exact-token-duplicaten migreerbaar.

## Ontwerpbeslissingen

### D1 — accent_soft() als gedeelde derivatie (F-06)
`accent_soft()` = `_mix_hex(BG_ALT, accent_color(), 0.20)` — zelfde
donkere accent-tint familie als legacy `#1B2A45` voor default accent
#568DD1 (result #192E47, perceptueel identiek), maar volgt accent-
wijzigingen. `accent_soft_hover()` = 0.32 mix voor hover-states.
`ACCENT_SOFT = accent_soft()` als **import-time alias** → álle
bestaande `from ui.design import ACCENT_SOFT` consumers (apps,
glass.py) worden automatisch accent-aware **zonder code-wijziging**.
`color("accent_subtle")` resolved live per call.

### D2 — Interactive-state tokens (F-05)
Nieuwe constants voor de voorheen gedupliceerde hover/soft values:
`PANEL_ACTIVE_HOVER=#28536F`, `DANGER_HOVER=#4A242E`,
`DANGER_HOVER_STRONG=#5A2B36`, `SUCCESS_SOFT=#17352A`,
`WARNING_SOFT=#3D3320`. design.py presets + apps migrated.

### D3 — Migratie-fornuis: alleen echte duplicaten
Gemigreerd: exacte token-value duplicaten (`#FF6B6B`→DANGER,
`#3A1E24`→DANGER_SOFT, `#EAF3F8`→TEXT, `#9FB3C8`→MUTED in chat) +
hover-token duplicaten. **Niet** gemigreerd: app-specifieke
semantic colors (chat theme, syntax highlight, math status tones,
accent swatches in settings, WIP-files math_studio/whiteboard/glass).

### D4 — F-07: existing factories zijn de contract
`empty_state`, `status_badge`, `list_row`, `card`, `panel`,
`section_label`, `primary`/`style_button`, `style_entry`,
`style_scroll`, `animated_hover` bestaan al — F-07 is_abort: document
+ adopteer waar obvious (math_studio badge duplication is WIP →
deferred). Geen nieuwe componenten zonder multi-app need.

## Gewijzigde files

| File | Wijziging |
|---|---|
| `ui/design.py` | helpers moved up, `_mix_hex`, `accent_soft()`, `accent_soft_hover()`, `ACCENT_SOFT` alias, 5 nieuwe tokens, COLORS/color()/factories bijgewerkt |
| `apps/settings.py` | 6 literals → tokens |
| `apps/display_guard.py` | 3 → PANEL_ACTIVE_HOVER |
| `apps/classroom_timer.py` | 1 → PANEL_ACTIVE_HOVER |
| `apps/lesson_planner.py` | 1 → PANEL_ACTIVE_HOVER |
| `apps/notes.py` | 1 → PANEL_ACTIVE_HOVER |
| `apps/calculator.py` | 3 → tokens + accent_soft_hover() |
| `apps/marwana_chat.py` | 5 → tokens (DANGER/DANGER_SOFT/TEXT/MUTED) |
| `tools/test_design_tokens.py` | NEW — 9 tests |

## Bewaarde contracten

- Alle token-constant namen ongewijzigd; `ACCENT_SOFT` blijft
  importeerbaar (nu derived).
- `COLORS` dict shape ongewijzigd; `color()` backward compatible.
- app-specifieke themes (chat scientific_dark) onaangeroerd.
- math_studio/whiteboard/glass/owner WIP — geen refactor.
