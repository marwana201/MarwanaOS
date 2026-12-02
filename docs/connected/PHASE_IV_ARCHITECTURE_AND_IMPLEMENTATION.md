# Phase IV — Architecture & Implementation

Engineering record for Phase IV: widget ecosystem completion, comprehensive
data-directory isolation, window-lifecycle hardening, real end-to-end GUI
verification and packaged-build verification. The acceptance summary lives
in `PHASE_IV_FINAL_REPORT.md`; Phase III background is in
`PHASE_III_RELIABILITY_AND_WIDGETS.md`.

No commits, pushes, merges, releases or deployments were made. All prior
WIP was preserved.

---

## 1. Widget ecosystem — final state

### 1.1 Model (`core/desktop_layout.py`)

- `WidgetDef` (frozen dataclass): `id`, `name`, `description`, `category`,
  fractional default/min/max size, `resizable`, `removable`,
  `configurable`, `allow_multiple`, `config_defaults`, `permissions`, and
  **`status`** (`"stable"` | `"experimental"` | `"planned"`).
- Instances remain plain dicts with `iid` (stable unique id), `wid`,
  `x/y/w/h` as **0..1 fractions**, `cfg`, `visible`.
- `validate_layout()` drops unknown ids, `planned` widgets, duplicates of
  single-instance widgets, and sanitizes config — untrusted layout data
  can never resurrect a planned or unimplemented widget.
- `add_widget()` rejects `planned`/unimplemented defs; `persist_layout()`
  writes atomically through `core.config.save_config`.
- `default_layout()` returns `[]` — **fresh installs have zero widgets,
  zero visible widgets, no placeholders**. `starter_layout()` is reachable
  only through explicit user actions (editor restore, context menu,
  command palette, presets).

### 1.2 Catalog (14 entries)

| Widget | Category | Status | Data source |
|---|---|---|---|
| clock | Essentials | stable | `datetime` |
| agenda | Productivity | stable | `calendar.json` via `core.data_store` |
| favorites | Applications | stable | `favorites` config + registry |
| recents | Applications | stable | `recent_apps` config + registry |
| notifications | System | stable | `core.notification_service` |
| system | System | stable | `psutil` |
| quick_notes | Productivity | stable | shared `notes.json` store |
| classroom_timer | Classroom | stable | `apps/classroom_timer.py` logic |
| math_quickref | Mathematics | stable | `apps/math_toolbox.py` content |
| ai_access / notes_access / timer_access / math_access | Applications / Classroom / Mathematics / Productivity | stable | App Registry launch (auth gates apply) |
| weather | Information | **planned** | none — no real provider |

`weather` is catalog-visible with status `planned`: it renders in the
library with a badge and **cannot be added** (rejected by `add_widget` and
`validate_layout`). No fake data was invented anywhere.

### 1.3 New widget implementations (`ui/desktop_widgets.py`)

- **quick_notes** — compact editor bound to the *same* `notes.json`
  store as the Notes app via `core.data_store`. Autosave path mirrors the
  Notes contract (debounced, atomic write). Removing the widget deletes
  only the layout instance; the note survives (verified by smoke test).
- **classroom_timer** — start/pause/reset driving the real Classroom
  Timer logic; state lives in widget `cfg`, single `after` tick, no
  duplicate loops (one tick registration per visible frame).
- **math_quickref** — compact reference cards sourced from the Math
  Toolbox content module; no duplicated formulas.
- **clock** — added `show_date` and `hour24` config options; still a
  single 1 s tick, no workers.
- **agenda** — now shows today + tomorrow from the shared calendar store.
- **system** — added uptime; still 5 s `psutil` poll, graceful "n/a"
  rendering when metrics are unavailable.

Each builder registers a per-type tick in `_TICKS` only when needed;
removed/hidden widgets destroy their frame and unregister work.
`WidgetFrame` gained an optional `destroy` hook for widget cleanup.

### 1.4 Catalog UI (`ui/desktop_editor.py`)

The edit-mode library panel is now a usable catalog browser:

