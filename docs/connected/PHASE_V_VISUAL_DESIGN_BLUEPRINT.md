# Phase V — Visual Design Blueprint

**Direction:** Elegant Floating Glass + Scientific Minimalism.
**Status of foundation:** the AURORA GLASS transformation (Visual
Transformation 5.0 + Increment 6, `docs/aurora/`) already implemented the
core of this direction — layered dark surfaces, baked ambient lighting,
floating capsule taskbar, glass tokens, HiDPI-correct widget placement and
a real-GUI screenshot harness. Phase V codifies that direction into a
binding per-component blueprint, closes the remaining gaps, and verifies
it — it does not restart the design.

Companion docs: `docs/aurora/*` (increment history),
`PHASE_IV_ARCHITECTURE_AND_IMPLEMENTATION.md` (systems), this file
(visual contract), `PHASE_V_ARCHITECTURE_AND_IMPLEMENTATION.md` (what was
done), `PHASE_V_FINAL_REPORT.md` (verdict).

---

## 1. Design tokens (binding)

All values live in `ui/design.py`. Components MUST use tokens; raw hex is
permitted only for one-off domain colors (charts, syntax) and must be
documented at the call site.

### 1.1 Color

| Token | Value | Role |
|---|---|---|
| `BG_DEEPEST` / `glass_desktop` | `#070B12` | desktop base, window bg |
| `BG` / `background_secondary` | `#0A1018` | app window background |
| `BG_ALT` / `surface_secondary` | `#0D1520` | sidebars, taskbar, titlebars |
| `PANEL` / `surface` / `glass_primary` | `#111B28` | cards, list rows, panels |
| `PANEL_HOVER` / `surface_hover` / `glass_interactive` | `#182636` | hover, elevated |
| `PANEL_ACTIVE` / `surface_active` / `glass_active` | `#1D3145` | selected, active |
| `ELEVATED` / `surface_elevated` / `glass_elevated` | `#1A2735` | popovers, inputs |
| `BORDER` | `#20303F` | hairlines |
| `BORDER_STRONG` | `#2C4054` | emphasized borders, inputs |
| `TEXT` | `#EAF3F8` | primary text |
| `MUTED` | `#8FA9BB` | secondary text |
| `FAINT` | `#5E7386` | captions, disabled-adjacent |
| `ACCENT` | `accent_color()` | **configurable**, default subtle blue `#58D6E8`-family per user setting |
| `ACCENT_SOFT` | `#1B3A47` | accent-tinted surfaces |
| `SUCCESS/WARNING/DANGER` | `#4CC38A/#FFB454/#FF6B6B` | status only — never decorative |
| `aurora_ambient` | `#58D6E8` | baked glow (configurable via personalization) |
| `aurora_vignette` | `#04080E` | bottom legibility gradient |

Rules: semantic status colors never follow the accent; accent changes
propagate through `accent_color()` at build time (existing mechanism —
full live re-tint of open windows is out of scope and documented).

### 1.2 Typography (`font()`)

Scale: `display` 30 · `title/page_title` 20 · `heading/section` 15 ·
`subsection/body` 13 · `secondary` 12 · `small/button` 11 ·
`caption` 10 · `micro/metadata` 9. Families: Segoe UI (UI),
Cascadia Mono (`mono=True`, terminal/technical). Hierarchy comes from
size+weight, not borders.

### 1.3 Shape / spacing / depth

- Radii: `sm` 6 · `md` 8 · `lg` 12 · `xl` 18. Widgets use 16 (between
  lg/xl — established in Increment 6). No other radii without reason.
- Spacing ramp: 4/8/12/16/24/32/48 (`SPACING`).
- Elevation: dark surfaces separate by **surface level + 1px hairline**,
  not shadows. Floating panels (taskbar, menus, popovers) may add a
  single soft shadow equivalent — CustomTkinter has no real shadow API,
  so "elevation" = lighter surface + border + (where used) baked glow.
- Motion: `ui.motion.motion_enabled()` gates all tweens;
  `animated_hover` is the canonical hover tween (6 steps × 22 ms,
  ease-out cubic). Reduced-motion setting disables it globally.

### 1.4 Shared primitives (`ui/design.py`)

Existing and binding: `card`, `panel`, `section_label`, `icon_badge`,
`empty_state`, `status_badge`, `list_row`, `primary`/`style_button`
(primary/accent/ghost/danger), `menu_button`, `style_entry`,
`style_scroll`, `animated_hover`, plus the import-time scrollbar theme.

Phase V additions (only where a real repeated need exists):
`icon_button` (chrome-style square ghost button — already duplicated in
window chrome, QS close, panel headers), `segmented_control` (QS density
row currently hand-rolls buttons). No speculative framework.

---

## 2. Desktop shell

### 2.1 Desktop background

- Wallpaper image cover-fit, cached scaled bitmap (`ui/desktop.py`);
  aurora ambient glow + vignette baked into the composite — zero
  per-frame cost. `personalization.ambient_enabled/intensity/color`
  (accent fallback) control it via Settings → Appearance.
