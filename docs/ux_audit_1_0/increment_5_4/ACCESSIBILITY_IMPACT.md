# Increment 5.4 — Accessibility Impact

## Direct effects

- Every migrated dialog now has a meaningful `title()` —
  toplevel window titles are the ONE thing Tk DOES expose to
  Windows accessibility (MSAA/UIA window name). Previously
  several dialogs had titles too — preserved.
- Escape-dismiss is now uniform → keyboard users get a
  predictable cancel path on all migrated dialogs (5.2 fixed
  shell popups; 5.4 extends to app dialogs).
- Modal dialogs take focus on open → keyboard interaction
  starts in the right place.
- No 5.3 a11y regressions: no icon buttons touched, no
  tooltips removed, locale keys untouched.

## Unchanged limits (honest)

- CTk canvas widgets still expose no UIA per-widget tree —
  F-13 platform-limited status unchanged.
- Dialog-internal buttons/entries remain canvas-drawn;
  Tab-order inside dialogs is app-owned and was not audited.
- `resizable=True` preserved — no focus-ring or keyboard-nav
  changes introduced.

## Net assessment

Small but real keyboard-accessibility improvement: uniform
Escape-cancel + focus-on-open + guaranteed cleanup across the
dialog surface. Screen-reader support remains platform-blocked.
