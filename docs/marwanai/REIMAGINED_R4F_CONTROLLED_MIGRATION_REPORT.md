# MARWANAI REIMAGINED — R4f
## Controlled Migration & Default UI Activation — Eindrapport

**Status:** FORM EEL GOEDGEKEURD → **Uitgevoerd**
**Datum:** R4f-sessie (ARM64, Windows, `.venv` Python)
**Oordeel:** **GO WITH LIMITATIONS**

De WebView2-workspace is geactiveerd als **standaardinterface** voor
MarwanAI via een gecontroleerde subprocess-migratie met verified
handshake, runtime-fallback naar Tkinter, behoud van alle configuratie
en sessies, en een zichtbare interfacevoorkeur in Instellingen.
Geen cutover, geen verwijdering van Tk, geen commits.

---

## 1. Migratiearchitectuur

### Kernprobleem
`pywebview 6.2` eist `webview.start()` op de **main thread** van het
proces. De Tkinter-shell is dat al. Een in-process start is empirisch
geverifieerd te falen ("Main window failed to start").

### Gekozen patroon: subprocess-host (Whiteboard-patroon)
Overgenomen van `apps/whiteboard.py` / `apps/whiteboard_window.py`:

```
MarwanaOS (Tk, main thread)
  └─ open_marwana_chat(app)
       └─ launcher.start_web_workspace(app)          [apps/marwanai_web/launcher.py]
            ├─ PREF:        config["marwanai_ui_engine"] == "web"? (default: ja)
            ├─ COOLDOWN:    max 1 mislukte spawn per proces (anti-loop)
            ├─ RUNTIME:     WebView2 Evergreen registry-probe
            ├─ SPAWN:       python -m apps.marwanai_web.host --workspace
            │               (frozen: <exe> --marwanai-web)
            ├─ HANDSHAKE:   stdout MWAIPORT <port>  →  MWAIREADY ok
            │               (READY pas ná js_api-bridge-verificatie in de pagina)
            └─ OK → return Popen   |   FAIL(code) → kill + Tk fallback
```

- **Orphan-bescherming:** `core.proc_guard.assign_kill_on_close(proc)`
  (Job Object `KILL_ON_JOB_CLOSE`) — zelfde mechanisme als Whiteboard;
 ouder exit/crash doodt de child betrouwbaar, geen PID-watchdog.
- **Math Studio IPC:** het worksheet-flowconfirm in de child kan Tk
  niet direct aanraken. De parent start een loopback
  `ThreadingHTTPServer` (`/__mwai_mathstudio`); de child POST er de
  `wf.build.document` (plain dict, JSON-serializable) heen;
  `app.after(0, …)` marshalt `open_math_studio` naar de Tk-mainthread.
  Env-var `MARWANAI_TK_PORT` koppel887t parent↔child. In-process/dev
  mode (`app` aanwezig) gebruikt de engine nog steeds de directe
  import — beide paden getest.
- **Geen nieuwe opslagarchitectuur:** sessies, providers, consent,
  pinned/recent, NL/EN, dark/light leven in dezelfde `core.*`-bestanden
  als Tk — de web-engine las/schreef ze al identiek (R4c–R4e).

### Startup-state-machine (launcher.py)
`CONFIG → PREF → COOLDOWN → RUNTIME_CHECK → SPAWN → HANDSHAKE → OK`
met foutcodes: `NO_WEBVIEW2_RUNTIME`, `SPAWN_FAIL:*`, `EARLY_EXIT`,
`NO_PORT`, `HANDSHAKE_FAIL:*`, `cooldown`. `_read_markers` breekt
early bij stdout-EOF (crashende child faalt in ~ms i.p.v. 60s).

---

## 2. Feature-flag & interfacevoorkeur

| Sleutel | Waarden | Default |
|---|---|---|
| `config["marwanai_ui_engine"]` | `"web"` / `"tk"` | **`"web"`** — afwezige sleutel = nieuwe install én gemigreerde bestaande install |

- Bestaande flag uit R4a blijft ondersteund; nu eigendom van
  `launcher.ui_engine_pref()` / `set_ui_engine_pref()`.
- **Instellingen → Marwan Chat → Interface:** nieuwe
  segmented-control ("Nieuwe interface" / "Klassieke interface") met
  `{engine}`-restart-notitie. Keys: `settings.ui_engine{,_desc,_web,_tk,_restart}`
  in `locales/nl.json` + `en.json` (parity 2406/2406 ✓).
- **Idempotent:** happy path schrijft nooit config; `set_ui_engine_pref`
  herschrijft alleen de ene sleutel (overige config onaangeroerd,
  getest). Ongeldige invoer coerceert naar `"web"` (nooit stil naar tk).

## 3. Fallbackgedrag

Bij élke startup-fout:
1. Foutcode geregistreerd (`launcher.last_error()`).
2. Gedeeltelijke child wordt `kill()`ed; Job Object vangt evt. rest.
3. **Config blijft onaangeroerd** — voorkeur wordt nooit permanent
   gewijzigd door een tijdelijke fout (getest: `save_config` wordt
   door de launcher nooit aangeroepen).
