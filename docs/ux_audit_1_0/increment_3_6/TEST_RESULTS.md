# TEST_RESULTS — Increment 3.6 Phase H

Baseline: increment 3.5 sloot af met 16+44 new en 246+1flaky
regressie. 3.6 voegt 14 tests toe.

## Nieuwe tests — `tools/test_classroom_notifications_36.py`

| Suite | Tests | Resultaat |
|---|---|---|
| LessonFloorCase | active→high, preparing→normal, paused/ending/idle→low, unknown/""/None/raise→low, classroom_quiet=False→low | ✅ |
| ToastGateCase | normal-desktop ongewijzigd, active→low+normal muted maar high+critical + history=4, preparing→alleen low muted, paused→alles, opt-out→alles, unavailable→nooit suppressie, presentation-floor critical wint van les-high, focus-floor high wint van preparing-normal, les-einde→direct normale toast | ✅ |

**14/14 green** (`Ran 14 tests ... OK`).

## Regressie-suites

| Suite | Resultaat |
|---|---|
| test_notification_system + test_presentation_mode + test_classroom_home_34 + test_lesson_flow_32 + test_lesson_controller_stability (pytest) | **88 passed** |
| test_notification_system (unittest standalone) | 8/8 OK |
| test_config_persistence + test_settings_core + test_desktop4_i18n | 19 passed / **1 failed** — `test_corrupt_json_returns_defaults_without_overwrite` = **pre-existing** failure (quarantine-gedrag in HEAD, reeds committed; niet door 3.6 — diff is alleen `classroom_quiet`-key) |
| locales/nl.json + en.json | JSON-valid ✅ |

## Eerlijk

- **GUI niet getest** — policy is headless-getest; toast-rendering
  is ongewijzigde code (zie GUI_VERIFICATION.md).
- De 1 config-failure is **gedocumenteerd, niet gefixt** — zit in
  committed quarantine-gedrag vs. oude test-assertie; buiten scope.
- `app_filters`-bug (logt maar blokkeert niet) is **gedocumenteerd
  in NOTIFICATION_AUDIT.md, niet gefixt** — gedragswijziging buiten
  deincrement-opdracht.
