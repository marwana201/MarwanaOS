# CROSS-APP CLASSROOM INTEGRATION — Analyse

**Onderzoeksgebied D:** Samenwerking tussen onderwijsapps.

## Huidige situatie (BEWEZEN via code)

### Bestaande integraties

| Van → Naar | Mechanisme | Contract | Status |
|---|---|---|---|
| MarwanaAI Chat → Whiteboard | `whiteboard.add_lesson` via ToolExecutor | permission-2, ConfirmationBroker, idempotent | ✅ **Mature** |
| LessonController ← → Apps | `events.py`, `display_context`, `math_context`, `combined_context` | internal event-bus | ⚠️ Core-only, geen app-callers |
| Whiteboard ← MarwanaAI | `deliver_lesson`/`post_lesson`/`get_lesson_result` HTTP IPC naar pywebview | request_id + async result | ✅ Real |
| Teacher Workspace → Apps | presets + today's-lesson deep-link | config-driven | ✅ Hub werkt |
| MarwanaAI → LessonController | `recommendations`, `respond_to_recommendation` | internal | ⚠️ WIP |

### Context die gedeeld KAN worden

- **LessonMode/EnvironmentMode** — lesson_controller state
- **Math context** — `math_context.py` (bron, message)
- **Display context** — `display_context.py` (475 regels, monitors)
- **Recommendations** — `recommendations.py` (673 regels)
- **Combined context** — `combined_context.py` (349 regels)
- **Teacher intel** — `teacher_intel.py` (1833 regels)

### Wat NIET gedeeld mag/hoeft

- Auth/credentials (Connected) — gescheiden ✅
- App-specifieke documents — whiteboard docs ≠ planner state
- Raw user data — privacy-scheiding respected

## Sterke punten

1. **Chat→Whiteboard is production-grade** — permission, confirm,
   idempotency, async result. Model voor toekomstige integraties.
2. **LessonController context-modules zijnrik** — display/math/
   combined context zijn herbruikbare bouwstenen.
3. **Teacher Workspace is een echte hub** — presets + deep-links,
   niet alleen een launcher.
4. **EventBus bestaat** — lesson_controller events kunnen apps
   voeden zonder directe coupling.
5. **teacher_intel is significant** — 1833 regels suggesties/
   analyse, probably feeds recommendations.

## Tekortkomingen

| # | Tekortkoming | Apps | Impact |
|---|---|---|---|
| X-01 | **LessonController heeft geen app-callers** — state machine exists maar apps lesen hem niet | Alle | Les-bewustheid is core-only |
| X-02 | **Lesson Planner ↔ Chat** — geen "open deze les in chat" deep-link | planner, chat | Voorbereiding is handmatig |
| X-03 | **Math Studio → Whiteboard** — geen transfer; math_content_model is WIP | math_studio, whiteboard | Wiskunde = twee werelden |
| X-04 | **Whiteboard docs ↔ Planner** — geen "dit doc hoort bij les X" | whiteboard, planner | Les is scatter |
| X-05 | **Teaching Library → Planner** — geen "voeg toe aan les" flow | library, planner | Materiaal verzamelen = handmatig |
| X-06 | **Recommendations → UI** — engine bestaat maar geen app consumeert | lesson_controller | Suggesties blijven intern |
| X-07 | **MarwanaAI les-bewustheid** — chat heeft workflow maar niet LessonMode | chat | AI kan niet "we zijn mid-les" |
| X-08 | **Duplicatie**: lesson_assistant vs lesson_workflow vs lesson_planner — drie "les"-concepten | chat, planner | Verwarring over "de les" |

## Integratie-contracten die FEITELIJK bestaan

```
whiteboard.add_lesson(payload)     → ToolExecutor, perm-2
whiteboard.deliver_lesson(...)     → HTTP IPC, async result
lesson_controller.snapshot()       → LessonState
lesson_controller.recommendations()→ list
lesson_controller.events           → EventBus
```

**NIET veronderstellen:** geen generic "share context" API, geen
cross-app clipboard, geen "open in app X" router.

## Mogelijke verbeteringen

1. **Les-context service** — LessonController als authority;
   apps subscriben op LessonMode events.
2. **Deep-link router** — `open_lesson(id)` distribueert naar
   planner+whiteboard+chat.
3. **Math→Whiteboard transfer** — math_content → lesson spec.
4. **Library→Planner** — "voeg toe aan les" action.
5. **Chat les-awareness** — lesson_workflow checkt LessonMode.

## Risico's

- LessonController is WIP — niet "voltooid" claimen.
- Teveel integratie = spaghetti; elke link moet les-waarde
  bewijzen.
- Whiteboard IPC is mature maar eng — generaliseren is WIP.

## Acceptatiecriteria

- Één les-context die alle apps kunnen lezen.
- Minstens 2 deep-links (planner→chat, library→planner).
- Math content kan whiteboard bereiken.
- Geen duplicatie van "les"-concepten.
