# WP-U-5A — Notes Focus Pane Pilot · Implementation Report

**Date:** 2026-12-12 · **Status:** implemented, uncommitted — awaiting
owner review. Pilot scope honored: Notes only; no other pane apps.

## 1. Architecture delivered

```
activate_app(app, "Notes", surface="pane", kind="note", target_id=…)
        │  core/app_navigation.py  (surface param, pane_supported flag)
        ▼
app.desktop.focus_pane.show(app, "Notes", {"note_id": …})
        │  ui/focus_pane.py  (single active pane, rebuild-on-show)
        ▼
apps.notes.open_notes(app, container=host_frame, note_id=…)
        │  additive `container` param — no toplevel, no register_window
        ▼
notes.json  (shared store — merge-on-write guards cross-surface edits)
```

- **Focus Pane** (`ui/focus_pane.py`, new): right-edge glass panel
  (`glass.glass_frame` level="elevated", radius 16) placed inside
  `desktop.frame`, ~40 % width capped at 460 px, above the taskbar
  footprint, re-laid out on frame Configure. Header shows app icon +
  localized title + "open in window" (↗) + close (✕) icon buttons with
  a11y labels. Exactly one pane app at a time.
- **Activation** (`core/app_navigation.py`): `activate_app(...,
  surface="pane")` handled before window reuse; only routes with
  `pane_supported=True` qualify (Notes only). Deep-link kwargs reuse the
  existing `launch_kwargs` adapter (`kind="note"` → `note_id`). Falls
  back to the normal window path when no pane host exists or the pane
  build fails. Auth-gated deep links keep pending-navigation semantics
  (`_pending_login` forwards `surface`).
- **Desktop** (`ui/desktop.py`): `FocusPane` instantiated defensively
  in `Desktop.__init__`; `toggle_focus_pane()`; taskbar "⧉" button
  next to Search opens/closes the pane (last-used pane app, Notes in
  the pilot).
- **Notes window → pane**: the Notes window header gained a "⧉" button
  (window mode only, only when a pane host exists) routing through
  `activate_app(..., surface="pane")`.

## 2. Notes integration (`apps/notes.py`)

- `open_notes(app, note_id=None, *, container=None)`: pane mode builds
  the identical UI (sidebar, search, editor, autosave, favorites,
  tutorial tags, paste guards, event contract) inside a frame — no
  `CTkToplevel`, `register_window`, window protocols or `_app_id`
  tagging. Sidebar narrows 260→150 px in pane mode. `<Control-s>` binds
  on the editors directly in pane mode (a frame can't own a
  toplevel-scoped binding); window path unchanged.
- **Flush hook** `_pane_flush`: save + join persist thread (same as
  window close) — Focus Pane calls it before destroying content.
- **Rebuild-on-focus** `_surface_reload`: `activate_app` now invokes a
  per-window opt-in hook on reuse; Notes reloads `notes.json` when
  clean (skips while dirty/persisting). Pane content is fully rebuilt
  on every `show()` — it always starts from disk state.
- **Merge-on-write** `_merge_notes(disk, ours, touched, deleted)`: the
  persist worker re-reads `notes.json` at write time and merges — only
  ids this surface touched/deleted override disk. Prevents pane ↔
  window ↔ Quick Notes widget clobbering each other's edits. Falls
  back to the plain snapshot if the store is unreadable (never drops
  data on transient read failure).
- Dialog parents use `winfo_toplevel()` so messageboxes parent
  correctly from a pane frame.

## 3. Files changed

| File | Change |
|---|---|
| `ui/focus_pane.py` | NEW — FocusPane host + pane builder registry (Notes only) |
| `apps/notes.py` | `container` param, merge-on-write, `_pane_flush`, `_surface_reload`, pane-mode bindings/button |
| `core/app_navigation.py` | `surface` param, `pane_supported` route flag, `_focus_pane`, `_pending_login(surface)`, `_surface_reload` hook on reuse |
| `ui/desktop.py` | FocusPane init, `toggle_focus_pane`, taskbar ⧉ button |
| `locales/en.json`, `locales/nl.json` | `focus_pane.close/open_pane/open_window` (both locales) |
| `test/test_focus_pane_notes.py` | NEW — 18 headless tests |
| `docs/wp_u5a/pane_{dark,light}.png` | real-Tk screenshots |

## 4. Test results

- **New suite** `test/test_focus_pane_notes.py`: **18/18 PASS** —
  route flags, pane activation + deep-link kwargs, malformed-target
  degradation, non-pane app isolation, builder registry scope,
  pending-login surface passthrough, `_surface_reload` on reuse,
  5 merge-on-write cases, locale parity.
- **Real-Tk verification** (temp script, isolated
  `MARWANAOS_DATA_DIR`): **24/24 checks PASS** in dark AND light —
  pane open/placed, no window registered, `kind="note"` deep link
  loads the note, autosave persists to `notes.json`, pane→window and
  window→pane transitions, window survives pane open, close+reopen
  rebuilds fresh disk state.
- **Regression** `python -m unittest discover -s test`: **289 ran,
  2 failed, 4 errors** — all pre-existing/environmental, none from
  WP-U-5A: `test_connected_notif_sse` i18n WIP failures (109≠81) and
  `test_hosting_prep` `pydantic_settings` ModuleNotFoundError (backend
  deps absent).
- **Notes stress suite** `tools/test_notes_autosave.py`: **6/6 OK**
  (real-Tk, incl. close-during-pending-save and 100k-char autosave).

## 5. Known limitations & risks

- **Notes internals keep legacy dark constants** (`BG_ALT`,
  `BG_DEEPEST`…) — same as the standalone window today; the pane
  chrome itself is theme-aware via `glass_frame`. Per-app light-mode
  migration remains WP-DS-01 follow-up work, not pane scope.
- **Same-note concurrent edits** in two surfaces within one persist
  window remain last-writer-wins (merge protects *different* notes;
  identical ids touched by both resolve to whichever persist lands
  last). Rebuild-on-focus bounds staleness to the autosave interval.
- **Quick Notes widget** does its own read-modify-write; a widget
  flush racing a notes persist can still lose the widget's edit
  (pre-existing race, unchanged by this WP — merge keeps the widget's
  record whenever Notes didn't touch that id).
- Pane does not go through `registry.launch` — no recent-apps entry,
  loader or fullscreen flag for pane opens (window path unchanged).
- Marwana Chat / all other apps untouched per scope.

## 6. Git status

HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits,
remote untouched, **no commit made**. ~619 WIP entries preserved
(incl. MarwanAI ANIMATION_03 + user's parallel file_manager/
lesson_planner/backend-share WIP). WP-U-5A files are additive or
surgical edits inside already-WIP files.

**Stopped after the Notes pilot — no further pane integrations
without separate evaluation and approval.**
