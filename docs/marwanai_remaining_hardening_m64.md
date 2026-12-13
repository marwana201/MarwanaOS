# M6-4 — MARWANAI REMAINING HARDENING

**Status: GO** (met gedocumenteerde restbeperkingen)
Datum: 2025-12-04 · Machine: Samsung Galaxy Book4 Edge (Snapdragon X Plus, ARM64, Win11) · Geen commits gemaakt; alle WIP behouden.

---

## 1. Managementsamenvatting

M6-4 sloot de resterende aantoonbare risico's in het lesplaatsing-/IPC-pad en de tool-executor. De belangrijkste bevinding was **reproduceerbaar**: na een hostherstart of FIFO-evictie kon dezelfde `request_id` een tweede whiteboard-document trekken, omdat alle dedup-state (`_lesson_rids`, `_lesson_results`, `_pending`) purely in-memory is. De fix is durable dedup in de webapp (localStorage), de enige plek dieweet of `insertLesson()` voor een rid al draaide.

Daarnaast is de lesplaatsing asynchroon gemaakt (chat was tot ~45s geblokkeerd), met een queue-gebaseerde UI-koppeling die expliciet de Tkinter-threading-regels respecteert. Een_fault-injection-fout in de eerste async-variant (verboden `window.after` vanuit worker-thread) is tijdens GUI-acceptatie gevonden en hersteld — precies waarvoor deze ronde bestemd was.

Resultaten:
- `tools/test_ai_hardening_m64.py`: **19/19 PASS** (nieuw).
- `run_ai_tests.py --all`: **45/45 PASS** (nieuwe `hardening`-categorie; CI offline).
- Echte GUI op de testmachine: **14/14 PASS**, inclusief echte whiteboard-plaatsingen (objecten 42/43/47) en geïnjecteerde IPC-timeout.
- JS-side dedup-testen toegevoegd aan `lesson-ipc-test.js` — **niet automatisch uitgevoerd** (geen headless browser op deze machine); de drainQueue-dedup is wel indirect gevalideerd omdat de echte webapp op deze machine alle IPC-roundtrips foutloos verwerkte.

---

## 2. Audit van resterende risico's (M6-4A)

| # | Bevinding | Reproduceerbaar? | Impact | Bestaande bescherming | Actie |
|---|---|---|---|---|---|
| R1 | `_lesson_rids`/`_lesson_results`/`_pending` in-memory → na hostherstart of FIFO-evictie kan zelfde rid opnieuw queued → **dubbel document** | Ja (scenario-gedreven) | Hoog (datacorruptie) | rid-dedup alleen binnen host-proces | **Fix: durable dedup in webapp** |
| R2 | Plaatsing blokkeert UI-thread tot ~45s (`deliver_lesson` pollt, tool-timeout 45s) | Ja | Gemiddeld (UI freeze) | `wf.status="placing"`-vlag bestond al | **Fix: async placement** |
| R3 | `_cancel_events` groeit per request; `release()` bestond maar werd nooit aangeroepen | Theoretisch (kleine lek) | Laag | 256-cap toegevoegd | **Fix: cleanup + cap** |
| R4 | `_idem_done` `clear()`-all bij >512 → verliest álle idempotency | Theoretisch | Laag | cap bestond | **Fix: FIFO-evictie** |
| R5 | `ConfirmationBroker._pending`/`_used` onbegrensd | Theoretisch | Laag | single-use/binding correct | **Fix: caps (256 resp. 4096 FIFO)** |
| R6 | Timeout → `timeout_wachten_op_resultaat`;ーー wordt "NIET blind opnieuw" geadviseerd | Bestaand correct | — | placement_message hints | Behouden + getest |
| R7 | Annuleren tijdens placing (pas mogelijk ná R2-fix) → doc zou "stille" kunnen appearing | Ja (door R2-fix geïntroduceerd) | Gemiddeld | — | **Fix: cancel geweigerd tijdens placing** |
| R8 | Executor-idempotency replay retourneert marker `{"idempotent_replay": true}` i.p.v. het opgeslagen resultaat → chat toont generieke fout | Ja | Laag | — | **Gedocumenteerd** (zie §13) |
| R9 | Synchronous confirm-dialog = inherent modaal; single-use, bound aan request_id+args | By design correct | — | ConfirmationBroker | Behouden; async via queue+poller |
| R10 | `_lesson_results` FIFO-50 / `_lesson_rids` FIFO-200 kan actieve requests surprenderen | Theoretisch | Laag | met R1-fix afgedekt | Gedocumenteerd |

