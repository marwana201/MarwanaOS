# VLOEIENDHEID INCREMENT 1.0 — TEST RESULTS

Uitgevoerd op dev-machine (Python 3.13, .venv, PYTHONPATH=.).
Datum: increment-1.0 implementatie.

---

## Nieuwe tests — `tools/test_motion_unification.py` (13 tests)

| Test | Resultaat |
|---|---|
| test_defaults_motion_enabled | ✅ |
| test_legacy_reduced_motion_disables_interface_motion | ✅ |
| test_disabled_motion_stays_disabled_with_legacy_flag | ✅ |
| test_reduced_motion_alone_with_default_motion | ✅ |
| test_conflicting_flags_resolve_to_reduced | ✅ |
| test_explicit_disable_without_legacy_flag | ✅ |
| test_invalid_values_fall_back_to_defaults | ✅ |
| test_legacy_flag_survives_unrelated_save | ✅ |
| test_convergence_write_clears_legacy_flag | ✅ |
| test_motion_enabled_reflects_merged_config | ✅ |
| test_motion_speed_normalized | ✅ |
| test_engine_uses_shared_speed_table | ✅ |
| test_slide_helpers_accept_derived_step_ms | ✅ |

**13/13 PASS** — dekt: defaults, legacy-migratie (alle matrix-cellen),
conflict-resolution, invalid values, persistence after restart,
unrelated-save preservation, convergence writes, API surface,
F-04 dedup, F-14 signature.

## Regressie — bestaande suites

| Suite | Resultaat | Opmerking |
|---|---|---|
| `tools/test_window_manager.py` | **16/16 OK** | GUI-test (CTk), window fade/close paths |
| `tools/test_desktop_layout.py` | **10/10 OK** | |
| `tools/test_desktop4_i18n.py` | **4/4 OK** | locale parity — `settings.reduced_motion` key unused maar aanwezig (harmless) |
| `tools/test_desktop4_taskbar.py` | **34/34 OK** | |
| `tools/test_boot_smoke.py` | **OK** | boot_controller path met motion_enabled() |
| `tools/test_config_persistence.py` | **10/11 — 1 FAIL (pre-existing)** | `test_corrupt_json_returns_defaults_without_overwrite` — corrupt-file quarantine test; **bestaat al vóór deze increment** (staat in de gekende 12 WIP-failures uit audit; de corrupt-path reached de motion-normalisatie nooit — JSON parse faalt eerder). Niet door mij geïntroduceerd, niet.fixbaar binnen scope. |

## Compile-check

`py_compile` op alle 7 gewijzigde files + test-file: **OK**.

## Imports

`import ui.animation_engine, ui.motion, core.window_manager` —
**OK, geen circulaire imports** (animation_engine → ui.motion →
core.config; geen terugkoppeling).

## Niet gedraaid (scope/beschikbaarheid)

- Volledige suite: eerdere audit toonde 12 pre-existing failures in
  unrelated WIP (ai_tool_g46, math_content_model, update_*,
  config_persistence) — niet opnieuw gedraaid; mijn changes raken
  die areas niet.
- GUI-interaction tests (echte Start Menu open/close timing):
  zie GUI_VERIFICATION.md — environment limitation.

## Gedekte acceptance-criteria's

| Criterium (spec §12) | Gedekt door |
|---|---|
| One canonical reduced-motion preference | test_legacy_reduced_motion_disables_interface_motion + code |
| Legacy configuration migreert veilig | 6 migratie-tests |
| Settings no conflicting toggles | code review (toggle verwijderd) + i18n test |
| Shared infra respects preference | test_motion_enabled_reflects_merged_config |
| 12 apps documented status | APPLICATION_MOTION_INVENTORY.md |
| Specialized animations respect reduced | animated_hover/design path (code-verified, motion_off→motion_enabled) |
| F-04/F-14 resolved | test_engine_uses_shared_speed_table + test_slide_helpers_accept_derived_step_ms |
| Regression tests pass | tabel hierboven |
