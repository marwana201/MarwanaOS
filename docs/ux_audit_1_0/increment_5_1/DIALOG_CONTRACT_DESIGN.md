# Increment 5.1 — Dialog Contract Design

## Existing infrastructure (checked first)

- `ui/glass.py::popup_window` — borderless owned toplevel with a
  Win32 ownership fix. Provides *window chrome*, not the dialog
  contract (no grab lifecycle, no Escape, no focus restore).
- `tkinter.messagebox` / `simpledialog` — used in ~20 app files;
  already native-modal and consistent. Left untouched.
- No prior shared modal-contract helper existed → new
  `ui/dialogs.py` is justified (real repeated problem: 10 files
  hand-roll `grab_set` with no release/Escape guarantees).

## `ui/dialogs.py` contract

`open_dialog(parent, *, title, geometry, modal, escape_closes,
on_escape, resizable, minsize, transient, on_close, ...)`

- **Lifecycle**: single `_finish()` cleanup path bound to
  `<Destroy>` — idempotent, fires `on_close` exactly once,
  releases grab on *every* destroy path (button, WM close,
  Escape, programmatic, parent destroy via `<Destroy>` hook on
  parent).
- **Modality**: explicit `modal=True|False`. `grab_set` deferred
  50 ms until mapped; `focus_force` follows. Modeless dialogs
  never grab.
- **Keyboard**: Escape routes through `_on_escape` → optional
  `on_escape` guard (return truthy = suppress close, for
  unsaved-work protection) → else close-as-cancel. **Never
  silently discards**: destructive flows keep their own confirm.
- **Escape binding detail (verified)**: `CTkToplevel` does not
  deliver the `<Escape>` event alias to widget bindings;
  `<KeyPress-Escape>` is the same physical key event and does.
  The contract binds `<KeyPress-Escape>` (also matches synthetic
  `event_generate('<Escape>')`).
- **Key delivery caveat (verified)**: Tk only routes key events
  to a toplevel once mapped+focused; tests must settle the
  dialog (`update` + brief sleep + `focus_force`) before
  `event_generate`.

`confirm_dialog(...)` — shared confirm primitive returning a
result dict `{value, done}`; destructive flag supported. Not yet
adopted by apps (native messagebox already covers most confirms);
available for new code.

## What it deliberately does NOT do

- No visual restyling — callers keep their own fg_color/layout
  (owner_console re-applies `SIDEBAR_BG` after creation).
- No second framework — it is a window-contract helper, not a
  widget kit.
- No focus-order management beyond `focus_force` on open;
  per-dialog tab-order remains app-owned.
