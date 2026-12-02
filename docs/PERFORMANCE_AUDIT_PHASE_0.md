# MARWANAOS — FASE 0: COMPLETE PERFORMANCE, BUG & ANIMATION AUDIT

**Date:** 2026-12-02
**Scope:** Full repository audit — `main.py`, `core/`, `apps/`, `ui/`, `updater/`, plus runtime process inspection on the dev machine.
**Method:** Static code analysis + live process inspection (`Get-Process`, `Win32_Process`). No production code was modified. No benchmarks were run on the Galaxy Book4 Edge; all CPU/GPU/RAM figures below are either **measured** (process list) or explicitly marked **estimated/theoretical**.

---

## A. Executive Summary

MarwanaOS is architecturally more disciplined than most Tkinter shells: the animation layer is deliberately cheap (geometry-only slides, cancellable tweens), network calls are threaded, file reads are mtime-cached, and the boot video pipeline is genuinely well-engineered (bounded queue, background decode, cleanup).

The real resource problems are concentrated in **process lifecycle, not rendering**:

1. **The Whiteboard pywebview host leaks.** Measured on this machine: **17 orphaned `apps.whiteboard_window` processes** from previous runs are still alive (~25 MB each ≈ **~425 MB of Python alone**, before counting their WebView2 children). The child's parent-watchdog is demonstrably failing. A single boot also spawns a hidden WebView2 instance that lives for the entire session even if the user never opens the whiteboard.
2. **A full uvicorn backend is spawned at every dev boot** (`backend_host.warm_start`), another ~70 MB+ permanent child process.
3. **All ~25 app modules are imported eagerly at startup** inside `AppRegistry.__init__` — including `psutil`, `PIL`, the entire Connected UI stack — on the UI thread.
4. **Corrupt `marwanaos.json` is never healed**: every `load_config()` call re-parses the broken file, logs an error, and silently returns defaults — settings are effectively dead until manual repair, and the log fills with repeated errors.

Animation-wise the codebase is in good shape; the few heavy paths (boot video, wallpaper recomposites, alpha fades) are bounded and mostly one-time. The steady-state idle cost is a set of small `after()` polls (500 ms–60 s) that are individually LIGHT but collectively unnecessary in a few places (notably the 1-second taskbar relayout and the 500 ms iconic watchdog, both of which could be event-driven).

**Bottom line:** the biggest wins are not micro-optimizations — they are *not starting things until needed* and *killing the orphan leak*.

---

## B. Critical Findings

### B1 — Orphaned whiteboard host processes accumulate forever — **P0**

- **Files:** `apps/whiteboard.py:198-206` (`warmup`), `apps/whiteboard_window.py:137-161` (`_parent_watchdog`), `main.py:71-74` (warmup call at every boot).
- **Evidence (measured, this machine, 2026-12-02):**
  - `Get-CimInstance Win32_Process` shows **17 live `python -m apps.whiteboard_window` processes** started between 09:52 and 13:33 across multiple MarwanaOS sessions — none killed when their parent exited.
  - Combined Python RSS of those orphans: roughly **400–450 MB** (each ~10–26 MB in the listing; the newest shows 140 MB).
  - System-wide `msedgewebview2` processes: **130 processes ≈ 1 192 MB** total working set. Not all are attributable to MarwanaOS (Teams/Widgets also use WebView2), but 17 hidden whiteboard hosts each holding a WebView2 instance is the dominant local contributor.
- **Root cause:** `apps/whiteboard_window.py:144-150` — the watchdog does `ppid = os.getppid()` once, then every 2 s checks `psutil.pid_exists(ppid)`. On Windows this fails in (at least) two ways:
  1. **PID reuse** — after the parent dies, Windows recycles PIDs quickly; `pid_exists(ppid)` then reports a *different* live process and the orphan never exits.
  2. The parent (`apps.whiteboard._proc`) is never explicitly killed on MarwanaOS shutdown (`main.py:destroy()` does not terminate it), so the child relies *solely* on the fragile self-watchdog.