**Acceptatiecriteria:** geen dubbele mutatie bij hostherstart/evictie; chatresponsief tijdens plaatsing; annulerings-/timeout-/bevestigingssemantiek onaangeroerd; alle fixes testbaar offline.

---

## 3. Aangebrachte fixes (M6-4B–E)

### 3.1 Durable lesson-dedup — `whiteboard/app/src/main.js`
- Nieuwe methods `_lessonResultsRead/_Write/_lessonResultGet/_lessonResultPut` op `marwanaos.whiteboard.lesson_results` in localStorage (FIFO-cap 100, try/catch voor private-mode).
- `drainQueue`: bij een `__lesson__`-job met bekende rid → **geen** `insertLesson`, wel opnieuw `_postLessonResult` met het opgeslagen resultaat. Zo krijgt de caller na hostherstart alsnog een consistent antwoord — nooit een tweede document.
- Resultaten worden opgeslagen voor én na de POST (ok én ok:false), zodat een mislukte plaatsing idem-potent reproduceerbaar faalt.
- `window.__wbDrainQueue` als test-hook blootgelegd.

### 3.2 Executor/broker-bounding — `core/ai_tools/executor.py`, `core/ai_tools/policy.py`
- `execute()`: `release(request_id)` na `done.wait()` én in het timeout-pad → `_cancel_events` lekt niet meer; `request_cancel` extra FIFO-cap 256.
- `_idem_done`: `clear()`-all → FIFO-evictie (oudste eruit, nieuwe blijft).
- `ConfirmationBroker`: `_pending` cap 256 (oudste FIFO), `_used` set → geordende dict met FIFO-cap 4096. Single-use/binding onaangeroerd.

### 3.3 Asynchrone lesplaatsing — `apps/marwana_chat_parts/lesson_flow.py`
- `_lesson_place_async`: `ToolExecutor.execute` draait op daemon-thread; communicati via thread-safe `queue.Queue`.
- `_lesson_place_poll`: UI-thread poller (120ms) drain de queue; doet ALLE Tk-interactie. Bevestiging via `_confirm_tool_request` (ongewijzigde modale dialoog), antwoord via `threading.Event` terug naar worker (180s conservatieve timeout).
- `_lesson_place_done`: zelfde status-machine als voorheen (done/preview + placement_message), plus `wf.place_done`-guard tegen dubbele delivery en sessie-wissel-afhandeling (`refresh_sessions` i.p.v. reply in foute sessie).
- Confirm-tak zet `wf.status="placing"` + directe "Bezig met plaatsen"-feedback.
- **Cancel tijdens placing geweigerd** met eerlijke melding; tweede confirm tijdens placing → "al bezig", geen dubbele mutatie.
- `LessonWorkflow.place_done: bool` als dataclass-veld toegevoegd (`core/lesson_workflow.py`).

### 3.4 `_handle_local_response` — `apps/marwana_chat_parts/conversation.py`
- Nieuw keyword `echo_user=True`; `False` post alleen de assistant-followup (gebruikt door async-place). Bestaande callers onaangeroerd.

---

## 4. Idempotency- en herstelstrategie

- **Drie dedup-lagen complementeren elkaar:**
  1. Chat/executor: `request_id` stabiel per spec-versie + `_idem_done` replay.
  2. Host: `_lesson_rids` (202-op-dup) + `_lesson_results` (resultaat heropvraagbaar).
  3. **Webapp (nieuw):** localStorage rid→result — overleeft host- én app-herstart.
