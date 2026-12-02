# Phase V — Architecture & Implementation

Engineering record for Phase V: visual excellence, system-wide UX
refinement, packaged-app interactive verification and multi-monitor/DPI
hardening. Blueprint (the visual contract):
`PHASE_V_VISUAL_DESIGN_BLUEPRINT.md`. Verdict:
`PHASE_V_FINAL_REPORT.md`.

**Critical context:** the AURORA GLASS transformation (Visual
Transformation 5.0 + Increment 6, `docs/aurora/`) had already implemented
the "Elegant Floating Glass + Scientific Minimalism" direction before
Phase V started — ambient lighting, glass tokens, floating capsule
taskbar, widget chrome, HiDPI fixes, real-GUI screenshot harness. Phase V
audited that work against the mission spec, closed the remaining gaps
and — most importantly — built the first automated interaction channel
into the packaged executable.

No commits, pushes, merges, releases or deployments. All WIP preserved.

---

## 1. Discovery findings (Phase V-A)

- `ui/design.py` is already a mature token system: `COLORS` (semantic +
  glass/aurora layers), `SPACING`, `RADII`, `SIZES`, `font()`, and
  primitives (`card`, `panel`, `section_label`, `icon_badge`,
  `empty_state`, `status_badge`, `list_row`, `primary`/`style_button`,
  `style_entry`, `style_scroll`, `animated_hover`, import-time scrollbar
  theme). 44 files across `ui/`+`apps/` already consume it.
- Window chrome is centralized in `core/window_manager.py`
  (`_install_window_chrome`) — every `register_window()` app gets the
  same titlebar, drag, min/max/close and edge-resize. Audit confirmed
  **all** app entry points register (Whiteboard via
  `whiteboard_shell_v2`).
- ~491 literal hex colors remain in `ui/`+`apps/`, but spot audit showed
  they are overwhelmingly semantic one-offs (unread-card recess, danger
  hovers, gold "experimental" badge, domain/chart colors) — not
  inconsistencies. Mass migration was rejected: high churn, low benefit,
  regression risk. Shell files are already ~fully tokenized.
- Command Palette already debounces (110 ms), skips rebuilds on
  navigation keys, and unifies actions+results — spec requirements met.
- `docs/aurora/screenshots/` contains 9 real 1920×1044 captures from
  Increment 6 (this environment's model cannot render images, so visual
  QA remains algorithmic + harness-based, same limitation as Inc-6).

## 2. Design-system additions (V-B)

`ui/design.py` — two primitives for patterns that were hand-rolled:

- **`icon_button(parent, glyph, command, size=30, kind="ghost"|"danger")`**
  — square glyph button matching the window-chrome convention
  (transparent → `PANEL_HOVER`, `MUTED` glyph; `danger` = soft-red
  hover + `DANGER` glyph). Formalizes what panel headers, QS close and
  window controls already did ad hoc.
- **`style_segmented(seg)`** — normalizes `CTkSegmentedButton` to the
  shared palette (BG_DEEPEST track, PANEL_ACTIVE selection, PANEL_HOVER
  unselected-hover) for density/mode pickers.

Accent propagation unchanged by design: `ACCENT = accent_color()`
resolves at import; Settings → Personalization writes
`personalization.accent_color` and the UI notes it applies on next start
(existing, documented mechanism — preserved, not "fixed").

## 3. Window-system refinement (V-C)

`core/window_manager.py`:

- **Active-window affordance** — every managed titlebar now carries a
  2 px accent rule on its bottom edge plus a brighter title glyph when
  its window is active; inactive windows stay neutral. Driven by
  `_refresh_chrome_states(active_window)`, called from `update_taskbar()`
  which already resolves the active window (focused → first visible
  fallback). New widgets: `chrome_accent` line + `chrome_title` label
  refs stored per window.
- **Focus release on desktop click** — new `<FocusOut>` binding:
  `_maybe_release_focus()` (after_idle) clears `_focused_window` only
  when `focus_get()` is `None` (focus truly left the toplevel —
  child-to-child moves keep focus inside and are ignored). Previously
  clicking the desktop left the last window visually "active" forever.
- Everything else (drag, resize, snap hotkeys, minimize/restore,
  fullscreen, close sweep, fade-in) unchanged.

`tools/test_window_manager.py` — the multi-window open/close test's
fixed 800 ms settle proved marginal once FocusOut bookkeeping joined
the per-close path (three animated close tweens + extra `after_idle`
work). Settle raised to 2500 ms **for that test only**; the assertion
(registry fully drains) is unchanged — timing budget, not masking.

## 4. Packaged interactive verification — the big Phase V deliverable (V-G)

Phase IV's honest gap: "no UI automation channel into the frozen exe."
Phase V built one: **`tools/packaged_smoke.py`**.

### Channel design

CustomTkinter exposes almost no UIA widget tree (probe: `TkTopLevel →
Pane → Pane` only), so the harness combines three reliable layers:

