# MARWANAOS 1.0 — FASE 4D.1: Lifecycle Baseline & Stress Instrumentation

**Status: testinfrastructuur + baseline-runs. Geen productiecode
gewijzigd.** Bewijslabels: GEMETEN / RUNTIME-VERIFIED /
BUILD-VERIFIED / CODE-VERIFIED / THEORETISCH / NIET GETEST /
BLOCKED.

## 1. Opgeleverde instrumenten

| Tool | Doel | Status |
|---|---|---|
| `tools/app_cycle_stress.py` | T-A1: herhaalde open/close van echte apps in één sessie | RUNTIME-VERIFIED |
| `tools/wb_workload.py` | T-B1/B2/C2: whiteboard-host-cycli, inserts, persistentie/origin-checks | RUNTIME-VERIFIED |

Beide: geïsoleerde `APP_DATA_DIR`/`MARWANAOS_DATA_DIR` (tempdir),
ephemere poorten, begrensde time-outs, CSV-output, cleanupALWAYS.

## 2. Architectuur & meetmethode

**app_cycle_stress**: identical aan `gui_smoke_apps.py`-patroon
(g_registry.launch → CTkToplevel-detectie → WM_DELETE_WINDOW-close)
+ psutil-sampling van eigen proces + recursive children.
Apps draaien in-process → private/WS/cpu van de main interpreter;
child-processen (whiteboard-host, WebView2) apart geteld.
CTkToplevel-detectie is **recursief** (les uit connected_e2e:
dialogen parenten aan owner, niet root). `hotkey_manager`-stub
omdat Settings `app.hotkey_manager` bij launch leest (productie:
main.py:84).

**wb_workload**: hergebruikt `wb_host_smoke.py`-patroon (subprocess
`python -m apps.whiteboard_window <poort>`, WBPORT-parse) plus:
- `POST /__wb_show` vóór inserts — de `/__wb_pending`-poll draait
  alleen bij `document.hidden=false` (F1.5 visibilitychange-design);
  zonder show drainet de queue nooit. **GEMETEN**: inserts zonder
  show blijven in de queue hangen.
- `POST /__wb_insert` met echte `{kind:"text"}`-items →
  `insertExternal`-pad → echte documentmutaties + autosave.
- `GET /__wb_state` read-back (document_id, page_count) na
  `wait_state`-poll (30s — eerste boot is traag).
- Meting: procesboom private/WS/cpu, `msedgewebview2`-telling,
  leveldb-grootte onder `MARWANAOS_DATA_DIR`, start/stop-latency.

## 3. Baseline-resultaten

### T-A1 app-cycle stress — 2 cycli × 26 apps (GEMETEN)

| Metric | baseline | c1 | c2 | final |
|---|---:|---:|---:|---:|
| procs (boom) | 1 | 9 | 9 | 9 |
| private MB | 40.6 | 401.7 | 363.1 | 362.8 |
| WS MB | 70.3 | 729.5 | 399.1 | 398.6 |
| cpu s | 0.4 | 20.1 | 40.4 | 40.5 |
| webview2 | 0 | 6 | 6 | 6 |

- Private-growth c1→c2: **-9.6%** (geen cumulatieve groei;
  WS-daling = Windows trimming, consistent met F3.5).
