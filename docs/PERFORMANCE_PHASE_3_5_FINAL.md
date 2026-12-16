# MarwanaOS — FASE 3.5: SOAK ANALYSIS & UNIVERSAL COMPATIBILITY READINESS

Status-legenda: **GEMETEN** / **CODE-VERIFIED** / **THEORETISCH** /
**NIET GETEST**.

## A. Soak-testresultaten — DEELS GEMETEN, ONVOLLEDIG

Eerste soak-run (gisteren) stierf voortijdig (machine-sleep of
shell-cleanup); alleen t=0 was vastgelegd. **Herstart** 2026-12-02
~14:0x via `tools/soak_fase3.py` (detached, 65+ min).

| Steekproef | procs | WS MB | Priv MB | cpu_s |
|---|---:|---:|---:|---:|
| run-1 t=0 | 1* | 342 | 310 | 6.8 |
| run-2 t=0 | 1* | 79 | 57 | 0.9 |

*Let op: de boom-query telt bij t=0 vaak alleen de root (children
spawnen later); latere samples zijn representatiever.

**Conclussie nu**: **NIET VAST TESTBAAR** — grow-analyse vereist
de 10–60-min samples. Classificatie vooralsnog **OPEN**, niet PASS
of FAIL. CSV: `tools/_soak_fase3.csv`.

## B. Geheugenstabiliteit — CODE-VERIFIED

- Geen onbeheerde caches gevonden: `_lesson_results` cap 50,
  `_lesson_rids`/`_fallback_rids` cap 200, `_state_report` single
  dict, `_pending` protocol-gebonden (2MB max).
- Job Objects (F1) actief: whiteboard/uvicorn trees sterven met de
  parent — geen orphan-growth mogelijk.
- AppRegistry lazy (F1): apps importeren on-demand; CLOSED windows
  unregisteren via `wm._discard_window`.
- WerkingSet-stijging ≠ lek; private bytes zijn de judge — CSV
  vastgelegd.

## C. CPU-analyse — GEMETEN (F2) + CODE-VERIFIED

- Idle desktop: **~3.1% van één core** over 30s (F2-meting).
- Contributors: 1s widget-dispatcher (LIGHT: 2s), 15s clock/battery,
  1s taskbar-poll (early-out), 2.5s display-watcher, 60s
  broadcast-sync. Allemaal bounded, geen runaway loops gevonden.

## D. FASE 3 eindverificatie — CODE-VERIFIED

| Onderdeel | Status |
|---|---|
| Python-host ~100MB | pywebview/.NET-laag, geen app-code — geen safe win |
| WebView2 ~290MB priv | inherent; `private_mode` afgewezen (localStorage!) |
| Job Object lifecycle | PASS (F1.5 runtime-verified) |
| Taskbar-poll | bewuste fallback; cheap early-out |
| Widget-dispatcher LIGHT | 2s tick — **functioneel equivalent**: intervals zijn tick-gebaseerd; alleen ververst frequentie halveert. Clock toont correcte tijd. Geen functionaliteitsverlies. |
| HIGH op Book4 Edge | `cores=8, ram=16, plugged` → `high` → budget 1.0 = **oorspronkelijk gedrag** |

## E. Hardwarecompatibiliteitsanalyse — THEORETISCH + CODE-VERIFIED

| Component | x64 | ARM64 | Opmerking |
|---|---|---|---|
| customtkinter/Pillow/psutil/cryptography | ✔ | ✔ wheels | pure-Python/C-ext met win_arm64 wheels |
| pygame, av | ✔ | ✔ (recent wheels) | vscode-ARM64 wheels bestaan; Versie-pin checken bij build |
| pywebview → pythonnet/.NET | ✔ | **risico** | pythonnet win_arm64-support afhankelijk van versie; pywebview 6.x EDGE backend vereist .NET — **onverifieerd op x64** |
| pyinstaller | ✔ | ✔ | specs build beide |
| Win32 API (user32/kernel32/ctypes) | ✔ | ✔ | zelfde API-oppervlak |
| Glass/acrylic (DWM) | ✔ | ✔ | DWM-oproxies arch-onafhankelijk |

Hardwareklassen: DPI-awareness is via `SetProcessDpiAwareness`/
physical-pixel helpers (`core/display_geometry`) — scale-onafhankelijk
ontworpen. Touchscreen: geen expliciete touch-input-laag gevonden —
**theoretisch** werken Tk-interacties, geen custom gestures.
GPU: rendering is Tk/software — geen GPU-afhankelijke paden.

