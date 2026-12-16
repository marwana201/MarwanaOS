# Increment 5.1 — Implementation Log

## New files

- `ui/dialogs.py` (~245 lines) — shared dialog contract:
  `open_dialog()`, `confirm_dialog()`, `DialogResult`,
  `_alive()` helper. No dependencies beyond customtkinter.
- `tools/test_dialog_contract_51.py` — 8 headless-Tk contract
  tests.

## Modified files

- `ui/owner_console.py`
  - import `open_dialog` from `ui.dialogs`
  - `_confirm_dialog()`: replaced raw `CTkToplevel` +
    `title/geometry/fg_color/transient/grab_set` block with
    `open_dialog(self.window, title=..., geometry="440x190",
    modal=True, escape_closes=True)` + re-apply
    `fg_color=SIDEBAR_BG`.
  - All content packing, button labels (`T("owner.common.cancel")`),
    colors (`DANGER_SOFT`, `BAD_COLOR`), `_confirm()` →
    `dlg.destroy()` + `on_confirm()` semantics preserved.

## Behavior deltas (owner_console confirm only)

| Aspect | Before | After |
|---|---|---|
| Escape key | dead (no binding) | closes = cancel (no `on_confirm`) |
| Grab release | implicit on destroy | explicit, idempotent, all paths |
| `on_close` cleanup hook | none | available (unused here) |
| Parent destroy | orphaned dialog possible | dialog closed via parent `<Destroy>` hook |
| Focus on open | none | `focus_force` after grab |

No user-facing regression expected: cancel semantics identical
(Escape now behaves like the Cancel button).

## Debugging notes (contract tests)

- `<Escape>` bind alias does not fire on CTkToplevel → contract
  binds `<KeyPress-Escape>`.
- `event_generate` only delivers once the toplevel is mapped +
  focused → tests use `_press_escape()` settle helper.
- Both discoveries verified by direct Tk probes, documented in
  DIALOG_CONTRACT_DESIGN.md.
