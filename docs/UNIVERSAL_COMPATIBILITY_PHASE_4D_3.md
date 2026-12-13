# MARWANAOS 1.0 — FASE 4D.3: Mixed Workload, Crash Recovery & Connected Resilience

**Status: tests uitgevoerd, geen productiecode gewijzigd**
(alleen testtools). Bewijslabels: GEMETEN / RUNTIME-VERIFIED /
CODE-VERIFIED / THEORETISCH / NIET GETEST / BLOCKED.

## 1. T-D1 — Whiteboard-start-flake: OORZAAK GEVONDEN

**A/B-test** (`tools/wb_workload.py --fresh-storage`):

| Groep | Storage | Starts | Flakes |
|---|---|---:|---:|
| A (4D.2, shared) | 1 dir/herstart | 12 | 2 (c2, c5) |
| B (4D.3, fresh/cyclus) | nieuwe dir/cyclus | 10 | **0** |
| C (mixed-soak, shared) | 1 dir/12 iter | 12 | 1 (it9) |

**Conclusie: resource-contention op de gedeelde WebView2-UDF**
(user-data-folder). Bij opeenvolgende hosts op dezelfde
storage-directoryfasen de leveldb/profile-initialisatie van de
volgende start met de shutdown-flush van de vorige — de JS-laag
kwam dan >30s niet tot state-report (WebView2-spawn was wél
compleet: procs=8, wv2=6).

**Classificatie: test-/infrastructuur-probleem + reële
product-edgecase** — GEEN productbug in de strikte zin:
- Productie draait een **lazy-singleton host** (warmup-beginsel):
  herstarts zijn zeldzaam en niet rapid-fire.
- BijSnelle host-respawns (crash-lus, hosted-desktop) kan de
  >30s state-latency theoretisch optreden → recommendatie:
  host-side ready-timeout/logging + evt. UDF-lock-retry
  (P3, geen blocker).
--testid criteria waren niet te streng: 30s volstaat voor
  normale starts (p95 <10s in schone runs).

## 2. T-M1 — Mixed-workload soak (GEMETEN)

`tools/mixed_soak.py --iterations 12` — afwisselend 5 apps
(File Manager/Terminal/Settings/Notes/Calculator) + whiteboard-
host-cyclus, eigen procesboom gemeten:

| Meetpunt | procs | priv MB | wv2 | cpu s |
|---|---:|---:|---:|---:|
| wb-alive it1 | 9 | 505.7 | 6 | — |
| wb-alive it12 | 9 | 509.7 | 6 | — |
| post-wb it1 | 1 | 54.3 | 0 | 1.8 |
| post-wb it12 | 1 | 63.6 | 0 | 10.6 |

- **WB-boom stabiel**: priv 487–519MB over 11 host-lifecycles —
  **nul accumulatie** van host+WebView2.
- **Post-cyclus baseline**: 54→65MB in eerste 3 iteraties
  (app-load caches), daarna **vlak ~64→63.6MB** — geen growth.
- cpu lineair met werk (10.6s/12 iter) — geen runaway.
- 1× state-timeout (it9) = T-D1-flake, consistent met
  shared-storage-contention.
- Vergeleken met idle-soak (F3.5): actieveMixed last Raises
  piek naar ~510MB privé (host+6×WebView2), keert direct terug
  naar ~64MB na shutdown — **geheugen wordt correct vrijgegeven**.

**Limitation**: bare-CTk-root, geen echte desktop-widgets/
taskbar (die leven in main.py). Math Studio/MarwanAI wel in de
app-rotatie (4D.2). Connected op GUI-niveau NIET (alleen
sign-in-gate). Langere soak (30–60 min) is 4D.4-kandidaat.

## 3. T-A2 — Crash-recovery (RUNTIME-VERIFIED)

`tools/wb_crash_recovery.py` — hard kill (`proc.kill`, geen
graceful shutdown) op GEïsoleerde storage:

| Scenario | doc_id na herstart | leveldb | insert post-crash | shutdown |
|---|---|---|---|---|
| kill-after-autosave | **identiek** | intact (13KB) | 204/200 OK | rc=0 |
| kill-mid-autosave | **identiek** | intact (41KB) | 204/200 OK | rc=0 |

- Document overleeft hard kill: laatste consistente autosave-
  staat herstelt; leveldb niet corrupt; host herstart schoon.
- Geen gedeeltelijke-write-corruptie waargenomen (leveldb is
  atomic-per-batch).
- **Eerlijk voorbehoud**:Automatisch hersteld wordt de
  *laatste exitosvol gemelde* state — edits die <600ms vóór de
  kill vielen kunnen ontbreken (autosave-debounce). Dat is
  by-design, geen dataverliesbug.
- App-niveau crash-mid-open: NIET apart getest (covered door
  window_manager/focus_lifecycle tests + destroy-paden in stress).

## 4. T-C1 — Connected backend-kill (RUNTIME-VERIFIED, API-niveau)

`tools/connected_resilience.py` — eigen uvicorn+SQLite (harness,
port 8899), register/login/chat/workspaces:

| Stap | Resultaat |
|---|---|
| register/login/authed calls | 201/200/200/200 |
| `proc.kill()` (kill -9) | rc=1 |
| health tijdens uitval | **False in 1.5s** |
| API-call tijdens uitval | **fails fast ~2.0s** (connect-refused, geen hang) |
| backend restart | **3.9s** tot healthy |
| oude token post-restart | **200 — sessie persistent** |
| relogin + workspaces + chat | alle 200, data consistent |

- Backend-over restart verliest **geen** gebruikersdata (SQLite
  persistent) en **geen** sessies (token blijft geldig).
- Foutgedrag is correct: rapido refusal, bounded timeouts —
  callers kunnen niet hangnen.
- **Niet getest**: GUI-client recovery-UX (connected_e2e run_s2
  dekt login-flow, geen kill-scenario), SSE/event-stream
  recovery, retry/backoff in client-code. Client retry-pad:
  CODE-VERIFIED review nog open → 4D.4.

## 5. B-3 & B-4 — risicoanalyses

### B-3 · Whiteboard origin-shift (P1-kandidaat)
- **Bewijs**: RUNTIME-VERIFIED — andere poort → andere
  localStorage-origin → andere/lege documentbibliotheek.
  Productie: `candidates=[47832,0]` in whiteboard_window.py:353.
- **Oorzaak**: WebView2 localStorage is origin-keyed
  (`scheme://host:port`); port-0-fallback verandert de origin.
- **Impact**: bij bezetting van 47832 (zombie-host, parallelle
  instance) start de host op een ephemeral port → gebruiker
  ziet een **lege bibliotheek**; documenten blijven op schijf
  (origin A) maar onbereikbaar. **Data niet verwijderd.**
- **Ernst**: P1-kandidaat — datazichtbaarheid-verlies in een
  smal scenario; geen corruptie.
- **Vervolgstap** (aparte opdracht, GEEN architectuurwijziging
  hier): (a) host detecteert bestaand document op alternatieve
  origin en waarschuwt/migreert; (b) stable-port-herstel vóór
  ephemeral fallback; (c) IndexedDB-of-bestand-backend als
  structurele fix.

### B-4 · localStorage-quota
- **Bewijs**: CODE-VERIFIED foutpad (setItem→throw→state='error'
  UI-zichtbaar); runtime: GEEN quota-fout ≤7.5MB leveldb;
  plateau's bleken commit-batching (flush bij shutdown).
- **Oorzaak**: Chromium localStorage ~5–10MB/origin (browser-
  afhankelijk); volledige doc-JSON per autosave.
- **Impact**: boven quota → saves falen → state='error' zichtbaar;
  document blijft in geheugen maar.pending niet persist; bij
  herstart último consistente state. Index/doc-split kan een
  doc orphanen (onbereikbaar in bibliotheek, niet corrupt).
- **Ernst**: P2 — reële maar smalle docs (>5MB JSON) vereist;
  error-state is zichtbaar (geen stille corruptie).
- **Vervolgstap**: runtime-quota exact meten (vereist
  ~10MB+ incompressibele doc of quota-override-test); IndexedDB-
  migratieanalyse als aparte opdracht.

## 6. Bevindingen- & bugsregister

| ID | Bevinding | Status |
|---|---|---|
| T-D1 | wb-start-flake = shared-UDF contention | **GECLASSIFICEERD** — infra-edgecase, P3 |
| T-M1 | mixed soak 12 iter | **PASS** — nul accumulatie |
| T-A2 | wb hard-kill recovery | **PASS** — doc consistent |
| T-C1 | backend kill/restart | **PASS** — 14/14, sessies persistent |
| B-3 | origin-shift | P1-kandidaat, analyse §5 — geen fix |
| B-4 | quota | P2, code-path verified, runtime-grens NIET GEMETEN |
| — | testtool-bugs (rc-tuple, 422-payload, .local-email) | opgelost in tools, geen productbugs |

## 7. Openstaande risico's

- **P1**: B-3 origin-shift (smal scenario, datazichtbaarheid).
- **P2**: B-4 quota (onmeetbare grens + error-state alleen).
- **P2**: wb-start >30s latency bij rapid respawn op zelfde UDF
  (product-edgecase, zeldzaam).
- **P2**: Client-side Connected retry/SSE-recovery — code-review
  open; GUI kill-scenario NIET TESTED.
- **P3**: multi-page/wissel-documenten via IPC NIET drivable.
- **NIET GETEST**: 30–60min gemengde soak, GPU-belasting,
  Display Guard hardware-scenario's (BLOCKED), x64-native GUI.

## 8. GO/NO-GO Fase 4D.4

**GO MET VOORWAARDEN**:
1. Alle Kritieke stabiliteitsvragen beantwoord: lifecycle-lek
   (negatief), mixed-belasting (stabiel), crash-recovery (OK),
   backend-resilience (OK).
2. Open P1 = B-3 → vereist een **apart godgekeurd
   opslag/origin-ontwerp**; is de enige structurele
   datarisico-post voor 1.0.
3. 4D.4-scope: client-side Connected recovery-review +
   optionele lang soak + finale regressiecompile + release-gate
   status (x64-CI smoke nog NIET gedraaid — push vereist).
4. Geen productiecode-wijzigingen zonder approval; B-1-fix staat
   klaar voor commit.