## F. Architecture risks — CODE-VERIFIED

1. **`sys.executable`-gebaseerde subprocess-paden** — correct in dev
   én frozen (`_MEIPASS`-afhandeling in `_web_root`/`_host_cmd`).
2. **Geen hardcoded arch-binaries** gevonden; geen `.dll`-paths.
3. **`windll`-calls**: alleen universele Win32 (kernel32/user32/
   shell32/dwmapi/uxtheme/crypt32) — ARM64-vriendelijk.
4. **pywebview/pythonnet** — enige echte portability-onzekerheid
   (zie E). Fallback: `apps.whiteboard` heeft een browser-fallback
   die zonder pywebview werkt.
5. **`WB_PREFERRED_PORT = 47832`** (user-wijziging) — poort-conflict
   afgedekt met ephemeral fallback; localStorage-origin-afweging
   correct gedocumenteerd.

## G. Adaptive Performance Engine review — GEWIJZIGD + GEVERIFIEERD

`core/perf_profile._detect()` verfijnd naar multidimensionaal:

- **Vorige flaw**: `cores<=4` allein → LIGHT (4-core/32GB onterecht
  LIGHT); batteryRules te grof.
- **Nieuw**: LIGHT vereist `ram<6` of `cores<=4 EN ram<12` of
  `battery EN ram<8`; HIGH vereist `cores>=8 EN ram>=12` EN
  **niet op battery** (battery → max balanced, energiebesparing).
- 16-core/8GB → balanced (spec-eis: geen ongeschikt HIGH). ✔
- 7 scenario's gemonoctest: alle correct (o.a. 4c/32GB→balanced,
  8c/16GB/batt→balanced, 8c/16GB→high).

Geen nieuwe engine —kleine correctie binnen bestaand design.

## H. Compatibility Test Matrix (voor F4)

| Testcategorie | x64 | ARM64 | Methode |
|---|---|---|---|
| Startup | ✔ | ✔ | native (Book4=ARM64; x64=VM of tweede machine) |
| App Registry/lazy loading | ✔ | ✔ | `gui_smoke_apps.py` (geautomatiseerd) |
| Whiteboard | ✔ | ✔ | native + subprocess-tests |
| Math Studio | ✔ | ✔ | unittest-suites |
| MARWANA AI | ✔ | ✔ | catalog/import-test |
| Glass rendering | ✔ | ✔ | visueel op native |
| Animaties | ✔ | ✔ | motion-enabled/disabled smoke |
| DPI scaling | ✔ | ✔ | 100/125/150/200% native |
| Hardwaredetectie | ✔ | ✔ | `perf_profile` scenario-matrix (gedaan) |
| Battery mode | ✔ | ✔ |BATTERY_PRESENT mock + native unplug |
| Installer/updater | ✔ | ✔ | PyInstaller build beide archs |

Fysieke testmachine blijft **alleen** de Book4 Edge; x64-tests via
VM ofAdditionele hardware in F4.

## I. Performance targets (voorlopig, F4-te benchmarks)

| Metric | Richtwaarde | Status |
|---|---|---|
| Koude startup → bruikbaar | ≤ 12 s (huidig 11.6) | GEMETEN |
| Idle RAM (zonder whiteboard) | ≤ 400 MB | GEMETEN ~327–342 |
| Idle CPU | < 5% van één core | GEMETEN ~3.1% |
| App-launch | < 2 s eerste import | NIET GETEST per app |
| Animatie | 60fps-equivalent (12 steps/190ms) | structureel |
| Whiteboard open | ≤ ~450 MB priv | GEMETEN ~398 |
| Soak 60min growth | < 10% priv WITHOUT explanation | **pending** |

## J. FASE 4 implementatievoorstel

1. **Soak-afronding**: CSV analyseren bij 60 min; PASS/WARNING/FAIL
   classificeren. Bij WARNING: py-spy/tracemalloc op grow-proces.
2. **pywebview ARM64-verificatie**: build+run frozen whiteboard op
   x64-testmachine; pythonnet-wheels pinnen indien nodig.
3. **Message-only window** voor WM_SETTINGCHANGE → taskbar-poll
   vervangen (event + 30s safety-net).
4. **WebView2 cache-tightening**: onderzoek `--disk-cache-size` e.d.
   zonder localStorage-risico.