- **Impact:** unbounded RAM/process growth across reboots of the shell; each orphan also keeps an HTTP server thread and a loaded webapp.
- **Recommended fix (Phase 1):** (a) have the parent kill `_proc` in `destroy()`/shutdown path; (b) make the watchdog robust — e.g. `OpenProcess(SYNCHRONIZE)` + `WaitForSingleObject` on the parent handle instead of PID polling, or pass a job-object/parent-death signal; (c) lazy-start the host on first `open_whiteboard()` instead of boot warmup (see G).
- **Verification:** launch → close MarwanaOS → assert zero `apps.whiteboard_window` processes remain; repeat 3×.

### B2 — Corrupt `marwanaos.json` is never repaired; every `load_config()` re-parses it — **P1**

- **File:** `core/config.py:168-206` (`load_config`).
- **Evidence:** production log shows repeated `Config load error: Expecting property name enclosed in double quotes`, plus `config root is not a JSON object` / `'int' object is not iterable` variants.
- **Mechanism:** on parse failure the function logs at ERROR, returns `copy.deepcopy(DEFAULT_CONFIG)`, and deliberately does **not** update `_cached_config`/`_cached_mtime_ns` — so *every subsequent call* stats + re-reads + re-parses + re-logs the corrupt file. `load_config()` is called from dozens of hot paths (every `motion._settings()`, widget tick helpers, registry launch, taskbar style, etc.).
- **Impact:** (a) log spam; (b) **all user settings silently revert to defaults** while the file is corrupt — the user experiences "settings don't save" with no visible error; (c) wasted disk I/O per call.
- **Recommended fix:** on parse failure, quarantine the file once (`marwanaos.corrupt-<ts>.json` — a `marwanaos.pre-import.json` backup mechanism already exists in `apps/settings.py`), keep serving the last-good `_cached_config` (or defaults), and surface a one-time notification. Do not re-parse on every call.
- **Risk:** low — write path already atomic (`core/storage.py:81`).

### B3 — Eager import of all ~25 apps at startup — **P1**

- **File:** `core/app_registry.py:23-50` — every `from apps.* import open_*` and `from ui.* import open_*` runs inside `AppRegistry.__init__`, which runs inside `MarwanaOS.__init__` → `create_desktop` on the **UI thread** during `start_desktop`.
- **What gets pulled in eagerly:** `apps.display_guard` & `apps.task_manager` → `psutil`; `apps.settings` → `PIL.Image`; `apps.marwana_chat` (4 121 lines) → `core.ai_lab`, `core.chat_sessions`, `ui.chat_formatting`; all `ui.owner_*`/`ui.account_window`/Connected windows; `apps.whiteboard` → `http.server`, `webbrowser`.
- **Impact:** hundreds of ms of import time on the Snapdragon X (module exec + PIL/psutil init) *before the desktop is usable*, plus permanent module memory for apps that may never be opened. Estimated, not measured — Phase 1 should time `start_desktop` with `python -X importtime`.
- **Recommended fix:** keep the `AppDefinition` table but store lazy thunks — e.g. `command=lambda app: _import_and_call("apps.marwana_chat", "open_marwana_chat", app)` — deferring each module import to first launch. `open_command_palette`/`registry.launch` already funnel through `definition.command`, so the change is localized.
- **Risk:** low-medium — must preserve `requires_authentication`/`fullscreen_start` flags (they live on the dataclass, unaffected).

### B4 — Local uvicorn backend spawned at every dev boot — **P1 (dev topology)**

- **Files:** `core/connected/backend_host.py:211-219` (`warm_start`), `main.py:742-748`.
- **Evidence (measured):** `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` running as a `.venv` child process, ~13 MB in the current listing (grows with app state; FastAPI apps typically settle 50–150 MB — **estimated**).
- **Behavior:** correct by design for local development (the Connected login screen needs the API), and it correctly no-ops for remote URLs/packaged builds/tests. But in dev it is a *permanent* child process even when the user never signs in.
- **Recommended fix:** defer `warm_start()` until the first Connected feature is actually invoked (account window, chat, notifications inbox), or make it opt-in via config (`connected.auto_start_backend`). The `ensure_ready` path is already lazy-safe.
- **Risk:** low — `ensure_ready` is idempotent; callers already handle "starting"/"unavailable".