- Live **search** across name/description/category.
- **Category filter** chips ("Alle" + real categories).
- **Status badges** (Stabiel / Experimenteel / Binnenkort) with color
  coding; `planned` rows show no add button.
- **Requirements line** ("Toegang:") generated from `permissions`
  (`local_data` → lokale data, `system_metrics` → systeemstatistieken,
  `app_launch` → app-start, `network` → netwerk).
- Install state shown per row; add/remove/configure/hide flows unchanged.

### 1.5 Lifecycle & placement

- Install → `add_widget` (rejects planned) → `WidgetFrame` build →
  per-type tick registration.
- Configure → `configure_widget` (typed, key-filtered) → frame rebuild.
- Move/resize → fraction coords persisted via `persist_layout`.
- Hide/show → `set_widget_visible`; hidden instances keep identity and
  config but get **no frame and no tick** (zero resource use).
- Remove → instance deleted only; app data untouched.
- Restart → `load_saved_layout` → `validate_layout` → only implemented
  widgets re-render; corrupt data falls back to `[]`.
- Geometry: fraction coords clamped at render (`_px`), min/max sizes
  enforced, `<Configure>` re-layout debounced 150 ms and skipped in edit
  mode; per-monitor V2 DPI awareness + `MonitorFromWindow` geometry keep
  placement correct across DPI/monitor changes. Widgets live on the
  desktop window's monitor only (documented limitation).

---

## 2. Data-directory isolation — comprehensive

### 2.1 Centralized resolution

`core.config.APP_DATA_DIR` is the single root:

```
MARWANAOS_DATA_DIR (env)  →  APP_DATA_DIR
  ├── marwanaos.json      (config: layout, prefs, favorites, recents)
  ├── data/*.json         (notes, calendar, whiteboard-adjacent stores)
  ├── logs/               (rotating marwanaos.log)
  ├── boot-markers/       (boot-ok-<pid>.json)
  ├── broadcasts/         (sync state)
  └── credentials store   (connected/credentials.py — Phase IV)
```

`core.data_store.data_dir(name)` resolves every app data file under
`APP_DATA_DIR/data/`; `core.logger` puts logs under `APP_DATA_DIR/logs`.

### 2.2 Environment override coverage

| Subsystem | Honors `MARWANAOS_DATA_DIR` | Mechanism |
|---|---|---|
| Config (`marwanaos.json`) | yes | `APP_DATA_DIR` at import |
| App data (`data/*.json`) | yes | `data_store.data_dir` |
| Logs | yes | `logger.LOG_DIR` |
| Boot markers | yes | under `APP_DATA_DIR` |
| Broadcast state | yes | under `APP_DATA_DIR` |
| Desktop layout / widget settings | yes | inside config |
| Connected credentials (session+refresh) | **yes (Phase IV)** | `credentials.default_*_path()` |
| Display Guard config | **yes (Phase IV)** | `APP_DATA_DIR` + legacy read fallback |
| Owner auth / audit stores | via `APP_DATA_DIR` | same config root |

Verified by `tools/test_data_isolation.py` (11 tests): override honored,
defaults unchanged without override, nonexistent dir created, isolated
profile never reads the real credential store, DPAPI round-trip lands
only in the temp dir, Display Guard writes central path and never the
legacy file, str/path regression for the credential store.

### 2.3 Credential isolation (`core/connected/credentials.py`)

- `default_session_path()` / `default_refresh_path()` now resolve under
  `APP_DATA_DIR` when `MARWANAOS_DATA_DIR` is set; without the override
  they keep the original `LOCALAPPDATA`-based locations — **no migration,
  no copying of credentials into test dirs**.
- The secure-storage mechanism is unchanged: Windows **DPAPI**
  (`CryptProtectData`, per-user) via `DpapiFileStore`. Encryption was not
  weakened; no tokens are logged.
- **Real defect fixed:** `default_*_path()` return `str`, but
  `DpapiFileStore` invoked `Path` methods (`.parent`, `.read_bytes()`)
  on the value — `save()` always failed, so sessions were never persisted
  to disk. The store now normalizes `str → Path` at its boundary; covered
  by `test_credential_store_accepts_str_and_path` and a real DPAPI
  round-trip test.