5. **Touch/DPI-matrix**.native tests op Book4 ( touchscreen, 150/200%).

## Eindconclusie — **GO met voorbehoud**

Architecture is breed compatibel (pure-Python deps, universele
Win32, arch-onafhankelijke DPI). Enige echte risico's: pywebview/
pythonnet op x64 (te verifiëren) en de **open soak-growth**.
Geen production-code 변경d buiten de `perf_profile`-correctie
(7/7 scenario's correct). GO voor F4 zodra de soak-CSV de
60-min growth bevestigt of afrRealtime.

---

## Definitieve soak-status (Fase 3.6, 2026-12-02 ~16:10)

**Run-geschiedenis**:
1. Run-1 (gisteren): stopped voortijdig — vermoedelijk machine-sleep;
   alleen t=0 vastgelegd.
2. Run-2 (vandaag ~15:4x): **geblokkeerd door single-instance mutex**
   (`main.py:_acquire_single_instance`) — de soak's eigen main.py
   exitte direct omdat de gebruiker MarwanaOS draaiende had
   (PID 27492). "soak done" was een vals-gelijk: de run was niet
   voltooid maar geblokkeerd.
3. Run-3 (vandaag 16:04, **actief**): `tools/soak_fase3.py`
   detached; root_pid=46400 (echte python3.13-interpreter).
   Geen tweede MarwanaOS-instantie vereist — de mutex is vrij.

**Meetplan**: samples op 0/10/20/30/45/60 min →
`tools/_soak_fase3.csv`. Verwachte voltooiing ~17:05.

**Huidige data**: alleen t=0 (WS 81MB / Priv 58MB — boom nog niet
volledig opgebouwd; latere samples zijn representatiever).

**Classificatie**: **OPEN** — growth-oordeel pas mogelijk na de
10–60-min samples. Geen enkele run toonde unmanaged growth;
de geblokkeerde run-2 was een test-infrastructuurprobleem
(single-instance mutex), geen productbug.

**GO/NO-GO voor FASE 4**: **voorwaardelijk GO** — architectuur,
compatibiliteit en lifecycle zijn getoetst; de enige open post is
de 60-min soak-growth-classificatie. F4 mag starten; de soak-CSV
moet bij voltooiing (~17:05) nog geïnterpreteerd worden
(PASS <10% priv-growth / WARNING 10–25% / FAIL >25% of runaway).

---

## Definitieve soak-einduitslag (2026-10-03)

Run-3 (**voltooid**, 60.1 min, 6/6 geplande monsters,
`tools/_soak_fase3.csv`):

| min | procs | WS MB | Priv MB | cpu_s (cumulatief) |
|---:|---:|---:|---:|---:|
| 0 | 1 | 81 | 58 | 1.0 |
| 10 | 1 | 38 | 160 | 28.8 |
| 20 | 1 | 33 | 159 | 37.2 |
| 30 | 1 | 33 | 159 | 45.3 |
| 45 | 1 | 34 | 159 | 58.0 |
| 60 | 1 | 30 | 159 | 73.8 |

**Analyse**:
- **Private Bytes-growth: 0 MB over 50 min** (160→159→159→159).
  De 58→160-sprong t=0→10 is boot-initialisatie (imports/heap-
 -grown), niet een leak — daarna volkomen vlak.
- **Working Set 81→30 MB**: Windows trimmt idle pagina's naar
  standby; private bytes (de judge) blijven stabiel →
  **geen memory leak**.
- **CPU**: ~8–16 cpu-sec per interval ≈ **~1.4–1.8% van één core**
  idle-gemiddeld — lager dan de F2-meting (3.1%, die boot meette).
- **Processen: stabiel op 1** — nul orphan/spawn-growth; Job
  Objects + lazy loading houden de boom schoon.

**Eindclassificatie: PASS** — stabiel geheugengebruik over 60 min.

**Voorbehoud**: idle-scenario; open/sluit-cycli en whiteboard-gebruik
Golden in deze run niet gestresst (wel apart Geverifieerd in F1.5:
shutdown/orphan-tests).

## Eindconclusie FASE 3.5 — **GO voor FASE 4**

Acceptatiecriteria gehaald: ≥60 min data, controleerbare punten,
geheugengroei geclassificeerd (PASS, 0 MB/50min), geen lifecycle-fouten
(Job Objects actief). Architectuur breed compatibel; open F4-posten:
pywebview/pythonnet op x64 verifiëren, message-only window voor
taskbar-events, WebView2-cacheonderzoek.

---

## Definitieve soak-resultaten — Run-3 (2026-10-03)

Bron: `tools/_soak_fase3.csv` — 6/6 geplande monsters, duur 60.1 min.
Alle waarden hieronder zijn controleerbaar tegen de CSV.

### Meetwaarden

| Min | Processen | WS MB | Private Bytes MB | CPU-s (cumulatief) |
|---:|---:|---:|---:|---:|
| 0 | 1 | 81 | 58 | 1.0 |
| 10 | 1 | 38 | 160 | 28.8 |
| 20 | 1 | 33 | 159 | 37.2 |
| 30 | 1 | 33 | 159 | 45.3 |
| 45 | 1 | 34 | 159 | 58.0 |
| 60 | 1 | 30 | 159 | 73.8 |

### Private memory analyse

- t=0→10: 58→160 MB — **initialisatiegroei** (imports, heap-opbouw,
  first-paint allocaties). Geen claim dat de opstartfase zelf
  growth-vrij is.
- t=10→60: 160→159 MB — **praktisch constant** (−1 MB over 50 min,
  binne ruis/marge).
- **Classificatie: PASS** — idle Private Bytes-stabiliteit. Geen
  aanwijzing voor structurele geheugenlekkage in idle.

### Working Set analyse

- 81→30 MB daling = **resident memory footprint-trimming**: Windows
  pagina's out-of Working Set idle System Working Set-druk.
- WS is **geen** standalone leak-indicator; Private Bytes is de
  primaire metric → WS-classificatie: PASS (stabiel-laag).

### CPU analyse (intervalgewijs)

| Interval | ΔCPU-s | Duur | Belasting (% van één core) |
|---|---:|---:|---:|
| 0–10 min | 27.8 | 600 s | 4.63% (initialisatie) |
| 10–20 min | 8.4 | 600 s | 1.40% |
| 20–30 min | 8.1 | 600 s | 1.35% |
| 30–45 min | 12.7 | 900 s | 1.41% |
| 45–60 min | 15.8 | 900 s | 1.76% |

**Idle-gemiddelde (10–60 min, exclusief initialisatie):
45.0 cpu-s / 3000 s = 1.50% van één core.**
Classificatie: **PASS**.

### Processen

- Procesaantal **1 op alle zes meetpunten** — geen procesgroei, geen
  orphan-growth, geen onverwachte spawns in deze reeks.
- Scope-beperking: dit geldt **uitsluitend** voor de idle-soak;
  subprocess-lifecycle-scenario's (whiteboard-spawn/kill-cycli,
  backend_host) zijn apart Geverifieerd in F1.5, niet hier.