---

## C. Animation Performance

Classification: **LIGHT** ≈ negligible · **MODERATE** ≈ noticeable but acceptable · **HEAVY** ≈ unnecessarily expensive · **CRITICAL** ≈ can cause stalls/instability. "Measured" vs "theoretical" is marked per item.

| # | Animation / effect | Implementation | Update rate | Class | Notes |
|---|---|---|---|---|---|
| C1 | Panel open/close (Start Menu, Quick Settings, Notification Center, Window Overview, command palette) | `ui/motion.py` `slide_rise`/`slide_drop`/`slide_fade_in` — pure `geometry()` moves, no `-alpha` | ~5–10 steps × 16–22 ms, once per open/close | **LIGHT** | Deliberately avoids alpha (comment at `motion.py:167-170` documents why). No cancellation, but ticks guard `winfo_exists()` — a closed panel wastes ≤5 idle callbacks. Fine. |
| C2 | Hover color tweens (all buttons/cards) | `ui/design.py:430` `animated_hover` — 6-step `#RRGGBB` lerp via `configure(fg_color=)` | 6 × 22 ms per hover | **LIGHT** | Re-tweens from current color; cancel-on-reverse is correct. |
| C3 | Window open fade-in | `core/window_manager.py:636-649` via `AnimationEngine` — `-alpha` 0→1 | 12 steps × ~16 ms | **MODERATE** | `-alpha` forces layered-window repaints; code comments elsewhere call this "expensive on weak GPUs". One-shot per window open, acceptable; could reuse `slide_rise` for consistency. |
| C4 | Boot signature animation | `ui/boot_controller.py` + `boot_video.py` + `boot_renderer.py` | ~30 fps canvas for ~8 s, once per boot | **HEAVY (bounded)** | Decode thread + bounded 12-frame queue + persistent canvas items + full cleanup — genuinely good engineering. CPU decode (PyAV/ffmpeg, software) is the heavy part; GPU decode not used (**theoretical**: on Adreno X1 a hardware path could help, but boot-only → low priority). |
| C5 | Greeting entrance | `ui/desktop.py:510-523` — 10 recomposites of the **full wallpaper** (PIL copy + text + ambient + `CTkImage`) | 10 × 18 ms after boot | **MODERATE (one-time)** | Each step re-runs `_compose_wallpaper` = full-screen PIL ops. Could bake once and slide a label instead — but labels can't be transparent over the image (documented constraint). Acceptable. |
| C6 | Ambient Light overlay | `ui/ambient_light.py` — cached RGBA render, static | once per (size, style, intensity, accent) | **LIGHT at runtime / MODERATE one-time** | `_render` calls `lum.point(lambda …)` **per channel per pixel** and `_tint(accent)` is recomputed *inside* the per-pixel lambda (lines 181-184) — ~4×W×H redundant tuple builds on first render. Cache limit 10 × ~8 MB RGBA ≈ up to ~80 MB worst case (**theoretical**, quantized keys make full churn unlikely). |
| C7 | Widget tick loop | `ui/desktop_widgets.py:227-240` — single `after(1000)` loop; per-widget period gating (`count % period`) | 1 Hz dispatch, renders only on period | **LIGHT** | Well-designed: clock 1 s, agenda 60 s, notifications 30 s, system 5 s, quick-notes 15 s, classroom timer 1 s. System widget calls `psutil.cpu_percent(interval=None)` — non-blocking. |
| C8 | Desktop clock + battery | `ui/desktop.py:811-835` `_tick_clock` | 15 s | **LIGHT–MODERATE** | `psutil.sensors_battery()` on the UI thread every 15 s — a WMI-backed call that can take tens of ms on Windows (**theoretical** hitch; small). |
| C9 | Acrylic taskbar relayout | `ui/desktop.py:1556-1650` `_layout_taskbar` | every frame `<Configure>` **+ new 1 s self-rescheduling job** | **MODERATE** | Each call runs `primary_monitor_geometry` (Win32), `set_physical_geometry` (up to 3× `geometry()`+`update_idletasks()`+`GetWindowRect`, `glass.py:573-616`), `apply_round_region` (`SetWindowRgn`), and possibly `_own_taskbar_to_desktop`. Constant 1 Hz churn of window-region + geometry calls forever; on auto-hide taskbars it exists to track work-area changes — see I-3 for an event-driven alternative (display-guard topology events already exist). |
| C10 | Boot-time window fade + taskbar re-raise | `main.py`, `desktop.py:627` | one-shot | **LIGHT** | Fine. |
| C11 | Toast notifications | `ui/toast.py:256-382` | progress tick ~100 ms while visible; `_animate_out` is instant (comment: "animated exits stutter on this hardware") | **LIGHT** | Already optimized for the target hardware. |
| C12 | Chat / AI streaming | `apps/marwana_chat.py:2467-2517`, `apps/marwana_ai.py:326` | `Queue.get_nowait` drain + `after(30)` poll **only while streaming** | **LIGHT** | Correct pattern; polling stops when done. |
| C13 | Terminal | `apps/terminal.py:108-129` | `after(60)` poll **only while a command runs** | **LIGHT** | Correct. |
| C14 | System Monitor / Task Manager apps | `apps/system_monitor.py:111` (1 s), `apps/task_manager.py:83-84` (5 s) | only while the app window is open | **LIGHT** | App-scoped, dies with window. |
| C15 | Whiteboard webapp pending-poll | `whiteboard_window.py:10-11` docstring + `whiteboard/app/src/main.js` | HTTP `GET /__wb_pending` every ~800 ms **for the whole hidden session** | **MODERATE** | Runs inside WebView2 even while the window is hidden — constant wakeups + localhost traffic 24/7 per orphan/host. Should pause when `document.hidden`/window not shown. |
| C16 | Broadcast sync | `main.py:434-451` | 60 s → worker thread → HTTPS fetch | **LIGHT** | Off-thread, bounded timeout (6 s). |
| C17 | Iconic-state watchdog | `main.py:146-192` | 500 ms Tk poll | **LIGHT** | Calls `state()`/`winfo_ismapped()`/`geometry()` + `primary_monitor_geometry` every tick when desktop is up. Could move the geometry check behind the abnormal branch only (it already mostly is) or extend interval to 1–2 s. |
| C18 | Display Guard watcher | `core/display_guard/watcher.py:160` | 2.5 s thread poll | **LIGHT** | Only runs while the Display Guard app is open; debounced, bounded, clean shutdown. |
| C19 | Animated window minimize/restore | none — `minimize_window`/`restore_window` are instant `withdraw()`/`deiconify()` | — | **LIGHT** | No animation = no cost. |
| C20 | DWM Acrylic/BlurBehind on taskbar | `ui/glass.py:514` `apply_acrylic` | static policy set once (+ on style change) | **LIGHT** | GPU-composited by DWM; the cheapest possible "glass". Multiple `-transparentcolor` toplevels (taskbar twin + panels) each cost compositor work — modest. |

