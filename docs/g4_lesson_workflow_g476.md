# G4.7.6 — Security Hardening & Final Acceptance

Status: **GO** — alle kritieke controles slagen; twee bevindingen
(rectificatie + retry-idempotency) zijn gevonden en verholpen.

## 1. Architectuuraudit — bevindingen

| # | Bevinding | Ernst | Actie |
|---|---|---|---|
| 1 | **Edit-na-confirm kon de aangepaste les nooit plaatsen**: `request_id` was stabiel per workflow → executor-idempotency replayde de eerste plaatsing zonder de nieuwe spec te versturen | Kritiek | `request_id` roteert nu per spec-versie (`_regen_*`) |
| 2 | **IPC-timeout → potentiële duplicaat**: `deliver_lesson` genereerde een eigen rid; retry na timeout queue'de een nieuwe job | Hoog | `request_id` wordt door de tool args heen gepropageerd (`lesson_spec` + optionele `request_id`) → webapp-dedup + persistent `_lesson_results` maken retry veilig |
| 3 | Geen TTL op previews; eviction kon een ándere sessies preview verwijderen | Midden | `WORKFLOW_TTL_S=1800` + expired→eerlijke melding; eviction slaat alleen ándere sid's over |
| 4 | Geen `placing`-status; falende plaatsing liet `status` niet naar preview terugkeren (retry onmogelijk) | Midden | `placing` tijdens execute; alle niet-succes-outcomes → `preview` |
| 5 | `apply_edit` op `placing`/`cancelled` zou payload stilletjes wijzigen/herstellen | Midden | status-invariant: edits alleen vanuit `preview`/`done` |

Geen bevindingen in: datastroom-validatie, schema-strengheid,
payload-limieten (2MB), docent-only-scheiding, `.mwbd`-compat,
G3-budget/privacygates (workflow raakt providers helemaal niet).

## 2. State-machine

Statussen: `preview → placing → done | preview` (retry na fout),
`cancelled` (terminaal). Invarianten afgedwongen in
`apply_edit`/`_lesson_workflow_step`/`is_expired`. Geteste overgangen:
edit-in-preview, edit-na-done (roteert rid → herbevestiging vereist),
edit-in-placing/cancelled (geweigerd), expired (vervalt), dubbele
confirm (idempotent replay), annulering (geen document), mislukte
plaatsing (nooit `done`).

## 3. ConfirmationBroker & ToolExecutor

Getest met echte `ToolExecutor`+`ConfirmationBroker`+dummy-registry:
- token single-use (`consume`→`resolve`→`_used`)
- token bound aan request_id én exacte arguments (tampering→deny)
- idempotent replay alléén bij zelfde `idempotency_key`+`request_id`
- invalid args → denied vóór handler
- `whiteboard.add_lesson` = LEVEL_MUTATING (2) → confirm verplicht
- `whiteboard.get_state` = LEVEL_READONLY (0)
- LEVEL_SENSITIVE (3) → denied
- ongeldige tool → denied; geen alternatieve route

## 4. IPC & idempotency

Route: `ToolExecutor → whiteboard.add_lesson → deliver_lesson(rid)
→ POST /__wb_lesson → insertLesson() → POST /__wb_lesson_result
→ GET poll`. Geverifieerd op echte `_Handler` én echte host:
- request_id consistent door de hele keten (GUI: `les-…` == IPC rid)
- dup POST zelfde rid → 202, géén re-queue, `get_lesson_result`
  blijft het initiële resultaat serveren → **timeout-recovery is
  veilig**: retry met zelfde rid kan nooit een tweede document maken
- punning: `deliver_lesson(payload, request_id=…)` optioneel;
  catalogus-schema `request_id` optioneel (maxLength 80)
- payload >2MB → 413 (+ `_drain_oversize_body` van user-side fix)
- host-restart: `_pending`/`_lesson_rids`/`_lesson_results` zijn
  in-memory → na herstart is een pending job weg; document zelf
  persistent in webview-opslag (bewezen: J2)
- **bekende grens**: `_lesson_rids` FIFO(200)/`_lesson_results` FIFO(50)
  — evictie na970+ jobs resp. 50 resultaten; retry met hele oude rid
  na host-restart kan dupliceren als het eerste doc vóór de restart
  was aangemaakt (resultaat was dan ook al weg). Documenteerde
  fail-safe blijft: nooit blind muteren, eerlijke melding.

## 5. Documentintegriteit

- `insertLesson()` bouwt `WhiteboardDocument.create()` → eigen
  document_id, naam "Les: {topic}", bestaand doc onaangeroerd
- Meerdere pagina's in volgorde; formules/grafieken/meetkunde native
- Docent-items gedempt als "docente:"-items, gescheiden van leerling
- Undo per pagina (G4.7.4 browser-harness 31/31)
- `.mwbd`-formaat onaangeroerd; opslagscript `private_mode=False` +
  `storage_path` + `WB_PREFERRED_PORT=47832` (met ephemeral fallback)
