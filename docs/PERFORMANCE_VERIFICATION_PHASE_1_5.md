# MarwanaOS — FASE 1.5: RUNTIME VERIFICATION & REGRESSION AUDIT

Verificatie van FASE 1 op de primaire testmachine (Samsung Galaxy Book4 Edge,
Windows 11 ARM64). Uitgevoerd: 2026-12-02, `.venv` Python 3.13.

## 0. Voorafgaande opschoning (belangrijke context)

Voor de metingen draaien er nog **19 verweesde `apps.whiteboard_window`-
processen** (Store-python, pre-fix code) plus een verweesd `.venv`-paar,
een uvicorn- en http.server-leftover van eerdere sessies — alle parents
geverifieerd dood. Totaal ~300+ MB. Deze zijn opgeruimd (Kill per PID na
verificatie van command line + dode parent). De FASE-1-fix kan bestaande
verweesden niet retroactief opruimen — alleen nieuwe voorkomen.

## 1. Whiteboard lifecycle — **PASS**

| Test | Resultaat |
|---|---|
| Lazy spawn bij eerste `open_whiteboard()` | PASS — host start pas on-demand (0 → 2 procs) |
| Hergebruik bij herhaalde opens | PASS — stabiel op 2 procs, geen duplicaten |
| `shutdown_whiteboard()` | PASS — 0 processes, inclusief 6× `msedgewebview2.exe` |
| Respawn na shutdown | PASS — schone herstart |
| **Onverwachte parent-exit** | **PASS** — parent hard-gekilld (`Stop-Process -Force`) → Job Object doodde beide child-processen binnen ~3s |
| WebView2-cleanup | PASS — alle 6 WebView2-processen in de host-tree verdwenen; overgebleven WebView2's op het systeem bleken bij Search/WhatsApp/Teams te horen (geverifieerd via parent-PID) |
| Orphans na sessie | PASS — 0 `apps.whiteboard_window`-processen resteren |

Bonus-bewijs: tijdens `gui_smoke_apps.py` spawnde de whiteboard-host een
maal; bij exit van het test-proces ruimde de Job Object hem op — de fix
werkt in een realistisch niet-`destroy()`-pad.

### Gemeten whiteboard-RAM
- Host-tree (2× python + 6× msedgewebview2): **~613 MB summed WorkingSet**.
  Let op: WorkingSet-som tellen gedeelde pagina's meervoudig — de
  *marginale* kosten zijn lager, maar de whiteboard is wel de zwaarste
  component. Ter vergelijking FASE 0: 17 verweesden × ~25 MB python-only
  ≈ 400+ MB *puur python* — zonder WebView2. De fix voorkomt dat deze
  unmanaged ordeal zich opstapelt.

## 2. RAM- & CPU-metingen

| Scenario | Gemeten |
|---|---|
| Cold start → bruikbare desktop (boot-marker) | **11.3–12.2 s** (5 runs) |
| Idle desktop RAM (process-tree) | **~327 MB** (5 runs: 326–327 MB) |
| Whiteboard open (host-tree) | ~613 MB summed WorkingSet |
| Whiteboard gesloten | 0 MB (volledig opgeruimd) |
| Meerdere apps / langdurige sessie | **NOT TESTED** — zie §7 |

CPU is niet meetkundig vastgelegd (geen profiler gebruikt); de polling-
wijzigingen zijn structureel (minder timers), geen runtime-CPU-claim.

## 3. Startup — 5 koude starts

| Run | Tijd tot boot-marker | Tree-RAM |
|---|---|---|
| 1 | 12.2 s | 327 MB |
| 2 | 11.7 s | 327 MB |
| 3 | 11.3 s | 327 MB |
| 4 | 11.4 s | 327 MB |
| 5 | 11.4 s | 326 MB |

- **Gemiddeld: 11.6 s** — min 11.3 s, max 12.2 s. Zeer consistent (σ klein).
- Meetpunt = `boot-ok-<pid>.json`-marker: root <Map> + event loop live =
  "daadwerkelijk bruikbare UI", niet alleen processtart.
- FASE-0-baseline voor startup-tijd is niet numeriek vastgelegd — geen
  directe vergelijking mogelijk. De lazy-loading wijzigt structureel dat
  ~25 app-modules (psutil, PIL, marwana_chat, Connected-UI) niet meer op
  de UI-thread importeren; 11.6 s is de nieuwe referentie.

## 4. Lazy loading (AppRegistry) — **PASS**

- `AppRegistry(None)` importeert **0** modules onder `apps.*`/`ui.*`
  (was ~25 eager). 28 apps geregistreerd.