**Cross-cutting:** every animation respects `motion.enabled`/`speed` via `ui/motion.py` + `AnimationEngine` — good. The only always-on *visual* cost is the acrylic taskbar (DWM) and the wallpaper/ambient composite (static). No animation runs while its window is minimized — **except C15** (hidden WebView2 keeps polling).

---

## D. Memory Optimization

| Item | Where | Assessment |
|---|---|---|
| **Whiteboard host + WebView2** | `apps/whiteboard.py`, `apps/whiteboard_window.py` | **Dominant.** Measured: 17 orphans ≈ 400+ MB Python RSS; each live host also carries a WebView2 instance (system total 130 webview2 procs ≈ 1.2 GB, partially attributable). Fix = B1 + lazy start. |
| **uvicorn backend** | `core/connected/backend_host.py` | ~13–150 MB permanent child in dev (measured 13 MB idle, **estimated** growth under load). Defer per B4. |
| **WallpaperCache** | `ui/desktop.py:38-…` `WallpaperCache(limit=4)` | Up to 4 full-screen PIL images ≈ 4 × ~6–8 MB RGB + CTkImage copies ≈ **~30–60 MB**. Bounded and intentional (instant resize). Could drop to 2 or store JPEG-decoded-on-demand; low priority. |
| **Ambient light cache** | `ui/ambient_light.py:30` `_CACHE_LIMIT = 10` | Up to 10 × ~8.3 MB RGBA ≈ **~80 MB** worst case. Quantized keys make full churn unlikely; consider limit 4–6. |
| **Chat history / sessions** | `core/ai_lab.py:516-526`, `core/chat_sessions.py` | Capped at 100 messages × 12 000 chars — bounded. `_read_cache` holds parsed JSON — fine. |
| **Broadcast store** | `core/broadcast_sync.py:47` | Capped at 100 entries — fine. |
| **Ollama runtime** | `core/ai_runtime.py` | `auto_start_runtime` spawns `ollama serve` at boot (background thread — good); `_preload_model` can pin a multi-GB model in RAM when enabled — user-configured, `keep_alive` default 5 m. Note: `ollama serve` itself idles ~100–300 MB (**estimated**) even with no model loaded. |
| **Module-level caches** | `_TAGS_CACHE` (`ai_lab.py:443`), `_read_cache` (`chat_sessions.py:14`), `event_bus` subscribers | All small/TTL'd — fine. |
| **Leaks** | `OPEN_WINDOWS` registry | Cleaned via `<Destroy>` → `_discard_window` (`window_manager.py:659-666`) — well handled. `AnimationEngine` per window is shut down on discard — good. Panel `after` jobs self-terminate via `winfo_exists` guards. No unbounded growth found in UI code. |

