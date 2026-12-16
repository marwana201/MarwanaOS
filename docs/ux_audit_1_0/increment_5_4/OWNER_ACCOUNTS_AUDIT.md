# Increment 5.4 — Owner Accounts Audit

All 5 CTkToplevels in `ui/owner_accounts.py` inspected
line-by-line.

## Per-dialog classification

| Dialog | Before | Defects found | After |
|---|---|---|---|
| `_show_admin_setup_guide` (L234) | modeless info, transient, no grab, Close button | no Escape, no parent-destroy cleanup | `open_dialog(modal=False, escape_closes=True, resizable=True)` |
| `_confirm_dialog_action` (L885) | modal confirm, grab_set | no Escape, grab release implicit only, no parent-destroy cleanup | `open_dialog(modal=True, escape_closes=True, resizable=True)` |
| `_reason_dialog` (L918) | modal + entry + Return-submit | same + unsaved-input question | same migration; Escape=cancel identical to Cancel button (input was never persisted) |
| `_edit_profile_dialog` (L967) | modal + 3 entries + Return-submit | same | same; Escape=cancel = Cancel-button semantics (edits discarded either way — NOT a new silent path) |
| `_delete_confirm` (L1070) | modal + typed "DELETE" | same | same; Escape cancels BEFORE any delete can fire — strictly safer |

## Escape-safety analysis (spec §B)

- **confirm/reactivate**: Escape → destroy, `on_confirm`
  never fires. Safe.
- **reason (suspend/delete)**: Escape → destroy, `on_reason`
  never fires, backend never called. Safe.
- **edit_profile**: Escape → destroy, `_submit` never fires,
  no `update_profile` call. Discarding unsaved edits is
  identical to the existing Cancel button — consistent, not a
  regression.
- **delete_confirm**: Escape → destroy before "DELETE" typed;
  `_submit`/`delete_account` unreachable via Escape. Safe.

## Preserved exactly

- Geometry (460x200 / 480x230 / 440x330 / 480x260 / 560x480),
  `fg_color=SIDEBAR_BG` re-applied post-creation,
  `resizable=True` (matches original default), all `T()`
  labels, button order/colors, `entry.focus_set()`,
  `dlg.bind("<Return>", _submit)` submit bindings, `_bg`
  background-thread pattern, audit-logged server calls.

## Bonus: focus

`open_dialog(modal=True)` adds deferred `grab_set` +
`focus_force` — dialogs now take focus on open (previously
grabbed but unfocused).
