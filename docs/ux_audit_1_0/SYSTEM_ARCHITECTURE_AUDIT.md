# VLOEIENDHEID 1.0 — SYSTEM-WIDE ARCHITECTURE AUDIT

Audit-only. Geen code-wijzigingen. Bron: repository-state op audit-datum
(betTribute: beta.6 WIP). Machine-context: Samsung Galaxy Book4 Edge
(Snapdragon X Plus, ARM64, 16 GB, Windows 11) — metingen uit eerdere
fases waar vermeld; live-GUI-meting was in deze fase beperkt (zie
PERFORMANCE_BASELINE.md voor condities).

---

## 1. Applicatie-inventaris (uit `core/app_registry.py`)

**Geregistreerde apps (23 zichtbaar + 2 hidden):**

| Categorie | Apps |
|---|---|
| Systeem | Settings, My Files, Display Guard |
| Productiviteit | Documents, Browser, Notes, Task Manager, System Monitor, Calendar |
| Tools | Terminal, MarwanAI, MARWANA CHAT |
| Wiskunde | Calculator, Math Studio, Math Toolbox |
| Classrom | Teacher Workspace, Teaching Library, Lesson Planner, Classroom Mode, Classroom Timer, Whiteboard |
| Verborgen | MarwanaCraft (hidden), MarwanaOS Connected (verborgen lab) |

**Launch-contract:** `AppRegistry.launch(definition)` —
1. recent_apps + recent_apps_ts bijwerken en `save_config` (synchroon,
   disk-I/O op UI-thread per launch — klein maar noteworthy);
2. `_wm.request_fullscreen(definition.fullscreen_start)` — one-shot flag,
   in `finally` gereset (correct, geen leak);
3. `definition.command(self.app)` — lazy import per app.

`fullscreen_start=True`: Settings, My Files, Math Studio, MARWANA CHAT,
Whiteboard, Teacher Workspace, Teaching Library, Lesson Planner,
Classroom Mode, Classroom Timer, Math Toolbox.

## 2. Venster-creatie & lifecycle

**Path A — CustomTkinter (dominant, ~19 apps):**
`open_x(app)` → `ctk.CTkToplevel(app)` → `register_window(window, title)`.
Bijna alle apps volgen dit patroon (calculator, calendar, classroom_mode,
classroom_timer, display_guard, file_manager, lesson_planner,
marwana_ai, marwana_chat, math_studio, math_toolbox, notes,
settings, system_monitor, task_manager, teacher_workspace,
teaching_library, terminal, ahk_center).

**Path B — pywebview (whiteboard only):**
`apps/whiteboard_window.py` — eigen host-proces met eigen main thread
(pywebview eist dat), static server, WebView2, `webview.start()`.
`apps/whiteboard.py` is de Tk-zijde: spawn host, poll poort, fallback
systeembrowser. Job Objects binden host+WebView2-children aan
kill-on-close van de parent. Documenten in WebView2 localStorage.

**Path C — ongeregistreerd:** `apps/model_catalog.py` gebruikt raw
Toplevel zonder `register_window` (buiten Window Manager — geen chrome,
geen taskbar-knop, geen snap). Klein integratiegat.

**register_window() doet:**
- per-venster `AnimationEngine` (settings-callback → `load_config()` per
  animatie — config-read per animatie, cached? check: `load_config`
  leest JSON van disk elke call — potentieel warm-path issue bij
  freqeunte animaties, maar animaties zijn zeldzaam);
- `_install_window_chrome` (custom titlebar), `_install_window_switcher`,
  `_install_round_region` (Win32 rounded corners);
- snap/maximize/minimize/close hooks, taskbar button, focus tracking;
- Alt-arrow snap-hotkeys per venster;
- `_sync_initial_geometry` via after_idle (160x160 default guard).

**Destructie:** `_discard_window` unregistert; `close_all_managed_windows`
voor shutdown; Job Objects voor pywebview-trees.

## 3. Focus & activatie

- `ui/focus.py::safe_focus/schedule_focus` — lifecycle-safe focus met
  TclError-guard en destruction-cancel. Correct patroon.
- `_activate_window` in window_manager voor focus-return.
- Modal dialogs: per-app `CTkToplevel` + `transient`/`grab_set` varianten
  — geen gedeeld modal-contract.

## 4. Positionering & resizing

- SnapPosition enum (NONE/LEFT/RIGHT/TOP_*/corners), work-area aware
  (`get_work_area`), previous_geometry save/restore, maximize toggle.
- Custom chrome installed per window; resize via `<Configure>`-binding
  met region-sync (comment: "on every Configure" — potentieel warm-path
  bij resize, maar region-update is Win32-call, cheap).

## 5. Animatie-scheduling

Twee-systemen (gedupliceerd maar coherent):

**`ui/motion.py`** — 6 helpers voor toplevels/panels:
`fade_in`, `slide_fade_in`, `slide_fade_out`, `slide_rise`, `slide_drop`,
`animate_popup`, `slide_widget`. Allen:
- check `motion_enabled()` → config `motion.enabled`;
- `_duration()` → speed map fast=120/normal=190/calm=300ms;
- `_steps(count)` → schaalt stap-aantal via `perf_profile.animation_budget()`
  (LIGHT profile rendert minder steps — zelfde duration);
- ease-out cubic / smoothstep / ease-in per helper;
- `winfo_exists()` guards per tick; `after_idle` start;
- alpha-vs-geometry: `slide_rise/drop` bewust geometry-only
  ("-alpha forces expensive layered-window updates").

