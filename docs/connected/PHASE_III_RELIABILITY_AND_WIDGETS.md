# Phase III — Reliability, Integration & Widget Ecosystem

> **Update (Phase IV):** the catalog grew to 14 entries — 13 implemented
> widgets plus `weather` marked `planned` (see §2a). `WidgetDef` gained a
> `status` field (`stable`/`experimental`/`planned`) and the editor gained
> search + category filter + status badges. `core/connected/credentials.py`
> and `apps/display_guard.py` now honor `MARWANAOS_DATA_DIR` (see §4a).
> Current state is documented in `PHASE_IV_ARCHITECTURE_AND_IMPLEMENTATION.md`.

Engineering notes for the Phase III work: architecture findings,
implementation details and verification evidence. The acceptance summary
lives in `PHASE_III_FINAL_REPORT.md`.

---

## 1. Repository state discovered

- Large pre-existing WIP across ~130 files (Phases I–II text-input work,
  connected backend, whiteboard, broadcast sync). All preserved; nothing
  was reset, committed or pushed.
- Desktop architecture: `main.py` → `MarwanaOS` (CTk root) →
  `ui/desktop.py` desktop frame → taskbar/start menu/command palette;
  apps are `AppDefinition`s in `core/app_registry.py` opened as
  `CTkToplevel`s registered with `core/window_manager.py`.
- A widget surface already existed (`ui/desktop_widgets.py`,
  `ui/desktop_editor.py`, `core/desktop_layout.py`) but **violated the
  core product rule**: `default_layout()` shipped 6 built-in widgets to
  every fresh install.

## 2. Widget ecosystem — implemented

### Model (`core/desktop_layout.py`, pure Python, headless-testable)

- `WidgetDef` (frozen dataclass): id, name, description, category,
  fractional default/min/max size, `resizable`, `removable`,
  `configurable`, `allow_multiple`, `config_defaults`, and **`permissions`**
  — a minimal declaration tuple (`local_data`, `system_metrics`,
  `app_launch`). Widgets get nothing else; there is no file, network,
  credential or admin capability in the model.
- Instances are plain dicts (`iid`, `wid`, `x/y/w/h` as **0..1 fractions**,
  `cfg`, `visible`) — fraction coordinates make saved layouts survive
  resolution and DPI changes; pixel clamping happens at render time.
- `validate_layout()` sanitizes untrusted data: unknown widget ids and
  duplicate single-instance widgets are dropped, coordinates clamped,
  config filtered to declared keys with type coercion.
- `persist_layout()` writes through `core.config.save_config` (atomic).

### EMPTY BY DEFAULT (mandatory requirement)

- `default_layout()` now returns `[]` — a fresh profile shows **zero**
  widgets.
- `starter_layout()` holds the previous curated 6-widget set and is only
  reachable through explicit user actions: edit-mode "Standaardherstel"
  (`DesktopEditor._restore_default`), the desktop context menu, and the
  command palette reset (`ui/command_palette.py`).
- `load_saved_layout()` falls back to `[]` on missing/corrupt data.
- Verified in the real packaged build: a fresh `MARWANAOS_DATA_DIR`
  profile contains no `desktop_layout` key → empty desktop.

### Catalog & lifecycle (`ui/desktop_widgets.py`, `ui/desktop_editor.py`)

- Catalog = `available_widgets()` grouped by category, shown in the
  edit-mode library panel with name, description and installed state.
  Catalog entries never imply installation.
- Explicit add via `surface.add()`; remove via widget context menu;
  enable/disable via `set_widget_visible` ("Verbergen"/"Tonen");
  configure via context menu (e.g. clock `hour24`); per-widget config
  reset via `reset_widget_config`; drag-move and resize handles in edit
  mode; cancel (`exit_edit(commit=False)`) restores a snapshot.
- Removal only deletes the layout instance — no application data is
  touched (verified by test).

### Shipped catalog (Phase III set — see §2a for the Phase IV additions)

| Widget | Data source | Permissions |
|---|---|---|
| clock | `datetime` | none |
| agenda | `calendar.json` via `core.data_store` | `local_data` |
| favorites | `favorites` config + registry | `local_data`, `app_launch` |
| recents | `recent_apps` config + registry | `local_data`, `app_launch` |
| notifications | `core.notification_service` | `local_data` |
| system | `psutil` | `system_metrics` |
| ai_access / notes_access / timer_access / math_access | App Registry launch buttons | `app_launch` |

Quick-access widgets go through `registry.launch()`, so connected-app
auth gates apply exactly as for Start Menu launches — widgets cannot
bypass authentication. No widget starts Ollama, opens sockets or reads
credentials. Weather and live-data widgets were deliberately **not**
implemented: no real provider is configured, and inventing one would
violate the no-fake-data rule.

### 2a. Phase IV catalog additions

- `WidgetDef.status`: `"stable"` (implemented, supported),
  `"experimental"`, `"planned"` (catalog-visible but rejected by
  `add_widget`/`validate_layout` — cannot be installed or persisted).
- Editor library panel: live search, category filter chips, status
  badges, and a human-readable "Toegang:" (requirements) line derived
  from `permissions`.
- New implemented widgets: `quick_notes` (writes the shared
  `notes.json` store — removal never deletes the note), `classroom_timer`
  (drives the real `apps/classroom_timer.py` logic), `math_quickref`
  (reference cards backed by `apps/math_toolbox.py` content).
- `clock` gained `show_date` + `hour24` config; `agenda` shows today +
  tomorrow; `system` shows uptime alongside CPU/RAM.

### Performance & lifecycle

- One 1 s `after` tick on the surface iterates **only visible**
  `WidgetFrame`s; hidden instances have no frame and do zero work.
