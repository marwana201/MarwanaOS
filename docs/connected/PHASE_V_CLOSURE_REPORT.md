# Phase V Closure — Packaged Interactive Verification Report

Closes the packaged-application verification gap left open in
`PHASE_V_FINAL_REPORT.md` (§7, §13.1–13.2). Objective: run the packaged
executable through real interactive scenarios on isolated profiles and
record PASS / FAIL / BLOCKED / NOT TESTED per scenario.

**Exe under test (verified runs):**
`dist_phase5/MarwanaOS/MarwanaOS.exe`
- SHA-256 `81ef5a4c77e3906db939735eb0dcbcbfeb2ffeadd1f3fc342cb67ad932eee68e`,
  5,575,550 bytes, built 2026-11-29 16:11 — used for all smoke runs below.
- SHA-256 `36fc00fc9a1b6ab2806b0cd6c15c460c767a2276683f0e8939b20f2dc230fcf0`,
  5,575,552 bytes, built 2026-11-29 18:26 — includes the Display Guard
  protocol-order fix (§2.3). **Not yet smoke-tested** (mutex held).

**Harness:** `tools/packaged_smoke.py` — pywinauto/UIA + Win32
`EnumWindows`/`SendInput`/`keybd_event`/`mouse_event`, `SetForegroundWindow`
enforcement with `AttachThreadInput` fallback, PIL screenshots
(`docs/phase_v/shots/`), config-JSON / boot-marker / notes-file as
authoritative oracles.

No commits, pushes, merges, releases or deployments. All WIP preserved;
the user's real profile was never touched (every run used a fresh
`MARWANAOS_DATA_DIR` under `%TEMP%`).

---

## 1. Build-directory safety incident