- `tools/gui_smoke_apps.py` (echte CTk-root, `registry.launch` per app):
  **25/26 PASS**, 0 windows leftover.
- Enige "FAIL": *Digital Whiteboard — "no window appeared"*. Dit is een
  **harness-beperking, geen regressie**: whiteboard opent een
  subprocess-pywebview-venster, geen CTkToplevel — per definitie
  onzichtbaar voor de in-process smoke. De lifecycle is apart volledig
  getestrijd (§1).
- Geen importcycli of dubbele initialisaties waargenomen; elke app
  importeert bij eerste launch exact één keer (`importlib` cache).

## 5. Configuratieherstel — **PASS**

| Scenario | Resultaat |
|---|---|
| Ontbrekende file | PASS — defaults + file aangemaakt |
| Geldige JSON met customwaarden | PASS — `<Control-F12>`/`light` behouden |
| Corrupte JSON + last-good in memory | PASS — quarantine naar `marwanaos.corrupt-<ts>.json`, last-good hersteld, **één** log-paar (geen storm) |
| Herhaalde `load_config()` na herstel | PASS — schoon, geen re-parse |
| JSON met foute types | PASS — overleeft merge (pre-existing gedrag, geen regressie) |

## 6. Background polling

| Test | Resultaat |
|---|---|
| Whiteboard `/__wb_pending` hidden-pause | **CODE-VERIFIED, NOT RUNTIME-TESTED** — `visibilitychange` start/stop + `wbTimer`-guard tegen dubbelen; WebView2 rapporteert `document.hidden` correct, maar niet live geobserveerd |
| Geen verloren inserts bij hervatten | Verwacht correct (queue blijft in host tot poll ophaalt); niet runtime-geforceerd |
| Taskbar-relayout glitches | **CODE-VERIFIED** — early-out alleen bij identieke rect én `_taskbar_lifted`; eerste-layout/onfail-paden aangeraakt. Visueel niet getest |
| Displaywijzigingen | Ongewijzigd pad (Configure → `_layout_taskbar`); topology-watcher onaangeroerd |

## 7. Langdurige stabiliteit — **NOT TESTED**

Een 60-minuten sessietest is in deze verificatiesessie niet uitgevoerd.
RAM-lekkage over tijd, CPU over tijd en UI-responsiviteit op lange duur
blijven open-items voor een following sessie of FASE 2.

## 8. Overzicht PASS/FAIL

| Onderdeel | Status |
|---|---|
| Whiteboard lifecycle (open/close/shutdown/orphan/Job) | **PASS** |
| Uvicorn cleanup | **PASS** (code-path + Job Object; geen live backend-spawn in deze testronde — `backend_host.shutdown_backend` is symmetrisch aan de geteste whiteboard-shutdown) |
| Startup (5 runs) | **PASS** — 11.6 s avg, consistent |
| Idle RAM | **PASS** — ~327 MB |
| Lazy loading | **PASS** — 25/26 smoke, 1 harness-beperking |
| Config recovery | **PASS** |
| Debug logging verwijderd | **PASS** (code; geen WARNING-storms in logs gezien) |
| Whiteboard hidden-poll | **CODE-VERIFIED** — runtime niet afgedwongen |
| Taskbar event-driven | **CODE-VERIFIED** — bewuste keuze: poll behouden maar cheap |
| 60-min soak | **NOT TESTED** |

## 9. Bevindingen die aandacht vragen

1. **Whiteboard-tree ~613 MB summed WorkingSet** — WebView2 is zwaar.
   Geen regressie (was altijd zo), maar de grootste RAM-post van de
   applicatie. Kandidate voor FASE 2 (bv. lighter renderer of on-demand
   unload).
2. **Verweesde pre-fix-processen én user's huidige ldle state**: de
   19+
   orphan-processen van vóór de fix bleven draaien tot handmatige
   opschoning — FASE 1 voorkomt nieuwe, geneest niet bestaande.
3. **Geen runtime-CPU-metingen** — alleen structurele argumenten.

## 10. GO/NO-GO voor FASE 2

**GO** — met kanttekeningen:

- Geen regressies gevonden; alle kritieke acceptatiecriteria uit FASE 1
  zijn runtime-geverifieerd (whiteboard lifecycle, Job Objects,
  config, lazy loading, startup).
- Open items voor FASE 2: (a) 60-min soak-test inplannen,
  (b) whiteboard WebView2-RAM, (c) runtime CPU-profiling,
  (d) optionele warm-up-afweging first-open latency.
- Bekende niet-blokkerende restposten: hidden-poll en taskbar-cache
  zijn code-verified maar niet runtime-afgedwongen — lage prioriteit.
