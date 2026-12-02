# Phase 5 — Math Studio

Date: 2026-11-27 · Verdict: PASSED WITH LIMITATIONS

## Changed file

`apps/math_studio.py`

## Inspection

Already a strong 3-pane workspace: left mode nav + document list,
center editor (title/subtitle/block cards), right question-settings
panel + formula palette. Modes: Documenten, Vragenbank,
Opgavengenerator, Grafieken, Figuren, Sjablonen. Exam mode (fullscreen
student view), grading mode (auto-check via math_verifier), PDF
export, Whiteboard bridge, algebra solver bridge.

## Changes made

- Replaced static "WERKRUIMTE" label with live **mode indicator**
  (`mode_label`, accent-colored) updated in `show_mode()` — users now
  see which workspace mode is active.

## Preserved

All modes, document store (`load/save_documents`), question bank,
PDF export, exam/grading flows, whiteboard/algebra bridges, formula
palette, status messaging.

## Notes

- Exam-mode screen intentionally uses a light "paper" theme
  (`#F7F9FB`/`#FFFFFF` cards) — correct for projection/print parity.
- Verdict colors `#7EE2A8`/`#245E86` etc. are exam-paper semantic —
  preserved.
