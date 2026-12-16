# Increment 5.2 — Implementation Log

## Code changes (6 files, all one-line-class fixes)

Each change moves a key binding from the dead `CTkFrame`
(canvas-proxy) target to the owning `CTkToplevel`. No callback,
scope, or semantics changed — only the widget the binding is
attached to.

1. `ui/desktop.py::_open_clock_panel` — `panel.bind("<Escape>")`
   → `win.bind("<Escape>")` (+ explanatory comment).
2. `ui/quick_settings.py` — `panel.bind` → `self._win.bind`.
3. `ui/notification_center.py` — `self.panel.bind` →
   `self._win.bind` (inside existing try/except).
4. `ui/recommendation_panel.py` — `panel.bind` → `win.bind`.
5. `ui/start_menu.py` — `self.menu.bind` → `self._win.bind`;
   entry-level `self.search.bind("<Escape>")` kept.
6. `ui/window_overview.py` — Escape + Up + Down + Return moved
   from `panel.bind` to `self._win.bind`.

## New test file

`tools/test_escape_bindings_52.py` — 8 tests, deterministic
bindtags-based verification (see TEST_RESULTS.md).

## Documentation correction

Increment 5.1 docs claimed `<Escape>` bindings on
CTkToplevel are "silently dead" — **retracted**: `<Escape>` and
`<KeyPress-Escape>` are the same Tk event pattern; both
deliver on toplevels. The 5.1 observation was a headless
focus/timing artifact. `ui/dialogs.py` keeps
`<KeyPress-Escape>` (equivalent, explicit) — no code change
needed; PRIORITIZED_FINDINGS.md corrected.

## Untouched

- ui/dialogs.py contract (already correct).
- All protected WIP files.
- settings.py redundant-but-working binds (documented).
