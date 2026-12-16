# LESSON_FLOW_ENTRY — Increment 3.4 Phase E

## Unified Lesson Flow via `core/lesson_orchestrator.py`

De orchestrator is **per-sessie** (prepare→begin→pause→resume→end→
finish/abort + delivery_request/mark_delivered). Er is geen singleton
om vanuit een widget zonder sessie-object aan te roepen — en dat is
juist: delivery en preview→confirm→delivery-contract leven in de
MarwanaAI/chat-laag waar de lesworkflow draait.

## Wat de widget echt aanbiedt

| Entry point | Pad | Contract |
|---|---|---|
| **Les voorbereiden** (idle) | `registry.by_name("MarwanaAI")` → `self_launch(wf, app_def)` | Echte app-launch via registry (respecteert auth-gates). In chat start de docent de workflow: preview → bevestiging → delivery. **Geen auto-delivery.** |
| **Pauzeren / Hervatten** (active/paused) | `lesson_controller.get_controller().pause_lesson()/resume_lesson()` | Publieke lifecycle-transitie; `TransitionResult.success` afgehandeld, reject → nette foutregel |
| **Presentatie / Focus / Desktop** | `presentation_mode.get_controller().enter/exit` | Bestaande 3.3-mode-authority; widget dupliceert geen mode-state |

## Wat bewust NIET via de widget

- **Geen** `end_lesson`-knop: ENDING→IDLE-afronding vereist
  orchestrator-`finish`, en een halve transitie vanuit een widget zou
  de les sessie kunnen vastzetten. Afronden blijft in de app waar de
  workflow draait.
- **Geen** delivery, `delivery_request`, `mark_delivered`, content-
  export — al die contracten blijven in chat/Whiteboard.
- **Geen** orchestrator-instantiatie vanuit de widget — zou een
  "spook-sessie" zonder echte content opleveren.

## Preview → bevestiging → delivery blijft leidend

De widget is een **deurganger, geen omweg**: hij opent MarwanaAI waar
de bestaande flow start, en bedient alleen lifecycle/presentation-
knoppen die sowieso publiek zijn. Er is geen pad waarin les-content
aan leerlingen wordt getoond zonder de bestaande bevestiging.

## Failure handling

- App niet in registry (`by_name` → None): fallback-regel
  "Lesworkflow via MarwanAI", geen dode knop.
- Transitie rejected/raising: `_ls_fail` → korte NL-melding in
  `_ls_note`, desktop en widget ongewijzigd, geen busy-state die blijft
  hangen (knoppen zijn stateless command-knoppen).
- Mode-enter faalt (`ModeResult.ok==False`): melding, mode niet
  half-wisselend (controller is atomair per 3.3).