**Idle desktop RAM (estimated composition):** Python+Tk+CTk+PIL+psutil+av ≈ 140 MB (measured for the *whiteboard child*; main shell likely 150–250 MB — **not measured this session**), + whiteboard host ~140 MB, + uvicorn ~13–150 MB, + WebView2 share. On 16 GB LPDDR5 this is tolerable but the *growth pattern* (orphans) is the problem, not the baseline.

---

## E. CPU/GPU Optimization

- **Rendering model:** Tkinter/CustomTkinter renders via GDI/software — **not GPU-accelerated**. Every `configure(fg_color=…)`, `place()`, `-alpha` change, `SetWindowRgn`, and `-transparentcolor` toplevel update costs CPU-side paint + DWM composition. This is inherent; the codebase already minimizes it (geometry-only slides, cached surfaces, persistent canvas items).
- **GPU side:** DWM Acrylic/BlurBehind and `-transparentcolor` regions are composited by DWM on the GPU — cheap for the app, small constant compositor cost. The boot video decode is CPU (PyAV/ffmpeg software path).
- **Steady-state CPU pollers (all LIGHT, listed for completeness):** iconic watchdog 2 Hz Tk calls; widget tick 1 Hz; taskbar relayout 1 Hz (C9 — the heaviest of the constants because it does Win32 geometry+region work); battery 1/15 Hz WMI; broadcast 1/60 Hz network; display watcher 2.5 s (app-scoped); whiteboard webapp 1.25 Hz HTTP **inside WebView2 even when hidden** (C15 — the only poll that should really stop).
- **UI-thread blocking risks found:** `psutil.sensors_battery()` every 15 s (C8); `update_idletasks()` inside `set_physical_geometry` up to 3× per taskbar layout (C9 — flushes *all* pending idle work); `apply_round_region`/`SetWindowRgn` per layout; wallpaper LANCZOS rescale on resize (debounced 120 ms — good) and greeting recomposites (bounded).
- **Threading:** broadcast pull, AI runtime, chat streaming, terminal, video decode, backend warm-start, hotkey message loop — all correctly off the UI thread with `after(0/…)` marshaling. No UI-thread `urlopen`/`subprocess.run`/`sleep` found in `ui/` or `apps/` hot paths (the two `time.sleep` hits are inside worker/watchdog threads — correct).