- leftover-vensters: **0**; procs stabiel (whiteboard-host is
  lazy-singleton, blijft lopen tot script-einde → parent-watchdog
  killt 'm — implciettested).
- cpu 40.5s / 52 launches ≈ 0.78s cpu per launch —.acceptabel.

### T-B1 whiteboard workload — 2 cycli + persist + origin (GEMETEN)

| Cyclus | procs | priv MB | wv2 | ldb KB | shutdown |
|---|---:|---:|---:|---:|---|
| c1 inserted | 8 | 436.2 | 6 | 0* | rc=0 graceful |
| c2 inserted | 4 | 118.5 | 2 | 8 | rc=0 graceful |
| persist seed | — | — | — | 11 | rc=0 |
| persist restart (zelfde poort) | 8 | 278.8 | 6 | 11 | rc=0 |
| origin restart (andere poort) | 8 | 355.3 | 6 | 11 | rc=0 |

\* leveldb wordt async geflusht; piekwaarden lopen — proxy, niet
exacte byte-telling (beperking,zie §6).

**Persist-check**: herstart zelfde poort+storage →
`document_id 69ca7d11…` **identiek** → localStorage-persistentie
**RUNTIME-VERIFIED**.

**Origin-check**: herstart ándere poort, zelfde storage →
`document_id 51f85a43…` **verschillend** → de whiteboard-library
is origin-keyed op `127.0.0.1:PORT`. **Empirisch bewijs voor de
T-B2-port-risico**: een host die op een andere poort start ziet
een lege bibliotheek. De preferred-port 47832 mitigeert dit in
productie, maar port-0-fallback (`candidates=[47832,0]`) riskeert
het —zie §5.

## 4. Bevestigde bugs

### B-1 · File Manager launch-crash — **BEVESTIGD, P1**

- **Repro**: `AppRegistry.launch(FileManager)` → directe exception.
  2/2 cycli identiek.
- **Fout**: `UnboundLocalError: cannot access local variable
  'go_up'`
- **Oorzaak**: `apps/file_manager.py:126` geeft `go_up` als
  command door aan `nav_button(...)` — de naam wordt bij het
  *aanmaken* van de toolbar-btn geevalueerd, maar `def go_up()`
  staat pas op regel 366. Python resolved de closure te laat →
  crash vóór de app überhaupt opent.
- **Impact**: File Manager is **volledig onbruikbaar** in deze
  build. Let op: bestand staat in de user's WIP-lijst — mogelijk
  mid-refactor.
- **Fix (niet uitgevoerd — prod-wijziging vereist approval)**:
  `lambda: go_up()` of verplaats de `def` boven de toolbar-code.
- **Regressietest**: app-cycle smoke moet File Manager obligated
  dekt (launch zonder exception) — zit al impliciet in
  gui_smoke_apps.

### B-2 · whiteboard c2 state-report-timeout — **vermoedelijk,
P3**

Tweede opeenvolgende host-start rapporteerde geen state binnen
30s (procs=4, wv2=2 → WebView2Trees halfopgestart). Geen reproduceren
op herhaling; waarschijnlijk resource-contention met de net
beëindigde c1-WebView2-processen. Observatie voor 4D.2, geen
bevestigde bug.

## 5. T-B2 localStorage-onderzoek

**CODE-VERIFIED** (`whiteboard/app/src/persistence.js`):
- Opslag: `localStorage` keys `marwanaos.wb.doc.<id>` +
  `marwanaos.wb.index` + `marwanaos.wb.current`; legacy
  `marwanaos.whiteboard.document.v1` eenmalig gemigreerd.
- Elke autosave (600ms debounce) schrijft het **volledige
  document-JSON** — O(doc-grootte) per save.
- `setItem` gooit bij quota → `DocumentStore.flush()` →
  `state='error'` + `lastError` → **UI-zichtbaar** (save-state),
  niet stilzwijgend op store-niveau. Gedeeltelijk stil scenario:
  doc-slaagt-maar-index-faalt → document orphaned (op schijf,
  onbereikbaar via bibliotheek).
- **Geen expliciete quota-afhandeling** — leunt op browserlimiet
  (~5–10MB/origin, niet gegarandeerd).

**RUNTIME-VERIFIED** (deze run):
- Persistentie over herstart: **PASS** (zelfde doc-id).
- Origin-dependentie: **BEVESTIGD** — andere poort = andere
  origin = andere/lege bibliotheek.

**NIET GETEST**:
- Workelijke quota-overschrijding (vereist ~5MB+ document of
  DOM/save-state-inspectie — geen JS-eval-interface op host).
- Gedrag bij index/doc-split-failure.
- Documentgrootte-verdeling S/M/L (dataset voor 4D.2).

**Beoordeling**: P1-risico **gedeeltelijk bevestigd** —
origin-shift is reëel maar gemitigeerd door preferred-port;
quotumData-loss is CODE-VERIFIED pad maar NIET runtime-
getriggerd. Geen 생산iecode-wijziging; oplossing (bv.
IndexedDB-backend of server-side doc-store) is een aparte
analyse voor 4D.2+.

## 6. Beperkingen & niet-uitgevoerde tests

- 2-cycli-baseline is **te kort** voor leak-conclusies — doeleinde
  was instrument-validatie + bug-vangst, niet growthisico.
- ldb-grootte is een async-flush-proxy; logische doc-grootte niet
  direct meetbaar zonder JS-eval (host-interface-bescheidenheid).
- Document-open/switch/nieuw is **NIET drivable** via HTTP —
  alleen insert/state/shutdown. Documentbibliotheek-switching
  blijft NIET GETEST (vereist evaluate_js of UI-drive).
- Long-running sessie (uren) — 4D.3 mixed-soak.
- app_cycle_stress dekt geen window-drag/minimaliseer-loops,
  geen crash-mid-open scenario (T-A2).
- c2-whiteboard-flake: zie B-2.

## 7. Resultaat & aanbeveling 4D.2

**Instrumenten: GO** — beide scripts reproduceerbaar, metingen
gekoppeld aan juiste procesbomen, cleanup aantoonbaar, testdata
geïsoleerd, geen prodcode-wijziging.

**Bugs**: B-1 is een **release-blocker-klasse bevinding** (app
crasht bij launch) — recommend direct fix + regression in
ui_smoke. Wacht op approval.

**4D.2-aanbeveling**:
1. **Fix B-1** (1-regel) + gui_smoke-regressie.
2. app_cycle_stress opschalen naar 10–20 cycli (rij~30–60 min) voor
   echte growth-data.
3. wb_workload: doc-dataset S/M/L genereren + opschalen naar
   50–200 items/cyclus; quota-grens benaderen metProgressieve
   text-chars (meet save-state-falen via state-of-DOM niet
   beschikbaar → gok op leveldb-delt + host-geheugen).
4. T-B2-oplossingsanalyse (IndexedDB vs server-store) apart
   voorleggen — GEEN architectuurwijziging zonder approval.
