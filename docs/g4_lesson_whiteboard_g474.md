# G4.7.4 — Whiteboard IPC & Lesson Document Integration

Implementatierapport. Voortbouwend op G4.7.1 (audit), G4.7.2
(`core/lesson_generator.py`), G4.7.3 (`core/lesson_content.py`).

## Wat is er gebouwd

MarwanAI kan nu een geverifieerde `LessonContent` omzetten in een
**nieuw, zelfstandig Whiteboard-document** via een expliciet
request/result-IPC-pad. Het bestaande document wordt nooit
overschreven.

```
LessonContent ──content_to_lesson_spec──▶ payload {title, pages[]}
      │                                        │
      │                          POST /__wb_lesson (202, queue)
      │                                        ▼
      │                            webapp drainQueue()
      │                                        ▼
      │                            insertLesson(payload)
      │                              ├─ _validateLessonPayload
      │                              ├─ WhiteboardDocument.create
      │                              ├─ per pagina:
      │                              │    _convertExternalItems
      │                              │    _commitExternalParts
      │                              ├─ docStore.replace + loadDocument
      │                              └─ POST /__wb_lesson_result
      │                                        ▼
      │                     GET /__wb_lesson_result?request_id=…
      └──────────── whiteboard.get_state ◀── POST /__wb_state_report
```

## Gewijzigde / nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `core/lesson_whiteboard.py` | **nieuw** — `content_to_lesson_spec()`, `validate_lesson_spec()` |
| `apps/whiteboard_window.py` | endpoints: `POST /__wb_lesson`, `POST /__wb_lesson_result`, `GET /__wb_lesson_result`, `GET /__wb_state`, `POST /__wb_state_report`; payload/state limieten |
| `apps/whiteboard.py` | clients: `post_lesson`, `get_lesson_result`, `get_whiteboard_state`, `deliver_lesson` |
| `whiteboard/app/src/main.js` | `insertExternal` gesplitst in `_convertExternalItems` + `_commitExternalParts`; nieuw: `_validateLessonPayload`, `insertLesson`, `_postLessonResult`, `_reportState`, `drainQueue` |
| `core/ai_tools/catalog.py` | tools `whiteboard.get_state` (L0, read-only) en `whiteboard.add_lesson` (L2, mutating → automatische confirmation via G4.6 registry) |
| `tools/test_lesson_whiteboard_g474.py` | **nieuw** — 18 tests |
| `whiteboard/app/test/lesson-ipc.{html,js}` | **nieuw** — browser-harness voor insertLesson |

## IPC-contracten

- `POST /__wb_lesson` — body `{request_id, payload}`; payload is het
  `content_to_lesson_spec`-dict (`spec_version`, `title`,
  `pages[{name, items[{kind,x,y,…}]}]`). Antwoord `202` = geaccepteerd
  in queue; `400` = structureel ongeldig; `413` = > 2 MB.
- `POST /__wb_lesson_result` — webapp → `{request_id, ok,
  document_id, document_name, page_count, object_count, errors[]}`.
- `GET /__wb_lesson_result?request_id=…` — `200` met resultaat of
  `404` (python-side `get_lesson_result` pollt tot ~30 s).
- `GET /__wb_state` — laatste webapp-rapport: `document_id`,
  `document_name`, `page_count`, `page_names[]`, `active_page`,
  `lesson_mode`, `_reported_at`. `404` tot de webapp voor het eerst
  rapporteert. Geen inhoud/-bestanden.
- `POST /__wb_state_report` — webapp →zelde shape (max 64 KB).

## Native objectmapping

Items gaan via exact hetzelfde pad als `insertExternal`:
`text`/`ellipse` → Quickdraw-shapes; `formula`, `expressie`,
`function`, `segment`, `circle`, `triangle`, `polygon`, `point` →
native math-objecten (`createObject` + mathBag). Grafieken,
meetkunde en diagrammen uit `LessonContent` worden via
`gen_spec` deterministisch geregenereerd
(`math_visualizer.to_whiteboard_items`) — geen benaderende
afbeeldingen. Docent-only-items (antwoorden/uitwerkingen) worden
onderaan de pagina in gedempte kleur (`#7EE2A8`) met een
"docente:"-label gerenderd — gescheiden van leerlingcontent.

## Documentlevenscyclus

- `insertLesson` bouwt een **nieuw** `WhiteboardDocument` in
  geheugen; pas na volledige processing `docStore.replace(doc)` +
  `loadDocument(doc)` → het lesdocument wordt getoond, het vorige
  document blijft in de bibliotheek (`openDocument(oldId)` werkt).
- Fout vóór persist → geen document; fout in één item → item
  overgeslagen + `errors[]` in resultaat (per-item try/catch in
  conversie). Per-pagina commit is atomair (bestaand
  transact/rollback-pad uit `insertExternal`).
- Elke pagina krijgt een eigen unified-history-entry → undo/redo
  werkt per pagina; opslaan/heropenen loopt via het ongewijzigde
  `DocumentStore`/`.mwbd`-formaat.

## Security