- Greeting block top-left; desktop icons column; context menu on
  right-click (existing routes preserved).
- Widgets are child frames of the desktop surface — they can never
  cover the taskbar (`_taskbar_footprint()` clamp) and re-clamp on resize.

### 2.2 Taskbar (bottom, floating capsule — Increment 6)

- Height: balanced density default; compact/spacious presets via
  `set_taskbar_option("density", ...)`. Never taller than ~56 px balanced.
- Contents left→right: start button, pinned apps (reorderable, overflow
  slot), running indicators; right: notification bell (unread dot),
  quick settings, system status (clock/date, battery, network), window
  overview.
- States: hover `PANEL_HOVER` tween; pressed `PANEL_ACTIVE`; active app
  = accent tick/indicator; disabled = `FAINT`.
- Pin drag shows a drop indicator; overflow pins collapse into "+N".

### 2.3 Start Menu (bottom-left floating panel)

- Panel: `PANEL`-level surface, radius 16, 1px `BORDER`, ~360 px wide,
  rises above taskbar. Header brand row + search field (`style_entry`).
- Pinned grid + all-apps list + recents; search filters without
  rebuilding config (registry query only); scroll position preserved;
  empty state via `empty_state`.
- Keyboard: ↑↓ navigate, Enter open, Esc close (existing).

### 2.4 Command Palette (centered floating panel)

- ~560 px centered panel, radius 16; input row on top (`style_entry`),
  results list below (`list_row`-style rows: icon badge + label +
  hint + shortcut). ↑↓/Enter/Esc; empty vs no-results distinguished.
- Debounced query; does not rebuild the palette per keystroke beyond
  the results list.

### 2.5 Notification center (top-right floating panel)

- Grouped cards: unread = `PANEL` + accent edge, read = `#0F1622`-level
  recess; title/body/timestamp hierarchy; per-card actions; clear-all
  with confirmation; click navigates to source app.

### 2.6 Quick Settings (bottom-right)
- Toggles (Wi-Fi-style rows reused for audio/ambient/etc.), density
  segmented control, clock-format picker, accent shortcut — all on
  `PANEL` rows radius 10.

### 2.7 Window Overview (centered)
- Card per managed window (title, app, state), click to focus,
  close/minimize affordances; empty state when no windows.

---

## 3. Window system

- All app windows are `CTkToplevel`s registered via
  `register_window()` → `window_manager` installs the custom chrome:
  `overrideredirect` + slim titlebar (`BG_ALT`, height `_CHROME_HEIGHT`,
  radius 0 top-anchored), drag zone, min / max-restore / close buttons
  (ghost `MUTED` → `PANEL_HOVER` hover; close hover `#5A2B36`/`DANGER`).
- **Phase V addition — active-window affordance:** the focused managed
  window's titlebar gets a 2 px accent underline (or accent-tinted left
  glyph); inactive windows stay neutral. Implemented in chrome via
  `FocusIn/FocusOut` on the toplevel → `_set_active_chrome()`.
- Consistent titlebar height across all windows (single constant).
- Minimize → taskbar indicator remains; restore via taskbar/overview.
- Maximize respects per-monitor geometry (`primary_monitor_geometry`,
  `MonitorFromWindow`); F11 fullscreen bypasses chrome correctly.
- Dialogs: modal `CTkToplevel` transient-parented, centered on parent,
  clamped to visible screen (`_clamp_to_screen` — verify each dialog
  call site; add helper if missing).
- No window may leave `after` callbacks targeting destroyed widgets —
  `_safe_after` pattern is the contract (Phase IV).

---

## 4. Widget system

### 4.1 Catalog / editor (`ui/desktop_editor.py`)

- Edit mode: toolbar strip ("BUREAUBLAAD BEWERKEN", add-library toggle,
  annuleren/klaar) + right-side library panel (search, category chips,
  status badges, requirements line, add buttons, installed state).
- Catalog rows: name (body bold) + description (small, wrap) + status
  badge + "Toegang:" requirements; `planned` rows show badge, no add.
- Empty search result → `empty_state`-style label.

### 4.2 Widget cards (`WidgetFrame`, radius 16)

- `PANEL` surface, 1px `BORDER`, padding 14/12; header row (title
  micro-bold + context menu on right-click in edit mode); content area
  per builder; selection ring = `ACCENT` border in edit mode; resize
  handle bottom-right (edit mode only).
- Per-widget art direction: clock = display-size time; agenda =
  today/tomorrow rows; system = labeled bars; quick_notes = mini
  editor; timer = big numeric readout; math_quickref = formula chips.
  (Deeper bespoke art remains a documented deferral where noted.)

### 4.3 Lifecycle contract (unchanged, verified)

install → validate (`planned` rejected) → build → per-type tick →
persist fractions → hide (no frame/no tick) → configure → remove
(instance only, data preserved) → restart restore. Empty install =
zero widgets, forever, unless the user adds one.

