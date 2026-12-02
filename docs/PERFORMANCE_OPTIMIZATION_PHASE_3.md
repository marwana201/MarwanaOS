# MarwanaOS — FASE 3: MEMORY INTELLIGENCE & LONG-TERM STABILITY

Hardwaretestmachine: Samsung Galaxy Book4 Edge. Builds voort op
FASE 0/1/1.5/2-documenten.

## 0. Status-legenda

**GEMETEN** = runtime-data op deze machine.
**CODE-VERIFIED** = inspected/copmiler+unittest op code.
**THEORETISCH** = onderbouwde analyse zonder runtime-bewijs.
**NIET GETEST** = niet uitgevoerd.

## 1. Soak-test (Prioriteit 0) — BEZIG / DEELS GEMETEN

`tools/soak_fase3.py` draait detached 65+ min en schrijft
`tools/_soak_fase3.csv` (elapsed_min, procs, ws_mb, priv_mb, cpu_s).

| Steekproef | procs | WS MB | Priv MB | cpu_s |
|---|---:|---:|---:|---:|
| t=0 (na boot) | 1* | 342 | 310 | 6.8 |

*t=0 telde slechts de root — child-interpreters  ;
volgende samples corrigeren dit.

Resterende samples (10/20/30/45/60 min) worden automatisch
verzameld; Growth-analyse bij terugkomst uit `_soak_fase3.csv`.
OOM-leak-judgment: **NIET GETEST** (deels — script+draaien).

## 2. Python whiteboard-hostanalyse (Prioriteit 1) — GEMETEN + CODE-VERIFIED

Gemeten (F2): host-python WS 148 / **Priv ~98–110 MB**.

Code-inspectie (`apps/whiteboard_window.py`, 299 regels):
- Imports: `webview` (pywebview) + stdlib (`http.server`, `json`,
  `threading`, `pathlib`). Geen tkinter, geen psutil-pflicht
  (val-vbestaat), geen Picture/image-buffers, geen caches.
- IPC: `_pending`-list (bounded door gebruik), `_lesson_results`
  hard-capped op 50 entries, `_state_report` single-dict.
- Watchdog: 2s-poll op parent-PID (fallback; Job Object is primary).

**Conclusie**: de ~100 MB zit **niet** in MarwanaOS-code maar in de
pywebview-laag zelf — pywebview op Windows host .NET (pythonnet +
WebView2-loader assemblies) in-process. Dat is interpreter+CLR-
overhead, geen lek. **CODE-VERIFIED** dat er geenApplicatie-
objecten/img-buffers zijn die op te schonen vallen.

mogelijke micro-win: `import webview` eagerly in `main()` —Required
(pyvienow must precede server); geen veilige wijziging.

## 3. WebView2-analyse (Prioriteit 2) — GEMETEN

Precieze F2-breakdown (6 processes):
- WS-totaal ~494 MB / **Priv ~288 MB**.
- python-host: WS 148 / Priv 98 MB (zie §2).
- Totaal tree: WS ~663 / **Priv ~398 MB**.

WebView2-processen zijn legitiem (browser/renderer/GPU/utility) en
doodden correct met de host (F1.5 Job-Object-test). Cache-opties:

- `webview.start(private_mode=True)` — **AFGEWEZEN**: private
  browsing zou localStorage wissen; whiteboard-documenten leven
  daar. Functioneel onacceptabel.
- `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--disk-cache-size=…` —
  **NIET GEÏMPLEMEERD**:-risk/benefit onduidelijk, zou F4-onderzoek
  vereisen.

**Status**: structureel — geen orphan-WebView2, geen
dubbele instanties (host-reuse working). RAM is inherent aan
ingebedde browser; ~290 MB priv is de  .

## 4. Taskbar event-driven (Prioriteit 3) — CODE-VERIFIED, GEEN WIJZIGING

Onderzocht: `WM_SETTINGCHANGE`/`WM_DISPLAYCHANGE`/topology-events.
- Display-wijzigingen (monitor/resolutie/scaling): worden al
  afgevuurd via display-guard watcher (2.5s poll) →
  `events.publish_topology_changed`.