### 2.4 Display Guard (`apps/display_guard.py`)

Its JSON config moved under `APP_DATA_DIR` (centralized). The legacy
location is still **read** as a fallback so existing settings survive;
writes go only to the central path and the legacy file is never deleted
or migrated destructively.

### 2.5 Migration safety

No data migration was introduced — existing profiles keep working because
defaults are unchanged when the env var is absent, and Display Guard's
legacy read fallback preserves prior settings. All writes remain atomic
(`core.storage.atomic_write` / `data_store.write_json`).

---

## 3. Window lifecycle & shutdown reliability

### 3.1 Contracts

- Every managed window registers with `core.window_manager`; close goes
  through its `WM_DELETE_WINDOW` handler.
- Autosave apps (Notes, Quick Notes widget) mark dirty on edit, debounce
  persist, single-flight worker, re-mark dirty on failure, join ≤3 s on
  close.
- Connected windows (`chat_window`, `share_window`,
  `invitations_window`, `notifications_window`, `account_window`) got a
  module-level `_safe_after` helper: worker-thread `window.after(...)`
  callbacks are wrapped so a destroyed window can't receive them.
  `workspaces_window` already guarded its `after` with try/except.
- `chat_window._ai_cancel` is now initialized in `__init__` — previously
  it only existed after `_render()`'s signed-in branch, so closing a
  gated (signed-out) chat window raised `AttributeError`.

### 3.2 Window manager & OS shutdown

- `window_manager.close_all_managed_windows()` (Phase III) invokes each
  managed window's own delete protocol; `MarwanaOS.destroy()` calls it
  before tearing down the root — child close handlers (autosave joins)
  now run on OS shutdown. Verified live: `taskkill` (WM_CLOSE) on the
  packaged exe exits cleanly with no orphan process.
- Repeated close requests are idempotent per window; sweep runs once.
- `core/logger.py` console handler now reconfigures stdout/stderr with
  `errors="replace"` — emoji in log messages (e.g. broadcast titles)
  previously raised `UnicodeEncodeError` inside `logging.emit` on
  cp1252 consoles; the handler is also skipped entirely when no console
  stream exists (frozen windowed mode).

---

## 4. End-to-end GUI verification

### 4.1 App launch sweep — `tools/gui_smoke_apps.py`

**26/26 PASS** — every registered app (Display Guard, Task Manager,
System Monitor, Owner Console, My Account, Notifications, Share,
Invitations, Chat, Workspaces, File Manager, Terminal, Settings, Lesson
Planner, Math Toolbox, Classroom Timer, Digital Whiteboard, Teaching
Library, Classroom Mode, Teacher Workspace, Notes, Calendar, Calculator,
Math Studio, MarwanAI, MARWANA CHAT) launches a real managed window and
closes cleanly; **0 windows left open** at end.

### 4.2 Widget smoke — `tools/gui_smoke_widgets.py`

**14/14 PASS** on a real `DesktopSurface` with an isolated config:
empty-by-default desktop → explicit add → hide/show → persistence →
remove → edit-cancel snapshot → unknown-id rejection → planned-widget
rejection → quick-notes round-trip through shared `notes.json` → note
survives widget removal → classroom timer start/pause/reset → math
quickref render → catalog search finds planned widget without add button.

### 4.3 Notes autosave — `tools/test_notes_autosave.py`

6/6 stress tests (~44 s): rapid edits during active save, in-flight
edits, write-failure recovery, close-during-save, reopen, 100 kB note.

### 4.4 Navigation / lifecycle suites

`test_window_manager.py` 16/16 (incl. open/close sequences — the Phase
III flake did not recur), `test_desktop4_taskbar.py` 34/34 (presets,
pin reorder/overflow), `test_focus_lifecycle.py`, `test_boot_*`,
`test_auth_gate.py` 16/16, `test_app_registry.py` 13/13.

### 4.5 Localization

- `locales/en.json` and `locales/nl.json`: **995 keys each, perfect
  parity, zero missing, zero empty** (`test_desktop4_i18n.py` 4/4).