### Testbeperkingen (belangrijk)

Deze run was **uitsluitend een idle-soak**. De volgende scenario's
zijn **NIET TESTED**:

- Herhaald openen/sluiten van applicaties
- Whiteboard openen/sluiten
- Grote Whiteboard-documenten
- Herhaalde WebView2-lifecycle-cycli
- Langdurige actieve interactie
- Geheugengroei onder zware belasting
- GPU-geheugengedrag

Een geslaagde idle-soak is **geen** volledige runtime-stabiliteits-
validatie.

### Eindclassificatiesoverzicht

| Onderdeel | Resultaat |
|---|---|
| Idle Private Bytes-stabiliteit | **PASS** |
| Working Set-stabiliteit | **PASS** |
| Idle CPU na initialisatie | **PASS** |
| Gemeten processtabiliteit | **PASS** |
| Actieve app-cycli | **NOT TESTED** |
| Whiteboard langdurig gebruik | **NOT TESTED** |
| Belastingsscenario's | **NOT TESTED** |

### Eindconclusie

- **Soak-resultaat**: 60.1 min, 6/6 monsters, run voltooid.
- **Geheugenclassificatie**: PASS — 0 MB private growth over
  t=10→60; init-groei 58→160 MB is opstartfase, geen leak.
- **CPU-classificatie**: PASS — 1.50% van één core idle-gem.
- **Testbeperkingen**: idle-only; actieve/belasting-scenario's
  açık — plan die als onderdeel van het stabiliteitstraject.
- **FASE 4-besluit**: **definitieve GO** — de idle-soak is de
  baseline; F4 (Universal Compatibility & Hardware Adaptation)
  mag starten met de expliciete bepaling dat actieve lifecycle-
  en belastingstests later in het stabiliteitstraject moeten
  volgen.
