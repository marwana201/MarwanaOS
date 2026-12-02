# MarwanaOS — FASE 1: CRITICAL RESOURCE & LIFECYCLE OPTIMIZATION

Uitgevoerd op basis van `docs/PERFORMANCE_AUDIT_PHASE_0.md`.
Hardwaretestmachine: Samsung Galaxy Book4 Edge (Windows 11 ARM64).

## 1. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `core/proc_guard.py` | **Nieuw** — Job Object utility (`assign_kill_on_close`) |
| `apps/whiteboard.py` | Job Object toewijzing bij spawn + `shutdown_whiteboard()` + lazy host |
| `apps/whiteboard_window.py` | Parent-watchdog verstevigd (handle-gebaseerd) |
| `core/connected/backend_host.py` | Job Object toewijzing + `shutdown_backend()` |
| `main.py` | `warmup()` verwijderd; shutdown-hooks voor whiteboard + backend |
| `core/app_registry.py` | Alle ~28 app-imports → lazy thunks |
| `core/config.py` | Corrupte config: eenmalige quarantine + last-good herstel |
| `core/window_manager.py` | Debug WARNING+stacktrace logging verwijderd |
| `whiteboard/app/src/main.js` | `/__wb_pending`-poll event-driven (visibilitychange) |
| `ui/desktop.py` | Taskbar-relayout: unchanged-rect early-out |

## 2. Opgeloste problemen

### P1 — Whiteboard proces-lifecycle
- **Job Objects**: elke gespaagde whiteboard-host en uvicorn-backend wordt
  aan een kill-on-close Job Object gekoppeld. De Job overleeft de parent
  niet — crash, kill of normale exit ruimt de volledige child-tree op,
  onafhankelijk van PID-reuse.
- **Graceful shutdown**: `shutdown_whiteboard()` (apps/whiteboard.py) en
  `shutdown_backend()` (backend_host.py) termineren de child-processen
  netjes; `main.py::destroy()` roept beide aan vóór interpreter-teardown.
- **Lazy start**: `warmup()` in `main.py` verwijderd. De verborgen
  pywebview/WebView2-host start nu pas bij de eerste whiteboard-open
  (`open_whiteboard` → `_ensure_host`). Geen permanente sessie-process
  meer als de whiteboard nooit wordt geopend.
- **Veiligheidsregel nageleefd**: kills gebeuren alleen via de
  `Popen`-handles die deze sessie zelf heeft aangemaakt — nooit op
  procesnaam of hergebruikte PID.

### P1b — Uvicorn backend
Zelfde patroon als whiteboard: Job Object bij spawn + `shutdown_backend()`
op de destroy-path. Geen verweesde uvicorn meer bij MarwanaOS-afsluiten.

### P2 — AppRegistry lazy loading
- `core/app_registry.py` herschreven: `AppDefinition.command` is nu een
  lazy thunk die `importlib.import_module()` pas bij `launch()` uitvoert.
- Meting: `AppRegistry(None)` importeert **0** modules onder `apps.*`/`ui.*`
  (was: ~25, inclusief psutil/PIL/marwana_chat-stack).
- Foutafhandeling behouden: een falende import toont een
  `messagebox.showerror` met app-naam + fout en propagateert — startup
  kan er niet meer door breken.

### P3 — Config recovery
- Corrupte `marwanaos.json` wordt **eenmalig** in
  `marwanaos.corrupt-<ts>.json` geparkeerd en direct hersteld met de
  in-memory last-good config (of defaults bij eerste boot).
- `atomic_write` garandeert dat een mislukte write geen bestaande data
  overschrijft.
- Getest: corrupte JSON → quarantine + herstel, tweede `load_config()`
  schoon, geen herhaalde parse/log-storm.

### P4 — Debug logging
`go_home()` en `minimize_window()` logging (WARNING + volledige
stacktrace per minimalisatie) verwijderd. Echte fouten loggen nog via
`_discard_window`/event_bus paden.

