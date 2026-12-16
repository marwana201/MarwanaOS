# INCREMENT 3.5 — FINAL REPORT
## Cross-App Integration: Math Studio ↔ Whiteboard

Datum: 2026-10-24 · Status: **IMPLEMENTED + TESTED** (GUI open item)

## Mission check

> "Make mathematical content created in Math Studio usable within
> Whiteboard through a coherent, predictable workflow — Create →
> Review → Transfer → Preview → Teacher confirmation → Whiteboard."

**Geleverd:** de brug bestond al grotendeels; deze increment voegt
de ontbrekende teacher-control-laag toe (preview+bevestiging,
contract-validatie, resultaat-feedback) en routeert de overdracht
door het **veilige** `/__wb_lesson`-pad (nieuw document) i.p.v. het
fire-and-forget `/__wb_insert`-pad (huidige pagina).

## Gewijzigde/nieuwe componenten

| Component | Status |
|---|---|
| `core/math_whiteboard_transfer.py` — contract-build, normalisatie, paginering, preview-summary, deliver | ✅ NEW |
| `apps/math_studio.py` — `_wb_preview_send`/`_wb_deliver_async`/`_wb_deliver_done` + reroute van `send_to_whiteboard` & `send_algebra_to_whiteboard` | ✅ MODIFIED |
| `tools/test_math_whiteboard_transfer_35.py` — 16 tests | ✅ NEW, 16/16 |
| `tools/test_math_whiteboard_roundtrip.py` — tests omgezet naar preview→deliver-contract + nieuwe cancel-test | ✅ UPDATED, 44/44 |
| `whiteboard/app/src/main.js`, `apps/whiteboard*.py`, `core/whiteboard_bridge.py`, `core/lesson_whiteboard.py` | ✅ **ONDERAARD** — hergebruikt, niet aangeraakt |
| `docs/ux_audit_1_0/increment_3_5/` — 11 docs | ✅ COMPLETE |

## Kern-eigenschappen (spec-conformiteit)

- **Geen auto-transfer** — preview-dialog met VERSTUUR/ANNULEREN;
  annuleren deliveret niets (test-dekt).
- **Teacher control** — scope-keuze (werkblad/blok/algebra),
  answers-vinkje + preview-waarschuwing, bevestiging vereist.
- **Document-bescherming** — `insertLesson` maakt ALTijd een nieuw
  document; bestaand whiteboard blijft in bibliotheek.
- **Contract** — versioned (`spec_version:"1.0"`), gevalideerd
  (Python+JS), idempotent (`request_id` + durable dedup), resultaat-
  rapporteerd (object_count, errors).
- **Fidelity** — latex→MathLive, grafiek→echte function, figuren→
  vector-shapes; conversies expliciet en zichtbaar.
- **Geen tweede engine/IPC/state** — alles hergebruikt.
- **Beschermde WIP intact** — main.js, math_studio models,
  lesson-infra, presentation_mode: geen signature-wijzigingen.

## Testresultaten

- New: **16/16** ✅
- Roundtrip (updated): **44/44** ✅
- Regression batch: **246 passed / 1 flaky-fail** (pre-existing
  socket-timeout in g474-harness, in isolatie groen)
- Eerder: 3.4 (16), presentation (23), flow (21) — ongewijzigd

## Eerlijk open

1. **GUI NIET geverifieerd** — checklist in GUI_VERIFICATION.md;
   end-to-end visuele acceptatie vereist handmatige test.
2. **Geen in-place insert** — overdracht = altijd nieuw document
   (bewuste veiligheidskeuze; insertExternal-pad blijft bestaan
   voor andere callers).
3. **1 flaky test** — `test_duplicate_request_id_queues_once`,
   pre-existing, niet door 3.5 veroorzaakt.
4. **Lesson-workflow niet gekwantificeerd** — transport gedeeld,
   lifecycle bewust independent (doc: LESSON_WORKFLOW_INTEGRATION).

## Out-of-scope gerespecteerd

Geen nieuwe editor/document-engine/conversielaag, geen geometry/
selection-work, geen timetable/notifications/les-states, geen
auto-delivery, geen tweede IPC, geen touch/stylus, geen app-
redesigns.

## STOP

Increment 3.5 is complete. **Increment 3.6 niet gestart.** Wacht op
goedkeuring.