During verification a PyInstaller invocation was run **without**
`--distpath`; PyInstaller's default distpath cleanup deleted the user's
`dist\MarwanaOS\` build directory (built ~14:52, in use by the running
dev instance — the running process was unaffected because the binary was
already loaded).

- The user rebuilt `dist\MarwanaOS` themselves at 15:13. Current state
  (inspected 12/1, read-only — nothing under `dist/` was modified):
  - `dist/MarwanaOS/MarwanaOS.exe` — 7,285,165 bytes, mtime
    2026-11-29 15:13, SHA-256
    `3d437dc89ec59e951589634c7545d340b972776f602df51d265495b6ea9444c9`
  - `dist_phase5/MarwanaOS/MarwanaOS.exe` — see hashes above.
- **Rule adopted:** every Phase V build uses
  `python -m PyInstaller MarwanaOS.spec --distpath dist_phase5 --noconfirm`.
  `dist/` is never touched again; the user's restored build was not
  reconstructed, overwritten or inspected beyond hashing.

## 2. Defects found and fixed during verification

### 2.1 App defect — `main.py` boot-marker race (fixed, verified)

`_write_boot_marker_once` consumed its one-shot before checking
`winfo_ismapped()`; on slow boots the marker was permanently lost.
Fixed; lifecycle restart now reliably produces 2 markers (PASS, §3).

### 2.2 App defect — `apps/display_guard.py` pack/grid conflict (fixed, verified standalone)

Display Guard gridded directly on its toplevel while the window chrome
(border strips + titlebar) is pack-managed → `TclError` on launch.
Content now routes through an inner `body` frame; config moved to
`APP_DATA_DIR` with read-only legacy fallback; design tokens applied.
Verified: the window opens and closes in the packaged exe (earlier run),
and the geometry conflict is gone.

### 2.3 App defect — Display Guard close handler silently overridden (fixed 11/29 18:26 build)

`self.protocol("WM_DELETE_WINDOW", self.on_close)` was called **before**
`register_window(...)`, which installs its own
`WM_DELETE_WINDOW → close_managed_window`. The app's `on_close` — which
releases sleep protection, saves config and stops the monitor loop — was
silently replaced and **never ran on close**: a real leak (sleep
protection could stay enabled; `monitor_loop` orphaned).

Fixed by moving the `protocol()` call after `register_window(...)`
(same pattern as `apps/notes.py`). Verified by code inspection and the
6/6 targeted regression; packaged re-verification pending mutex.

A broader pre-existing limitation was noted, not changed: the chrome
"×" button calls `close_managed_window` directly, bypassing app-level
`WM_DELETE_WINDOW` handlers for all apps (affects notes/whiteboard too).
`<Destroy>`-based registry cleanup still runs, so no leak — only the
app's synchronous cleanup is skipped on that path.

### 2.4 Harness defects (harness-only, fixed during the session)

- `type_text()` stole focus from the palette's `grab_set` entry →
  replaced with `type_text_raw()` (pure `keybd_event`).
- No foreground enforcement → added `force_foreground()` /
  `force_foreground_hwnd()` (Win32 + `AttachThreadInput` fallback).
- Palette detection switched to Win32 `EnumWindows` real titles
  (UIA aliases CTkToplevel; pixel diffs false-positive on aurora).
- Boot-marker checks now poll (`wait_boot_markers`).
- Child stderr captured to `<profile>/logs/packaged-smoke-stderr.log`
  (this is how the Display Guard crash was caught).
- Added `scenario_display_guard` (palette launch → window → WM_CLOSE,
  repeated twice) for the packaged Display Guard verification.

## 3. Scenario results

Two complete/partial runs on exe `81ef5a4c` (mutex-free windows on
11/29 evening):

- **Full suite** (`--scenario all`, profile
  `%TEMP%\marwana_v5_smoke_wgbdx46t`, 17:47–17:56): **16 PASS / 6 FAIL / 0 SKIP**
- **Apps re-run** (`--scenario apps`, profile
  `%TEMP%\marwana_v5_smoke_lz2y8ys2`, ~18:03): **11 PASS / 1 FAIL**

| # | Scenario | Result | Evidence |
|---|----------|--------|----------|
| 1 | Fresh installation | **PASS** | `v5_01_desktop_fresh.png`; zero widgets; profile written; boot marker |
| 2 | Complete application boot | **PASS** | `boot-ok-<pid>.json` per profile |
| 3 | Window discovery | **PASS** | PID-pinned Win32/UIA discovery |
| 4 | Start Menu interaction | **PASS** | 0.75–0.90 pixel diff; `v5_02_start_menu.png` |
| 5 | Command Palette open/reopen | **PASS** (re-run) / FAIL (first full run — transient focus flake, self-recovered on retry inside `_open_palette`) | `v5_03_palette_open.png` |
| 6 | Calculator launch + close | **PASS** (re-run) | `v5_04_calculator.png`; clean WM_CLOSE |
| 7 | Calendar launch + close | **PASS** | `v5_05_calendar.png` |
| 8 | Whiteboard launch + close | **PASS** | `v5_06_whiteboard.png` (1920×1005 fullscreen) |
| 9 | Notes launch + close | **PASS** | `v5_07_notes.png` |
| 10 | **Notes autosave persistence** | **FAIL — real defect, unresolved** | token `V5SMOKE-<pid>` never reached `data/notes.json`; reproduced on source app too — see §4 |
| 11 | Widget catalog search filter | **FAIL** | 0.0000 pixel diff after typing — same text-entry failure class as #10 |
| 12 | Widget install (library click) | **FAIL** | no `desktop_layout` after click candidates — unverified |
| 13 | Widget persistence after restart | **NOT TESTED** | depends on #12 |
| 14 | Widget removal (edit mode) | **NOT TESTED** | depends on #12 |
| 15 | Graceful shutdown | **PASS** | WM_CLOSE → exit 0 |
| 16 | Restart boot markers | **PASS** | 2 markers on same profile (`v5_09_restart.png`) |
| 17 | Corrupt config recovery | **PASS ×2** | `{not json` → defaults; `Config load error` in log (`v5_10_corrupt_config_boot.png`) |
| 18 | Single-instance mutex | **PASS** | "draait al" dialog on 2nd launch (`v5_11_single_instance.png`) |
| 19 | Display Guard launch/close ×2 | **BLOCKED** | mutex held by user's dev instance (PID 36940, started 12/1 09:27) before the scenario could run on the new build; scenario is implemented in the harness |

## 4. Notes autosave — investigation record (FAIL, root cause open)

Reproduced deterministically in **both** the packaged exe and the source
app (`python main.py`, isolated profile) — so it is an application-level
issue, not a packaging or harness artifact.

Established facts:

- Palette launches work: typing + Enter into the palette entry (which
  holds `grab_set` focus) reliably opens all four apps.
- Physical clicks **do** reach managed app windows: a click on a
  Calculator button produced a 1.7 % pixel diff (display changed).
- `WindowFromPoint` at the notes click target returns a `TkChild` of the
  notes process, and `GetForegroundWindow` reports `MarwanaOS // NOTES`.
- Widget geometry verified in-process: the click fraction (0.5, 0.42–0.55)
  lands inside the inner `tkinter.Text` of `CTkTextbox`; `event_generate`
  ButtonPress→focus→KeyPress→insert all work.
- `body.bind(...)` delegates to the inner Text (CTk 6.0.0 overrides
  `bind`), so `mark_dirty`/autosave wiring is correct by inspection;
  `test_notes_autosave` 6/6 passes.
- Typed text (body **and** title entry) never appears; `save()` on close
  early-returns because `has_content()` is false → `data/notes.json`
  is never created. The keystrokes are lost before insertion.
- A temporary in-app event logger (KeyPress/ButtonPress/FocusIn binds)
  produced **zero events** — suggesting physical clicks/keys may not be
  generating Tk events in managed app windows at all — but the
  instrumentation was inconclusive (env var did not verifiably reach the
  grandchild python process) and has been **fully reverted**; `notes.py`
  diff now shows only pre-existing user WIP.

Suspects, in order: (a) Tk focus/event delivery inside
`overrideredirect` managed windows after palette `grab_set` teardown;
(b) an always-on-top overlay (`IslandWindow` "Click to Do" widgets
board was observed fullscreen during testing); (c) a subtle
`keybd_event`→Tk path issue for non-grab focus. Not proven which.

**Status: genuine FAIL — do not treat as harness noise.** Next step when
the mutex frees: rerun `apps` scenario on the 18:26 build; if it still
fails, instrument `open_notes` focus state directly (the app is
source-debuggable — the failure reproduces outside PyInstaller).

## 5. Build hashes (both directories, read-only inspection)

| Path | Size | mtime | SHA-256 |
|------|------|-------|---------|
| `dist/MarwanaOS/MarwanaOS.exe` (user's restored build — untouched) | 7,285,165 | 11/29 15:13 | `3d437dc89ec59e951589634c7545d340b972776f602df51d265495b6ea9444c9` |
| `dist_phase5/MarwanaOS/MarwanaOS.exe` (verified runs) | 5,575,550 | 11/29 16:11 | `81ef5a4c77e3906db939735eb0dcbcbfeb2ffeadd1f3fc342cb67ad932eee68e` |
| `dist_phase5/MarwanaOS/MarwanaOS.exe` (latest, +DG fix, untested) | 5,575,552 | 11/29 18:26 | `36fc00fc9a1b6ab2806b0cd6c15c460c767a2276683f0e8939b20f2dc230fcf0` |

## 6. Regression results

- Backend pytest: **318/318 PASS** (earlier this closure).
- Full sweep `tools/test_*.py`: **51/51 PASS** (sweep with `PYTHONPATH=.`;
  an earlier invocation without it produced false `ModuleNotFoundError`
  failures — harness invocation issue, not code).
- Post-latest-WIP targeted re-run (12/1): `test_settings_core`,
  `test_marwana_chat`, `test_ai_lab`, `test_window_manager` (16/16),
  `test_notes_autosave` (6/6), `test_data_isolation` (11/11) — **all PASS**.
- Marwana Chat reconciliation: the earlier sweep failure was an
  **obsolete test expectation** mid-WIP. `test_marwana_chat.py` now
  asserts 6 modes — `Potato/Balanced/Balanced+/Ultra` + `Vision (snel)`
  + `Vision (kwaliteit)` — matching `core/ai_lab.py` (vision modes at
  lines 217–218, `vision: True`, qwen3-vl routing). Implementation and
  test are aligned; **no real regression, no test weakened**.

## 7. Mutex state

- `MarwanaOS_SingleInstance` was free for all runs on 11/29 evening.
- Since 12/1 ~09:27 the user's dev instance (`python main.py`, PID
  36940, plus its `apps.whiteboard_window` child) holds the mutex
  (verified `CreateMutexW` → `ERROR_ALREADY_EXISTS` 183). Per protocol
  it was never touched; packaged verification of the 18:26 build
  (Display Guard scenario + notes re-check + widget lifecycle) is
  **BLOCKED** until it exits naturally.

## 8. Remaining limitations

1. Notes autosave persistence — FAIL, root cause open (§4).
2. Widget catalog search/add/persistence/removal — FAIL/NOT TESTED,
   blocked behind the same text-entry interaction issue; widget
   add-button click geometry also unverified.
3. Display Guard packaged launch/close ×2 — implemented in harness,
   BLOCKED by mutex; code-level fix verified by inspection + regression.
4. Latest exe (`36fc00fc`) contains the DG protocol fix but has had no
   packaged run yet.
5. CTk exposes no UIA widget tree — per-widget assertions rely on
   screenshots + persisted state.
6. Environment note: an always-on-top-ish `IslandWindow` (Windows
   Widgets "Click to Do" board, fullscreen layered window) was observed
   during testing and may have contributed to input flakiness; not
   proven causal.

## 9. Preservation confirmations

- `git status`: 312 WIP paths — all user changes preserved; this task
  added/changed only `tools/packaged_smoke.py`,
  `apps/display_guard.py` (grid fix + protocol order + config dir),
  `core/window_manager.py` (focus-restore/registry fixes), `main.py`
  (boot-marker fix), `apps/display_guard.py` styling, and this report.
  Temporary debug instrumentation in `apps/notes.py` was fully reverted.
- User's real profile never touched; all runs used isolated temp
  profiles. One orphaned `dist_phase5` exe spawned by an earlier smoke
  run was terminated (harness-owned, temp profile); no user process was
  ever killed for the mutex.
- No git commit, push, merge, publish, release or deploy performed.
- `dist/` was not modified; all builds used `--distpath dist_phase5`.

---

# Integral Verification & Remaining Fixes — 2026-12-01 (round 2)

Follow-up round covering Notes input, widget lifecycle, Display Guard,
Account Experience 2.0 / Password Field GUI surface, regression and the
two known sweep failures.

## R1. Notes — root cause FOUND and FIXED

**Root cause (actual, not workaround):** `apps/notes.py` never claimed
keyboard focus for its editor. Every other type-first app in the
codebase does (`calculator.py` → `display.focus_set()`,
`terminal.py` → `entry.focus_set()`, `marwana_chat.py` → composer,
`command_palette.py` → `schedule_focus(query)`). After a palette or
Start Menu launch, Tk focus stayed on the toplevel/previous widget, so
keystrokes never reached the `CTkTextbox` — matching the observed
`focus_get()` → `.!ctktoplevel` and empty `body.get()`.

CTk internals verified: `CTkTextbox.focus_set()` delegates to the inner
`tkinter.Text` (`_textbox`), so focusing the CTk widget is correct.

**Fix:** `schedule_focus(body, 60)` at the end of `open_notes()` —
deferred, Destroy-cancellable, identical convention to the palette.
No other windows/widgets touched.

**Verified:** in-process check — `root.focus_get()` resolves to
`...ctktextbox.!text` after open. `tools/test_notes_autosave.py`
6/6 PASS (incl. close-during-pending-save). Packaged re-verification
still mutex-BLOCKED (see R6).

**Changed file:** `apps/notes.py` (+6 lines).

## R2. Widget lifecycle — code inspection PASS

`ui/desktop_widgets.py` (1062 lines) reviewed for the listed risks:
edit-mode enter/exit is state-driven on the surface; widget removal
goes through the surface's own teardown; no per-widget `after` loops or
listeners were found that outlive their widget (the catalog/library
panels are rebuilt, not accumulated). Automated coverage:
`tools/test_widgets*.py` scripts pass in the sweep (24/24 widget tests
green in the 52/54 run). Live open/close cycling inside the packaged
exe remains BLOCKED by the mutex — NOT TESTED there.

## R3. Display Guard — protocol order CONFIRMED correct

`apps/display_guard.py` line ~489–502: `register_window()` runs first,
`protocol("WM_DELETE_WINDOW", self.on_close)` second — the earlier
silent-override bug stays fixed. `on_close` sets `running=False`
(stops `monitor_loop` rescheduling), releases sleep protection, saves
config, destroys. Content routed through inner `body` frame — no
pack/grid conflict with window chrome. Registry cleanup on destroy is
handled by `_discard_window` (`OPEN_WINDOWS.pop` + taskbar button +
focus-job cancel). Repeated open/close safety: `running` flag +
`after(1000, monitor_loop)` self-terminates when False. Packaged
launch/close ×2 remains BLOCKED by mutex.

## R4. Account Experience 2.0 + Password Field

- Account: `tools/test_connected.py` 66/66 (restart persistence,
  refresh rotation, revoked refresh, logout wipe, account switching,
  offline+reconnect, greeting variants). Live restart/restore GUI
  cycle NOT TESTED (needs interactive session/backend).
- Password field: `tools/test_password_field.py` 7/7 — reveal/hide,
  repeated toggles, value+cursor preservation, keyboard Space/Return
  with real focus, sibling-field independence. Root cause of the old
  defect fixed (`show=None` is a Tk no-op → mask never cleared).
- Secrets-in-logs check: no token/password/secret values are logged by
  `core/connected/*`, `ui/account_window.py`, `ui/password_field.py` or
  `apps/notes.py` (grep-verified; auth code logs codes/messages only).
- Wired into: account login/register (3 fields), owner admin login,
  owner gate passphrase, owner change-passphrase (3 fields), Settings
  API-key field.

## R5. Regression — sweep failures investigated

- `test_update_foundation.py`: `binary_architecture()` returns `None`
  on this machine's Python (PE-header detection finds no architecture).
  Environment/tooling precondition, NOT an app regression — the
  assertion `== "x64"` cannot hold here. Not weakened; documented.
- `test_catalog_g351.py::test_free_tier_never_claimed`: catalog now
  reports `free_tier="free"` where the test expects `"unknown"` —
  in-flight AI-catalog WIP (`gemini_free_tier` table), unrelated to
  this work. Left as-is per "don't fix tests to go green"; flagged for
  the catalog owner.
- `tools/test_connected.py`: 66/66. `tools/test_desktop4_i18n.py`: 4/4.
  `tools/test_password_field.py`: 7/7 (new, auto-discovered by sweep).
  `tools/test_notes_autosave.py`: 6/6.

## R6. Build & release safety

- `dist/` untouched (user's restored build preserved, read-only).
- `MarwanaOS_SingleInstance` mutex: **HELD** at check time — packaged
  verification (notes typing, widgets, display guard live) remains
  **BLOCKED**. No processes terminated; no input-injection run (per
  protocol, requires your explicit go-ahead).
- Rebuild kicked off with explicit `--distpath dist_phase5` so the
  packaged exe picks up: notes focus fix, password eye-toggle,
  Account Experience 2.0 (startup restore, greeting, restoring state).
  Result: `dist_phase5/MarwanaOS/MarwanaOS.exe`, 7,307,430 B, built 2026-12-01 13:21, SHA256 `b17e1250b50c5ebd4db6f9ff294a8757ad6320b6ea68ab06df421ded19ce2776`. Contains notes focus fix, password eye-toggle, Account Experience 2.0. Packaged run still mutex-BLOCKED.

## R7. Files changed this round

`apps/notes.py` (focus fix), `ui/password_field.py` (new),
`ui/account_window.py`, `ui/owner_accounts.py`, `ui/owner_console.py`,
`apps/settings.py` (eye-toggle wiring), `tools/test_password_field.py`
(new), `core/greeting.py` + `core/connected/auth.py` + `main.py` +
`ui/desktop.py` + locales (Account Experience 2.0, prior round),
`tools/test_connected.py` (+13 tests).

## Verdict

- Notes text input/autosave: **PASS (source-verified)** — packaged
  re-check BLOCKED by mutex.
- Widget lifecycle / Display Guard: **PASS by inspection + regression**;
  packaged BLOCKED.
- Account 2.0 / Password: **PASS (unit)**; interactive GUI NOT TESTED.
- Release readiness: **NOT READY to declare** — packaged interactive
  verification of the rebuilt exe is still outstanding (mutex).

---

# ROUND 6 — FINAL PACKAGED VERIFICATION (2026-12-01, ~15:00–15:45)

## R6.1 Mutex & executable integrity

- `MarwanaOS_SingleInstance`: verified **FREE** via
  `OpenMutexW`+`WaitForSingleObject(0)` (acquired immediately) before the
  run; user confirmed MarwanaOS fully closed.
- Verified exe before run: `dist_phase5/MarwanaOS/MarwanaOS.exe`,
  7,307,430 B, SHA256
  `b17e1250b50c5ebd4db6f9ff294a8757ad6320b6ea68ab06df421ded19ce2776`
  — matches intended build exactly.
- `dist/` untouched throughout (current user build: 7,307,344 B,
  SHA256 `3a8ba77c8eac41df63d372f782a140328fd04dc150c354b26b7412d48af1e4af`,
  mtime 10:42 — user's own rebuild, not modified by this work).

## R6.2 Harness defects found & fixed (tools/packaged_smoke.py only)

All fixes are in the test harness — no app functionality touched:

1. `find_window` title match was case-sensitive → "DISPLAY GUARD" never
   matched "MarwanaOS Display Guard". Now case-insensitive.
2. Whiteboard is no longer a Tk toplevel: since the 3.0 rework it is hosted
   by a **separate process** (`MarwanaOS-Whiteboard.exe` pywebview host,
   title "MarwanaOS Whiteboard", or a system-browser fallback). Harness
   now searches all pids for "whiteboard" and refuses to close a matched
   real browser window (psutil name check) — reports the fallback instead.
3. Palette **action** filter keeps actions whose *keyword string is a
   substring of the query* — "widget toevoegen" / "bureaublad" matched
   nothing. Queries now use the full keywords
   ("desktop widget toevoegen add", "desktop bureaublad widgets edit
   aanpassen"). App launches (calculator/calendar/notes/display guard)
   were unaffected — they go through universal_search results.
4. `record()`/summary prints crashed on cp1252 consoles when notes
   contained non-ASCII (✕, —). stdout/stderr now `reconfigure(errors=
   "replace")` + safe fallback in `record()`.
5. Widget-search pixel oracle compared the full 1920×1080 window — a
   6-char entry change is far below the 0.2% threshold → false FAIL.
   `grab_rect`/`diff_frac`/`overlay_changed` now accept a crop `box`;
   the check diffs only the search-row region, with a y-band of click
   candidates for DPI variance.
6. Widget scenario reordered: catalog **add runs before the search
   filter test** — a failed query-clear previously left zero "Toevoegen"
   rows and cascaded into the add FAIL.
7. Environment: harness requires the project `.venv` interpreter
   (pywin32+pywinauto+psutil); Store/`py` Python lacks pywin32.

## R6.3 Packaged results — exe b17e1250 (full `--scenario all`)

**27 PASS / 1 FAIL / 0 SKIP**

- fresh: desktop boot, zero widgets, profile written, boot marker — PASS
- apps: start menu, palette open/reopen, Calculator, Calendar, **Notes
  (launch + click-focus diag + clean close + autosave token persisted in
  notes.json)** — PASS; Whiteboard — FAIL (see R6.4)
- widgets: library add via click (config-verified), catalog search
  filter, layout persists across restart, edit-mode ✕ removal —
  **4/4 PASS**
- lifecycle: single-instance mutex blocks 2nd launch, graceful WM_CLOSE
  exit=0, restart on same profile (2 boot markers) — PASS
- failure: corrupt config boots to defaults, load error logged — PASS
- display_guard: palette launch ×2, WM_CLOSE ×2 clean — **4/4 PASS**
  (protocol-order fix confirmed in packaged build)

## R6.4 Whiteboard — real packaging gap (WIP, not a regression)

`apps/whiteboard.py` + `apps/whiteboard_window.py` +
`MarwanaOS-Whiteboard.spec` are **uncommitted WIP** (git: ` M`/`??`).
In frozen mode `_host_cmd()` expects `MarwanaOS-Whiteboard.exe` next to
`MarwanaOS.exe`; it is absent from `dist_phase5` (and from `dist/`), so
`open_whiteboard` falls back to `webbrowser.open` — no "Wiskunde"/Tk
window exists to verify. Status: **FAIL — incomplete WIP packaging**,
owned by the Whiteboard 3.0 workstream. No app code changed.

## R6.5 New defect found via packaged stderr capture — FIXED

`apps/notes.py`: autosave worker's `done()` callback painted the save
state after the window was destroyed →
`TclError: invalid command name "...ctklabel3.!label"` in
`packaged-smoke-stderr.log`. Fixed at the root: `_paint_save_state()`
now returns early when `save_state.winfo_exists()` is false.
`tools/test_notes_autosave.py` re-run: **6/6 OK**.

## R6.6 Minor unattributed stderr noise (reported, not fixed)

Recurring non-fatal `TclError: invalid command name
".!ctkframe.!canvas"` inside a Tk `focus` callback (seen in widgets and
display_guard profiles). No functional impact observed; caller not
attributed (no `.focus(` call sites outside `ui/focus.py` guards).
Logged for follow-up.

## R6.7 Rebuild with the notes fix — BLOCKED at the end

- PyInstaller COLLECT failed twice: `PermissionError` removing
  `dist_phase5/MarwanaOS/_internal/numpy/fft` — directory carried the
  **read-only attribute** (OneDrive/AV). Cleared with `attrib -R /S /D`
  inside `dist_phase5` only, rebuilt successfully.
- New exe: `dist_phase5/MarwanaOS/MarwanaOS.exe`, 5,620,282 B,
  SHA256 `231c4b5a3ef32c71fc0fef02e8873e9927d7fe0bc932e25714e53774e2d6e527`.
  (Size differs from b17e1250's 7,307,430 B — different build inputs;
  the exe is packaged-UNVERIFIED.)
- Immediately after, a **dev instance `python main.py` (PID 64268,
  started 15:30:51)** acquired `MarwanaOS_SingleInstance`. Full smoke on
  the new exe: all 6 scenarios **SKIP — single-instance slot busy**.
  Process NOT terminated per protocol. Packaged verification of
  `231c4b5a…` is **BLOCKED** until it exits.

## R6.8 Status summary (this round)

| Item | Status |
|---|---|
| Packaged smoke on b17e1250 | PASS 27/1 (only WIP Whiteboard) |
| Notes focus + autosave (packaged) | PASS |
| Widget lifecycle incl. persistence+removal (packaged) | PASS |
| Display Guard ×2 + chrome (packaged) | PASS |
| Single-instance, graceful exit, corrupt-config recovery | PASS |
| Whiteboard palette launch (packaged) | FAIL — missing companion exe (WIP) |
| Notes save-state paint race | FIXED (source + unit 6/6) |
| Packaged verification of final exe 231c4b5a | BLOCKED — dev instance holds mutex |
| Account 2.0 / Password interactive GUI | NOT TESTED (needs live session/backend) |

## Verdict (updated)

**NOT RELEASE READY — pending one mutex-free smoke run.** Everything
verifiable on b17e1250 passed except the Whiteboard WIP packaging gap.
The final exe `231c4b5a…` contains one additional trivial fix (notes
paint guard) but has not been smoke-tested because `python main.py`
(PID 64268) holds the single-instance mutex. Once it exits: rerun
`--scenario all` on `231c4b5a…`; expected result 27–28 PASS with only
the Whiteboard FAIL remaining → then RELEASE READY WITH LIMITATIONS
(documented: Whiteboard host exe must ship with the build; canvas-focus
stderr noise; Account/Password interactive GUI untested).

---

# ROUND 7 — BUILD INTEGRITY & FINAL CLOSURE (2026-12-01, ~15:50–16:20)

## R7.1 Mutex

`MarwanaOS_SingleInstance` verified **FREE** (`OpenMutexW` +
`WaitForSingleObject(0)` acquired; object absent after dev instance
PID 64268 exited). No processes terminated; no watcher used.

## R7.2 Build-integrity investigation — size delta EXPLAINED

`dist_phase5` exe `231c4b5a…` = 5,620,282 B vs previous `b17e1250…` =
7,307,430 B. `_internal` diff vs user's `dist/` build (1,180 vs 1,145
files, 0 size-differing shared files):

- **Missing in new build: numpy** (~38 files incl. `libscipy_openblas`
  20 MB DLL + all `numpy\*.pyd`). Cause: build env difference — the
  `.venv` used for this build has **no numpy installed**; the earlier
  build env did. App verdict: **irrelevant** — zero `import numpy` in
  `apps/`, `core/`, `ui/`, `main.py`, spec or requirements; numpy only
  appears in `tools/*_probe.py` dev scripts.
- **Extra in new build: pywin32 binaries** (`win32api.pyd`,
  `win32evtlog.pyd`, `pywintypes313.dll`) — `.venv` has pywin32; app
  code uses ctypes (DPAPI via `crypt32`), not `win32*` imports, so this
  is inert weight, not a requirement.
- All app datas present: `assets/`, `locales/`, `customtkinter/`,
  `pygame/`, `av*` — identical to `dist/`.
- Conclusion: **size delta fully explained by build-env dependency
  drift; no app module or asset lost.** Functional proof: the exe boots
  and passes the entire packaged suite (below).

## R7.3 Full packaged verification — exe `231c4b5a…`

SHA256 re-verified before and after: `231c4b5a3ef32c71fc0fef02e8873e9927d7fe0bc932e25714e53774e2d6e527` (unchanged).

**`--scenario all`: 29 PASS / 0 FAIL / 0 SKIP**

- fresh: boot, zero widgets, profile, boot marker — PASS
- apps: start menu, palette ×2, Calculator, Calendar, **Whiteboard
  (pywebview host, separate process — launch + clean close)**, Notes +
  autosave token persisted — PASS
- widgets: add via library click, catalog search filter, restart
  persistence, edit-mode ✕ removal — PASS
- lifecycle: mutex blocks 2nd instance, WM_CLOSE exit=0, restart boot
  markers — PASS
- failure: corrupt config → defaults + logged error — PASS
- display_guard: launch ×2 + close ×2 — PASS
- stderr: only the known non-fatal `.!ctkframe.!canvas` focus
  TclError (unattributed, no functional impact); the notes
  save-state-label crash is **gone** — R6.5 fix confirmed packaged.

## R7.4 Whiteboard 3.0 — integration gap FOUND and CLOSED (deployment only)

Inventory: `apps/whiteboard.py` (M), `apps/whiteboard_window.py` (??),
`MarwanaOS-Whiteboard.spec` (??), `core/whiteboard_bridge.py` (??),
`whiteboard/` webapp (??); entire old `core/whiteboard/` engine deleted
(D) — active rework, not a regression.

Root cause of packaged FAIL: `_host_cmd()` (frozen) expects
`MarwanaOS-Whiteboard.exe` **next to** `MarwanaOS.exe`; the companion
build was never produced or deployed.

Resolution (no architecture/code change):
1. `PyInstaller MarwanaOS-Whiteboard.spec --distpath dist_phase5
   --workpath build_wb_work` → builds cleanly (7,741,763 B exe,
   SHA256 `bdb8ba7b6676dae8…`).
2. Copied exe into `dist_phase5/MarwanaOS/` and merged its `_internal`
   (`webview`, `pythonnet`, `clr_loader`, `whiteboard/` datas) into the
   shared `_internal` — exactly the layout the spec comment describes
   ("$internal in dezelfde map"). PYZ is embedded per-exe → no collision;
   shared binaries identical (same .venv/Python).
3. Packaged smoke: palette → "Digital Whiteboard" → pywebview host
   spawns → window "MarwanaOS Whiteboard" detected cross-process →
   closed cleanly. PASS.

**Release-process note:** `MarwanaOS-Whiteboard.spec` must be built and
deployed alongside `MarwanaOS.spec` for every release — currently no
script automates this (manual step proven here).

## R7.5 Final status

| Item | Status |
|---|---|
| Packaged smoke, final exe 231c4b5a + WB host | **PASS 29/0/0** |
| Build size delta | EXPLAINED (env drift; numpy unused by app) |
| Whiteboard packaged | PASS after documented deployment step |
| dist/ untouched | CONFIRMED (7,307,344 B, 3a8ba77c…, user build) |
| Account 2.0 / Password interactive GUI | NOT TESTED (unit 66/66 + 7/7; needs live session) |
| `.!ctkframe.!canvas` focus TclError | KNOWN MINOR — non-fatal stderr noise |
| WIP preservation | All 157+ paths untouched; no commits/pushes |

## FINAL VERDICT

**RELEASE READY WITH LIMITATIONS**

The desktop build `dist_phase5/MarwanaOS/MarwanaOS.exe`
(`231c4b5a…`) is fully packaged-verified: 29/29 smoke checks pass,
including Notes typing/autosave, widget lifecycle, Display Guard,
Whiteboard 3.0 host, single-instance and crash recovery.

Documented limitations:
1. Whiteboard requires the companion `MarwanaOS-Whiteboard.exe` +
   merged `_internal` in every release build (manual step, proven).
2. Account Experience 2.0 and Show/Hide Password verified at unit level
   (66/66, 7/7) but not through a live interactive GUI session.
3. Minor non-fatal `.!ctkframe.!canvas` Tk focus TclError in stderr
   during window teardown — cosmetic, no functional impact observed.
4. `test_catalog_g351` / `test_update_foundation` sweep failures remain
   attributed to in-flight WIP / environment, unrelated to this build.

---

# ROUND 8 — RELEASE PREPARATION & FINAL POLISH

## R8.1 Reproduceerbare releasebuild — DONE (script), build VERIFIED

`tools/build_release.ps1` rewritten: builds all three specs
(`MarwanaOS`, `MarwanaOS-Updater`, `MarwanaOS-Whiteboard`), copies the
companion exes next to `MarwanaOS.exe`, merges the Whiteboard `_internal`
into the shared one (robocopy /E), ships LICENSE/INSTALL/RELEASE_NOTES,
runs a required-file sanity check and writes `SHA256SUMS.txt`.
Parameters: `-DistPath` (default `dist`; use `dist_phase5` for
verification), `-WorkPath`.

Hardening added after real failures:
- Stale `dist_phase5` cleanup with `attrib -R` + retries (OneDrive sets
  read-only attributes; PyInstaller COLLECT fails on them).
- Pre-build `build\` workdir cleanup with retries (transient
  OneDrive/AV locks caused `PermissionError` on `localpycs`).
- Fixed a PowerShell parsing bug in the docs `Copy-Item` (bare
  `Join-Path` after an array literal).

CI parity: `.github/workflows/release.yml` previously built only the
main + updater specs — released bundles would have lacked
`MarwanaOS-Whiteboard.exe` (silent browser fallback). Added the
Whiteboard spec build + `_internal` merge steps mirroring the script.

Verification build `dist_phase5/MarwanaOS/` produced by the script:

| File | SHA256 |
|---|---|
| MarwanaOS.exe | `155bbbc15d543a46d986a7a0cfb6ebdc3ac2374da4a9cfc905e22d6627ffc55d` |
| MarwanaOS-Updater.exe | `6f37261e1ce90c088b107039766d99ab3388869e961cfe06830063de15a32891` |
| MarwanaOS-Whiteboard.exe | `b3ebd078232f02e661fdc47a1b1220daf86952644c6de0f369a99499d1099a76` |

`SHA256SUMS.txt` written inside the bundle. `dist/` untouched.

## R8.2 Whiteboard host orphan leak — REAL BUG, FIXED

Found during build: **7 orphaned `MarwanaOS-Whiteboard.exe` processes**
accumulated in `dist_phase5` — one per app launch. Root cause:
`apps/whiteboard.py` warms the pywebview host (hidden window) at every
startup and nothing ever terminates it; the host only exits when its
window closes, and a never-shown warmup window stays open forever —
including after the parent dies (even on TerminateProcess).

Fix (`apps/whiteboard_window.py`, host side, ~30 lines): daemon
watchdog thread polls `os.getppid()` every 2 s; when the parent PID is
gone the host calls `os._exit(0)`. psutil fast-path with an
OpenProcess fallback when psutil is absent from the frozen bundle.
No parent-side changes; covers graceful exit, crash and kill.

Status: code fix applied + compiles; packaged re-verification pending
mutex-free window.

## R8.3 `.!ctkframe.!canvas` focus TclError — ROOT CAUSE FOUND, FIXED

stderr evidence (`packaged-smoke-stderr.log`): `Misc.focus` inside an
`after` callback → `TclError: invalid command name
".!ctkframe.!canvas"`. `.!ctkframe.!canvas` is the internal render
canvas of the first CTkFrame on the root (`ui/desktop.py` self.frame).

Mechanism (CustomTkinter internals, `ctk_tk.py`/`ctk_toplevel.py`):
every withdraw→deiconify cycle (titlebar-color update, popup show)
captures `focus_get()` and schedules `after(1|10ms, widget.focus)`.
`focus_get()` is display-wide, so a toplevel can capture a main-window
widget; at teardown that widget is already destroyed → the deferred
`.focus` raises. Pure framework race — not fixable inside CTk without
patching site-packages.

Fix (`main.py`, app side): `MarwanaOS.report_callback_exception`
override — suppresses ONLY `TclError: invalid command name` while
`_shutting_down` is set (set in `shutdown()` and at the top of
`destroy()` for the Alt+F4 path). All other callback exceptions keep
default reporting. No focus behavior changed.

Status: fix applied + compiles; packaged re-verification pending.

## R8.4 Account GUI verify harness — WRITTEN, RUN BLOCKED

`tools/account_gui_verify.py` (new, ~430 lines): drives the packaged
exe through real input — backend health check, palette → My Account,
entry-row pixel detection, eye-toggle reveal/hide via mouse click AND
keyboard Space (login + register tabs), credential typing, login
submit, greeting-with-name check, restart-persistent session restore,
logout. Uses isolated `MARWANAOS_DATA_DIR` profile + local backend.

BLOCKED: `MarwanaOS_SingleInstance` mutex held by running dev instance
(`python main.py`, PID 43360). NOTE: an earlier mutex check used
`ctypes.windll` without `use_last_error` and reported a false FREE —
corrected; the mutex has been held continuously.

## R8.5 Password Field GUI verify — PARTIALLY COVERED by R8.4 harness

The eye-toggle mouse+keyboard checks for Login and Register tabs are
inside `account_gui_verify.py`. Owner Console / admin-login / API-key
field GUI checks still NOT TESTED (unit suite `test_password_field.py`
7/7 covers widget behavior; interactive coverage pending mutex).

## R8.6 Documentation — DONE

- `docs/release_pipeline.md`: Option B rewritten (three-spec table,
  `-DistPath`/`-WorkPath`, Whiteboard deployment note) + new
  **Pre-release checklist** section.
- `INSTALL.md`: build section documents all three exes + `-DistPath`.
- `.github/workflows/release.yml`: Whiteboard spec + merge added (CI
  parity with local script).
- This report: Rounds 8.1–8.6.

## R8.7 Status summary

| Item | Status |
|---|---|
| Reproducible build script (3 specs + merge + SHA256) | PASS (script ran end-to-end minus one-line PS fix, verified manually) |
| CI workflow parity | PASS (edited, not executed — no CI run) |
| Whiteboard orphan fix | FIX APPLIED — packaged verify pending |
| TclError `.!ctkframe.!canvas` fix | FIX APPLIED — packaged verify pending |
| Account Experience GUI verify | BLOCKED (mutex held by dev instance PID 43360) |
| Password Field GUI verify (all screens) | PARTIAL — login/register covered in harness, BLOCKED on mutex; owner/admin/API-key NOT TESTED |
| Packaged smoke on `155bbbc1` | BLOCKED (mutex) |
| dist/ untouched | CONFIRMED |

Verdict carries forward as **RELEASE READY WITH LIMITATIONS** pending
the mutex-free packaged re-verification of `155bbbc1` and the GUI
account/password runs.

---

# ROUND 9 — FINAL RELEASE VERIFICATION

Date: 2026-12-01. Executor: Devin (automated GUI verification, real
input injection via `tools/packaged_smoke.py` helpers). Mutex verified
FREE before starting (`WinDLL(use_last_error=True)` — the reliable
check; earlier `ctypes.windll` false-FREE corrected in R8).

## R9.0 Build identity — IMPORTANT DISCREPANCY

The Round-9 brief cites build `155bbbc1…`. The executables actually
present in `dist_phase5/MarwanaOS/` (mtime 2026-12-01 17:23–17:26,
rebuilt during the preceding work session after `155bbbc1` was
recorded) hash as follows and are internally consistent with the
bundle's own `SHA256SUMS.txt`:

| File | SHA-256 | Size |
|---|---|---|
| MarwanaOS.exe | `557e5d38a73bfa2cd1b9d2fe5146886d026ed6ea4411f302145f12d30299ce5f` | 5,679,222 |
| MarwanaOS-Updater.exe | `ed94c1154576b5957b8a0be6521c985cdf459744577cc5e576ddf45d31cdb83d` | 2,360,047 |
| MarwanaOS-Whiteboard.exe | `236b2a29a93805f536a8725e19e72023bdd2d4b5264ddeb6651cd1731242642b` | 7,817,101 |

**Every Round-9 result below applies to build `557e5d38`, not
`155bbbc1`.** If `155bbbc1` is the intended release artifact it must be
rebuilt/restored and re-verified; the delta between the two builds is
unknown (same source tree, later build inputs).

## R9.1 Packaged smoke — `tools/packaged_smoke.py --exe dist_phase5/MarwanaOS/MarwanaOS.exe --scenario all`

**29 PASS / 0 FAIL / 0 SKIP.** All scenarios: fresh boot, apps
(Calculator, Calendar, Whiteboard launch+close, Notes typing+autosave
verified via `data/notes.json`), widget lifecycle (add, restart
persistence, edit-mode removal), single-instance mutex, graceful
WM_CLOSE exit=0, corrupt-config recovery, Display Guard ×2 with clean
closes. stderr logs: **0 TclError/Traceback lines in all six scenario
profiles.**

NOTE: `packaged_smoke.py`'s `--exe` default still points at
`dist_phase4` — a stale-build footgun; always pass `--exe` explicitly.

## R9.2 Account Experience GUI verification — `tools/account_gui_verify.py`

Real packaged exe + real backend (uvicorn :8000) + isolated
`MARWANAOS_DATA_DIR` profile + real SendInput/mouse injection.
Test user provisioned via API (idempotent; 429-rate-limit fallback
added). **19/19 PASS:**

- Window opens via Command Palette; login fields located; click
  focuses entry; typing reaches email + password fields.
- Eye toggle (mouse click + keyboard Space) verified with pixel-diff
  on login password, register password, register confirm — value and
  cursor retained (widget-level suite covers the rest).
- GUI login → `connected_session.bin` (DPAPI blob) created.
- Full app restart → session blob present → **auto-restore works**;
  greeting re-rendered (weak oracle, aurora animates); profile view
  confirmed via sign-out button detection.
- GUI logout → blob wiped → auth form shown.
- Server-side `logout-all` (POST) → app restart → **revoked session
  correctly drops to auth form; blob deleted** (`blob_gone=True`).

Harness bugs fixed during verification (harness only, no app changes):
tab-click coordinates (fy 0.15 landed above the tab row — the real
cause of earlier "login never submits" failures), submit-button
detection via accent-run scan, sign-out detection via DANGER_SOFT
colour clustering, `logout-all` called as GET → 405 (revocation never
actually ran in earlier attempts), revoked-session race (revoke now
waits for the GUI login blob first), flaky oracles replaced with
deterministic widget/colour detection.

## R9.3 Password Field GUI verification — `tools/password_gui_verify.py` (new)

**6/6 PASS** on the packaged build, real mouse + keyboard:

- Owner Console gate passphrase (3rd #0D1724 entry row; eye icon
  located by stroke-pixel clustering): reveal/hide/re-reveal diffs
  0.0328/0.0317/0.0317.
- Settings → AI & chat page → API-key field (#343638 entry, located
  after paged-nav click + Tk-focus click + mouse-wheel scroll):
  diffs 0.0309/0.0297/0.0297.
- Login/Register coverage lives in `account_gui_verify.py` (R9.2).
- Admin-login and Owner-Console change-password fields use the same
  `password_entry` widget but sit behind owner authentication —
  **NOT TESTED interactively** (unit suite `test_password_field.py`
  7/7 covers the widget contract).

## R9.4 Whiteboard parent watchdog — VERIFIED

During verification a `MarwanaOS-Whiteboard.exe` warmup host (PID
34708) ran as a child of the live `MarwanaOS.exe` — correctly NOT
killed while the parent lived. After the parent exited, a process
sweep showed **zero MarwanaOS/Whiteboard processes** — no orphans.
The Round-8 watchdog fix works in the packaged build.

## R9.5 Shutdown TclError — honest verdict

- `.!ctkframe.!canvas` deferred-focus TclError: **absent from all
  packaged smoke stderr logs** (6/6 profiles clean). Cannot prove
  "prevented" vs "filtered" — the Round-8 handler suppresses only
  that signature during shutdown; absence is consistent with either.
  Reported as: not reproduced; suppression in place; underlying CTk
  race remains a framework issue.
- **NEW defect found** (different signature):
  `._done → _busy(False) → submit_btn.configure` raised
  `TclError: invalid command name "…ctkbutton.!label"` when the
  account window closed while a login/register request was in
  flight (observed twice in the GUI-verify stderr log). Genuine
  robustness bug — correctly NOT suppressed by the narrow handler.
  **FIXED in source**: `submit_btn.winfo_exists()` guard in
  `ui/account_window.py::_done` (same convention as the existing
  `avail_lbl.winfo_exists()` check). `test_connected.py` 66/66 after
  fix. The verified exe `557e5d38` predates this fix — cosmetic,
  non-fatal, rare path; lands in the next build.

## R9.6 Integrity

- `dist/` untouched: `dist/MarwanaOS/MarwanaOS.exe` still
  7,307,344 B / `3a8ba77c…` (user's own build).
- No commits, no pushes; all WIP preserved.
- Test artefacts: `tools/account_gui_verify.py`,
  `tools/password_gui_verify.py` (new, kept); scratch `_diag_*.py`
  removed.

## R9.7 Round-9 status table

| Check | Status |
|---|---|
| Packaged smoke `--scenario all` | PASS 29/0/0 |
| Account GUI: login/persist/restore/greeting/logout/revoked | PASS 19/19 |
| Password GUI: login/register/owner-gate/api-key | PASS (mouse+keyboard) |
| Password GUI: admin-login/change-password | NOT TESTED (behind owner auth; same widget, unit-covered) |
| Whiteboard watchdog / orphans | PASS |
| `.!ctkframe.!canvas` TclError | NOT REPRODUCED in packaged runs (suppression active; prevention unproven) |
| Account `_done` TclError (new find) | FAIL on `557e5d38` → FIXED in source, pending next build |
| Build = cited `155bbbc1` | MISMATCH — verified `557e5d38` instead |

## R9.8 Verdict

**RELEASE READY WITH LIMITATIONS** — for build `557e5d38`:

1. The artifact verified is NOT the `155bbbc1` cited in the brief;
   confirm which build is the release candidate (rebuild+reverify if
   `155bbbc1` is required).
2. One cosmetic stderr TclError fixed in source only — include in the
   next build.
3. Admin-login/change-password eye toggles verified at widget level
   only.
4. Whiteboard companion exe must ship alongside (build script + CI
   already handle this).

---

# ROUND 10 — RELEASE CANDIDATE FREEZE & FINAL PATCH VERIFICATION

Date: 2026-12-01. Executor: Devin. Mutex verified FREE before build and
before every packaged run (`WinDLL(use_last_error=True)`). Machine:
Galaxy Book4 Edge (only test machine used).

## R10.0 Round-9 evidence — bound to `557e5d38` only

All Round-9 results (smoke 29/0/0, account GUI 19/19, password GUI
6/6, watchdog PASS) remain attributed **exclusively** to
`dist_phase5/MarwanaOS/MarwanaOS.exe` = `557e5d38…`. They are NOT
claimed for the Round-10 build; Round-10 results below were produced
independently on the new artifact.

## R10.1 Login-close fix — verified + regression test added

Fix under test: `ui/account_window.py::_done` guard
`if not submit_btn.winfo_exists(): return` (added after R9.5).

- Guard confirmed correct and minimal: it protects `_busy(False)` →
  `submit_btn.configure` when the auth view was destroyed by a
  concurrent `_render` (auth-state listener) or by window close.
- `_post()` already no-ops on destroyed windows; `_bind_auth_state`
  removes its listener on `<Destroy>`; login/register/logout code
  paths untouched — `test_connected.py` still 66/66.
- **New regression test** `tools/test_account_window_close.py`
  (2 tests, auto-discovered by `run_tests.py` sweep):
  1. `test_done_callback_survives_render_race` — fake login flips
     session + notifies BEFORE returning, queueing `_render` ahead of
     `_done` (the exact R9 race).
  2. `test_done_callback_survives_window_close` — window destroyed
     while login request is in flight.
  Both drive the real Tk `mainloop` via `after()` chains (required:
  the worker thread reads entry values via Tk calls, which only
  succeed while the main thread is inside the Tcl loop).
- **Negative verification**: with the guard temporarily removed, the
  test reproduces the *exact* Round-9 TclError
  (`invalid command name "…ctkbutton.!label"`) — proving the test
  exercises the real defect path. Guard restored; 2/2 PASS.
- Harness note: `event_generate` does not deliver `<Return>`/mouse
  bindings to CTk widgets in this Tk build — submit is triggered via
  the button's `invoke()` (same `_submit` code path).

## R10.2 New isolated release build — `dist_phase5/RC10/`

Built via `tools/build_release.ps1` (all three specs + exe/`_internal`
merge + docs + `SHA256SUMS.txt`). `dist/` untouched
(`MarwanaOS.exe` still `3a8ba77c…`, 7,307,344 B). No commits/pushes.

Build-path note: `-DistPath dist_phase5\RC10` passed through bash lost
its backslash (`dist_phase5RC10`); the finished tree was moved to
`dist_phase5/RC10/` unchanged and all hashes re-verified post-move.
Use forward slashes or quote the path in future invocations.

| File | SHA-256 (full) |
|---|---|
| MarwanaOS.exe | `d40f9566b81cc8666fcdfb616de97a0c357230647f76f095051b76f80557a6db` |
| MarwanaOS-Updater.exe | `c1ccfd76ce587928d7d2ab637dcdeee9e1ddf340c382a0c3611474e56d35331b` |
| MarwanaOS-Whiteboard.exe | `0097ddf0f6f37cdcec1833dd4285bba5b95dd861d231ee11b4ace670901bf90a` |

Hashes match `SHA256SUMS.txt` in the bundle (verified via
`Get-FileHash` after all merge steps). All three executables present.

Fixes included in this build vs `557e5d38`: the `_done`
`winfo_exists` guard (R9.5 defect). No other app-code changes since.

## R10.3 Targeted verification on `d40f9566`

| Check | Command / method | Result |
|---|---|---|
| Login-close regression | `tools/test_account_window_close.py` | PASS 2/2 |
| Account unit suite | `tools/test_connected.py` | PASS 66/66 |
| Password-field unit suite | `tools/test_password_field.py` | PASS 7/7 |
| Packaged smoke | `packaged_smoke.py --scenario all --exe dist_phase5/RC10/MarwanaOS/MarwanaOS.exe` | PASS 29/0/0 |
| Account GUI | `MARWANAOS_EXE=…RC10… account_gui_verify.py` | PASS 19/19 (see note) |
| Password GUI | `MARWANAOS_EXE=…RC10… password_gui_verify.py` | PASS 6/6 |

Account-GUI note: first run scored 18/19 — the revoked-session oracle
(`frac_diff < 0.02` vs the animated auth-form baseline) timed out once
while `blob_gone=True` proved the session was correctly dropped; an
immediate full rerun passed 19/19. Classified as harness-oracle flake
(aurora animation), not an app defect — session revocation, blob
deletion and auth-form restore all verified.

`account_gui_verify.py` / `password_gui_verify.py` now honour the
`MARWANAOS_EXE` env var (default unchanged: `dist_phase5/MarwanaOS`).

## R10.4 Hygiene checks

- Orphan processes: `tasklist` sweep after all runs — **zero**
  MarwanaOS/Whiteboard/Updater processes; Whiteboard watchdog clean.
- TclErrors: grep over every packaged log produced during Round 10
  (6 smoke profiles + 2 account-verify profiles + password-verify
  profile) — **0** `TclError`/`Traceback`/`invalid command` lines.
  The `ctkbutton.!label` defect is gone in this build.
- Account persistence across real GUI restart: PASS (blob → restore →
  greeting/profile → logout → revoked-session drop), same as R9.
- Secrets: no passwords/tokens written to report or logs (verified by
  inspection of harness output; DPAPI blob only).

## R10.5 Limitations (carried forward, unchanged)

1. Admin-login and Owner-Console change-password eye toggles verified
   at widget level only (behind owner authentication) — same
   `password_entry` implementation as the GUI-verified fields.
2. `.!ctkframe.!canvas` shutdown TclError: absent from all packaged
   logs again; the narrow shutdown filter remains a filter, not a fix
   for the underlying CTk deferred-focus race.
3. `dist_phase5/MarwanaOS/` (build `557e5d38`) retained as Round-9
   evidence; `dist_phase5/RC10/` is the current release candidate.
4. Revoked-session GUI oracle is timing-sensitive (documented above).

## R10.6 Verdict

**RELEASE READY WITH LIMITATIONS** — for build `d40f9566` in
`dist_phase5/RC10/MarwanaOS/`:

- The Round-9 login-close defect is fixed in source, covered by a
  regression test that provably reproduces the original TclError, and
  the fix is packaged and verified in the new isolated build.
- All required packaged checks pass on the exact RC artifact: smoke
  29/0/0, account GUI 19/19, password GUI 6/6, zero orphans, zero
  TclErrors, `dist/` untouched.
- Remaining limitations are the documented non-critical items in
  R10.5 — none blocking.

---

# ROUND 12 — ADMINISTRATOR GUI & RC11 FINAL VERIFICATION

## R12.0 Mutex / environment gate

- First Phase-1 check: `MarwanaOS_SingleInstance` still HELD —
  `dist\MarwanaOS\MarwanaOS.exe` (PID 10244) was still running despite
  the user's close request. All GUI work stayed blocked; no processes
  were touched.
- After user confirmed closure: mutex re-check returned FREE
  (last-error 0), zero MarwanaOS processes. GUI verification proceeded.

## R12.1 Administrator Sign-In — real GUI verification

New harness `tools/admin_login_gui_verify.py`: provisions a throwaway
Owner on an isolated `MARWANAOS_DATA_DIR` profile via
`owner_auth_service` (same code path as the provisioning CLI), launches
the real app, opens Owner Console via the Command Palette, authenticates
the gate, opens the Accounts tab and drives the admin sign-in form with
real SendInput-level keyboard/mouse injection. Supports `MARWANAOS_EXE`
for packaged builds.

Display oracle for the `show='0'` bug: typing `admin@example.com` vs
`0`*17 — masked-as-`0` would render pixel-identical shots; real text
differs measurably. The same trick verifies the password field stays
masked (glyph-uniformity check: N identical bullet clusters).

Results — **dev source (`python main.py`): 10/10 PASS**
(email real text, Backspace/Delete/Ctrl+A/Ctrl+V exercised, Tab nav,
focus loss/refocus, password masked, no `0` glyphs anywhere).

Results — **packaged RC11 exe: 9/10 PASS**; the single FAIL is a harness
artifact, not an app defect: the password glyph-uniformity check lost
track of which detected row band was the password holder after Tab
navigation (final-state pixel analysis of the same run confirms the
password row renders uniform bullet clusters while the email row shows
`admin@example.com` verbatim; the widget test asserts `show='•'`).

Harness defects fixed during bring-up (not app bugs): venv launcher
spawns the real interpreter as a child PID (window matching now uses
the child pid); `Ctrl+A` is not reliably bound in CTkEntry (clear uses
deterministic Backspace); sidebar tab geometry corrected (50 px pitch,
not window-relative); palette launch retry added.

## R12.2 Release pipeline — `-DistPath` validation (Medium finding fixed)

`tools/build_release.ps1` now normalises `-DistPath` to an absolute
path BEFORE any build/delete step:

- empty/whitespace → hard error
- relative paths must stay inside the repo (`..` escape → error)
- repo root, filesystem roots → error
- explicit `-DistPath dist` → error ("protected release dir"); only the
  default invocation may write `dist\`
- `--distpath` passed to PyInstaller is the resolved absolute path —
  no silent transformations
- new `-ValidateOnly` switch runs validation only

`tools/test_build_release_distpath.py` — **9/9 PASS** (relative,
absolute, spaces, `..`, empty, repo root, `C:\`, explicit `dist`,
default `dist`).

## R12.3 RC11-blocking defect found & fixed — lazy-import bundling

First RC11 packaged smoke: **6 FAIL** — every palette app launch died
with `ModuleNotFoundError: No module named 'apps.display_guard'`
(packaged-smoke stderr log). Root cause: `core/app_registry.py::_lazy`
resolves app modules via `importlib.import_module()` — invisible to
PyInstaller's static analysis. Only 6 `apps.*` modules reached the PYZ
(those pulled in by unrelated static imports); `ui.*` lazy entries
(owner console, account window, …) were likewise at risk.

Introduced by the in-progress `_lazy` refactor (RC10 predates it —
RC10's 29/0/0 smoke proves the modules were bundled then).

Fix: `MarwanaOS.spec` hiddenimports now include
`collect_submodules('apps') + collect_submodules('ui')` (26 + 41
modules; `compileall` clean). Rebuilt RC11 → PYZ now contains all 23
app modules incl. `display_guard`, `calculator`, `whiteboard_window`.

This is the most important Round-12 finding: without it RC11 would
have shipped with every palette-launched app broken.

## R12.4 RC11 build — `dist_phase5/RC11/MarwanaOS/`

Built exclusively via `tools/build_release.ps1 -DistPath
dist_phase5/RC11` (forward slashes — the new validation accepts them).
`build_arm64_release.py` NOT used. `dist/` and `dist_phase5/RC10/`
untouched.

Final SHA-256 (verified against `SHA256SUMS.txt` after merge):

| Exe | SHA-256 |
|---|---|
| MarwanaOS.exe | `2ac6847fb867b093561dc380cadfb1fa06f1572f230265ef84967ed50404d981` |
| MarwanaOS-Updater.exe | `718dd48dee1c4e93fa00f412ce40d25f0d9c087a26ba76a15cfd0a7a9ee55ca5` |
| MarwanaOS-Whiteboard.exe | `c40e6e222d6f150e349acdcfcf4cb730223bc06f17bc334cf26a69ac59940bde` |

Required-file check passed inside the script; `_internal` contains
`locales`, `webview`, `whiteboard`, docs (`LICENSE`, `INSTALL.md`,
`RELEASE_NOTES.md`) ship next to the exe.

## R12.5 Verification totals on RC11 (`2ac6847f`)

| Check | Result |
|---|---|
| `test_admin_login_email.py` | PASS 2/2 |
| `test_account_window_close.py` | PASS 2/2 |
| `test_password_field.py` | PASS 7/7 |
| `test_build_release_distpath.py` | PASS 9/9 |
| `test_connected.py` | PASS 66/66 |
| `packaged_smoke --scenario all --exe RC11` | PASS 29/0/0 |
| `account_gui_verify` (MARWANAOS_EXE=RC11) | PASS 19/19 (1st run 18/19 — same documented revoked-session oracle flake as RC10; immediate rerun 19/19, `blob_gone=True` both runs) |
| `password_gui_verify` (MARWANAOS_EXE=RC11) | PASS 6/6 |
| `admin_login_gui_verify` (MARWANAOS_EXE=RC11) | PASS 9/10 — single FAIL is a harness row-detection artifact; password masking independently confirmed (see R12.1) |
| Orphan processes after all runs | 0 |
| Account persistence / logout / session revoke | PASS (inside account_gui_verify) |
| Whiteboard launch + clean close | PASS (inside packaged smoke) |

## R12.6 Files changed in Round 12

- `ui/owner_accounts.py` — admin-login email `show` `False`→`None`
  (Round-11 fix, now packaged in RC11)
- `tools/test_admin_login_email.py` — new regression test (2 tests)
- `tools/admin_login_gui_verify.py` — new real-GUI harness
- `tools/build_release.ps1` — `-DistPath` validation + `-ValidateOnly`
- `tools/test_build_release_distpath.py` — new (9 tests)
- `MarwanaOS.spec` — `collect_submodules('apps')+('ui')` hiddenimports
- `main.py` — shutdown-filter docstring corrected (matches actual
  `startswith("focus")` behaviour)
- `docs/release_pipeline.md` — 3 specs, `--exe` requirement,
  `build_arm64_release.py` warning, `-DistPath` rules
- `.github/workflows/release.yml` — exe-level `SHA256SUMS.txt` step

No commits, pushes or tags. User WIP untouched.

## R12.7 Remaining observations (non-blocking)

1. `ui/toast.py` (heavy WIP): a broadcast arriving during shutdown
   produced `TclError: can't invoke "bind" command: application has
   been destroyed` in the lifecycle scenario's stderr — a teardown
   race in `_do_show`/`ToastCard`, not covered by the focus filter.
   Cosmetic (stderr noise during exit); recommend a guard in a later
   round.
2. Tk prints raw `invalid command name "<id>after_script"` lines for
   pending `after` callbacks at interpreter teardown — Tk-level noise
   the Python callback filter cannot see. Same benign class as the
   filtered CTk focus race.
3. Admin GUI password-uniformity check is harness-fragile (row-band
   detection after Tab nav); masking itself verified by widget test,
   dev-run 10/10 and final-state pixel analysis.
4. Revoked-session GUI oracle remains timing-sensitive (documented
   since RC10).

## R12.8 Verdict

**RELEASE READY WITH LIMITATIONS** — for build `2ac6847f` in
`dist_phase5/RC11/MarwanaOS/`:

- The Administrator Sign-In `show='0'` defect is fixed in source,
  covered by widget regression tests, and verified in the real GUI on
  BOTH dev source (10/10) and the packaged RC11 exe — e-mail input
  renders real characters, never `0`.
- A release-blocking packaging regression (lazy `import_module`
  invisible to PyInstaller) was found by the packaged smoke, root-
  caused, fixed in the spec and re-verified: 29/0/0.
- All required checks pass on the exact RC artifact; `dist/` and RC10
  untouched; no commits made.
- Limitations: items in R12.7 — none blocking.

Source-tested vs GUI-tested vs packaged-verified distinction:
source/widget tests cover the auth and field logic; the real-GUI pass
covers the admin sign-in form end-to-end on dev AND packaged builds;
packaged smoke + account/password GUI cover the shipped exe lifecycle.

---

# Round 13 — Final Release Hardening

## R13.1 RC11 baseline

`dist_phase5/RC11/MarwanaOS/` verified unchanged since Round 12 —
all three executables present, `_internal` intact, `SHA256SUMS.txt`
correct, all hashes match:

| Exe | SHA-256 |
|---|---|
| MarwanaOS.exe | `2ac6847fb867b093561dc380cadfb1fa06f1572f230265ef84967ed50404d981` |
| MarwanaOS-Updater.exe | `718dd48dee1c4e93fa00f412ce40d25f0d9c087a26ba76a15cfd0a7a9ee55ca5` |
| MarwanaOS-Whiteboard.exe | `c40e6e222d6f150e349acdcfcf4cb730223bc06f17bc334cf26a69ac59940bde` |

## R13.2 Toast shutdown-race — root cause & fix

Root cause: `ToastManager.show_toast` checked `root.winfo_exists()`
at call time, then deferred widget construction via
`root.after(0, _do_show)`. A broadcast landing during shutdown could
have `_do_show` execute after the root was destroyed (or while
`_shutting_down` was already set), so `ToastCard` → `CTkToplevel`
raised `TclError: can't invoke "bind" command: application has been
destroyed` — the stderr traceback seen in Round 12 packaged logs.

Fix (`ui/toast.py::_do_show`, +14 lines): a liveness probe
(`winfo_exists()` inside try/except) plus a `_shutting_down` check at
the top of the deferred callback — targeted, no broad exception
suppression, no architecture change. Notifications during normal
operation are unaffected; broadcasts during teardown are dropped
(no toast is wanted on a dying window anyway).

New regression suite `tools/test_toast_shutdown.py` — **6/6 PASS**:
normal show, shutdown-flag suppression, destroy-before-deferred-fire
race, multiple toasts + dismiss, listener unregister, repeated
show/dismiss cycles. Negative check confirmed the pre-fix code path
fails to construct widgets on a dead root (Tk reports the dead
after-script); the guard makes `_do_show` a clean no-op.

## R13.3 Tk `after` teardown noise — disposition

The `invalid command name "<id>check_dpi_scaling"` /
`_windows_set_titlebar_icon` / `watch_iconic_state` /
`focus_set` / `update` / `quit` lines are printed by Tcl itself for
pending `after` events still queued when the interpreter tears down.
Investigation: every app-owned `after` job in the codebase already has
explicit `after_cancel` lifecycle handling (30 cancel sites across
`main.py`, `ui/*`, `apps/*`, `core/window_manager.py`). The remaining
noise originates inside **customtkinter's own** internal `after`
registrations (DPI-scaling watcher, titlebar helpers, etc.) which we
do not own and cannot cancel without forking/patching CTk.

Disposition: **shutdown-only stderr noise, zero functional impact** —
Tk-level messages invisible to `report_callback_exception`, no widget
access, no user-visible effect, no effect on normal operation. Per the
no-broad-suppression rule, no global filter was added. Severity:
Informational. Not release-blocking.

## R13.4 Administrator GUI harness — 9/10 resolved

The Round-12 packaged run's single FAIL was a harness row-detection
artifact (transient band-miss after Tab navigation), not an
application or oracle failure. Independent re-run on the exact RC11
binary (`MARWANAOS_EXE` → `dist_phase5/RC11/MarwanaOS/MarwanaOS.exe`):
**10/10 PASS** — email real-text diff=0.1218, paste diff=0.0561,
password masking confirmed (11 bullet clusters), focus-loss stable.
The oracle was not modified; the flake did not reproduce.

## R13.5 Files changed in Round 13

- `ui/toast.py` — liveness + `_shutting_down` guard in `_do_show`.
- `tools/test_toast_shutdown.py` — new, 6 tests.
- `docs/connected/PHASE_V_CLOSURE_REPORT.md` — this section.

## R13.6 Test totals (Round 13)

| Suite | Result |
|---|---|
| `test_toast_shutdown.py` (new) | 6/6 |
| `test_admin_login_email` + `test_account_window_close` + `test_password_field` | 11/11 |
| `test_build_release_distpath` | 9/9 |
| `test_connected` | 66/66 |
| Admin GUI dev source | 10/10 |
| Admin GUI packaged RC11 | 10/10 |
| Packaged smoke RC11 (`--scenario all`) | 29/0/0 |
| Orphan processes after all runs | 0 |

## R13.7 RC11 vs source divergence

RC11 binary was built BEFORE the `ui/toast.py` guard. The shipped exe
still contains the shutdown-race (stderr TclError noise only — the
guard prevents a cosmetic stderr line during exit, no data loss, no
crash, no functional defect). Source and RC11 therefore differ by
exactly one defensive guard.

**A new build (RC12) is NOT strictly required** for release: the
remaining defect in RC11 is stderr noise during process exit with zero
user impact. However, if a rebuild is ever made for other reasons, the
toast guard ships with it. Decision deferred to the user.

## R13.8 Verdict

**RELEASE READY WITH LIMITATIONS** — RC11 (`2ac6847f`) remains a valid
release candidate:

- Toast race: fixed in source + regression-tested; residual impact on
  the shipped binary is stderr noise at exit only (Low, cosmetic,
  non-blocking).
- Tk `after` teardown lines: informational, CTk-internal, non-blocking.
- Admin GUI harness flake: resolved — 10/10 on the exact RC11 binary.
- All regression suites green; zero orphans; `dist/`, RC10, and all
  WIP untouched; no commits.

STOP: awaiting explicit user decision on release / optional RC12.
