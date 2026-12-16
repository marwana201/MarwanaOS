# VLOEIENDHEID INCREMENT 2.0 — TEST RESULTS

Uitgevoerd op dev-machine (Python 3.13, .venv, PYTHONPATH=.).

---

## Nieuwe tests — `tools/test_design_tokens.py` (9 tests)

| Test | Resultaat |
|---|---|
| test_default_accent_soft_is_dark_blue_family | ✅ |
| test_custom_accent_changes_soft_color | ✅ |
| test_soft_hover_stronger_than_soft | ✅ |
| test_color_accent_subtle_resolves_live | ✅ |
| test_interactive_state_tokens_exist | ✅ |
| test_semantic_colors_map | ✅ |
| test_status_badge_uses_soft_tokens | ✅ |
| test_no_missing_design_imports_in_migrated_apps | ✅ |
| test_component_factories_exist | ✅ |

**9/9 PASS** — dekt: accent_soft-afleiding (default/custom/live),
token-existence, semantic-map, factory-source-inspectie,
app-import-integriteit, component-presence.

## Regressie — bestaande suites

| Suite | Resultaat |
|---|---|
| `tools/test_desktop_layout.py` | **10/10 OK** |
| `tools/test_desktop4_taskbar.py` | **34/34 OK** |
| `tools/test_desktop4_i18n.py` | **4/4 OK** |
| `tools/test_motion_unification.py` (Increment 1) | ongewijzigd — design.py imports auth unaffected |

## Compile + imports

`py_compile`: design.py + 7 app-files + test → **OK**.
`import apps.{settings,display_guard,classroom_timer,lesson_planner,
notes,calculator,marwana_chat}` → **OK** (geen circulaire imports).

## Niet gedraaid

- Volledige suite (12 pre-existing WIP-failures uit audit —
  niet opnieuw gedraaid; changes raken die areas niet).
- GUI-screenshot tests — geen image-input (zie VISUAL_VERIFICATION).

## Acceptatie-dekking

| Criterium | Gedekt |
|---|---|
| Tokens clear ownership | DESIGN_TOKEN_SPEC.md |
| Accent follows config | accent_soft() tests |
| Live updates where supported | color("accent_subtle") live-test |
| Shared components | existing factories documented |
| Migration matrix | APPLICATION_MIGRATION_MATRIX.md |
| Exceptions explained | matrix + spec §7 |
| Reduced-motion intact | Increment 1 unchanged; animated_hover motion-aware |
| Regression | tabel hierboven |
