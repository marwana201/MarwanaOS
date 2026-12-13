# MARWANAOS 1.0 — FASE 4D-AUDIT: Active Stability & Workload Validation

**Status: AUDIT + TESTPLAN. Geen productiecode gewijzigd.**
Bewijslabels: GEMETEN / RUNTIME-VERIFIED / BUILD-VERIFIED /
CODE-VERIFIED / THEORETISCH / NIET GETEST / BLOCKED.

## 1. Executive summary

De idle-baseline (F3.5: 60 min, 0 MB private-growth, ~1.5% CPU)
is ventures arrief maar bewijst **niets over actief gebruik**.
F4D moet de leaps over: herhaalde app-lifecycle, whiteboard-workload,
Connected-netwerkherstel, Display Guard-overgangen en
backup/update-integriteit — alleebiides Code-VERIFIED of
gedeeltelijk getest, geen enkele als *actieve workload* afgerond.

**Eindoordeel: GO MET VOORWAARDEN** — uitvoerbaar,testinfrastructuur
is goed (129 testbestanden in tools/, connected_e2e-harness,
wb_host_smoke, soak-fundament). Voorwaarden:(phased)executie,
impact op runner-tijd, en expliciete scope voor "echte
interactieve GUI" vs headless.

## 2. Repository- en testinfrastructuurinventarisatie

| Asset | Locatie | Relevantie |
|---|---|---|
| 129 `tools/test_*.py` | tools/ | unittest/pytest-collectie via `tools/run_tests.py` (180s/test-timeout) |
| Soak-monitor | `tools/soak_fase3.py` | 60-min CSV-sampler; **uit te breiden naar actieve workload** |
| Whiteboard-smoke | `tools/wb_host_smoke.py` (4C.1) | echte host + HTTP + graceful shutdown |
| GUI-harness | `tools/connected_e2e/harness.py` + `run_s2.py` | marshalled Tk-interactie, eigen backend+DB |
| GUI-smokes | `gui_smoke_apps/notes/widgets.py`, `packaged_smoke.py` | app-level smoke |
| Display Guard tests | `test_display_guard_{engine,fase2,fase3,fase4}.py` | engine + snapshot + layout |
| Backup/updater | `test_backup.py`, `test_update_{engine,foundation,status}.py`, `test_auto_update_runtime.py` | arch-aware updater (F4B) |
| Lifecycle | `test_focus_lifecycle.py`, `test_window_manager.py`, `test_boot_renderer_lifecycle.py` | venster/death-pad |
| Perf | `core/perf_profile.py`, `ui/motion.py` `_steps()` | LIGHT/BALANCED/HIGH |
| Whiteboard host | `apps/whiteboard_window.py`, `apps/whiteboard.py`, `whiteboard/app/src/*` | pywebview+WebView2+Job Object |
| Whiteboard doc-laag | `whiteboard/app/src/{document,history,render}.js` | localStorage-documenten |

**Bemerking**: `core/whiteboard/` bestaat niet — documentlogica
woont in `whiteboard/app/src/*.js` (webapp) + bridge in Python.
Whiteboard-documenten leven in WebView2 localStorage (origin-keyed
op poort) — relateert direct aan testgebied B.

## 3. Bestaande stabiliteitsmetingen

| Meting | Bron | Dekking |
|---|---|---|
| Idle soak 60 min | F3.5 CSV | RAM/CPU/processen — **idle only** |
| Startup ~11.6s, idle ~327MB | F1.5 | cold-start + idle |
| Whiteboard lifecycle | F1.5 | open/close/parent-kill/Job Object |
| x64 whiteboard smoke | F4C/4C.1 | host+HTTP+shutdown op x64-emulatie |
| perf_profile matrix | F2 | 6 hardwareprofielen |
| 59 updater tests | F4B | arch-detectie + rollback |

## 4. Lifecycle-risicoanalyse (Testgebied A)

