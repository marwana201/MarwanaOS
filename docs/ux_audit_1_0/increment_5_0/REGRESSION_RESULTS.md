# REGRESSION_RESULTS — Increment 5.0

## Code-wijzigingen

**Geen** — 5.0 is audit/documentatie-only. Geen Python-code,
geen tests gewijzigd.

## Baseline (ongewijzigd, native ARM64)

- Breedste regressie-batch (3.8): **260 passed / 0 failed**
- `test_classroom_notifications_36`: **15/15**
- `test_config_persistence`: **11/11** (HW-02 fix)

5.0 voegt geen failure toe; suites onaangeroerd.

## Wat is getest vs niet

| Niveau | Status |
|---|---|
| Unit/integration (code) | ✅ 260+15 groen |
| Static/code-inspectie | ✅ dialogs/touch/SR/frozen-exe |
| Native ARM64 tests | ✅ baseline |
| Frozen-executable meting | ❌ niet beschikbaar (GUI-launch vereist) |
| GUI-verificatie | ❌ PENDING-USER |
| Hardware-verificatie | ✅ ARM64 baseline (3.7) |
| Manual user acceptance | ⏳ 8 tests PENDING-USER |
