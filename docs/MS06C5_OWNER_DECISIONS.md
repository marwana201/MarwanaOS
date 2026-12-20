# MS-06c.5 — Owner Decisions (consolidated, current state)

## Ratified (MS-06c.1–c.3)

| # | Decision | Status |
|---|---|---|
| D1 | Shared canonical user data across channels | APPROVED |
| D2 | StartupTask opt-in, never auto | APPROVED |
| D3 | €0 test-environment route | APPROVED (finding: no verified €0 ARM64-native path on current setup) |
| D4 | arm64 manifest fix at next signing | APPROVED |
| D5→N8/N9 | GeoGebra EXCLUDE Store; Classroom stays non-canonical | APPROVED |
| D6 | €0 budget | APPROVED |
| N7 | Mutual exclusion via global mutex | APPROVED |

## Still open (need owner input/action)

| # | Question/Action | Blocks | Since |
|---|---|---|---|
| O1 | Partner Center enrollment + legal entity choice | G1 → everything downstream | MS-05 |
| O2 | N1: second Windows device available? | G3 test env | MS-06c.1 |
| O3 | N2: install free VM software on daily machine acceptable? | G3 test env | MS-06c.1 |
| O4 | G5: confirm performance thresholds | acceptance sign-off | MS-06c |
| O5 | Authorize P1–P3b hardening implementation phase | data-integrity + UX improvements | MS-06c.4/5 |
| O6 | Authorize StartupTask/Run-key implementation | D2 feature | MS-06c.1 |
| O7 | Authorize arm64 manifest re-signing | MS06-AUDIT-02 | MS-06a |
| O8 | Authorize pre-existing test-failure repair | regression cleanliness | MS-06a audit |
| O9 | Website 17→16 correction | public consistency | MS-05 |
| O10 | Real-data migration authorization (when Tier-3 done) | migration validation | MS-06c |
| O11 | GeoGebra license pursuit (optional — exclusion stands) | possible future inclusion | MS-06c.3 |
| O12 | Support contact + privacy URL values | Store listing | MS-05 |

## Decision health

All product/architecture decisions are RATIFIED. Remaining items are
actions (enrollment, environment, authorizations) — not open design
questions. The project is decision-complete; it is now
action/external-registration-bound.