**CODE-VERIFIED(Onrisico's)**:
- `AppRegistry` lazy-import (F1): open/close-cyclussen belasten
  geen eager imports meer → cumulatieve import-groei onwaarschijnlijk.
- `proc_guard.Job Object`: whiteboard/backend children sterven mee
  met parent → orphan-groei gemitigeerd (RUNTIME-VERIFIED F1.5).
- `window_manager`/`focus_lifecycle` tests: register/unregister pads
  bedekt, maar **geen herhaalde open/close-stress** (bv. 50 cycli).

**NIET GETEST**:
- 20–50× open/close van meerdere apps in één sessie → ctypes/
  Tk-objecten, after()-callbacks, event-bus subscriptions.
- Minimaliseer/herstel-loops; window-drag-resize storms.
- Crash-herstel: app die exception gooit mid-open → -.

**Risico**: P2 — Tk is single-threaded;lekkage zoutraag zijn
maar bij 1.0-gradeDesktop is "50 cycli zonder growth" de acceptatie.

## 5. Whiteboard-workloadanalyse (Testgebied B)

**CODE-VERIFIED**:
- Host is lean (~100–150MB = pywebview CLR/WebView2-laag; F2-meting).
- 6 WebView2-processen per host (F4C); localStorage per
  origin(poort) — herstart op andere poort = andere storage!
  `WB_PREFERRED_PORT=47832` mitigates; smoke gebruikt ephemeral.
- Documenten: JSON in localStorage — **format/size-limieten
  NIET gedocumenteerd** (5MB localStorage-quota per origin is de
 /browserlimiet; große docs riskeren stille data-loss → P1-).

**NIET GETEST**:
- Documentgrootte-schaal (klein/middel/groot — dataset moet worden
  gedefinieerd, NIET verzonnen).
- Meerdere paginencicli, undo/redo-diepte, render-cache-druk.
- 10+ host start/stop-cycli → WebView2-process accumulation.
- Whiteboard open + andere apps actief (geheugeninteractie).

**Meetmethode**: per cyclus private-bytes van host-tree + aantal
msedgewebview2 + WBPORT-laatency; CSV naar `tools/_wb_workload.csv`.

## 6. Memory- en resourceanalyse (Testgebied C)

Vervolg op F3.5:
- **Baseline**: idle 159MB priv, 0 growth/50min — CONTRACT.
- **Uitbreiding**: soak_moet een *werkprofiel* parameter krijgen:
  `idle` (huidig) vs `mixed` (periodieke app-cycli + whiteboard).
- Private bytes per proces apart registreren (hoofd / whiteboard-host
  / WebView2-kinderen) — huidige soak meet de boom total.
- Timer/callback-lekkage: `ui/desktop_widgets` tick is adaptief
  (F3); `display_guard` privacy-loop nu op eigen thread (user-WIP,
  CODE-VERIFIED in diff).

**NIET GETEST**: 2-uurs mixed-workload soak; WebView2-cache-groei;
file-handle accumulatie bij documentwisselingen.

## 7. CPU- en responsiviteitsanalyse (Testgebied D)

- Idle ~1.5% core (F3.5) — CONTRACT.
- Animaties schalen via perf_profile (F2) — CODE-VERIFIED.
- **NIET GETEST**: CPU tijdens whiteboard-tekenen, MARWANA AI
  inference (Ollama), Connected-sync — pieken + sustained load.
- UI-freeze-detectie: toolkit `after()`-chains; geen formeler
  frame-time-instrumentatie aanwezig → testplan moet een
  event-loop-latency probe toevoegen (gemiddelde/p99 van
  `root.update()`-cycli of `after_idle`-markers).

## 8. Display Guard-risicoanalyse (Testgebied E)

**CODE-VERIFIED** (incl. recente user-WIP):
- Snapshot-assessment (`valid/usable/restorable/stale`) — F3.
- Privacy-scan verplaatst naar daemon-thread → geen Tk-block.
- `<Destroy>`-guard voorkomt dubbele cleanup.
- Topology-events + 1s poll met early-out (F1).

**NIET GETEST**:
- Echte monitor add/remove/DPI-wijziging — alleen simulateerbaar
  via `ChangeDisplaySettings` API of tests met gefabriceerde
  topologie. Geen multi-monitor-hardware op Book4 → **BLOCKED
  voor echte hardwarevalidatie**; sim-tests + code-review zijn
  het plafond. Claim accordingly.
- Display Guard app zelf is single-monitor-gericht; external-
  monitor-scenario's leunen op Win32 API — code-reviewed maar
  niet runtime-geverifieerd.

## 9. Connected-netwerkherstelanalyse (Testgebied F)

**CODE-VERIFIED**:
- `backend_host.py` uvicorn in Job Object (F1b) — cleanup OK.
- `connected_e2e/harness.py` spin eigen backend+DB (alembic
  upgrade head) — geisoleerde testomgeving bestaat al.
- `run_s2.py` dekt login/logout/workspace-flow (user-WIP_actief).

**NIET GETEST**:
- Backend kill -9 mid-chat → reconnect/timeout/retry-pad.
- Offline→online transitie met open chat; auth-token-expiry.
- Backend-herstart terwijl UI subscribed is (event-stream recovery).
- Network-simuleer: alleen te doen via firewall-rule of backend-
  stop — GEEN echte packet-loss injectie nodig; backend-stop is
  de realistische failure-mode.

**Contract**: backend-storingen mogen desktop niet laten hangnen —
accepteerbaar: chat toont status, andere apps onaangeroerd.

## 10. Backup-, restore- en updateranalyse (Testgebied G)

**CODE-VERIFIED** (F4B):
- Updater arch-bewust (PE-header), manifest x64/arm64-assets,
  SHA-256, rollback, 59 tests PASS.
- `test_backup.py` bestaat — dekking van restore-in-isolatie
  moet geverifieerd worden (wat test het precies?).

**NIET GETEST**:
- Geëindigde update-run op geisoleerde install (download→staging→
  swap→restart) — heavyweight; PyInstaller-bundle vereist.
- Onderbroken download mid-write → integriteitsval.
- Verkeerd-arch artefact → covered door unit-tests (arm64-mismatch
  rejection), maar niet end-to-end.
- Restore-backup met conflicterende bestaande data.

**Aanbeveling**: updater-e2e op CI (GH windows-latest heeft de
build-artifacts al) — géén destructieve test op dev-install.

## 11. Testmatrix

| ID | Gebied | Wat | Omgeving | Prioriteit |
|---|---|---|---|---|
| T-A1 | Lifecycle | 30× open/close 5 apps, proc+mem sampling | ARM64 native | P0 |
| T-A2 | Lifecycle | app-crash mid-open → herstel | ARM64 native | P1 |
| T-B1 | Whiteboard | host 10× start/stop, proc-growth | ARM64 native | P0 |
| T-B2 | Whiteboard | doc-schaal S/M/L dataset (definiëren) | ARM64 native | P1 |
| T-B3 | Whiteboard | open/wissel cycli + undo/redo | ARM64 native | P1 |
| T-C1 | Memory | mixed-workload soak 120 min (app-cycli+WB) | ARM64 native | P0 |
| T-C2 | Memory | per-proces private-bytes breakdown | ARM64 native | P1 |
| T-D1 | CPU/UI | event-loop latency probe tijdens load | ARM64 native | P1 |
| T-D2 | CPU | Ollama-inferentie + desktop idle-compete | ARM64 native | P2 |
| T-E1 | Display | simulated topology/DPI-wijzigingen | unit+sim | P1 |
| T-E2 | Display | echte multi-monitor | — | **BLOCKED** (hardware) |
| T-F1 | Connected | backend kill -9 → reconnect | e2e harness | P0 |
| T-F2 | Connected | offline→online + auth-expiry | e2e harness | P1 |
| T-F3 | Connected | backend-restart met open chat | e2e harness | P1 |
| T-G1 | Backup | restore in isolated dir + hash-verify | unit/e2e | P1 |
| T-G2 | Updater | download→staging→swap op CI-build | GH Actions x64 | P1 |
| T-G3 | Updater | interrupted download/write | unit | P2 |
| T-X1 | x64 smoke | wb_host_smoke op GH windows-latest | CI x64 | P0 (gate) |

## 12. Gefaseerd uitvoerbaar testplan

**Fase 4D.1 — Baseline & lifecycle ( ARM64 native, ~2u)**:
T-A1, T-B1, T-X1(CI). Doel: cumulatieve growth-detectie op
kort cycli. Reuse: soak_fase3-sampler + wb_host_smoke.

**Fase 4D.2 — Whiteboard workload (~3u)**:
T-B2 (definieer doc-dataset eerst: S=5pg, M=20pg, L=50pg+objecten),
T-B3, T-C2. Output: `tools/_wb_workload.csv`.

**Fase 4D.3 — Active soak (~2u runtime)**:
T-C1 mixed-workload soak 120 min: elke 10 min 1 app-cyclus +
whiteboard open/close; sampler per proces-tree. Acceptatie:
private-growth <10% over run, geen orphan-processen, geen
UI-freeze >500ms (T-D1 probe).

**Fase 4D.4 — Connected & Display (~2u)**:
T-F1..F3 via connected_e2e-harness (eigen backend, kill -9
tussen fases); T-E1 simulated topology. T-E2 blijft BLOCKED.

**Fase 4D.5 — Backup/updater (~1u)**:
T-G1..G3; updater-e2e op CI-build indien realiseerbaar, anders
unit-dekking documenteren als CI-VERIFIED.

Volgorde-logica: lifecycle/eerst (hoogste_leak-risico),dan
whiteboard (grootste resource),daarna lange soak (vereist stabiele
basis),connected/display (functioneel),updater (laatste,
meest afgeschermd).

## 13. Benodigde scripts en testdata

| Wat | Actie |
|---|---|
| `tools/app_cycle_stress.py` | NIEUW — open/close-N× sampling (base op soak_fase3) |
| `tools/wb_workload.py` | NIEUW — whiteboard-cycli + doc-dataset driver |
| `tools/soak_fase3.py` | UITBREIDEN — `--profile mixed`, per-proces CSV |
| `tools/_wb_docs/` | NIEUW — S/M/L documentfixtures (gegenereerd, geen user-data) |
| `tools/ui_latency_probe.py` | NIEUW — event-loop-latency histogram |
| connected_e2e | HERGEBRUIK — kill/backend-restart scenario's toevoegen |
| doc-dataset | whiteboard JS export-formaat uit `document.js` bestuderen |

## 14. Testomgevingsbeperkingen

- Enige physieke machine: Book4 Edge (ARM64). Geen x64-native
  hardware → T-X1 blijft CI/VM.
- Multi-monitor: **BLOCKED** — geen tweede display.
- GPU: Adreno X1-45 only; Intel/AMD/NVIDIA-claims NIET TESTBAAR.
- Ollama: afhankelijk van lokale model-beschikbaarheid.
- GUI-tests: headless-concept bestaat niet voor Tk — alle GUI-
  tests ต้องen interactief desktop (deze machine wel).
- Git-Bash python-nesting: wrappers spawnenChildren — PID's
  resolven via real-interpreter (patroon in admin_login_gui_verify).

## 15. Openstaande risico's

| Risico | Ernst | Status |
|---|---|---|
| LocalStorage 5MB-quota → stille doc-data-loss | P1 | NIET GETEST — T-B2 |
| Cumulatieve Tk/callback-lekkage bij app-cycli | P2 | NIET GETEST — T-A1 |
| WebView2-process accumulatie | P1 | partially Geverifieerd(F1.5 lifecycle, niet stress) |
| Event-loop UI-freeze onder load | P2 | geen instrumentatie — T-D1 |
| Connected reconnect-edge-cases | P1 | CODE-VERIFIED paths, runtime NIET |
| Updater e2e op echte install | P2 | CI-only |
| Display Guard multi-monitor | P1 | BLOCKED hardware |

## 16. Prioriteiten

1. **P0**: T-A1, T-B1, T-C1, T-F1, T-X1 — directe leak/crash/verbinding.
2. **P1**: T-B2/B3, T-C2, T-D1, T-E1, T-G1/G2, T-F2/F3.
3. **P2**: T-A2, T-D2, T-G3.
4. **BLOCKED**: T-E2 (hardware), native-x64 GUI (CI_PENDING).

## 17. Eindbeoordeling

**GO MET VOORWAARDEN** voor uitvoering van Fase 4D-testen.

Voorwaarden:
1. Testen in de fasen §12 — geen "alles tegelijk".
2. Geen productiecode-wijzigingen zonder separaat approval
   (deze audit is plan-only).
3. Elke test krijgt Test-ID + acceptatiecriteria vóór 실행;
   resultaten in eigen docs-bestand per fase.
4. BLOCKED-items (multi-monitor, native-x64 GUI) expliciet
  .closed houden — geen assumption-based PASS.
5. Bestaande ~2.256 tests + user-WIP (display_guard,
   release_orchestrator, connected_e2e) ongemoeid.

**Eerstvolgende concrete stap**: T-A1+T-B1 scriptbouw
(`app_cycle_stress.py`, `wb_workload.py`) — klein, reproduceerbaar,
geeft direct cumulatieve-growth-signaal. Wacht op goedkeuring.
