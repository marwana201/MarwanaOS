# ISSUE_REGISTER — Increment 3.7 Phase I

Classificatie: P0 data-loss/security · P1 core-workflow-broken ·
P2=functionele degradatie · P3=minor.

## Bevindingen

### HW-01 — `app_filters` blokkeert niet (P3, pre-existing)

- **Component:** `core/notification_service.py::notify()`
- **Hardware:** ARM64 X1P-42100 — code-pad is pure Python,
  arch-onafhankelijk; **bevestigd op device**.
- **Reproductie:** stel `notifications.app_filters` in op een app;
  genereer notificatie → filter logt maar toast wordt **niet**
  geblokkeerd.
- **Verwacht:** filter onderdrukt toast (config-semantiek).
- **Werkelijk:** filter registreert alleen; toast verschijnt.
- **Root cause:** filter-pad is observational-only — geen
  suppressie-branch (3.6-audit reeds gedocumenteerd).
- **Severity:** P3 — functional degradation, geen dataverlies.
- **Actie:** **GEEN FIX** (spec §11: geen silent fix; fix =
  behaviour change buiten classroom-workstream). Documented als
  apart issue voor latere_ITER.
- **Regressietest:** `tools/test_notification_system.py` dekt
  filter-pad; geen nieuwe test (geen code-change).
- **Status:** OPEN — awaiting explicit approval.

### HW-02 — `test_corrupt_json_returns_defaults_without_overwrite`
fails (P3, pre-existing, unrelated)

- **Component:** `core/config.py` quarantine-pad vs.
  `tools/test_config_persistence.py` assertie.
- **Hardware:** ARM64 — **reproduceerbaar op device**.
- **Reproductie:** corrupt `marwanaos.json` → `load_config()`
  quarantaineert + restored defaults; test verwacht dat het
  damaged file **niet** overschreven wordt.
- **Verwacht (test):** file blijft "{not valid json!!!".
- **Werkelijk (code):** file wordt vervangen door defaults +
  `.corrupt-*.json`-backup.
- **Root cause:** quarantine-gedrag is **committed HEAD**
  (reeds vóór 3.x-classroomwerk); test-assertie is verouderd.
  **Niet** caused door `classroom_quiet`-default (diff is alleen
  die key).
- **Severity:** P3 — test/code-contract mismatch, geen
  productbug.
- **Actie:** **GEEN FIX** — pre-existing, buiten classroom-
  workstream; documented om onderscheid new-vs-old te bewaren.
- **Status:** OPEN — pre-existing, unrelated to 3.1–3.6.

### HW-03 — GUI-verification gaps (P2, process)

- **Component:** alle zichtbare classroom-gedragingen.
- **Status:** **NOT GUI-VERIFIED** — als CLI-agent kan ik de
  Tkinter-desktop niet Meaningvol aansturen zonder de actieve
  usersessie teverstoren (spec §2.2).
- **Impact:** visuele acceptatie (toast-positie, mode-visuals,
  whiteboard-render, scaling) is handmatig-open.
- **Actie:** checklists in elke verificatie-doc +
  HARDWARE_EVIDENCE.md.
- **Severity:** P2 — geen productbug, maar verificatie-dekking.

## Geen P0/P1 gevonden

Geen dataverlies, geen security-issue, geen core-workflow-
breakage, geen nieuwe regressies in classroom-code.

## Summary

| ID | Severity | Status | Fix? |
|---|---|---|---|
| HW-01 app_filters | P3 | OPEN | Nee (pre-existing, apart issue) |
| HW-02 config-test | P3 | OPEN | Nee (pre-existing, unrelated) |
| HW-03 GUI-gaps | P2 | OPEN | Handmatige checklist |