---

## F. Code Optimization

| # | Finding | File:lines | Cause | Impact | Risk | Suggested fix |
|---|---|---|---|---|---|---|
| F1 | Orphan process leak | `apps/whiteboard_window.py:137-161`, `apps/whiteboard.py:102-131`, `main.py` destroy | PID-based parent watchdog + no parent-side kill | **High** RAM/process growth | Low | Parent kills `_proc` on shutdown; watchdog uses handle-wait not PID poll; lazy start |
| F2 | Config parse retry storm | `core/config.py:196-206` | Corrupt file re-parsed + re-logged on every `load_config()` | Log spam + dead settings | Low | Quarantine-once + serve last-good |
| F3 | Eager app imports | `core/app_registry.py:23-50` | 25 module imports on UI thread at boot | Startup latency + memory | Low-Med | Lazy thunks in `AppDefinition.command` |
| F4 | Backend warm-start always-on | `core/connected/backend_host.py:211`, `main.py:744` | uvicorn child spawned at boot in dev | ~13–150 MB idle | Low | Defer to first Connected use / config flag |
| F5 | Leftover diagnostic logging | `core/window_manager.py:503-508` (`go_home`), `:963-969` (`minimize_window`) | Debug stack-trace WARNINGs left in production | `traceback.format_stack()` + log line **on every minimize** | Trivial | Remove or downgrade to DEBUG |
| F6 | Per-pixel `_tint()` recompute | `ui/ambient_light.py:181-184` | `_tint(accent)` inside 4 `point()` lambdas → called W×H times | One-time render slowdown (~4× redundant tuple math) | Trivial | Hoist `tint = _tint(accent)` before lambdas |
| F7 | `update_taskbar` rebuild | `core/window_manager.py:1055-…` | Destroys + recreates **all** window-tab buttons on every focus/minimize/register | O(N) widget churn per focus change | Low | Diff-update only changed tabs, or update styles in place |
| F8 | `position_floating_panel` silent swallow | `ui/glass.py:380-381` | Bare `except Exception: pass` around the whole placement | Panel can open unpositioned/invisible with zero diagnostics | Low | Log at DEBUG/ WARNING once |
| F9 | Stray/legacy files | `Backmainup.py` (imports removed symbols — dead), `nul` (artifact), ~30 `build-*`/`dist-*` dirs in repo root | Repo hygiene | Confusion, packaging risk, repo bloat | Trivial | Archive/remove outside source tree |
| F10 | Whiteboard hidden-window polling | `whiteboard/app/src/main.js` (~800 ms `__wb_pending` poll) | Polls even when `hidden=True` window never shown | Constant WebView2 wakeups per host+orphan | Low | Gate poll on visibility/state |

No significant *duplicate* implementations were found — `motion.py`, `glass.py`, `display_geometry.py` are properly shared. `core/system.py` and `Backmainup.py` are legacy/unused surfaces (F9).

---

## G. Startup Optimization

Boot sequence today (`main.py`): DPI-awareness → `MarwanaOS.__init__` → `AppRegistry` (eager imports, F3) → `apps.whiteboard.warmup` thread (F1) → `AIRuntimeManager.ensure_running_background` (may spawn `ollama serve`) → hotkey thread → boot screen (video decode thread, ~8 s) → `start_desktop` → `create_desktop` (wallpaper LANCZOS + greeting bake + acrylic taskbar + widgets + pins) → `account_auth.kickoff_restore` + `backend_host.warm_start` (uvicorn, F4) → broadcast/update checks at +3 s.

Lazy-load candidates, ranked:

