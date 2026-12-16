# PRESENTATION ENVIRONMENTS

**Fase B — drie desktop-omgevingen.**

## NORMAL — standaard desktop

| Aspect | Gedrag |
|---|---|
| Taskbar | Normaal zichtbaar, alle functies |
| Desktop widgets | Zichtbaar |
| Notifications | Bestaand gedrag (quiet_hours, min_priority, app_filters) |
| Windows | Vrij beheerbaar |
| Start Menu / Overview | Normaal |

**Ongewijzigd** buiten de nieuwe modi.

## PRESENTATION — student-facing

| Aspect | Gedrag |
|---|---|
| Target window | Gemaximeerd + gefocust (work-area) |
| Other windows | Doorgaan — z-order houdt target boven; `minimize_others` opt-in |
| Desktop widgets | Verborgen (`hide_all_widgets`) |
| Taskbar | Zichtbaar (default) — exit-toegang |
| Notifications | Floor = CRITICAL — alleen urgente meldingen |
| Teacher controls | Taskbar menu (exit), window chrome |

**Doel:** maximale les-oppervlakte, minimale ablating.

**Niet:** fullscreen-only — teacher retains taskbar access,
window switching, notification center.

## FOCUS — teacher-focused

| Aspect | Gedrag |
|---|---|
| Windows | Onaangeroerd — teacher werkt met meerdere apps |
| Desktop widgets | Verborgen (optioneel) |
| Taskbar | Zichtbaar — window switching behouden |
| Notifications | Floor = HIGH — low+normal onderdrukt |
| Teacher controls | Volledige desktop interactie |

**Doel:** rustige werkomgeving zonder chrome-ruis, maar met
volledige app-toegang.

**Verschil met PRESENTATION:** geen window-maximalisatie, geen
minimize-others, hogere notification floor (HIGH vs CRITICAL).

## INTERACTIVE_BOARD — compatibiliteit

`EnvironmentMode.INTERACTIVE_BOARD` bestaat in LessonController
maar is **orthogonaal** aan DesktopMode — het is een *lesson
environment* (waar de les gebeurt), niet een *desktop chrome*
mode. De twee zijn compatibel:

- LessonController.INTERACTIVE_BOARD → "les op digibord"
- DesktopMode.PRESENTATION → "desktop in presentatie-stand"

**Geen aparte interactive-board subsystem** geïmplementeerd —
hardware-validatie (touch/stylus) is buiten scope. De modus is
compatibel maar env-mode UI-effects zijn **unverified**.

## Mode-combinaties

| Lesson state | Desktop mode | Betekenis |
|---|---|---|
| IDLE | NORMAL | Geen les, normale desktop |
| PREPARING | FOCUS | Les voorbereiden, rustiger |
| ACTIVE | PRESENTATION | Les presenteren |
| ACTIVE | FOCUS | Les geven, meerdere apps |
| PAUSED | FOCUS/NORMAL | Pauze, desktop herstellen |
| ENDING→IDLE | NORMAL | Les voorbij, normale desktop |

**Les ≠ mode** — ACTIVE lesson kan met NORMAL desktop
samengaan (docentPresenting op eigen scherm). Mode is
onafhankelijk activeerbaar.

## Wat NIET is geïmplementeerd

- ❌ Geen auto-mode bij lesson start (teacher-controlled)
- ❌ Geen second desktop / parallel WM
- ❌ Geen taskbar-hide default (acrylic twin fragiel)
- ❌ Geen window-snapshot van arbitrary app internals
- ❌ Geen interactive-board hardware effects
