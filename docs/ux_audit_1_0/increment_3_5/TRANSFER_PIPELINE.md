# TRANSFER_PIPELINE — Increment 3.5 Phase C

Gescheiden verantwoordelijkheden — geen één-monolithische functie.

## Pipeline (Math Studio → Whiteboard)

| Stap | Component | Code |
|---|---|---|
| 1. Bron-selectie | Docent kiest scope via bestaande UI: rail "⇥" (heel werkblad), per-blok "→ WB" (`send_block_to_whiteboard`), algebra (`send_algebra_to_whiteboard`) | `apps/math_studio.py` |
| 2. Extractie | `document_to_items(document, include_answers)` / `algebra_result_to_items(res)` → neutrale items | `core/whiteboard_bridge.py` (ongewijzigd) |
| 3. Serialisatie/conversie | `build_lesson_payload(title, items)` → genormaliseerde items → gepagineerde spec | `core/math_whiteboard_transfer.py` (nieuw) |
| 4. Contract-validatie | `normalize_item(s)` per item + `validate_lesson_spec(spec)` — Python-spiegel van JS | `math_whiteboard_transfer` + `core/lesson_whiteboard.py` |
| 5. Transfer-request | `new_request_id()` → `ms-<hex>` | `math_whiteboard_transfer` |
| 6. Bestemmings-validatie | JS `_validateLessonPayload` (strikt, prepaid) + host structurele checks (rid/payload/2MB) | `whiteboard/app/src/main.js`, `whiteboard_window.py` (ongewijzigd) |
| 7. Preview-voorbereiding | `preview_summary(spec, scope, include_answers)` → dialog-data | `math_whiteboard_transfer` + `_wb_preview_send` |
| 8. Teacher-confirmation | Modal "Naar Whiteboard": scope, titel, N items/pagina's, inhoud-soorten, antwoord-waarschuwing, "nieuw document"-notitie → VERSTUUR / ANNULEREN | `apps/math_studio.py::_wb_preview_send` |
| 9. Insertie | `deliver(spec, request_id)` → `deliver_lesson` → POST `/__wb_lesson` → webapp `insertLesson()` → **nieuw** document → `/__wb_show` | `apps/whiteboard.py`, `main.js` (ongewijzigd) |
| 10. Resultaat | Poll `get_lesson_result` → `_wb_deliver_done` → NL-status (ok: doc-naam + object-count; fout: gemapte NL-melding) | `math_whiteboard_transfer.deliver` + `_wb_deliver_done` |

## Fout-afhandeling

| Fout | Gedrag |
|---|---|
| Whiteboard host onbereikbaar | `deliver_lesson` → `{ok:False, error:"whiteboard_host_onbereikbaar"}` → status "Whiteboard niet beschikbaar" |
| Payload ongeldig (Python) | `build_lesson_payload` → ValueError → statusregel, géén dialog, géén send |
| Payload ongeldig (JS) | `insertLesson` → `{ok:False, error}` → `_wb_deliver_done` NL-melding |
| Timeout (30s) | `{ok:False, error:"timeout_wachten_op_resultaat"}` → "reageerde niet op tijd — probeer opnieuw" |
| Duplicate request_id | Host 202-zonder-requeue; webapp localStorage-dedup → geen dubbel document |
| Document closed/mid-transfer | Items staan in pending-queue; insert gebeurt zodra webapp pollt — of host wegvalt → timeout-pad |
| Annuleren | Dialog destroy; er is **noch geen** POST gedaan — beide apps onaangeroerd |
| Shutdown tijdens transfer | Thread is daemon; deliver faalt veilig → foutdict; host Job-Object kill-on-close dekt procesdood |
| Gedeeltelijke insert | `insertLesson` is atomair per document (convert→commit→flush→replace→load); `errors[]` per pagina wordt doorgegeven in result |

## Threading

`_wb_deliver_async` draait `deliver` (tot 30s poll) in een daemon-
thread; UI blijft responsief. Resultaat keert terug via
`window.after(0, _wb_deliver_done)`; destroyed-window → try/except.
Buttonen in de dialog zijn na VERSTUUR direct gesloten — geen
permanent-busy-state.
