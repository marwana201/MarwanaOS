# Desktop 3.4 — Window Overview

Date: 2026-11-27 · Status: **IMPLEMENTED (v1)**

## What was built

`ui/window_overview.py` — `WindowOverview` overlay panel on the
desktop frame:

- Live projection of `core.window_manager.OPEN_WINDOWS` — title,
  state (actief/open/geminimaliseerd), alive-check via `_window_alive`.
- Actions reuse existing lifecycle: `restore_window`,
  `minimize_window`, `_activate_window`, `close_managed_window`.
- Re-renders after every action; empty state "Geen open vensters";
  Esc/✕ closes.
- Lazily created via `Desktop.toggle_window_overview()` — no cost
  when unused, no duplicate managers.

## Access routes

- Command Palette: "▦ Vensteroverzicht" (always available, not gated
  on widget surface).
- Desktop context menu: "Open vensters".

## Not implemented (honest)

- Live thumbnails — no reliable capture in CTk; cards used instead
  (documented, not faked).
- Dedicated global hotkey — existing shortcuts untouched; palette +
  context menu are the routes. Alt+Tab-style switcher bars already
  exist per-window (Phase 3).