**`ui/animation_engine.py`** — generieke tween-engine per venster:
`run(key, update, complete, steps=12)` met cosine-ease
`(1-cos(pi*t))/2`, key-based cancel, `settings()`-callback,
`slide(key, widget, y0, y1)`. Gebruikt door window_manager voor
window-animaties (taskbar-synching e.d.).

**Overlap/dup:** motion.py en animation_engine.py implementeren
onafhankelijk tween-logica (andere easing, andere API). Geen gedeelde
primitive — maar wel consistent contract (motion.enabled + speed).

## 6. UI-thread & background

- Alles CustomTkinter = single UI-thread; `after`/`after_idle` scheduling.
- pywebview-host: eigen proces+thread, IPC via static server + poort.
- Background workers: notification_service, display-watcher (2.5s),
  soak/monitor tools — bounded, earliest-out polls.
- `core/perf_profile.py`: adaptive LIGHT/BALANCED/HIGH via cpu_count,
  RAM, battery; manual override `performance.profile`; cached.
- Widgets: 1s dispatcher met per-widget intervals (system 5s, agenda 60s,
  notifications 30s) — cheapest-path, geen stacking (job-replacement).

## 7. Theme & accent propagatie

- `ui/design.py` tokens: BG_DEEPEST #070B12, BG #0A1018, PANEL #111B28,
  BORDER #20303F, TEXT #EAF3F8, MUTED #8FA9BB, ACCENT = `accent_color()`
  (live config), COLORS dict, SPACING/RADII/SIZES, FONT_UI "Segoe UI",
  FONT_MONO "Cascadia Mono".
- `ui/glass.py`: floating glass panels (611 regels) — acrylic surfaces.
- Accent propagateert via `accent_color()` calls op render-moment;
  ambient light 72/28 accent-mix (2.4-frozen).
- **Afwijking:** hardcoded hex in apps — marwana_chat 46, settings 14,
  math_studio 13, display_guard 4, calculator 3 (totaal ~85 literals).
  21 app-bestanden importeren ui.design; 11 gebruiken glass.

## 8. Reduced-motion

- Config: `motion.enabled` (Settings → Animations) +
  `boot.reduced_motion` (aparte flag, boot-only? check: boot_controller
  respecteert beide; motion.py respecteert alleen `motion.enabled`).
- `motion_enabled()` in motion.py → `motion.enabled` — **één bron**.
- `animation_engine.settings()` → zelfde `motion` dict — consistent.
- QuickSettings heeft eigen `_motion_enabled/_set_motion_enabled`
  (schrijft waarschijnlijk naar dezelfde config — verifiëren).
- **Gap:** `boot.reduced_motion` is een aparte flag die NIET door
  motion.py wordt gelezen — twee reduced-motion-bronnen die uit
  sync kunnen lopen (settings.py toont beide toggles apart).
- Apps met eigen animaties (niet via motion.py): alleen ~7 apps
  importeren motion-helpers (calendar, marwana_ai, marwana_chat,
  math_studio, settings, teacher_workspace, teaching_library).
  Resterende ~12 apps hebbenwel animatie-achtige UI maar geen
  shared-motion-adoptie — hverfied per app in MOTION_CONSISTENCY_AUDIT.

## 9. DPI-scaling

- CustomTkinter `dpi_scaling` auto; Win32 region/corners via
  `_install_round_region` — DPI-aware calls. Geen expliciete
  per-monitor-V2 manifest-audit in deze fase.

## 10. Multi-venster

- OPEN_WINDOWS dict keyed op widget; taskbar button per window;
  window-switcher (Alt-Tab equivalent) per window installed;
  focus/activation via `_active_window`/`_activate_window`;
  snap hotkeys per window; `close_all_managed_windows` cleanup.

## 11. Ontdekte inconsistenties & gaps (kandidaten voor findings)

1. **Tweeling reduced-motion flags** — `motion.enabled` vs
   `boot.reduced_motion` niet gesynchroniseerd; motion.py negeert
   boot-flag. → P2 (consistency) of P1 (toegankelijkheid).
2. **model_catalog.py** ongeregistreerd venster — geen chrome/taskbar/
   snap. → P2.
3. **Tweeling tween-engines** (motion.py vs animation_engine.py) —
   ander easing, andere API, beide motion-aware maar niet gedeeld.
   → P3 (works, but duplicated).
4. **Config-read per animatie** — `load_config()` per `AnimationEngine`
   settings-callback en per `motion_enabled()` call; JSON-disk-read is
   cached? (core.config caches — verifiëren; zo niet: warm-path I/O).
5. **Modal contract afwezig** — per-app transient/grab varianten.
6. **~85 hardcoded hex-kleuren** vs design tokens — visuele drift
   (marwana_chat 46 isuitschieter).
7. **Motion-adoptie ~37%** van apps — rest heeft eigen/geen animaties.
8. **Whiteboard pywebview** — aparte proces-architectuur (gerechtvaardigd:
   pywebview eist eigen main thread); IPC via HTTP+poort; fallback
   browserPad consistent maarander rendering pad.
9. **recent_apps save_config per launch** — sync disk-I/O op UI-thread;
   klein (één JSON write) maar prefecte candidate voor debounce.
10. **Fullscreen_start flag** — one-shot request, correct implementatie;
    maar 11 apps starten fullscreen → consistent?

## 12. Wat NIET is gedupliceerd (sterke punten)

- Window Manager is échte single source voor chrome/snap/taskbar.
- perf_profile adaptive budgets — geen per-app duplicatie.
- Job Objects voor pywebview — geen orphan-processen.
- focus.py lifecycle-safe helpers — gedeeld correct patroon.
- design.py tokens breed geadopteerd (21 apps).
- Ambient light in wallpaper-pixels — geen overlay-widget gedoe.