- IPC is transport, geen permissielaag: `whiteboard.add_lesson` is
  LEVEL_MUTATING → G4.6 registry dwingt confirmation af; chat kan
  de IPC niet omzeilen (alleen via tools).
- Strikte validatie Python-zijde (payload ≤ 2 MB, request_id ≤ 80)
  én JS-zijde (`_validateLessonPayload`: kinds-whitelist,
  numerieke coords, string-caps, ≤ 30 pagina's, ≤ 400 items/pagina,
  verplichte kernvelden per kind).
- Geen evaluatie van payload-inhoud: items worden als data
  tratamientoerd; latex/expr gaan door de bestaande math-engine
  parsers (geen `eval`).
- Read-back is minimal: metadata only, geen inhoud.

## Testresultaten

| Suite | Resultaat |
|---|---|
| `test_lesson_whiteboard_g474` | **19/19 OK** — spec-bouw, validatie, alle 5 IPC-endpoints tegen echte `_Handler`, client-helpers, catalog-registratie, request_id-dedup |
| Browser-harness `lesson-ipc.html` (headless Edge, echt gedraaid) | **31/31 PASS** |
| Echte GUI/IPC-test (`tools/_tmp_g474_gui.py`, pywebview-host + tool-laag) | **13/13 PASS** |
| `test_lesson_content_g473` / `test_lesson_generator_g472` | 23/23, 20/20 OK |
| Regressie G4.1–G4.6 + lesson_controller + catalog + providers (17 suites) | **alle OK** |

### Browser-harness (verplicht A–H)

Gedraaid in headless Edge tegen `http://127.0.0.1/app/test/lesson-ipc.html`:
validatie (12 reject-cases), multi-page creatie, QD/math objectcounts
per pagina, uni-history per pagina, oud document heropenbaar, lesdocument
heropenbaar na flush, undo op lespagina, invalid payload → geen document,
gesimuleerde commit-fout halverwege → `ok:false` + origineel intact +
geen half document in bibliotheek, overgeslagen items in `errors[]`.

### Echte GUI-test (verplicht §4) — 13/13

Les "kwadratische functies havo 3" via `deliver_lesson()` in de echte
pywebview-host: `ok:true`, `document_id` nieuw, **3 pagina's**,
2 formules + function/circle-objecten (visualisatie), `GET /__wb_state`
rapporteert identieke metadata, dubbele `request_id` → één job/één
document, aparte rid → apart document, **host herstart → lesdocument
met 3 pagina's herladen** (persistentie vastgelegd).

## Door acceptatie gevonden & gefixt

1. **`webview.start()` private_mode-default (pywebview 6.2)** —
   default `True` + tempfile-UDF → localStorage verdween per herstart;
   álle whiteboard-documenten waren niet persistent. Fix:
   `webview.start(private_mode=False, storage_path=…/whiteboard-webview)`.
2. **Ephemeral poort → origin-wissel** — localStorage is
   origin-keyed (host+port); elke herstart op een nieuwe poort had de
   storage onzichtbaar gemaakt. Fix: `WB_PREFERRED_PORT = 47832`
   (host + fallback), ephemeral fallback bij bezetting.
3. **Geen request_id-dedup** — dubbele POST queue'de twee lessen.
   Fix: `_lesson_rids`/`_fallback_rids` FIFO-set (200 ids) → 202
   zonder re-queue; resultaat blijft pollbaar.
4. **`_reportState`-throttle** — documentwissel kon binnen het
   700ms-window vallen; fix: doc-wissel omzeilt de throttle.
5. **`_FallbackHandler` miste les-endpoints** — browser-fallback had
   geen lespad; nu volledige contract-pariteit.
6. **Testfout (geen productfout)**: verwachte QD-aantallen negeerden
   dat `formula`/`function`/`segment` math-objecten zijn.

Let op: docs uit early private-mode sessies zijn verloren gegaan
(temp-UDF's); de nieuwe persistente profile start schoon. Er staan
nu drie "Les: kwadratische functies"-testdocumenten in de
bibliotheek — via het documentmenu te verwijderen.

## Performance (Gemini Book4 Edge, dev-machine)

`plan_lesson → generate_content → content_to_lesson_spec`:
**gem. 17.5 ms** per les (5 scenario's). Payloads 5.6–7.2 KB —
ruim onder de 2 MB-limiet. Document-aanmaak in de webapp is
O(items) commits; geen full-document-herbouw per object.

## Bekende beperkingen

- `table`-items worden als monospace-tekstregels gerenderd
  (geen native tabelcomponent in de whiteboard).
- `whiteboard.get_state` werkt alleen als de webapp draait en
  rapporteert (nu beide host- en fallback-pad).
- Bij bezetting van poort 47832 valt de host terug op een ephemeral
  poort → die sessie persist niet over herstart (zeldzaam;_singleton
  ontwerp maakt dit onwaarschijnlijk).
- Volledige chatworkflow (lesverzoek → preview → bevestiging →
  place) is G4.7.5; de tools staan klaar.

## Eindoordeel

**GO** — Python 19/19, browser-harness 31/31 (echt gedraaid),
echte GUI/IPC 13/13 inclusief persistentie over host-herstart.
Go voor G4.7.5.
