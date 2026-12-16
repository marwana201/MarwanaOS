# INTEGRATION_READINESS — Increment 3.5 Phase A

Audit van de **huidige** working tree (niet alleen eerdere rapporten).
Datum: 2026-10-24.

## Wat al bestond (groot deel van de bridge was er al)

| Laag | Onderdeel | Bevinding |
|---|---|---|
| Content→items | `core/whiteboard_bridge.py` | `document_to_items(document, include_answers)` → neutrale items (text/formula/expressie/function/segment/circle/triangle/polygon/ellipse); `algebra_result_to_items(res)`. Berekende lay-out in pagina-coördinaten. |
| Items→objecten | `whiteboard/app/src/main.js` | `insertExternal(items)` → `_convertExternalItems` → `_commitExternalParts` met **qd-rollback + math-rollback** bij fout. `insertLesson(payload)` → `_validateLessonPayload` (strikt) → **nieuw** `WhiteboardDocument` → zelfde conversiepad. |
| IPC-host | `apps/whiteboard_window.py` + `apps/whiteboard.py` | `/__wb_insert` (fire-and-forget array) én `/__wb_llesson` (request_id + payload, idempotent via `_lesson_rids`, resultaat via `/__wb_lesson_result`, durable dedup in localStorage — M6-4). `deliver_lesson()` high-level helper. Singleton host → géén tweede instance. |
| Python-validatie | `core/lesson_whiteboard.validate_lesson_spec` | Spiegel van de JS-validator; `SPEC_VERSION="1.0"`, limieten MAX_PAGES=30, MAX_ITEMS=400, MAX_TEXT=4000. |
| Math Studio UI | `apps/math_studio.py` | Rail "⇥ Whiteboard" → `send_to_whiteboard()`; per-blok knoppen → `send_block_to_whiteboard()`; algebra → `send_algebra_to_whiteboard()`; `answers_var`-checkbox ("Antw."). |
| Lesson-flow | `core/ai_tools/catalog.py::_h_whiteboard_add_lesson` | Chat-tool valideert + `deliver_lesson` — zelfde pad als nu Math Studio gebruikt. |
| Tests | `tools/test_math_whiteboard_roundtrip.py` (44), `test_lesson_whiteboard_g474`, `_b6ms4_wb_roundtrip_acceptance.py` | Bestaande dekking vanConversie + IPC. |

## Gaten t.o.v. de increment-spec

1. **Geen preview/bevestiging** — `send_to_whiteboard` postte items direct
   via `/__wb_insert` (fire-and-forget) op de **actieve pagina** van het
   **huidige** document. Geen teacher-confirm, geen resultaat-feedback.
2. **`/__wb_insert`-pad had geen contract** — geen spec_version, geen
   request_id, geen resultaat, geen Python-validatie.
3. **Resultaat onzichtbaar** — status zei optimistisch "gestuurd" ook
   als de JS-insert faalde (rollback was stil).

## Ontwerpbeslissing

Math Studio-route wordt omgeleid van `/__wb_insert` (insertExternal,
huidige pagina) naar **`/__wb_lesson` (insertLesson, nieuw document)**:

- **Document-bescherming:** insertLesson bouwt een eigen
  `WhiteboardDocument`; het bestaande document blijft onaangeroort in
  de bibliotheek — precies wat spec §6 eist. insertExternal appended op
  de active pagina (meer invasief, geen confirmed-resultaat).
- **Contract volledig hergebruikt:** spec_version, request_id-idempotentie,
  Python+JS validatie, structured result, `/__wb_show`, window-reuse —
  **nul JS-wijzigingen** in de WIP-zware `main.js`.
- Alle `document_to_items`-kinds vallen binnen de JS `KINDS`-set.
- `insertExternal`/`/__wb_insert` blijft onaangeroerd voor andere
  callers (workload-tools, evtl. toekomstige in-place inserts).

## lesson_status-widget routing-check (spec §3)

`lesson_status` (3.4) roept `lesson_controller.get_controller()
.pause_lesson()/resume_lesson()` direct aan — **bewust**: dit zijn
pure lifecycle-transities; de LessonController is de state-authority
en de orchestrator delegeert ernaar toe. Content-flow
(prepare/deliver) loopt via chat/orchestrator. **Concern gedocumenteerd,
geen refactor nodig** — widget roert geen les-content aan.

## Readiness verdict

**READY WITH CONDITIONS** — de kern (contract, IPC, conversie,
document-bescherming) bestond al en is getest; de ontbrekende
preview/bevestiging +/python-validatie/paginering is in deze
increment toegevoegd. Voorwaarde: GUI-verificatie blijft open
(headless env).
