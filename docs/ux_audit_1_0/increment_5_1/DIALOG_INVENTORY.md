# Increment 5.1 — Dialog Inventory (revalidated)

Baseline from Increment 5.0 said ~89 `CTkToplevel` / ~50 files.
**Revalidated count (this increment): 68 `CTkToplevel(` call sites
across 42 files** under `apps/`, `core/`, `ui/`. The 5.0 figure
counted mentions/aliases; the call-site count is authoritative.

## Contract-relevant observations

| Metric | Count | Notes |
|---|---|---|
| `CTkToplevel(` call sites | 68 | 42 files |
| Files using `grab_set` | 10 | owner_accounts ×4, owner_console ×2, chat_window, command_palette, lesson_flow, providers, math_studio |
| Files with Escape handling | ~36 | mixed `<Escape>` / `<KeyPress-Escape>` |
| Native `tkinter.messagebox` confirms | many | already consistent/modal — no migration needed |

## Classification by risk

### Tier 1 — migrated this increment
- `ui/owner_console.py::_confirm_dialog` — destructive-capable
  modal confirm. Previously: raw `grab_set`, **no Escape
  handling**, no guaranteed grab-release contract, no focus
  restore. Now on `ui.dialogs.open_dialog`.

### Tier 2 — high value, deferred (protected WIP or complex)
- `apps/math_studio.py:2323` — grab dialog inside user WIP
  (B6-MS9 profile payload). Do not touch without scope.
- `apps/marwana_chat_parts/{lesson_flow,providers}.py` — grab
  dialogs inside user WIP (M6-6). Deferred.
- `ui/owner_accounts.py` ×4 — owner-auth dialogs; sensitive
  flows, need dedicated review pass.
- `ui/chat_window.py:1368`, `ui/command_palette.py` — shell
  surfaces; command palette is modeless-by-design (verify before
  classifying modal).

### Tier 3 — app-shell toplevels (NOT dialogs)
- `apps/file_manager.py`, `apps/notes.py`, `apps/settings.py:26`,
  `apps/calculator.py`, etc. — these are application main
  windows hosted in CTkToplevel by the window manager. They are
  intentionally non-modal, non-transient and must NOT get grab or
  Escape-close. Excluded from the dialog contract.

### Tier 4 — transient info/modeless
- `ui/notification_center.py`, `ui/quick_settings.py`,
  `ui/start_menu.py`, `ui/window_overview.py`,
  `ui/recommendation_panel.py` — desktop shell surfaces;
  modeless by design. Candidate for `modal=False,
  escape_closes=False` contract adoption in a later pass, but
  current behavior is intentional.

## Method note

Classification used grep for `CTkToplevel(`, `grab_set`,
`<Escape>`/`<KeyPress-Escape>`, `transient(`, plus manual reads of
each grab_set site. Full per-dialog behavioral matrix for all 68
sites is NOT claimed — Tier 2/3/4 entries are classified by
pattern + spot reads, and remain listed as unverified in
OPEN_FINDINGS.md.
