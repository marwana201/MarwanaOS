# MARWANAOS 1.0 — FASE 4D.2: Lifecycle Stress, Whiteboard Persistence & B-1 Fix

**Status: fixes + runs uitgevoerd. Productiecode:ALLEEN
`apps/file_manager.py` (B-1 + B-1b).** Bewijslabels: GEMETEN /
RUNTIME-VERIFIED / CODE-VERIFIED / THEORETISCH / NIET GETEST /
BLOCKED.

## 1. Git/WIP-controle

- `apps/file_manager.py`: **niet gewijzigd t.o.v. HEAD** — de bugs
  zaten in de committed baseline, geen user-WIP-conflict.
- Overige WIP (display_guard, release_orchestrator,
  connected_e2e, math_*) onaangeroerd.

## 2. B-1 fix — File Manager

### Oorzaak (CODE-VERIFIED)
`nav_button("↑", go_up, 48)` en `nav_button("⟳", render_list, 48)`
(apps/file_manager.py:126-127) evalueerden de functienamen **bij
toolbar-creatie** — de `def`s staan pas op regels 223/366 →
`UnboundLocalError` bij élke launch. File Manager was volledig
onbruikbaar.

### Fix (minimaal, productie'stijl)
```python
nav_button("↑", lambda: go_up(), 48)
nav_button("⟳", lambda: render_list(), 48)
```
Lambda-deferred callbacks — identiek aan het bestaande
`lambda: go(-1)`-patroon. Geen verplaatsing, geen refactor.

### Bonus-bug B-1b (BEVESTIGD, zelfde app)
Na de eerste fix crashte `render_list()` alsnog:
`border_color="transparent"` op CTkButton — customtkinter weigert
transparency voor border_color (`ValueError`). Enige occurrence in
de codebase; conventie in hetzelfde bestand is `BORDER`.
Fix: `border_color=BORDER` (subtiel randje, consistent met
toolbar-knoppen). Zonder deze fix had File Manager nog steeds
bij élke render gecrasht.

### Regressietests — `tools/test_file_manager_nav.py` (NIEUW, 3/3 PASS)
- launch zonder exception + toolbar-knoppen klikbaar
- échte omhoog-navigatie (subdir → parent pad in entry)
- 3× open/close zonder errors/leftovers

## 3. Lifecycle-stress — T-A1 (GEMETEN)

`tools/app_cycle_stress.py --cycles 10 --all-apps` — **26 apps ×
10 cycli = 260 launches**:

| Metric | baseline | c1 | c10 | final |
|---|---:|---:|---:|---:|
| procs | 1 | 9 | 9 | 9 |
| private MB | 40.6 | 389.3 | 392.8 | 393.1 |
| WS MB | 70.2 | 702.2 | 430.6 | 430.6 |
| cpu s | 0.4 | 18.8 | 163.1 | 163.2 |
| webview2 | 0 | 6 | 6 | 6 |

- **Growth first→last derde: +2.3%** (383.9→392.6MB) — binnen
  cache-noise; géén cumulatieve leak over 260 launches.
- **0 errors** (File Manager fix gevalideerd in stress),
  **0 leftover-vensters**, procs stabiel.
- cpu 163s/260 launches ≈ 0.63s per launch.
- WS-schommeling = Windows trimming (consistent F3.5).

**Conclusie T-A1 (10 cycli): PASS** — groeisignaal negatief.
20 cycli niet nodig: growthisico is afwezig, niet marginaal.

## 4. Whiteboard workload — T-B1 (GEMETEN)

`tools/wb_workload.py --cycles 10 --items 30 --persist --origin`:

- **9/10 cycli volledig schoon**: WBPORT → show → state-report →
  insert(204) → pages=1 → shutdown 204 → **rc=0 graceful** →
  procesboom 8→0 procs, 6×WebView2 opgeruimd.
- **c5 FAAL**: geen state-report binnen 30s (procs=8, wv2=6 —
  WebView2 wél omhoog, JS reportte niet). Zie §7 flake.
- Private-growth over 10 insert-cycli: **+1.1%** (434→439MB) —
  geen host/WebView2-lek.
- **persist: match=True** (doc-id identiek na herstart zelfde
  origin) — RUNTIME-VERIFIED, consistent met 4D.1.
- **origin: differs=True** — andere poort = andere doc-id, elke
  run reproduceerbaar.
- ldb-profiel: elke cyclus nieuwe origin → +~13KB localStorage
  (10 origins geisoleerd — geen cross-contaminatie).

## 5. Testdataset & storage-probe (T-B2)

`tools/wb_storage_probe.py` — ladder S(50×100c)/M(200×300c)/
L(800×800c) via echte inserts; storage-metriek = **alleen
Local-Storage-leveldb** (UDF-caches gefilterd).