- `tr()` fallback chain: language catalog → `en` → humanized key —
  missing keys degrade gracefully.
- The desktop **shell** (taskbar, start menu, command palette, widget
  editor) is Dutch-hardcoded — the established convention predating
  Phase IV; connected/account surfaces use `tr()`. Retrofitting shell
  i18n is documented as future work, not a Phase IV regression.

---

## 5. Packaged verification — `dist_phase4/`

Build: `pyinstaller MarwanaOS.spec --distpath dist_phase4` (PyInstaller
6.22.3, ~40 s). All Phase IV modules confirmed in `PYZ-00.toc`
(`core.desktop_layout`, `ui.desktop_widgets`, `ui.desktop_editor`,
`core.connected.credentials`, `apps.display_guard`, `ui.chat_window`,
`core.text_limits`, `ui.auth_gate`).

Live runs with `MARWANAOS_DATA_DIR=<temp profile>`:

1. **Cold boot, empty profile** — process stable, hotkey registered,
   boot marker written, `marwanaos.json`/logs/broadcasts/notifications
   all inside the isolated profile; broadcast pull + notification
   dispatch live; **no `desktop_layout` key → zero widgets**.
2. **Seeded layout restart** — profile pre-seeded (via the app's own
   `preset_layout('starter')` + `serialize_layout`) with 6 widgets and a
   note; exe booted cleanly (`boot-ok-<pid>.json`), `desktop_layout`
   preserved in config — packaged widget persistence verified.
3. **Graceful shutdown** — `taskkill /PID` (WM_CLOSE, no /F): process
   exited cleanly, sweep ran, no orphans.
4. Console-attached run confirmed the `errors="replace"` logging fix —
   no `UnicodeEncodeError` spam.

Honest scope: verification is launch/profile/pipeline/config level. There
is no UI-automation channel into the frozen exe, so in-window click paths
inside the packaged build are covered by the real-Tk smoke suites (§4)
rather than the exe itself.

---

## 6. Backend & connected services

- `backend/tests`: **318/318 passed** (52 s) — auth, sessions, chat,
  workspaces, share, notifications, invitations, admin boundaries.
- Local Owner auth remains a separate mechanism from online admin
  identity; normal accounts cannot reach admin functions (backend suite).
- Connected-app gates verified: exactly the 5 connected apps carry
  `requires_authentication`; quick-access widgets launch through
  `registry.launch()` so gates apply identically.
- Offline states remain honest; AI features do not depend on backend
  auth.
- Backend supervisor unchanged; no duplicate-process issues observed.

---

## 7. Performance findings

- Empty widget environment: `default_layout()=[]` → `render_all()`
  iterates nothing; the single surface `after` tick still runs but does
  no per-widget work — negligible overhead.
- Hidden widgets: no `WidgetFrame`, no tick registration — zero polling.
- Tick intervals are per-type and coarse (system 5 s is the fastest);
  no unbounded loops; all ticks die with their frame.
- `<Configure>` re-layout is debounced (150 ms) and skipped in edit mode.
- One broken widget cannot take down the surface (per-instance try/except
  in `render_all`).
- Notes autosave: O(1) dirty check, single-flight persist thread,
  coalesced pending flag — 100 kB note stress passes.

---

## 8. Known limitations

1. No automated click-through inside the frozen exe — packaged
   verification is launch/profile/pipeline level; interactive paths are
   covered by real-Tk smoke suites.
2. Widget catalog has metadata + status, not preview thumbnails.
3. `weather` remains `planned` — no real provider exists.
4. Desktop shell strings are Dutch-hardcoded (pre-existing convention);
   only connected/account surfaces are localized via `tr()`.
5. Widgets render on the desktop window's monitor only; no per-monitor
   widget spanning.
6. `MARWANAOS_DATA_DIR` is a test/sandbox hook; it is not a supported
   end-user profile-switching mechanism.
7. `dist_phase3/`, `dist_phase4/`, `build*/` left in place for
   inspection (disposable build artifacts).