1. **Whiteboard host** — biggest win: defer `_ensure_host()` to first `open_whiteboard()` (the function already calls it). Warmup only saves ~1–2 s on *first* open; costs a permanent process otherwise.
2. **App modules** — lazy `command` thunks (F3).
3. **uvicorn backend** — defer to first Connected call (F4).
4. **`av` import** — `ui/boot_video.py:22` imports PyAV at module import (inside try). Only needed during boot; could lazy-import inside `VideoPlayer._init_video`. Minor.
5. **Ollama `serve`** — already backgrounded; consider gating on `ai.auto_start_runtime` being explicitly enabled rather than default-true for users who never use AI (**check default** in Phase 1).
6. **`psutil`** — imported by 3 app modules eagerly via registry; lazy app imports (F3) removes it from boot unless needed. `desktop_widgets` already imports it lazily inside `_tick_system` — good pattern to copy.

On-heavy-main-thread-at-boot: `create_desktop` does wallpaper decode+scale (LANCZOS), ambient render, greeting bake, ~200+ widget constructions, acrylic policy calls — all synchronous on the UI thread *after* the boot animation, so it doesn't delay first paint but does delay interactivity. Wallpaper decode could move to a worker thread with a placeholder (Phase 2 candidate).

---

## H. Bug Inventory

| # | Bug | Severity | Evidence | Status |
|---|---|---|---|---|
| H1 | Whiteboard host orphans never die | **High** | 17 live processes measured | Open — F1 |
| H2 | Corrupt config → silent default-reset + parse-retry storm | **High** | Repeated log errors; `config.py:196-206` | Open — F2 |
| H3 | Leftover diagnostic WARNING+stack logging on every minimize/`go_home` | Medium | `window_manager.py:503-508, 963-969` | Open — F5 |
| H4 | `update_taskbar` full rebuild per focus event | Low-Med | `window_manager.py:1067-1069` | Open — F7 |
| H5 | `position_floating_panel` swallows all errors silently | Low | `glass.py:380-381` | Open — F8 |
| H6 | Whiteboard webapp polls `__wb_pending` while hidden | Low-Med | `whiteboard_window.py:10-11` | Open — F10 |
| H7 | Multi-monitor: panels/taskbar anchor to `primary_monitor_geometry` = monitor under window (verified `MonitorFromWindow`) — **correct**, not a bug | — | `display_geometry.py:47-57` | Verified OK |
| H8 | ARM64: no ARM-specific defects found in audited paths; PyAV/ffmpeg, Pillow, psutil, pywebview all ship win_arm64 wheels. PyInstaller `.spec` builds target the dev machine — verify ARM64 packaging separately | Info | — | Verify in Phase 1 on-device |
| H9 | Long-session growth: `_read_cache`, `OPEN_WINDOWS`, event-bus subscribers all bounded/cleaned; no leak found in UI layer | — | code review | OK |
| H10 | Race: `_ensure_host`/`_ensure_fallback` share `_lock` — single-flight OK; `_read_port` reader thread is daemon — OK | — | `whiteboard.py:102-131` | OK |
| H11 | `register_window` ownership trick duplicated in `glass.popup_window` (now) — consistent, but two copies of the same Win32 snippet; consider shared helper | Low | `window_manager.py:605-630`, `glass.py:170-195` | Refactor candidate |

Previously-fixed-this-session bugs (for the record, already resolved): panel z-order burial (Win32 ownership), `SetWindowPos` HWND_TOP/BOTTOM mix-up, hotkey stuck-modifier guard, iconic-state watchdog, taskbar work-area anchoring.

---

## I. Optimization Roadmap (proposed, not executed)

Ordered by impact-per-effort. Each item lists the verification test.