---

## 5. Application interfaces

Shared contract for all 19+ apps:

- Window title `MarwanaOS // <NAME>`; `register_window()` for chrome +
  taskbar tracking; `fg_color=BG` root; content on `PANEL`/`BG_ALT`
  surfaces; `style_entry` inputs; `style_scroll` scrollers; `primary()`
  buttons; `section_label` headers; `empty_state` for empty lists;
  `status_badge` for states.
- Per-app notes (audit findings → Phase V-D actions):

| App | Audit finding | Phase V action |
|---|---|---|
| Notes | two-pane sidebar+editor already on tokens | verify autosave indicator clarity; keep |
| Calendar | month grid + event list | today indicator accent; empty-day label |
| Calculator | display + key grid | key grouping radius consistency |
| Whiteboard | canvas-first, toolbars | minimal chrome already; keep geometry |
| Math Toolbox / Studio | formula cards | token sweep on hardcoded hex |
| Lesson Planner / Teaching Library / Classroom Timer / Mode / Teacher Workspace | teacher suite | shared header + section labels |
| Terminal | mono font already | `FONT_MONO` token check |
| MARWANA CHAT / MarwanAI / connected windows | `tr()` localized, gate states | loading/empty/error state consistency |
| Workspaces / Share / Notifications / Invitations / Account / Owner Console | card lists | `list_row`/`status_badge` adoption where hand-rolled |
| Settings / Personalization | sectioned already | accent picker clarity; ambient controls (done Inc-6) |

Hardcoded-hex audit: ~491 literal colors exist across `ui/`+`apps/`.
Phase V migrates **shell + repeated roles** (borders, hovers, panel
levels) to tokens; domain colors (charts, syntax highlighting, status
tints) stay literal and documented. Full migration is explicitly out of
scope — risk/benefit unfavorable.

---

## 6. System experiences

- **Boot:** existing boot controller/renderer (video + status) —
  unchanged; reduced-motion honored.
- **Loading:** spinners = animated accent dot or `primary` disabled
  state; no blocking sleeps; skeleton = `PANEL` blocks at most.
- **Dialogs:** `messagebox`→styled `CTkToplevel` where already wrapped;
  destructive actions always confirm (`empty_state`-consistent dialogs).
- **Auth gate:** `ui/auth_gate.py` card on `PANEL`, accent progress,
  honest offline/error text (localized).
- **Errors:** toast (`ui/toast.py`) top-center, `WARNING`/`DANGER`
  border, auto-dismiss; never raw tracebacks to users.
- **Empty states:** `empty_state()` everywhere a list can be empty.
- **Offline:** honest labels ("offline", stale-data notes) — never fake
  freshness.

---

## 7. Motion

Allowed: hover tweens (`animated_hover`), panel fade/slide ≤180 ms,
window open instant (CTk has no real window animation — skip),
notification toast slide ≤200 ms, loading pulse.
Forbidden: bouncing, scaling spam, per-frame effects, UI-thread sleeps,
callbacks after destroy (`_safe_after`/`winfo_exists` guards).
`motion_enabled()` config gates all of it.

---

## 8. Multi-monitor / DPI contract

- Per-monitor V2 awareness at startup; `MonitorFromWindow` geometry for
  maximize/fullscreen; Tk fallback.
- **Widgets follow the desktop window** (single surface). On monitor
  move/resize, `<Configure>` re-clamps fractions — layouts are preserved
  (they're relative, not absolute). Widgets never duplicate per monitor.
  This is the documented, chosen behavior.
- HiDPI: `_ctk_scale()` correction (Increment 6) — `place()`/ctor dims
  are divided by CTk widget scaling so fractions map to true pixels.
- Dialogs clamp to the visible screen of their parent monitor.

---

## 9. Packaged verification strategy (V-G)

- Dev-side real GUI: `tools/aurora_capture.py` harness (production
  `create_desktop`, isolated profile, real screenshots).
- Frozen exe: investigate `pywinauto`/UIA. Tk exposes a thin UIA tree,
  so the reliable channel is **Win32-level**: find window by title →
  `GetWindowRect` → `SetCursorPos`/`mouse_event`/`SendInput` keys +
  `PrintWindow`/screen-grab evidence. Global hotkeys (Ctrl+Space palette,
  Alt+A) are the most robust drivers. If coordinate clicking proves too
  brittle, document exactly which journeys ran and which remain manual.
- All packaged runs use `MARWANAOS_DATA_DIR=<temp>`; never the real
  profile.

---

## 10. Acceptance mapping

Blueprint sections map to mission parts: §1→§1–2 spec, §2→§4, §3→§5,
§4→§6, §5→§7, §6→system experiences, §7→§8 spec, §8→§9 spec,
§9→§10 spec. Regression requirements → `tools/run_tests.py` +
backend pytest + smoke harnesses (§14 spec).
