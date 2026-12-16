# LESSON FLOW — Analyse

**Onderzoeksgebied B:** Volledige workflow van een docent.

## Huidige situatie (BEWEZEN via code)

### De elf stappen — wat bestaat

| Stap | App/infra | Status |
|---|---|---|
| 1. Lesvoorbereiding | `lesson_planner` | ✅ Apart — eigen state |
| 2. Materiaal verzamelen | `teaching_library`, `file_manager` | ✅ Losse apps |
| 3. Content genereren | `lesson_workflow` (chat) | ✅ Deterministisch |
| 4. Preview/bewerken | `marwana_chat` + `render_preview` | ✅ In chat |
| 5. Plaatsing whiteboard | `whiteboard.add_lesson` (IPC) | ✅ **Bestaat** |
| 6. Presentatie | `classroom_mode`, `fullscreen_start` | ✅ Window-presets |
| 7. Wisselen apps | `Alt-snap`, window overview | ✅ OS-niveau |
| 8. Interactie materiaal | `whiteboard` canvas | ✅ pywebview |
| 9. Les afronden | `classroom_timer` countdown | ✅ Timer |
| 10. Opslaan/hervatten | `lesson_planner` state, whiteboard docs | ✅ Deels |
| 11. Evaluatie | `teacher_intel`, `response_classifier` | ✅ Backend |

### Depipeline (`core/lesson_workflow.py`) — BEWEZEN

```
lesverzoek → is_lesson_request → plan_lesson
  → generate_content → content_to_lesson_spec
  → preview in chat → gebruiker bevestigt
  → whiteboard.add_lesson (ToolExecutor, permission 2,
    ConfirmationBroker) → deliver_lesson → docs
```

**Deterministisch, geen LLM nodig, één bron van waarheid.**
Dit is de sterkste bestaande integration — chat→whiteboard werkt.

### Les-state machine (`core/lesson_controller/`)

- `LessonMode`: IDLE→PREPARING→ACTIVE⇄PAUSED→ENDING→IDLE
- `EnvironmentMode`: LAPTOP/PRESENTATION/INTERACTIVE_BOARD
- Transition-guards (pure predicates), events, display/math/
  combined context, recommendations engine.
- **Fase 2.1: state machine werkt, external actions nog niet.**

## Sterke punten

1. **Les-pipeline isievel** — deterministisch, testbaar,
   provider-onafhankelijk, veilig (ConfirmationBroker).
2. **Chat→whiteboard IPC is echt** — geen "demo", een gevalideerd
   contract met idempotency.
3. **Lesson controller architectuur is clean** — guards scheiden
   state van actions, events enable future orchestration.
4. **Math context exists** (`math_context.py`) — wiskunde is
   first-class context, niet los.
5. **Recommendations engine** — context-gedreven suggesties
   bestaan al.

## Tekortkomingen

| # | Tekortkoming | Impact |
|---|---|---|
| L-01 | **Geen guided flow** — docent moet zelf weten: chat→preview→confirm→whiteboard. Geen "nu les starten" orakel | Veel handelingen, risico op chaos |
| L-02 | **Les-state machine is niet gekoppeld aan UI** — LessonController heeft geen callers in apps (alleen core) | State bestaat maar stuurt niets |
| L-03 | **Les-planner is los** — geen "open in chat" of "stuur naar whiteboard" deep-link | Materiaal verhuizen = handmatig |
| L-04 | **Whiteboard documents zijn los van planner** — geen "dit document hoort bij les X" linking | Hervatten vereist zoeken |
| L-05 | **Math Studio ↔ Whiteboard** — geen transfer-flow (math_content_model WIP, los) | Wiskundige les = twee werelden |
| L-06 | **MarwanaAI heeft les-context maar niet les-state** — chat weet niet "we zijn mid-les" | AI kan niet lesbewust handelen |
| L-07 | **Geen les-pakket** — geen "open alle lessen-materiaal in één actie" | Starten van les = veel clicks |
| L-08 | **Opslaan is app-specifiek** — whiteboard docs, planner state, chat history zijn gescheiden | "Les van gisteren" is scatter |

## Mogelijke verbeteringen (prioriteit)

1. **Les-context bus** — LessonController als authority; apps
   abonneren op LessonMode/EnvironmentMode events.
2. **Deep-link contract** — `open_lesson(lesson_id)` vanuit
   teacher_workspace → planner+whiteboard+chat in één flow.
3. **Les-pakket** — manifest van relevante docs/apps per les.
4. **Math→Whiteboard transfer** — math_content → whiteboard spec.
5. **Chat les-bewustheid** — lesson_workflow respecteert
   LessonController.state.

## Risico's

- LessonController is WIP — niet "voltooid" claimen.
- IPC-contract whiteboard is mature maar eng (lesson-specifiek).
- Niet alle apps hebben les-context nodig — don't over-integrate.

## Acceptatiecriteria

- Docent kan een les starten vanuit teacher_workspace met ≤3
  handelingen.
- Les-state is zichtbaar en consistent over apps.
- Wiskundige content kan whiteboard bereiken zonder copy-paste.