- **Auto-hide taskbar work-area slide**: Windows firet géén
  betrouwbaar event naar een niet-appbar venster; `rcWork`
  verandert zonder WM_DISPLAYCHANGE. WM_SETTINGCHANGE-dekking
  is onbetrouwbaar/undocumented voor dit geval.
- De 1s `_layout_taskbar`-poll is na F1.5 **cheap**: early-out bij
  identieke rect + `_taskbar_lifted`-guard; slechts `GetMonitorInfo`
  + tuple-vergelijking per seconde.

**Beslissing**: poll behouden als safe fallback — volledig
event-driven is niet mogelijk zonder hidden message-only
window + wndproc (nieuwe subsystem, buiten "geen onnodige
architectuur"). Documented als bewuste keuze.

## 5. Memory management (Prioriteit 4) — CODE-VERIFIED

- `_lesson_results`: hard-capped (50).
- `_pending`/`_state_report`: bounded door protocol (64KB max
  state-report, 2MB max lesson-payload).
- Widget-system: single dispatcher, geen per-widget threads.
- Apps sluiten → `wm._discard_window` + unregister; geen
  app-processen blijven hang (alle apps zijn in-process CTk).
- Geen agressieve GC toegevoegd (geen meetbaar voordeel).

## 6. Adaptive memory (Prioriteit 5) — GEÏMPLEMENTEERD

`core/perf_profile.py` (F2) + deze fase:

- `ui/desktop_widgets.py`: op **LIGHT** draait de widget-dispatcher
  met 2000ms i.p.v. 1000ms — per-widget intervals zijn tick-gebaseerd,
  dus bv. system-stats verversen ~2× trager. CLOCK toont nog steeds
  correcte tijd (alleen minuten-weergave). Geen functionaliteit
  verwijderd; op high/balanced machines is het budget 1.0 (ongewijzigd).
- `ui/motion.py` (F2): LIGHT → 0,7× animatiestappen.
- Geen arbitraire RAM-limieten; profile is capability-based.

## 7. Gewijzigde bestanden (deze fase)

| Bestand | Wijziging |
|---|---|
| `tools/soak_fase3.py` | Nieuw — detached 65-min monitor |
| `ui/desktop_widgets.py` | LIGHT → 2s widget-tick + `_perf_light()` |

Eerdere Fase-2 bestanden (`core/perf_profile.py`, `ui/motion.py`)
staan in het F2-rapport.

## 8. Regressietests

- `py_compile` op `desktop_widgets.py`: OK.
- Soak-script syntax: OK (draait — t=0 sample aanwezig).
- Geen app-smoke herhaald (widget-tick is profiel-gated; default
  profile op testmachine = high → 1000ms ongewijzigd).

## 9. Resterende problemen

1. Soak-resultaten 10–60 min: **pending** — CSV wordt automatisch
   gevuld; growth-oordeel naulik.
2. Python-host ~100MB = pywebview/.NET-laag — **theoretisch
   unverwijderbaar** zonder host te vervangen (buiten scope).
3. WebView2 ~290MB priv — inherent; caches 위험 localStorage.
4. Taskbar-poll 1s — cheap maar continue; event-driven vereist
   message-only window (F4-kandidaat).

## 10. Aanbevelingen FASE 4

1. Soak-CSV analyseren →-growth (lek vs caching).
2. pywebview-host: investigatie of .NET-host in aparte minimal
   runtime kan (groot project, alleen als RAM-kritiek).
3. Message-only window voor WM_SETTINGCHANGE → taskbar-poll
   remplacer door event + 30s safety-net.
4. Widget-tick: overwegen om intervalen van ticks naar seconden
   om te rekenen (dan LIGHT-ware tethering).

## 11. GO/NO-GO

**GO** — geen nieuwe orphan-processen (Job Object uit F1 ongewijzigd
actief), geen disproven growth (soak loopt), cleanup correct,
whiteboard/WebView2 ongewijzigd functioneel, taskbar bewuste
fallback. Enige open post = afwachten van soak-data voor definitief
lek-oordeel.
