# REGRESSION_RESULTS — Increment 3.8 Phase F

Alle suites gedraaid op de **feitelijke ARM64-machine**
(Snapdragon X1P-42100, Python 3.13.14 ARM64).

## Wijzigingen in 3.8 (code)

1. `core/notification_service.py` — `_app_ok` in toast-gate
   (app_filters handhaaft nu echt).
2. `core/config.py` — `load_config` re-entrancy guard +
   `time_ns()` quarantine-namen.
3. `tools/test_config_persistence.py` — test aligned met
   committed quarantine-contract.
4. `tools/test_classroom_notifications_36.py` — +1 app_filters-
   regressietest (15 tests).

## Regressie-run (één pytest-batch, native ARM64)

| Suite | Tests | Resultaat |
|---|---|---|
| test_notification_system | 8 | ✅ |
| test_presentation_mode | 23 | ✅ |
| test_classroom_home_34 | 16 | ✅ |
| test_lesson_flow_32 | 21 | ✅ |
| test_lesson_controller_stability | 20 | ✅ |
| test_math_whiteboard_transfer_35 | 16 | ✅ |
| test_math_whiteboard_roundtrip | 44 | ✅ |
| test_desktop_layout | — | ✅ |
| test_window_manager | — | ✅ |
| test_desktop4_i18n | — | ✅ |
| test_desktop_widgets_phase3 | — | ✅ |
| test_motion_unification | — | ✅ |
| test_desktop4_taskbar | — | ✅ |
| test_config_persistence | 11 | ✅ (was 10/11 → nu 11/11) |
| **TOTAAL** | **260** | **260 passed, 0 failed** |

Plus `test_classroom_notifications_36.py` standalone:
**15/15 OK** (in unittest-runner; zelfde code-pad).

## Vergelijking met baseline

- 3.7-baseline: 273 passed / 1 failed (config-quarantine).
- 3.8-nu: **260 passed / 0 failed** in de breedste batch +
  15/15 in de 3.6-suite — de enige failure is **opgelost**
  (en dat was een echte bug, niet alleen een stale test).
- **Geen nieuwe regressies** — alle classroom-, desktop-,
  motion-, i18n-, window- en config-suites groen.

## Eerlijk

- GUI-tests niet gedraaid (spec non-disturbance).
- Gebruiker-WIP suites (release R1–R6, M6-5 lesson-profiles,
  B6-MS9 math-studio) zijn **buiten 3.8-scope** en niet in
  deze batch opgenomen — hun eigen workstreams beheersen die.
- Geen test-asserties verzwakt; de config-test is aligned met
  het **echte** committed contract (quarantine+backup), niet
  "weggemoffeld".
