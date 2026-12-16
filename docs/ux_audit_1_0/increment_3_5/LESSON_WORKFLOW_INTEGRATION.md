# LESSON_WORKFLOW_INTEGRATION — Increment 3.5 Phase G

## Beoordeling: **bewust independent gehouden**

De spec staat toe: "If the existing workflow cannot support a safe
integration without architectural changes, document that limitation
and keep the direct Math Studio → Whiteboard workflow independent."

## Feiten

| Pad | Mechanisme | Betrekking tot 3.5 |
|---|---|---|
| Chat-lesson-flow | `core/lesson_workflow` + `_h_whiteboard_add_lesson` → `deliver_lesson` | **Zelfde** `/__wb_lesson`-contract, andere bron (gegenereerde les-content i.p.v. studio-document) |
| `lesson_status`-widget (3.4) | `lesson_context` + controller/presentation_mode actuators | Geen content-transfer-acties — bewust read-only + lifecycle |
| Math Studio → WB (3.5) | `document_to_items` → `build_lesson_payload` → `deliver` | Directe, teacher-initiated overdracht |

## Waarom géén integratie

1. **Verschillende content-bronnen** — LessonWorkflow genereert
   `LessonContent` (secties/pagina-plannen via G4.7.3); Math Studio
   produceert `document.blocks`. Ze delen het *transport*-contract
   maar niet het *content*-model; een brug zou een tweede
   conversielaag vereisen = spec §13 "geen universele conversie".
2. **Verschillende lifecycle-semantiek** — les-delivery is
   preview→confirm→deliver *binnen* een actieve les-sessie met
   request_id's en orchestrator-tracking; studio-overdracht is een
   standalone teacher-actie zonder sessie. Koppelen zou ofwel
   sessie-less transfers forceeren ofwel een "verborgen" sessie
   vereisen — beide in strijd met "do not automatically start a
   lesson" / "no competing coordinator".
3. **Veiligheid** — de les-flow is precies waar unfinished content
   niet naarleerlingen mag; een extra pad vergroot het
  surface zonderXO clear teacher-benefit.

## Wat WEL gedeeld wordt

- **Transport**: identiek `/__wb_lesson`-contract, zelfde
  idempotentie, zelfde validatie, zelfde new-document-semantiek.
- **Resultaat**: zelfde result-dict-vorm → consistent foutafhandeling.
- **Whiteboard**: zelfde `insertLesson()`-inserting pad — de webapp
  kan niet onderscheiden wie de payload stuurde (en hoeft dat niet).

## Conclusie

De integratie is **transport-gedeeld, lifecycle-independent** — de
nette scheiding die de spec voorstaat. Geen compelled end-to-end
claim; het directe studio→whiteboard-pad staat op zichzelf.
