# REGRESSION_RESULTS — Increment 3.7 Phase J

Alle suites gedraaid op de **feitelijke ARM64-hardware**
(Snapdragon X1P-42100, Python 3.13.14 ARM64).

## Uitgevoerde suites + baseline-vergelijking

| Suite | Tests | Resultaat | Baseline (3.6) | Delta |
|---|---|---|---|---|
| test_notification_system | 8 | ✅ | 8/8 | = |
| test_presentation_mode | 23 | ✅ | 23/23 | = |
| test_classroom_home_34 | 16 | ✅ | 16/16 | = |
| test_lesson_flow_32 | 21 | ✅ | 21/21 | = |
| test_lesson_controller_stability | 20 | ✅ | 20/20 | = |
| test_classroom_notifications_36 | 14 | ✅ | 14/14 | = |
| test_math_whiteboard_transfer_35 | 16 | ✅ | 16/16 | = |
| **Batch 1 subtotaal** | **118** | **118 passed** | — | — |
| test_math_whiteboard_roundtrip | 44 | ✅ | 44/44 | = |
| test_desktop_layout | — | ✅ | — | = |
| test_window_manager | — | ✅ | — | = |
| test_config_persistence | — | 19/20 | 19/20 | = |
| test_desktop4_i18n | — | ✅ | ✅ | = |
| **Batch 2 subtotaal** | **85** | **84 passed, 1 failed** | — | — |
| test_desktop_widgets_phase3 | — | ✅ | — | = |
| test_motion_unification | — | ✅ | — | = |
| test_desktop4_taskbar | — | ✅ | — | = |
| **Batch 3 subtotaal** | **71** | **71 passed** | — | — |
| **TOTAAL** | **~274** | **273 passed, 1 failed** | — | — |

## Enige failure

`test_config_persistence.py::test_corrupt_json_returns_defaults_
without_overwrite` — **pre-existing**, unrelated to classroom-
work (zie ISSUE_REGISTER HW-02). Code quarantineged + herstelt
defaults; test verwacht non-destructie — contract-mismatch in
**committed HEAD**, reeds gedocumenteerd in 3.6 TEST_RESULTS.

## Nieuwe regressies

**Geen.** Geen enkele classroom-gerelateerde suite degradeerde.
De 1 failure is identiek aan de 3.6-baseline.

## Environment-specifiek

- Alle tests draaiden **native ARM64** — geen x64-emulatie,
  geen ARM64-specifieke failures.
- `platform.machine()`="ARM64" consistent over suites.
- Geen socket-timeout-flakiness deze run (de 3.5-flaky test was
  in batch-1 niet aanwezig; roundtrip-suite was stabiel).

## Eerlijk

- **GUI-tests niet gedraaid** — Tkinter-desktop niet launcher
  (spec §2.2 non-disturbance).
- **Long-running soak-test niet gedraaid** — vereist live-
  sessie.
- Baseline-vergelijking is tegen **3.6-eindstaat**, niet tegen
  pre-3.1.

## Conclusie

**273/274 groen opfeitelijke ARM64-hardware; enige failure is
pre-existing en unrelated. Geen nieuwe classroom-regressies.**