- Ongeldige payload → 400/413/validated reject, geen half document
  (JS-side atomic commit per pagina, rollback bij fout)

## 6. Wiskundige & didactische integriteit

85 parametrische topic-tests (8 topics × niveaus): `verified=True`
uitsluitend met `verification`-string uit engine+check; onbekend
topic → géén "geverifieerde" oefenitems, wel warnings;
docent-antwoorden teacher_only; pagina-plan dekt alle secties met
items; tijdverdeling consistent (±afronding). Geen herontwerp van de
geaccepteerde G4.7.1–G4.7.3-mathematiek.

## 7. Privacy & providergrenzen

- `lesson_workflow` importeert géén providers/network (import-regel
  test) — de hele keten is deterministisch/lokaal
- Lesrequests returnen vóór `plan_for_chat` → **nul** provider-
  involvement: Ollama én Gemini-route identiek, offline bruikbaar,
  €0 structureel (geen budgetpad aangeraakt)
- Geen secrets in logs (`_sanitize_for_log` redacted keys);
  tooloutput `untrusted`; prompt-injection kan geen extra tools
  forceren (deterministische select_tools + policy)
- Geen shell/Python/bestands-toegang in de lesworkflow

## 8. Foutinjectie

Getest: garbage/Unicode/5000-char requests, enormous spec (<2MB),
script-tags in preview, `__import__`/paden in spec-JSON, invalid
payload (pages=[]) → denied/failed, host-down →
`whiteboard_host_onbereikbaar` (eerlijk), dup rid → zelfde doc,
dubbele confirm → replay, annulering → geen doc, expired → verval.
Bij elke fout: geen document, geen wijziging aan bestaande docs,
status correct, eerlijke melding.

## 9. Performance & soak

- workflow+edit+toolrequest: **avg 16.5ms, max 73ms** (15× soak)
- spec ~6.8KB (limiet 2MB); tracemalloc piek <50MB over 15 workflows
- Geen leaks: workflows per sessie (max 8), executor-idem-cache
  begrensd (512), IPC rid/result FIFO begrensd

## 10–12. Tests

| Suite | Resultaat |
|---|---|
| `test_lesson_workflow_g476` (nieuw) | **39/39** |
| `test_lesson_workflow_g475` | 51/51 |
| `test_lesson_whiteboard_g474` | 19/19 |
| `test_lesson_content_g473` + `g472` + context/math/difficulty/routing/task | — |
| **Regressies G4.1–G4.7.6 (16 suites)** | **797 passed, 55 subtests** |
| `_tmp_g476_gui.py` echte host | **14/14** |

GUI-dekking A–O: request→preview, edit→preview-update, annuleren→
geen doc, confirm→doc (3 p., 46 objecten), rid-propagatie,
dubbele confirm→replay, invalid→failed, state+persistentie na
herstart, dup-rid→zelfde document, host-down→eerlijk.
Headless/browser-harness: G4.7.4 31/31 (ongewijzigd JS).
Handmatige visuele inspectie: whiteboard-venster 480s open.

## 13. Gewijzigde bestanden (G4.7.6)

- `core/lesson_workflow.py` — v1.1: rid-rotatie, TTL, status-guard,
  `is_expired`, placing-status
- `apps/marwana_chat.py` — TTL-check, placing/restore-status,
  safe eviction, try/except om execute
- `apps/whiteboard.py` — `deliver_lesson(request_id=)`
- `core/ai_tools/catalog.py` — `_h_whiteboard_add_lesson(request_id)`
  + optioneel schema-arg
- `tools/test_lesson_workflow_g476.py` (nieuw), `_tmp_g476_gui.py`
  (nieuw), `test_lesson_workflow_g475.py` +
  `test_lesson_whiteboard_g474.py` (aangepaste fakes/signaturen)

## 14. Resterende beperkingen

- `deliver_lesson` timeout→retry is veilig zálfsde host leeft;
  host-restart-tussen-door + al.voltooid doc → theoretische dup
  (resultaten in-memory). Mitigatie: documenteerde fail-safe.
- "Maak er N pagina's mét uitleg" → les-detector wint van edit
  (bewuste ambiguïteitskeuze).
- Bevestigingsdialoog synchron op UI-thread (bestaand G4.6-patroon).
- Structurele tekst blijft draft_template (docent-editeerbaar).
- IPC kan geen bibliotheek enumereren → "bestaand document intact"
  is via state-readback + documentmenu visueel te verifiëren.

## 15. Eindoordeel: **GO**

Alle acceptatiecriteria gehaald: kritieke controles slagen, geen
beschadigde/overschreven docs, geen duplicaten bij herhaling,
annulering/foutafhandeling betrouwbaar, echte GUI-workflow volledig
groen, wiskundige verificatie intact, G3-gates onaangeroerd, geen
kritieke regressies. De twee bevindingen zijn verholpen en
test-afgedekt.

**Stop — wacht op expliciete goedkeuring voor een volgende
ontwikkelfase.**
