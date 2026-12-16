# Increment 5.4 — Visual Findings

**No GUI/visual verification performed** — headless tests +
code inspection only.

## Static visual-preservation evidence

For every migrated dialog, verified unchanged:

- `geometry(...)` strings identical.
- `fg_color` re-applied to the original value after
  `open_dialog`'s transparent default.
- `resizable=True` → original resizable behavior kept.
- `minsize` preserved (model_catalog 640x480).
- All child-widget packing, fonts, colors, labels (`T()`),
  button order and commands untouched — diffs show ONLY the
  creation block + import line changed.
- `animate_popup` calls preserved where present (calendar,
  teacher_workspace, marwana_ai) — reduced-motion path
  unchanged (animate_popup internally respects motion.enabled).

## Expected visual deltas (intended, minimal)

- Modal dialogs take OS focus on open (focus_force) —
  previously grabbed but unfocused; subtle, positive.
- Escape now dismisses — new capability, no visual change.
- Modeless dialogs gained transient parenting — may alter
  taskbar/activation edge cases positively (no orphan
  activation, consistent with popup_window rationale).

## Requires user GUI pass

- Owner console/accounts dialogs (auth flows).
- Calendar task/day dialogs.
- Chat new-conversation + context menu + search results.
- Notifications prefs, shortcuts help, model catalog,
  MarwanaAI README/Releases, widget-info.