| Fase | leveldb KB | doc-keys |
|---|---:|---:|
| boot | 0 | 0 |
| insert-S | ~0 | 0→1 |
| insert-M/L | ~2.4MB* | 1 |
| shutdown | 7.5–16MB | 1–2 |

\* commit-batching: leveldbCommitted pas bij shutdown/compile-
grenzen — piekmeting vlak vóór shutdown is onbetrouwbaar
(GEMETEN,zie §6).

**Dataset-karakterisering** (via inserts, geen echte bestandsdocs —
whiteboard-documenten leven in localStorage, niet als bestand):
S≈50 objecten, M≈250, L≈1050 objecten op één pagina;
JSON-grootte incidentie ≈ 0.5–1.5KB/object + tekst. Multi-page
docs: **NIET drivable** — lesson-pad ((/__wb_lesson, max 30
pagina's) zet `lesson_mode` → autosave gesuspendeerd; geen
page-switch API via HTTP. Beperking, geen bug.

## 6. localStorage-quota — runtime-uitslag

Twee quota-runs (compressibel én incompressibel toevalstekst,
200×4000 tekens/batch ≈ 0.8–1.2MB):

- Leveldb plateau's **bleken commit-batching**: writes worden
  deferred en flushed bij shutdown (7.2–7.5MB endingstand).
  Met 8s-extra-hermeet was het plateau reëel maar was het
  **write-behind**, geen setItem-falen.
- **Geen quota-fout waargenomen tot ≥7.5MB leveldb** — werkelijke
  WebView2-quota (>5MB) is RIJP-veeld;
  NIET GEMETENExacte Grense. Quota-overschrijding:
  **NIET GETEST** (vereist ~10MB+ incompressibele docs).
- Foutpad (setItem→throw→state='error') blijft CODE-VERIFIED;
  index/doc-split-weerspiegeld.

## 7. Open punt: whiteboard-start-flake (vermoedelijk, P2)

2/12 starts (c2 in 4D.1, c5 hier) geen state-report binnen 30s
ondanks volledige WebView2-spawn (wv2=6). Patronen:
- Optreedt pas na meerdere opeenvolgende hosts →-resource-
  contention (vorige host's WebView2-browser-proces +
  gedeelde UDF per storage-dir).
- De probe-runs (verse storage-dir per run) hadden 0/3 flakes;
  workload hergebruikt één storage-dir → correlatie.
- Concurrente pytest-belasting van de gebruiker is een
  alternatieve verklaring — NIET uitgesloten.

**Classificatie: vermoedelijke bug / 환경afhankelijk —
GEEN bevestigde productbug.** Aanbeveling 4D.3: dedicated
start-latency-test (20× herstart, zelfde storage) om
contention-vs-race te scheiden; evt. host-side state-ready
timeout/logging.

## 8. Origin/persistentie — integrale bevinding (P1-beoordeling)

Productiepad (`whiteboard_window.py:353`): `candidates=[47832,0]`
→ bij bezetting van 47832 ephemeral port → **andere origin →
lege bibliotheek** (documenten niet verwijderd,maar onzichtbaar;
RUNTIME-VERIFIED zowie oral). Impact: reële maar smalle
scenario's (parallelle host, zombie-port). preferred-port dekt
99% van de gevallen. **Classificatie: bekende
beperking met P1-potentieel → Solutionsanalyse (server-side
doc-store of origin-stable fallback) verd-Ablesing in 4D.3+.**

## 9. Bugsregister

| ID | Bug | Status |
|---|---|---|
| B-1 | File Manager UnboundLocalError go_up/render_list | **OPGELOST** + regressietest |
| B-1b | border_color="transparent" CTkButton crash | **OPGELOST** (zelfde fix-scope) |
| B-2 | wb-start state-timeout flake (~15%) | VERMOEDELIJK — 4D.3-onderzoek |
| B-3 | localStorage origin-shift | BEKENDE BEPERKING — P1-analyse apart |
| B-4 | localStorage quota-foutpad | CODE-VERIFIED, runtime NIET getriggerd |

## 10. Rest-risico's

- 20-cycli-app-stress niet gedraaid (10 genoeg voor growthisico).
- Multi-page/wissel-documenten NIET drivable via IPC.
- quota-hard-grens NIET GEMETEN.
- c5-flake oorzaaksanalyse open.
- app-crash-mid-open (T-A2), window-drag/minimaliseer-loops,
  Connected uptime — 4D.3+ scope.

## 11. GO/NO-GO Fase 4D.3

**GO MET VOORWAARDEN**:
1. B-1(B-1b) fix is committed-klaar; Inclusion in release-
   pipeline vereist.
2. 4D.3 prioriteit: (a) wb-start-flake isolatie,
   (b) mixed-workload soak (app-cycli + whiteboard resistent),
   (c) T-A2 crash-recovery, (d) Connected backend-kill.
3. B-3/B-4-oplossingsanalyses Separaat voorleggen — GEEN
   opslagarchitectuur-wijziging zonder approval.
