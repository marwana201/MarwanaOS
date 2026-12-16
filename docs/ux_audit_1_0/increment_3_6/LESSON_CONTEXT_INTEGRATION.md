# LESSON_CONTEXT_INTEGRATION — Increment 3.6 Phase C

## Consumptiepatroon

```python
def _lesson_floor(config):
    if not config.get("classroom_quiet", True):
        return "low"
    try:
        from core import lesson_context as lc
        snap = lc.snapshot()
    except Exception:
        return "low"
    ...
```

- **Read-only** — `snapshot()` is de publieke facade; geen
  LessonController-import, geen state-duplicatie.
- **Geen subscription** — de floor wordt per `notify()` aangeroepen
  vers berekend. Events zijn overbodig: er is geen "actieve"
  suppressie-state die bijgehouden hoeft te worden; elke nieuwe
  notificatievraag=test de context fresh. Geen polling, geen
  callbacks-na-destroy, geen duplicate-subscribers — het
  subscription-probleem bestaat hierstructureel niet.
- **UNKNOWN/unavailable** → "low": nooit bewijzen dat een les
  actief is, nooit notificaties weggooien.

## Lifecycle-dekking

| Transitie | Floor-effect |
#|---|---|
| IDLE→PREPARING | "low"→"normal": low-toasts onderdrukt |
| PREPARING→ACTIVE | "normal"→"high": ordinary onderdrukt |
| ACTIVE→PAUSED | "high"→"low": directe terugkeer naar voorkeuren |
| PAUSED→ACTIVE | "low"→"high" |
| ACTIVE→ENDING | "high"→"low": afronding = normale meldingen |
| ENDING→IDLE | "low" |

Geen nieuwe LessonController-states; lifecycle onaangeroerd.
`is_active`/`is_lesson_running`-properties worden bewust NIET
gebruikt — de mapping is op raw `mode` zodat PREPARING/ENDING
onderscheiden blijven (spec-eist dat).

## Gecombineerde context (les × desktop-mode)

`effective_floor = max(mode_floor, lesson_floor)`:

| Context | Resultaat |
|---|---|
| ACTIVE les + NORMAL desktop | high → ordinary onderdrukt |
| ACTIVE les + FOCUS | max(high,high)=high — consistent |
| ACTIVE les + PRESENTATION | max(high,critical)=**critical** — presentation wint, les verzwakt niet |
| PREPARING + FOCUS | max(normal,high)=high — focus wint |
| IDLE + PRESENTATION | critical — 3.3 ongewijzigd |

Getest in `test_presentation_floor_never_weakened` en
`test_focus_floor_combines_with_lesson`.
