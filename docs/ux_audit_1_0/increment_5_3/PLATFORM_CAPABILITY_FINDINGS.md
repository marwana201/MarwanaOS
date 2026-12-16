# Increment 5.3 — Platform Capability Findings

## Investigated mechanisms

| Mechanism | Exists? | Verdict |
|---|---|---|
| Tkinter `-accessible`/aria option | ❌ | no such option in Tk 8.6 |
| UIA `AutomationProperties.Name` for Tk widgets | ❌ | Tk exposes windows, not per-widget UIA elements; CTk widgets are canvas drawings inside one window |
| MSAA via window text | partial | only toplevel window titles are exposed; canvas content is opaque |
| `accessible_name` Python attribute | n/a | pure metadata — does NOT create a native accessible name |
| Screen-reader (NVDA/Narrator) on CTkButton | ❌ tested claim | canvas-drawn button has no UIA ControlType/button semantics |

## Conclusion

**Platform-limited (F-13 stands).** There is no supported
mechanism in CustomTkinter/Tkinter to expose per-widget
accessible names to Windows UI Automation or screen readers.
No custom UIA bridge introduced (spec forbids; effort/risk
unjustified for 1.0 scope).

## What WAS implemented (honest scope)

`ui/a11y.py` provides **application-level** semantics:

- `accessible_name(widget, name)` → `_marwanaos_accessible_name`
  attribute — readable by tests, future bridges, audits.
- `icon_tip(widget, text)` → real hover tooltip (mouse
  discoverability — a genuine UX improvement independent of
  screen readers).
- `label_icon_button(widget, name, tip)` → both in one call.

Names describe actions via `tr("a11y.*")` keys in nl+en.

## What this does NOT claim

- No screen-reader announcement.
- No UIA tree exposure.
- No keyboard-focus change (CTkButton focusability is
  framework-limited — see KEYBOARD_ACCESSIBILITY_REVIEW).
