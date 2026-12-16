# Increment 5.4 — Implementation

## Mechanism

Every migration replaces the manual 5-line creation block
(`CTkToplevel` + title + geometry + fg_color + transient +
grab_set) with:

```python
dlg = open_dialog(parent, title=..., geometry=...,
                  modal=True|False, escape_closes=True,
                  resizable=True)
dlg.configure(fg_color=<original bg>)
```

`resizable=True` preserves the original Tk default (these
dialogs were resizable before). `fg_color` re-applied because
`open_dialog` defaults to `"transparent"` for glass surfaces.

## Files changed (10)

| File | Dialogs | Import added |
|---|---|---|
| ui/owner_accounts.py | 5 | `from ui.dialogs import open_dialog` |
| ui/owner_console.py | 1 (+1 in 5.1) | already present |
| ui/chat_window.py | 3 | added |
| apps/calendar.py | 2 | added |
| ui/notifications_window.py | 1 | added |
| apps/teacher_workspace.py | 1 | added |
| apps/model_catalog.py | 1 | added |
| apps/marwana_ai.py | 2 | added |
| ui/desktop_widgets.py | 1 | added |

## ui/dialogs.py changes

**None.** The 5.1 contract covered every needed case
(modal/modeless, escape_closes, minsize, resizable,
transient, on_close). No helper defect found — spec §D
condition not triggered.

## Behavior deltas (uniform)

- Escape now closes/cancels every migrated dialog.
- Modal dialogs: deferred grab + focus_force on open;
  guaranteed grab release + parent-destroy cleanup.
- Modeless dialogs: gained transient parenting + Escape +
  parent-destroy cleanup (previously could orphan).
- `minsize` preserved where originally set (model_catalog).