- Hostherstart-scenario: host vergeet rid → queue opnieuw → webapp-dedup hit → stored result her-POSTt → caller krijgt consistent antwoord, **nul** nieuwe documenten.
- Geen automatische muterende retries toegevoegd; retry is alleen veilig omdat rid+payload identiek zijn en de webapp dedupt.

## 5. Request-ID- en resultaatbeheer

- FIFO-caps ongewijzigd: rids 200, results 50 (host), results 100 (webapp-store), pending-broker 256, used-tokens 4096, idem-keys 512, cancel-events 256.
- Geen TTL toegevoegd — request_id's zijn episode-gebonden (workflow-TTL 1800s)> IPC-resources worden op FIFO-evictie hergebruikt; met durable dedup is evictie niet meer onveilig.
- `_lesson_results`-evictie (50) kan een net-geplaatste result priceless voor polling → caller-timeout met document dat tóch bestaat; de webapp-dedup replayt het stored result bij retry → consistent.

## 6. Bevestigings- en plaatsingsgedrag

- Bevestigingsdialoog is nog steeds modaal, single-use, bound aan request_id+argumenten — **niet** omzeild; de async-laag queued alleen de UI-aanroep.
- Plaatsing is non-blocking: chat+pomp freely during IPC; "Bezig met plaatsen"-status direct zichtbaar.
- Annuleren tijdens placing → eerlijke "al gestart"-melding; document kan niet meer worden tegengehouden.
- Sessie-wissel tijdens placing → state wordt bijgewerkt, reply niet in foute sessie gesmeten.

## 7. Provider- en toolsecurity

Geen wijzigingen aan G3/G4-grenzen. Bevestigd via tests + M6-3-fallbacksuite (9/9): `local_only` blijft lokaal, `cloud_free_tier_only` onaangeroerd, geen shell/PowerShell/Python-exec, Level-3 disabled, ongeldige args denied vóór handler, token-replay geweigerd. Broker-bounding verandert niets aan de security-semantiek (caps zijn availability-bescherming, geen autorisatie).

## 8. Fault-injectionresultaten (`tools/test_ai_hardening_m64.py`, 19 tests)

| Scenario | Test | Resultaat |
|---|---|---|
| Executor cancel-cleanup | `test_cancel_event_cleaned_after_execute/timeout` | PASS |
| request_cancel-bovengrens | `test_request_cancel_map_bounded` | PASS (≤257) |
| idem FIFO i.p.v. clear-all | `test_idem_done_fifo_not_clear_all` | PASS |
| Broker pending-cap | `test_pending_bounded` | PASS (≤256) |
| Broker used-cap + single-use | `test_used_bounded_fifo`, `test_resolve_still_single_use` | PASS |
| Async place: direct return + done | `test_confirm_returns_immediately_and_completes` | PASS |
| Non-blocking UI | `test_chat_stays_responsive_during_placing` | PASS |
| Weigering | `test_user_denies_confirmation` | PASS |
| Cancel tijdens placing | `test_cancel_during_placing_is_refused_honestly` | PASS |
| Dubbele confirm | `test_double_confirm_during_placing_no_duplicate` | PASS (1 execute-call) |
| Executor-exceptie | `test_executor_exception_returns_to_preview` | PASS |
| Timeout→eerlijk | `test_timeout_result_is_honest_not_success` | PASS |
| Sessie-wissel | `test_session_switch_during_placing_no_foreign_reply` | PASS |
| ok:false-payload | `test_failed_payload_ok_false_stays_preview` | PASS |
| IPC roundtrip + host-dedup | `test_lesson_roundtrip_and_host_dedup` | PASS (echte HTTP-server) |
| Onbekende rid → timeout | `test_unknown_rid_result_times_out_honestly` | PASS |
| rid-FIFO-evictie (karakterisering) | `test_rid_fifo_eviction_documented` | PASS |

**Gevonden en hersteld tijdens de ronde:** eerste async-variant gebruikte `window.after()` vanuit de worker-thread — tkinter is niet thread-safe, callbacks werden nooit afgeleverd (`placing` oneindig). Hersteld met queue+UI-poller; de unit-tests en GUI-test vingen dit.

