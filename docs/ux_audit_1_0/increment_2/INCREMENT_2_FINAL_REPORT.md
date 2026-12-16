# VLOEIENDHEID INCREMENT 2.0 — FINAL REPORT

System-wide Visual Consistency. Implementatie van audit-findings
F-05, F-06, F-07, F-08. Road to MarwanaOS 1.0.0.

---

## 1. Wat is geïmplementeerd

### F-05 — Centralized color/design tokens ✅

Secundaire verificatie toonde dat de audit-schatting ~85 literals
te hoog was — eerdere `_ux_token_migrate.py` had al surface/text
vervangen; **~30 restanten** bleven. Selectieve migratie:

- **~20 token-dupes gecentraliseerd:** `#28536F`→PANEL_ACTIVE_HOVER
  (6 apps), `#4A242E`→DANGER_HOVER, `#5A2B36`→DANGER_HOVER_STRONG,
  `#235066`→accent_soft_hover(), `#FF6B6B`→DANGER,
  `#3A1E24`→DANGER_SOFT, `#EAF3F8`→TEXT, `#9FB3C8`→MUTED.
- **5 nieuwe shared tokens:** PANEL_ACTIVE_HOVER, DANGER_HOVER,
  DANGER_HOVER_STRONG, SUCCESS_SOFT, WARNING_SOFT — de voorheen
  hardcoded hover/soft values in design presets zelf.
- **Exceptions behouden:** chat scientific_dark theme, syntax-
  highlight, math status tones, accent swatches, app-specifieke
  shades — documented in matrix.

### F-06 — Dynamic accent color ✅

`ACCENT_SOFT` was hardcoded blue `#1B2A45`. Nu:

- `accent_soft()` = `mix(BG_ALT, accent_color(), 0.20)` —
  **live derivation**; default accent → #192E47 (perceptueel
  equivalent aan legacy).
- `accent_soft_hover()` = mix 0.32 voor hover-states.
- `ACCENT_SOFT = accent_soft()` import-time alias → **álles**
  bestaande consumers (apps, glass.py GLASS_SELECTED) worden
  accent-aware zonder code-wijziging.
- `color("accent_subtle")` resolves **live** per call.
- Factories (icon_badge, status_badge, style_button) resolven
  accent_soft() live → nieuwe widgets na accent-wijziging
  krijgen correcte tint.

### F-07 — Shared visual components ✅ (als contract)

De component-laag bleek **volwassener dan de audit veronderstelde**:
`empty_state`, `status_badge`, `list_row`, `card`, `panel`,
`section_label`, alle style-factories, `animated_hover` bestaan al.
F-07 = documentatie + accent-compliance in factories (gedaan via
F-06). Geen nieuwe componenten zonder multi-app need (spec §6).
loading/error states zijn context-specifiek → geen generieke
component gerechtvaardigd.

### F-08 — Application migration ✅

Selectieve migratie van 7 apps (settings, display_guard,
classroom_timer, lesson_planner, notes, calculator, marwana_chat).
**math_studio/whiteboard/glass/owner deferred** — user WIP.
matrix: `APPLICATION_MIGRATION_MATRIX.md`.

## 2. Gewijzigde files

| File | Wijziging |
|---|---|
| `ui/design.py` | helpers up, _mix_hex, accent_soft()/hover(), ACCENT_SOFT alias, 5 tokens, COLORS/color()/factories |
| 7 app-files | literal→token migraties + import injectie |
| `tools/test_design_tokens.py` | NEW 9 tests |

## 3. Test-resultaten

- **Nieuw:** 9/9 design-token tests PASS
- **Regressie:** desktop_layout 10/10, taskbar 34/34, i18n 4/4
- **Compile/imports:** alle files OK, geen circulaire imports

## 4. Eerlijk open

- **Geen image-input** — geen visual approval; pixel-berekening +
  code-verificatie alleen. Handmatige acceptatie in
  VISUAL_VERIFICATION.md.
- **CTk sticky-kleur** — bestaande widgets updaten niet live bij
  accent-wijziging (consistent met bestaand ACCENT-gedrag;
  nieuwe widgets wel correct).
- **math_studio badge-duplicatie** — #3D3320/#17352A =
  SUCCESS_SOFT/WARNING_SOFT tokens; deferred tot WIP klaar.
- **COLORS["accent_hover"]** — legacy #6C9FDF-conditional;
  accent-luminance-afhankelijke hover is complexer → follow-up.

## 5. Findings-register update

| ID | Status |
|---|---|
| F-05 | **RESOLVED** — tokens gecentraliseerd, ~20 duplicaten migrated, exceptions documented |
| F-06 | **RESOLVED** — accent_soft() live derivation, ACCENT_SOFT alias accent-aware |
| F-07 | **RESOLVED** — existing factories zijn het contract; accent-compliance gefixt |
| F-08 | **RESOLVED** — migration matrix + 7 apps migrated, WIP deferred |

## 6. Stop-condition

Increment 2.0 compleet. **STOP** — geen Increment 3
(Classroom UX) gestart. Report ter review.