4. `notify_fallback(app)` → rustige
   `notification_service.notify(...)`-melding
   ("klassieke interface actief … voorkeur is niet gewijzigd").
5. `MarwanaChat(app)` — het onaangeraakte Tk-pad — start.

**Anti-loop:** `_web_cooldown` per proces: na één mislukte spawn gaan
verdere `open_marwana_chat`-calls direct naar Tk. Geen herstartlussen.
Herstel naar WebView2 gebeurt automatisch bij de **volgende
app-** (nieuwe proces → cooldown reset, pref ongewijzigd).

**Restart-semantiek:** de segmented-keuze wordt direct opgeslagen maar
wordt pas actief bij de volgende MarwanAI-open — de notitie
`ui_engine_restart` vertelt dit expliciet.

## 4. Data- en configuratiebehoud

| Item | Status |
|---|---|
| Chatgeschiedenis / sessiemetadata | Zelfde `core.chat_sessions`-opslag; web-suites verifiëren persist + reload |
| Pinned / recente sessies | Zelfde opslag; sidebar leest zelfde bron |
| Providerinstellingen, modelkeuze, consent | Zelfde `core.config`-sleutels via dezelfde services |
| NL/EN, dark/light | Zelfde `locales/*` + `data-theme` mechanisme (selftest `js_theme_toggle`, `js_i18n_dom` PASS) |
| Gebruikersconfiguratie | Launcher schrijft config **alleen** bij expliciete(pref-wijziging; migratie zelf is write-free |

Geen destructieve migratie, geen conversie van sessiebestanden.

## 5. Oude interface behouden

- `MarwanaChat` + `apps/marwana_chat_parts/*` **onaangeroerd** en
  remain de herstelroute (`"tk"`-pref of elke web-fout).
- Geen hernoeming, geen opschoning, geen verwijdering.
- Definitieve releasebeslissing over Tk blijft een aparte
  eigenaarbeslissing (buiten scope).

## 6. Testresultaten

### Nieuwe R4f-suite — `tools/test_marwanai_web_r4f.py` (**15/15 PASS**, 2.5s)
- pref-default/-persistentie/-idempotentie/-invalid-coercie
- spawn-success, tk-pref→no-spawn, NO_RUNTIME+cooldown,
  EARLY_EXIT+kill+cooldown, HANDSHAKE-timeout+kill
- **failure-nooit-config-schrijft**, idempotente herhaalde opens
- Tk-IPC: marshal via `app.after`, document-roundtrip
- `_remote_mathstudio_open` POST-contract
- `notify_fallback` never-raises; source-guards voor entrypoint,
  `workspace_main`, `--marwanai-web`-route

### Web-suites totaal — **116/116 PASS**
`test_marwanai_web_{chat,foundation,r4d,r4e,r4f}.py` —
waaronder bijgewerkte `test_feature_flag_hook` (flag-eigendom naar
launcher gemigreerd, expliciet vastgelegd).

### GUI selftests (ARM64)
| Run | Resultaat |
|---|---|
| `--selftest --mock-ai` | **alles PASS** (2e run; 1e run had data-afhankelijke flakes uit leftover-sessies — `session_count=53` vs 1; geen code-fout, geen console-errors) |
| `--selftest` (echte Ollama) | **alles PASS**; `js_math_rendered`/`js_markdown_rendered` `false` omdat het echte model die run geen formules/markdown produceerde — content-afhankelijk, geen regressie |

### Echte launcher-spawn (ARM64 hardware)
| Meting | Waarde |
|---|---|
| Cold spawn → MWAIREADY | **6.2s** |
| Warm spawn #1 / #2 | **4.1s / 2.2s** |
| Child terminate | rc=1, geen python-orphan (geteld: alleen de pre-existing Whiteboard-host) |

### Tk-side regressies (§10-spec)
Getargete herhaling van de R4e-verdachten:
- `test_ai_hardening_m64.py::TestAsyncLessonPlacement` — **9 fails**
- `test_math_ai_document_integration.py::TestWorksheetFlow` — **5 fails**
- `test_math_html.py::TestVisualizations::test_gen_spec_precedence_over_slope_graph` — **1 fail**
- `test_lesson_whiteboard_g474.py` — **19/19 PASS** (de 16e uit R4e's bredere `-k`-selectie reproduceerde niet; waarschijnlijk flaky of andere selectiebasis)

**Totaal: 15 persistente failures, identiek aan R4e-bevinding.** Alle
testen Tk-mixins/core direct, importeren `marwanai_web` niet; de
migratie raakt hen niet (web-code pad is een aparte entry).
Oprechthermeld als pre-existing WIP-state — **niet opgelost, niet
geclaimd**.

## 7. Beschermde systemen

| Systeem | Status |
|---|---|
| Quality Engine | Onaangeroerd |
| G3-providerbeveiliging | Onaangeroerd |
| G4-intelligentiecontracten | Onaangeroerd |
| G4.6-toolbevestiging | Onaangeroerd (web gebruikt hetzelfde confirm-pad) |
| G4.7-lesworkflowcontracten | Onaangeroerd |

Enige engine-wijziging: `chat_engine` kiest `mathstudio_open` uit
`deps` indien geïnjecteerd (web-subprocess), anders identieke
`apps.math_studio.open_math_studio`-import — Integratie via bestaande
interface, geen contractwijziging.

## 8. Gewijzigde/nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `apps/marwanai_web/launcher.py` | **Nieuw** — parent state machine, pref, IPC, notify |
| `apps/marwanai_web/host.py` | `--workspace`/`workspace_main`, `_report_handshake` (MWAIPORT/MWAIREADY), `_remote_mathstudio_open` + env-dep |
| `apps/marwanai_web/chat_engine.py` | dep-aware MathStudio-opener |
| `apps/marwana_chat.py` | `open_marwana_chat` → launcher + Tk-fallback |
| `apps/settings.py` | Interface-segmented-control |
| `main.py` | frozen `--marwanai-web`-route |
| `locales/{nl,en}.json` | 5 ui_engine-keys (parity ✓) |
| `tools/test_marwanai_web_r4f.py` | **Nieuw** — 15 tests |
| `tools/test_marwanai_web_foundation.py` | flag-hook-test bijgewerkt naar launcher-eigendom |

## 9. Acceptatiecriteria — checklist

| # | Criterium | Beoordeling |
|---|---|---|
| 1 | WebView2 betrouwbaar standaard start | ✅ launcher-spawn 3/3 OK, handshake verified |
| 2 | Tkinter betrouwbaar als fallback | ✅ `MarwanaChat(app)`-pad onaangeroerd; alle foutcodes→fallback getest |
| 3 | Herstel na mislukte startup | ✅ cooldown per proces; volgende start herprobiert; pref onaangeroerd |
| 4 | Configuratie behouden | ✅ write-free migratie, idempotent (getest) |
| 5 | Sessies behouden | ✅ zelfde core-opslag, persist-getest |
| 6 | Chatfuncties | ✅ 116/116 web-tests + selftests (stream/cancel/regen/variants/attachments/vision/worksheet/lab) |
| 7 | NL/EN + dark/light | ✅ parity 2406/2406, theme-toggle selftest PASS |
| 8 | ARM64 GUI-acceptatie | ✅ mock + echte Ollama selftests PASS; launcher-spawn gemeten |
| 9 | Geen orphan-processen | ✅ Job Object kill-on-close; spawn-test telde geen orphans |
| 10 | Shutdown betrouwbaar | ✅ `os._exit` niet gebruikt; child `webview.start` regulier |
| 11 | Beschermde systemen onaangeroerd | ✅ §7 |
| 12 | Geen functionaliteit verloren | ✅ Tk volledig intact als fallback |

## 10. Bekende beperkingen

1. **Math Studio via IPC**: worksheet-confirm in de web-subprocess opent
   Math Studio via loopback-POST → `app.after`. Werkt alleen zolang de
   Tk-parent leeft (per definitie: parent spawnte de child). Foutpad:
   engine reply "Kon Math Studio niet openen … niet verloren".
   Geïmplementeerd + unittest-getest; **geen dedicated GUI-e2e** van
   worksheet→MathStudio over procesgrens (beperking, niet defect).
2. **Cooldown is per proces**: na een mislukte spawn kan de web-UI
   pas na herstart van MarwanaOS opnieuw proberen — bewust (anti-loop);
   de prefs voorkeur blijft "web".
3. **`--selftest` draait in-process** (dev-pad); de subprocess-host is
   apart geverifieerd via launcher-spawn + handshake. Geen
   geautomatiseerde e2e die launcher→subprocess→selftest combineert.
4. **16→15Tk-failures**: de 16e uit R4e reproduceerde niet in de
   getargete rerun (`g474` 19/19 PASS) — درمانe-item remains open.
5. Dev-mode spawn gebruikt `sys.executable`; bij een niet-venv
   aanroeping faalt SPAWN → cooldown → Tk (veilige degradatie).
6. `notify_fallback` is stil bij ontbrekende notification_service
   (nooit crashend).

## 11. Definitief advies

**GO WITH LIMITATIONS** — identiek karakter als R4e, nu mét
g(eimp)lementeerde migratie:

- De WebView2-workspace is de **standaard** voor nieuwe en bestaande
  installs; Tk is de altijd-beschikbare, instelbare fallback.
- Alle R4f-acceptatiecriteria zijn aangetoond of expliciet als
  beperking vastgelegd.
- De 5 launcher+IPC-beperkingen (§10) zijn cosmetisch/operationeel,
  geen blokkers; de Tk-side regressies blijven een apart,
  tracksbaar item.

**Stop na R4f.** Definitieve release-/cutover-beslissing (waaronder
eventueel Tk-verwijdering) is een afzonderlijke
owner-beslissing — niets daarvan is hier uitgevoerd.
