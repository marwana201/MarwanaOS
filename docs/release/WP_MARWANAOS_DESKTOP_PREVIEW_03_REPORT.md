# WP-MARWANAOS-DESKTOP-PREVIEW-03 · Report

## Git
575 changed/untracked paths — all preserved, zero git mutations.

## Key wins this phase
1. **pytest found**: `.venv` has pytest + pywinauto. `tests/test_i18n05_quality_cancel.py` had a stale import (`quality_report_from_dict` → real API is `QualityReport.from_dict`); fixed → **4 PASSED**. Cancellation regression now has executed proof.
2. **UI Automation PoC proven**: pywinauto (win32) enumerates, focuses and captures preview-exe windows by PID — shell 1920×1080 + dialog captured.
3. **Root cause confirmed**: EN/NL identical captures = `widgets: []` empty state, not an i18n defect (tr() verified both languages).
4. **Deliverables**: `MARWANAOS_PREVIEW_USER_TEST_GUIDE.md`, `desktop_preview_screenshots/MANIFEST.md`, `WP_MARWANAOS_DESKTOP_PREVIEW_03_UI_AUTOMATION.md`.

## Findings
- App windows inside preview are `CTkToplevel` with generic titles — title-based detection insufficient; PID + geometry/ordering needed.
- Hotkey-driven app launch (Alt+a palette) not yet reliable — app-launch automation is the remaining blocker for full screenshot coverage.
- Stale `python main.py` processes create confusing duplicate windows — always PID-filter to the preview exe.

## Scores
- Manual test readiness: **GO** — guide is complete and non-technical.
- UI automation readiness: **GO WITH LIMITATIONS** — detection/capture PASS; app-launch PARTIAL.
- Screenshot readiness: **GO WITH LIMITATIONS** — shell only; 6 app surfaces pending.
- Localization readiness: **GO WITH LIMITATIONS** — infra PASS; surface proof needs app windows.
- Overall preview readiness: **GO WITH LIMITATIONS**.

## Next steps
1. User runs `MARWANAOS_PREVIEW_USER_TEST_GUIDE.md` and reports PASS/FAIL per surface.
2. Or: extend UIA PoC with app-launch (palette flow or IPC) to automate the remaining 12 captures.
3. Re-run full pytest suite via `.venv` for regression coverage.
