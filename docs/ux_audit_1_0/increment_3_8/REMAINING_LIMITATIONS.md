# REMAINING_LIMITATIONS — Increment 3.8

Eerlijke restpunten na 3.8. Niets is hier "opgelost" dat dat
niet is.

## Product-limitations (bestaand, documentair)

1. **GUI-verificatie open (HW-03)** — alle zichtbare
   classroom-gedragingen (toast-positie, mode-visuals,
   whiteboard-render, scaling) zijn code/integration-getest
   maar niet fysiek-gezien. Checklist: OPEN_HARDWARE_VERIFICATION.
2. **Multi-monitor niet verifieerbaar** — geen externe display
   aanwezig; single-display-success mag multi-monitor niet
   infereren (3.7-spec).
3. **Live-performance niet gemeten** — geen idle/load CPU/GPU/
   RAM-profiel van de draaiende desktop; code is polling-vrij
   en bounded, maar geen hardware-cijfers.
4. **Langdurende stabiliteit open** — geen soak-test; soak-
   checklist vereist.
5. **Suppressed-toast actions** — actions op underdrukte
   toasts zijn ontoegankelijk zolang de toast niet bestaat;
   history behoudt action_data voor toekomstige UI.
6. **Geen deferred delivery** — suppressed toasts replayen
   niet na mode-exit (bewuste keuze, spec-preferentie).

## Architecture-notities (geen bug)

- `lesson_status` widget → directe controller-calls: reviewed,
  **consistent** (orchestrator-pause/resume zijn thin-delegates
  zonder eigen state). Geen refactor.
- `release_*`-gates defaulten `expected_architecture="x64"` —
  release-pipeline, geen runtime-pad; `SUPPORTED_ARCHITECTURES`
  bevat arm64 al. Geen runtime-blokkade.

## Process-limitations

- 3.8 is **geen** release, **geen** freeze, **geen** 1.0.0-
  declaratie — conform spec §12.
- Gebruiker-WIP (release R6, M6-5 profiles, B6-MS9, whiteboard
  G0-D3) is parallellopend en **buiten 3.8-scope**; hun eigen
  increments/regressies beheersen die.
- Handmatige GUI-acceptatie door de gebruiker is de resterende
  stap voor "fully verified".
