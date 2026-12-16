# TEST_RESULTS — Increment 3.4 Phase H

Baseline: increment 3.3 eindigde met 137 green / 0 failures over de
gerelateerde suites. Increment 3.4 voegt 16 tests toe; regressies ongewijzigd.

## Nieuwe tests — `tools/test_classroom_home_34.py`

| Suite | Tests | Resultaat |
|---|---|---|
| Registration | widget_def, builder in `_BUILDERS`, preset bestaat+valid, preset reversibel (`validate_layout(serialize_layout)`), `teacher`-preset onaangeroerd | ✅ |
| SnapshotMapping | idle/active/preparing/paused/ending→keys, None→unavailable, snapshot_safe retourneert echte snapshot, alle `_LS_STATUS`-labels gedekt | ✅ |
| Actions | pause/resume callen controller, rejected (`success=False`) safe, raising controller safe, mode enter/exit safe zonder PM | ✅ |
| SubscriptionLifecycle | subscribe_lifecycle→unsubscribe roundtrip, dup/None-unsub safe | ✅ |

**Totaal: 16/16 green** (`Ran 16 tests ... OK`).

## Regressie-suites (gerelateerd)

| Suite | Commando | Resultaat |
|---|---|---|
| desktop_layout + widgets phase3 + lesson_controller_stability | `pytest tools/test_desktop_layout.py tools/test_desktop_widgets_phase3.py tools/test_lesson_controller_stability.py -q` | **54 passed** |
| presentation_mode (3.3) | `python tools/test_presentation_mode.py` | **23/23 OK** |
| lesson_flow (3.2) | `python tools/test_lesson_flow_32.py` | **21/21 OK** |

Geen weakened assertions, geen unrelated failures aangeraakt.

## Wat NIET getest is (eerlijk)

- **GUI-rendering** van de widget (Tk-control lifecycle, exacte pixels,
  overlap) — headless unittest dekt logica, niet visuele output. Zie
  GUI_VERIFICATION.md.
- **Live les-events → widget repaint** — subscription mechaniek is
  getest, de visuele refresh via `after_idle` is code-reviewed maar niet
  live geobserveerd.
- **Real MarwanaAI launch** vanuit de widget — `self_launch` is
  bestaand/tested mechaniek; de specifieke `by_name("MarwanaAI")`
  lookup is registry-standaard.
- **Scaling/DPI varianten** — fractionele layout is ontwerp-schaalbaar,
  niet pixel-getest.