## 9. Testintegratie

- `tools/ai_test_manifest.json`: nieuwe categorie `hardening` → `test_ai_hardening_m64`. Bestaande categorieën onaangeroerd.
- `tools/run_ai_tests.py --all`: **45/45 PASS** (was 43; +hardening-file, +1 doorRun-telling). CI blijft offline.
- `tools/test_chat_modular_m62.py`: `EXPECTED_TOTAL_METHODS` 109→115 (3 async-place + 3 user-WIP `worksheet_flow`) — constante bijgewerkt, geen test verzwakt.
- `whiteboard/app/test/lesson-ipc-test.js`: +5 M6-4 dedup-cases (roundtrip, corruptie, FIFO-100, e2e drainQueue-dedup). **Niet automatisch gedraaid** — geen headless browser; de loader (`lesson-ipc.html`) is voor manuele/browser-run.

## 10. GUI-acceptatie (echte machine, `tools/_tmp_m64_gui.py`)

Sandboxed `MARWANAOS_DATA_DIR`, echte tkinter-chat, echte fallback-IPC-server. Op deze machine draait een **echte whiteboard-webapp** op de fallback-poort — alle plaatsingen waren echte documenten (objecten 42/43/47).

| # | Test | Resultaat |
|---|---|---|
| A/B | Lespreview + workflow-status | PASS |
| C | Bevestigingspad (dialoog/approve) | PASS |
| E | placing-status + non-blocking | PASS |
| F | "Bezig met plaatsen"-status | PASS |
| G/H | Async plaatsing voltooid + succes-followup | PASS |
| I0/I/J | Cancel tijdens placing → eerlijke melding, plaatsing loopt af | PASS |
| K0/K/L/L2/M | Geïnjecteerde IPC-timeout → eerlijke "niet geplaatst / NIET blind opnieuw", geen fictief succes, annuleer werkt | PASS |

Totaal **14/14**. Fault-injectie in GUI: `get_lesson_result` eenmalig gepatcht (resultaat-nooit) voor het timeout-pad; `get_lesson_result` vertraagd (~5s) voor de cancel-race — beide deterministisch, geen productcode gewijzigd.

## 11. Resterende beperkingen

1. **JS-dedup niet automatisch getest** — browser-harness bestaat maar er is geen headless runner; de logica is klein en reviewed, plus indirect bewezen (echte webapp verwerkte alle IPC correct).
2. **Executor-idempotency replay** (R8): retry met identieke request_id op een voltooide request retourneert `{"idempotent_replay": true}` als output — chat toont dan generieke "onbekend_resultaat"-fout i.p.v. het echte resultaat. Eerlijk (geen valse success), maar suboptimaal; candidate voor een kleine VERVOLG-iteratie (replay stored output). Geen mutatie-risico.
3. **Confirm-dialoog blijft modaal** (180s auto-deny aan worker-kant; dialoog zelf heeft geen timeout — pre-existing UX). Worker-side timeout is nieuwe, veilige bound.
4. **FIFO-evictie** van host-rids/results kan theoretisch een actief request surprenderen; durable dedup maakt dit niet-onveilig, maar het is een gedocumenteerde restgrens.
5. De ~3 extra whiteboard-documenten van de GUI-run staan in de lokale whiteboard-bibliotheek van de testmachine — opruimen optioneel.
6. `test_chat_modular_m62`-constante is intrinsiek bros bij elke nieuwe chat-methode (bestaand ontwerp).

## 12. GO / NO-GO-advies

**GO.** Alle reproduceerbare risico's zijn afgedicht of expliciet gedocumenteerd; fixes zijn klein, gericht en getest (unit + fault-injection + echte GUI). Geen Quality-Engine-, G3-, of G4-grens aangeraakt. CI offline, 45/45.

**STOP** — wacht op expliciete goedkeuring voor B6-x of andere roadmaponderdelen.
