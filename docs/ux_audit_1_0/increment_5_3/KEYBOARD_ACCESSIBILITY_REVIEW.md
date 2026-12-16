# Increment 5.3 — Keyboard Accessibility Review

## Verified framework facts

- `CTkButton` is canvas+label drawn; CustomTkinter does not put
  it in the Tab order by default and exposes no focus-ring
  contract — **framework-limited**, unchanged by this increment.
- `password_field.py`'s `_EyeToggle` (real `tk.Canvas` with
  `takefocus=1`, Space/Return handlers) is the existing
  keyboard-accessible pattern — app-specific, left as-is.
- Icon-only CTkButtons remain mouse-primary; Enter/Space
  activation works when the widget has focus (CTkButton binds
  internally) but Tab-reachability is not guaranteed by the
  framework.

## What this increment did for keyboard users

- Nothing regressed: no bindings, focus order, or shortcuts
  touched.
- Tooltip text is hover-only (no keyboard equivalent) —
  documented limitation; the accessible-name metadata at least
  gives future tooling the semantic target.
- Window Overview / popups retain their 5.2-fixed keyboard
  dismissal (Escape/arrows) — icon close buttons inside them
  are now named for any future focus tooling.

## Honest gaps (open)

- No Tab-order audit performed (app-wide, large scope).
- No visible focus indicator added (framework doesn't provide
  one for CTkButton; adding custom focus rings = design change,
  deferred).
- Screen-reader announcement: impossible on current stack.