1. **P0 — Stop the whiteboard orphan leak + lazy-start the host.** Parent kills `_proc` on `destroy()`; watchdog uses a parent-handle wait (or job object) instead of PID polling; `warmup()` removed or gated behind config. *Test:* 3× launch/close cycles → zero `apps.whiteboard_window` processes; first whiteboard open still < 3 s.
2. **P1 — Heal corrupt config once.** Quarantine + last-good cache in `load_config`. *Test:* write garbage to `marwanaos.json`, boot → settings intact, one log line, `.corrupt-*.json` backup exists.
3. **P1 — Lazy app imports.** Thunks in `AppRegistry`. *Test:* `python -X importtime main.py` before/after; every app still launches; palette search unaffected.
4. **P1 — Defer uvicorn warm-start** to first Connected use (or config flag). *Test:* boot with no Connected action → no uvicorn child; opening My Account spawns it.
5. **P2 — Remove leftover diagnostic logging** in `go_home`/`minimize_window` (F5). *Test:* minimize a window → no new WARNING lines.
6. **P2 — Taskbar relayout: event-driven instead of 1 Hz.** Subscribe to display-guard topology-change events (already exist: `events.publish_topology_changed`) + keep Configure-triggered layout debounced (~150 ms like widgets). *Test:* auto-hide taskbar slide still tracked; idle CPU delta measurable.
7. **P2 — Pause hidden-webapp polling** (visibilitychange → stop `__wb_pending` poll; resume on show). *Test:* hidden host → zero HTTP requests/min.
8. **P2 — Ambient-light render hoist** `_tint()` out of per-pixel lambdas; consider cache limit 6. *Test:* first-render timing before/after; pixel-identical output.
9. **P3 — `update_taskbar` diff-update** instead of destroy/recreate all tabs. *Test:* open 5 windows, alt-tab → tab widgets not recreated (instrument count).
10. **P3 — Iconic watchdog interval** 500 ms → 1000–1500 ms, and skip `_geometry_on_screen` unless state changed. *Test:* watchdog still catches Win+D; idle Tk calls halved.
11. **P3 — Repo hygiene:** remove/archive `Backmainup.py`, `nul`, old `build-*`/`dist-*` dirs from the source tree. *Test:* `main.py` unaffected; repo size delta.
12. **P3 — Shared Win32 ownership helper** for `popup_window` + `register_window` + taskbar twin (three copies today). *Test:* all three surfaces keep correct z-order.

---

## J. Prioriteitenmatrix

| Prioriteit | Bevindingen |
|---|---|
| **P0** | B1/F1 whiteboard orphan leak (+ hidden WebView2 always-on) |
| **P1** | B2/F2 corrupt-config retry storm · B3/F3 eager app imports · B4/F4 uvicorn always-on |
| **P2** | F5 diagnostic log spam · C9/F? 1 Hz taskbar relayout → event-driven · F10 hidden polling · C6 ambient per-pixel recompute · F7 taskbar rebuild · C15 webapp hidden poll |
| **P3** | C17 watchdog interval · F8 silent panel swallow · F9 repo hygiene · H11 shared ownership helper · C3 alpha fade consistency · G5 Ollama default check |

## FASE 1 Proposal — PERFORMANCE OPTIMIZATION

Scope for Phase 1, based strictly on measured/static findings above:

1. **Process lifecycle first** (items 1, 4, 7): kill-or-don't-spawn for whiteboard host + uvicorn; pause hidden polling. Expected: several hundred MB RAM recovered at idle, zero orphan growth.
2. **Startup path** (items 2, 3): config self-heal + lazy app imports + `python -X importtime` baseline measurement on the Galaxy Book4 Edge.
3. **Steady-state pollers** (items 5, 6, 10): remove debug logging, event-drive taskbar relayout, relax watchdog.
4. **Render micro-fixes** (items 8, 9, 12): ambient hoist, taskbar diff-update, shared ownership helper.

**Explicitly out of scope for Phase 1:** animation redesigns, wallpaper pipeline changes, GPU decode for boot video, ARM64 packaging verification (needs on-device session), and any UI/visual changes — per the Elegant Floating Glass constraint.

**Measurement plan for Phase 1:** baseline on the Galaxy Book4 Edge *before* changes — `Get-Process` RSS/CPU for `main.py` + children at idle/1-app/5-apps, `python -X importtime` boot import cost, and a 30-min idle CPU sample. Repeat after each roadmap item. No claims without these numbers.