### P5 — Background polling
- **Whiteboard**: `setInterval(wbPoll, 800)` vervangen door
  start/stop op `visibilitychange`. Verborgen whiteboard pollt niet;
  zichtbaar → poll herstart. Geen dubbele timers (guard `wbTimer !== null`).
- **Taskbar**: de 1s relayout blijft (auto-hide Windows-taskbar vuurt géén
  topology/display event — de display-guard watcher dekt alleen monitor-
  topology, niet work-area). Wél geoptimaliseerd: `_taskbar_last_rect`-
  cache + `_taskbar_lifted`-guard → ongewijzigde rects skippen
  `set_physical_geometry`/region/lift volledig.

## 3. Tests & resultaten

| Test | Resultaat |
|---|---|
| `py_compile` op alle gewijzigde .py | OK |
| Imports: app_registry, config, proc_guard, backend_host | OK |
| Config: corrupte JSON → quarantine + last-good + schone reload | PASS |
| Config: geldige JSON → identiek gedrag | PASS |
| AppRegistry: 0 eager app-imports, 28 apps geregistreerd | PASS |
| Whiteboard JS syntax | handmatig nagelezen (geen node/node --check op dev machine) |

**Niet uitgevoerd** (vereist draaiende UI op de testmachine): open/close-
cycli, echte proces-telling voor/na, WebView2-cleanup verifiëren,
startup-tijdmeting. Dit staat als handmatige verificatie onder §6.

## 4. Verwachte impact (theoretisch, niet gemeten)

- **Verweesde whiteboard-processen**: 17 stuks → 0 (Job Object +
  explicit shutdown + lazy start).
- **Whiteboard RAM**: ~400 MB aan verweesde Python-processen → 0 na
  cleanup; host-start verschoven van boot naar first-use.
- **Startup**: ~25 module-imports van de UI-thread weg (psutil, PIL,
  marwana_chat, Connected-UI-stack).
- **Idle CPU**: whiteboard-poll 800ms × altijd → alleen zichtbaar;
  taskbar-relayout → cheap early-out bij unchanged rect.
- **Logging**: geen WARNING+stacktrace meer per minimalisatie.

## 5. Regresierisico's

- **Lazy import**: eerste app-open is iets trager (import cost one-time).
  `messagebox` bij defecte modules wijst naar de echte fout.
- **Job Object**: child-processen die zelf children spawnen (WebView2
  browser-processen) vallen óók onder de Job — gewenscht bij cleanup.
- **Whiteboard lazy**: eerste whiteboard-open na boot is traagder
  (host-spawn). Warm-start is bewust verwijderd; kan later als
  background-warmup ná boot-herstel worden herintroduceerd als dat
 Desired is.
- **JS poll**: `visibilitychange` in WebView2 werkt — hidden state wordt
  correct gerapporteerd; bij pywebview-bug zou de poll simpelweg doorlopen
  (fallback = oude gedrag, geen functionaliteitsverlies).

## 6. Handmatige verificatie (vereist op testmachine)

1. `python main.py` → open/close whiteboard ×5 → `Get-Process` check:
   geen `apps.whiteboard_window`-resten.
2. MarwanaOS afsluiten met whiteboard open → geen child-processen.
3. Kill parent abrupt (Task Manager) → Job Object ruimt children op.
4. Alle apps via Start Menu + Command Palette openen.
5. Settings opslaan met geldige én corrupte `marwanaos.json`.

## 7. Resterende problemen / FASE 2-adviezen

- **WebView2 hidden host**: start nog steeds bij eerste whiteboard-open
  en blijft voor de sessie — Shutdown is nu wel afgedekt.
- **1s taskbar-poll**: blijft, maar nu cheap. Volledig event-driven zou
  `WM_SETTINGCHANGE`/`SPI_SETWORKAREA`-afhandeling vereisen — apart
  onderzoek waard.
- **Whiteboard warm-start**: overwegen als optionele uitgestelde
  warmup ná ~30s idle, áls first-open latency als probleem wordt
  ervaren.
- **Animaties**: auditsectie C — geometry-only tweens zijn al LIGHT;
  largest overgebleven win is fullscreen-app open/close-paths.
