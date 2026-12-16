# ISSUE_RESOLUTION — Increment 3.8 Phase C

## HW-01 — `app_filters` handhaaft niet → **RESOLVED**

- **Root cause:** `notify()` logde de filter-match maar de
  toast-gate checkte `app_filters` nooit — de setting uit de
  Settings-UI was dood.
- **Classificatie:** genuine defect (user-facing setting die
  niets deed), geen classroom-specifiek maar classroom-relevant
  (docent wil afleidende apps dempen).
- **Fix:** `_app_ok = app_filters.get(source_app, True) is not
  False` toegevoegd aan de toast-gate — **toast-only
  suppressie**, consistent met floors/quiet-hours-contract
  (suppression ≠ deletion; history + events blijven).
- **Regressietest:** `test_app_filter_suppresses_toast_keeps_
  history` in test_classroom_notifications_36.py — filtered app
  → 0 toasts + 1 history-record; andere app → toast normaal.
- **Behouden:** priorities, lesson-floor, presentation/focus-
  floor, history — allen onaangeroerd.
- **Status:** ✅ RESOLVED + tested (15/15 suite groen).

## HW-02 — config-quarantine test-failure → **RESOLVED**

- **Eerste giả:** "pre-existing test/code mismatch".
- **Werkelijke bevinding bij reproduceren:** **echte P2-bug**
  in committed HEAD, ernstiger dan thought:
  - `load_config()` parse-fail → except → `get_logger("Config")`
    → `logger.py:40` roept **`load_config()` opnieuw aan** →
    onbegrensde recursie (load→log→load→log…).
  - Elke unwind-laag quarantaineerde opnieuw: eerst het corrupte
    bestand, daarna (bij unwind) het net-gehealed defaults-
    bestand — want `int(time.time())` collideerde per seconde,
    overschreven backups elkaar → **het corrupte origineel ging
    verloren**; log-storm van honderden regels per aanroep.
  - Exact het "retry-storm"-scenario dat de code-comment
    claimde te voorkomen — via de logger-poort, niet via retry.
- **Fix (2 kleine, gerichte wijzigingen in `core/config.py`):**
  1. Re-entrancy guard: `load_config()` is nu een wrapper;
     nested calls (bv. logger die log-level leest tijdens heal)
     krijgen `DEFAULT_CONFIG` i.p.v. de parse/quarantine-pad te
     herbetreden. Origineel body → `_load_config()`.
  2. Quarantine-naam: `int(time.time())` → `time.time_ns()` —
     uniciteit, geen same-second overschrijving.
- **Test:** stale assertie vervangen door het echte contract:
  defaults returned + `last_config_error` + exact één
  `marwanaos.corrupt-*.json` backup **met het corrupte
  origineel** + healed config is valide JSON. 11/11 groen.
- **Status:** ✅ RESOLVED + tested. Config-gedrag voor callers
  ongewijzigd (zelfde return-type, zelfde defaults); alleen de
  interne recursie is gedicht.

## HW-03 — GUI-verification gaps → **PENDING-MANUAL**

Niet automatiseerbaar zonder de actieve desktop te disturben
(spec §2.2 analoog). Checklist in OPEN_HARDWARE_VERIFICATION.md.
Geen valse claim.

## Geen nieuwe issues gevonden

Integration-audit (Phase A) toonde verder geen missing links;
architectuur is coherent (één authority per domein).
