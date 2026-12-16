# REGRESSION_RESULTS — Increment 4.0

## Code-wijzigingen in 4.0

**Geen** — 4.0 is audit-only; geen Python-code of tests
gewijzigd. Regressie is daarmee de 3.8-baseline.

## 3.8-baseline (native ARM64, Onmiddellijk voor 4.0)

| Suite-set | Resultaat |
|---|---|
| Breedste batch (14 suites) | **260 passed / 0 failed** |
| test_classroom_notifications_36 | **15/15 OK** |
| config_persistence (was failing) | **11/11** (HW-02 fix) |

## 4.0-regressie

Geen nieuwe tests nodig (geen code-change). Bestaande suites
bleven onaangeroerd en groen — 4.0 voegt geen failure toe.

## Eerlijk

- GUI-tests niet gedraaid (non-disturbance).
- User-WIP suites (release R1–R6, M6-5, B6-MS9, G0-D3) buiten
  deze baseline — eigen workstreams.
