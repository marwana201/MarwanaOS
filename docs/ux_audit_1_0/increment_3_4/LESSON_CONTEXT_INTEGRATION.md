# LESSON_CONTEXT_INTEGRATION — Increment 3.4 Phase D

## Consumed interface (alleen publiek)

```python
from core import lesson_context as lc
snap = lc.snapshot()                 # LessonContextSnapshot | raise→None
sub  = lc.subscribe_lifecycle(cb)    # fires on ending/ended/
                                     # mode_changed/environment_changed
lc.unsubscribe(sub)                  # safe no-op on None/dup
```

**Geen** `core.lesson_controller`-privates, geen eigen state-machine,
geen gedupliceerde les-state. De widget is een pure view + actuator.

## Levenscyclus

| Moment | Wat gebeurt |
|---|---|
| Build | `_ls_snapshot_safe()` → `_ls_refresh()` tekent initiële staat; `subscribe_lifecycle(_on_event)` |
| Les-event | `_on_event` → `wf.frame.after_idle(_ls_refresh)` — UI-thread safe, geen polling |
| Destroy | `wf._on_destroy = _ls_unsub` → `lc.unsubscribe(sub)`; sub=None |
| Refresh-dubbel | `_ls_refresh` destroyed eerst alle children van `_ls_body` → idempotent, geen dubbele widgets of listeners |
| Subscribe-fout | try/except → `_ls_sub=None`, widget toont "Niet beschikbaar" |

`subscribe_lifecycle` dekt mode_changed + environment_changed →
PRESENTATION/board-wisselingen updaten de widget zonder tick.

## UNKNOWN & unavailable — veilig

| Geval | Gedrag |
|---|---|
| `snapshot()` raised / facade ontbreekt | `_ls_snapshot_safe()` → None → `_ls_key` → `unavailable` → "Niet beschikbaar" (MUTED), géén valse "Geen les actief" |
| `environment` onbekend of `""` | env-regel weggelaten (alleen getoond als label bestaat én les relevant) |
| Controller singleton faalt | `_ls_controller_safe()` → None → pauzeer/hervat-knoppen simpelweg niet getekend |
| presentation_mode faalt | `_ls_mode_safe()` → None → mode-knoppen niet getekend |
| Actie faalt / rejected | `TransitionResult.success==False` of exception → `_ls_fail` toont korte NL-fout in `_ls_note`, widget blijft bruikbaar, retry = knop opnieuw |

## Actuator-calls (publiek, geen duplicatie)

- `pause_lesson()`/`resume_lesson()` — `LessonController`-singleton,
  `TransitionResult.success` nagelopen; reject → "Pauzeren/Hervatten
  niet mogelijk".
- `presentation_mode.get_controller().enter(mode)`/`.exit()` —
  `ModeResult.ok` nagelopen; 3.3-authority onaangeroerd.

## Wat bewust NIET wordt getoond

LessonMode-raw-waarden, event-namen, fingerprints, controller-id's,
revisions, orchestrator-internals. Docent ziet: "Les actief",
"Les gepauzeerd", "Omgeving: Presentatie".
