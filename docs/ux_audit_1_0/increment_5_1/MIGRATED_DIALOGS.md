# Increment 5.1 — Migrated Dialogs

## Migrated (1)

### `ui/owner_console.py::_confirm_dialog`

- **Purpose**: owner-console destructive/action confirmations
  (dashboard actions routed through `_confirm_dialog(title,
  message, confirm_text, on_confirm, danger)`).
- **Contract**: `modal=True, escape_closes=True` — decision
  modal; Escape = cancel.
- **Preserved**: geometry 440x190, `SIDEBAR_BG` background,
  title/message labels, Cancel + confirm buttons, danger
  coloring, `on_confirm` callback timing (after destroy),
  `T()` localization of cancel label.
- **Gained**: working Escape-cancel, guaranteed grab release,
  parent-destroy cleanup, focus on open.
- **Test coverage**: contract-level via
  `tools/test_dialog_contract_51.py` (the shared helper the
  dialog now uses). No owner_console-specific GUI test exists;
  visual/manual verification PENDING-USER.

## Explicitly NOT migrated

- All app-shell CTkToplevels (Tier 3) — they are windows, not
  dialogs.
- Desktop shell surfaces (Tier 4) — intentionally modeless.
- `math_studio.py`, `marwana_chat_parts/*` grab dialogs —
  protected user WIP (B6-MS9 / M6-6); deferred to a scoped
  follow-up.
- `ui/owner_accounts.py` ×4 — auth-sensitive; needs dedicated
  review before touching.
- `ui/chat_window.py`, `ui/command_palette.py` — need
  modality verification first (palette likely modeless).

## Remaining native dialogs

`tkinter.messagebox`/`simpledialog` call sites (~20 files) are
already consistent native modals — no migration justified;
replacing them with CTk dialogs would be a downgrade in
native integration (OS theming, sound, UIA exposure).