- Ticks are per-widget-type registered in `_TICKS` (clock 1 s, agenda
  60 s, notifications 30 s, system 5 s); builders that need no polling
  (favorites, recents, launch buttons) register none.
- `render_all()` destroys and rebuilds frames; a single broken widget is
  caught per-instance so it cannot take down the surface.
- Resize events are debounced (150 ms) and skipped entirely in edit mode.
- Desktop creation is defensive in `ui/desktop.py` — widget/editor
  failure degrades gracefully and never blocks the desktop.

## 3. Reliability fixes made in Phase III

### Notes autosave — verified, no production defect found

The Phase II background-persist design (1.5 s debounce, single-flight
worker, `persist_pending` coalescing, dirty re-mark on failure, 3 s
close-join) survived a 6-test stress suite: rapid edits during an active
save, edits while a write is in flight, simulated write failure +
recovery, close during pending save, reopen persistence, and a 100 kB
note. The earlier "only filler persists" symptom was a **test-harness
artifact**: Tk does not deliver synthesized `<KeyRelease>` events to
unmapped widgets, so `mark_dirty` never ran. Tests now fire `<<Paste>>`
(same `mark_dirty` binding, works unmapped). See
`tools/test_notes_autosave.py`.

### Shutdown sweep — real gap fixed

`MarwanaOS.destroy()` previously tore down the root directly; child
windows' `WM_DELETE_WINDOW` handlers never ran, so Notes' close-join
(and any other per-app cleanup) was skipped when the whole OS closed —
an in-flight autosave could be lost. Added
`window_manager.close_all_managed_windows()` which invokes each managed
window's own delete protocol, called at the top of `MarwanaOS.destroy()`.
Verified: content typed before a simulated OS shutdown lands in
`notes.json`. Per-window close remains unchanged and safe.

### Config hardening

`core.config.load_config()` now treats valid-JSON-but-non-object config
files (e.g. a top-level list) as load errors — previously they silently
returned defaults with `last_config_error() == None`, inconsistent with
the malformed-JSON path. Corrupt files are still never overwritten.

### Test-only fix

`tools/test_text_limits.py::test_paste_after_rejection_still_works`
relied on the default `messagebox.showwarning` path and blocked for the
full 150 s harness timeout in the suite run. It now passes an explicit
`on_reject` collector like the other paste tests.

## 4. Test-profile isolation

`core.config` now honors `MARWANAOS_DATA_DIR` — an environment override
for the whole `APP_DATA_DIR` tree (config, `data/`, logs, boot markers,
broadcasts). Used for all packaged smoke testing; the real user profile
was never touched.

### 4a. Phase IV extension — full credential isolation

`core/connected/credentials.py` was updated so `default_*_path()` helpers
resolve under `APP_DATA_DIR` when `MARWANAOS_DATA_DIR` is set, while
preserving the DPAPI `DpapiFileStore` mechanism unchanged. A real defect
was found and fixed: the store received a `str` path but called `Path`
methods on it, so `save()` always failed and sessions never persisted —
`DpapiFileStore` now normalizes to `Path` at its boundary
(`tools/test_data_isolation.py` covers round-trip, isolation and the
str/path regression). `apps/display_guard.py` config moved under
`APP_DATA_DIR` with legacy-path read fallback; the original file is never
deleted or migrated destructively.

## 5. Display / DPI / multi-monitor

- `enable_per_monitor_dpi_awareness()` requests PER_MONITOR_AWARE_V2
  before Tk starts.
- `primary_monitor_geometry()` uses `MonitorFromWindow` +
  `GetMonitorInfoW` + `GetDpiForWindow` so fullscreen/windowed geometry
  follows the monitor the window is actually on; Tk fallback exists.
- Widget coordinates are resolution/DPI independent fractions; the
  surface re-clamps on `<Configure>` (debounced) so resolution changes,
  F11 and monitor moves re-place widgets without saving bad pixels.
- Wallpaper rescale on resize exists in `ui/desktop.py`.
- Widget placement is confined to the desktop frame (one monitor — the
  one the OS window lives on); per-monitor widget spanning is out of
  scope and documented as a limitation.

## 6. Backend / auth / connected services

- Backend supervisor (`core/connected/backend_host.py`) unchanged;
  dev backend healthy on `localhost:8000` (`/api/v1/health` → ok).
- Auth boundaries verified by `tools/test_auth_gate.py` (return-app
  allowlist, pending-consume, alive-window dedup) and
  `tools/test_app_registry.py` (exactly the 5 connected apps carry
  `requires_authentication`; local apps do not).
- Offline/online resilience is covered by the 318-test backend suite
  (auth, chat, workspaces, share, notifications, invitations, admin).

## 7. Known limitations (honest list)

- Packaged exe verified to: launch, stay up ~5 min, write boot marker,
  bootstrap isolated config, run broadcast pull + notification dispatch.
  In-app click-through on the frozen build was **not** automated (no UI
  automation tooling); dev-mode real-GUI smoke covered the widget
  surface instead.
- `test_window_manager.py::test_multiple_windows_open_close_sequence`
  was timing-flaky under suite load in the Phase III sweep; it passed
  16/16 standalone **and** in the Phase IV full re-run (51/51 files).
- ~~Widget catalog has no live preview thumbnails~~ — still true; the
  editor now shows status badges, requirements and search/filter instead.
- ~~Data-backed widgets beyond the shipped six are catalog-ready but not
  implemented~~ — Phase IV implemented `quick_notes`, `classroom_timer`
  and `math_quickref`; only `weather` remains `planned`.
- ~~`MARWANAOS_DATA_DIR` does not redirect credentials~~ — resolved in
  Phase IV (§4a).