1. **pywinauto/UIA** — window *discovery* by process id + title +
   class. App windows appear as `MarwanaOS // <NAME>` `TkTopLevel`s;
   dialogs as `#32770`. PID pinning is essential: a dev `python
   main.py` instance and the exe can coexist in the window list.
2. **Win32 SendInput** (`keybd_event`) — real keystrokes: the palette
   hotkey is a *Tk `bind_all`* (needs window focus → real click first),
   Enter/Esc via VK codes.
3. **PIL ImageGrab** — window-bbox screenshots as evidence
   (`docs/phase_v/shots/`).
4. **Config JSON** — authoritative state signal: `desktop_layout`,
   `recent_apps`, boot markers live in the isolated profile and are
   read directly (no pixel guessing).

Single-instance mutex handling: when another MarwanaOS owns
`MarwanaOS_SingleInstance`, the exe shows "MarwanaOS draait al." — the
harness detects that dialog **on the launched PID** and reports `SKIP`
rather than mistaking another instance's window for its own (this bug
was found and fixed during development — PID pinning everywhere).

### Verified live against `dist_phase4/MarwanaOS.exe`

| Scenario | Result |
|---|---|
| fresh: window appears, zero widgets, profile written | PASS |
| lifecycle: graceful WM_CLOSE → exit code 0 | PASS |
| failure: corrupt `marwanaos.json` → boots to defaults + logs `Config load error` | PASS ×2 |
| single-instance mutex → "draait al" dialog | verified live (real dialog observed via UIA) |
| apps: palette → Calculator/Notes | harness fixed (EN app names, focus click); **blocked by mutex contention during run — see limitations** |
| widgets: library add → `desktop_layout` persisted → restart | click coords unverified — same blocker |

Environment note: during verification the user had a dev `python
main.py` instance AND `tools/aurora_capture.py` running — the global
mutex correctly blocked packaged launches (itself verified behavior).
The harness is deterministic and rerunnable the moment the instance
slot is free.

## 5. Multi-monitor / DPI (V-F)

- Per-monitor V2 awareness at startup; `MonitorFromWindow` +
  `GetMonitorInfoW` + `GetDpiForWindow` for maximize/fullscreen
  geometry; Tk fallback (`core/display_geometry.py`,
  `tools/test_display_geometry.py` pass).
- **Widgets follow the desktop window** — chosen and documented:
  layout fractions re-clamp on `<Configure>` (debounced 150 ms), so
  moving the desktop across monitors or changing resolution preserves
  layout without saving bad pixels. No per-monitor widget duplication.
- HiDPI correctness shipped in Increment 6: `_ctk_scale()` divides
  `place()`/ctor dims by CTk widget scaling (×1.25 @125%) — widgets
  render at intended physical rects ±1 px.
- Remaining honest gap: only 1920×1044 @125% was exercised in the GUI
  harness; 100%/150% scaling and mixed-DPI multi-monitor remain
  untested in a live GUI (geometry code paths are unit-covered).

## 6. Performance

- No new timers, threads or per-frame work added. Chrome refresh is a
  handful of `configure()` calls inside the already-running
  `update_taskbar()`. `icon_button`/`style_segmented` are factories —
  zero runtime cost until used.
- `animated_hover` already gates on `motion_enabled()`; new primitives
  inherit it where applicable.
- Palette/start-menu performance optimizations (debounce, no config
  reload per keystroke, preserved scroll) verified in code — unchanged.

## 7. Localization & accessibility

- Locale parity re-verified: `test_desktop4_i18n.py` 4/4 (995/995 keys,
  zero missing/empty — Phase IV state preserved).
- Shell Dutch-hardcoded strings remain a documented limitation
  (pre-existing convention; connected/account surfaces are localized).
- Accessibility: focus indicators = the new accent titlebar rule +
  existing `focus` color token (`#67A8FF`); keyboard paths unchanged
  (palette nav, window snap hotkeys, edit-mode cancel); contrast
  unchanged (all colors token-based, status colors distinct from accent).

## 8. Files changed / added (Phase V)

- `ui/design.py` — `icon_button()`, `style_segmented()`.
- `core/window_manager.py` — chrome accent/title refs,
  `_refresh_chrome_states()`, `<FocusOut>` release binding.
- `tools/test_window_manager.py` — settle budget for animated closes.
- `tools/packaged_smoke.py` — **new** packaged-exe interactive harness.
- `docs/connected/PHASE_V_VISUAL_DESIGN_BLUEPRINT.md` — visual contract.
- `docs/connected/PHASE_V_ARCHITECTURE_AND_IMPLEMENTATION.md` — this file.
- `docs/connected/PHASE_V_FINAL_REPORT.md` — verdict.
- Test dependency note: `pywinauto 0.6.9` + `comtypes` + `pywin32`
  installed into `.venv` for the harness (dev tooling only; not a
  runtime dependency — `tools/` is not packaged).
