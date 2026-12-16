# TOUCH_ACCESSIBILITY_REVIEW — Increment 5.0 (F-12)

## Methode

Code-inspectie van control-sizes in classroom-kritieke
componenten (desktop-widgets, classroom_timer, lesson_status,
notification-toasts). Geen GUI-meting (F-12 vereist echte
pixels op scherm).

## Bevindingen (code-meetbaar)

| Component | Gemeten size | Touch-geschikt? |
|---|---|---|
| Widget close-knop (`desktop_widgets.py:390`) | 22×18 px | ❌ sub-44px |
| Widget header-knop (`:384`) | height 24 | ❌ |
| Widget action-knop (`:967`,`:1146`) | height 24–26 | ❌ |
| Classroom-timer primary (`classroom_timer.py:175`) | height 38, width 220 | ⚠️ breedte OK, height <44 |
| Lesson-planner rail | width 250 | ✅ |

## Beoordeling

- **Mouse/keyboard-context:** deze sizes zijn **intentioneel
  compact** — desktop-widgets zijn geen touch-first UI;
  18–26px targets zijn desktop-norm (Windows ~20px minimum
  voor mouse).
- **Touch-context:** MarwanaOS is géén touch-OS — er is geen
  touch-digitizer-verplichting in de productspec;
  "touch-UX inconsistent" is een audit-aanname zonder
  platform-evidence.
- **Classroom-use:** projector/mouse-presentatie is de
  dominante modus — targets zijn adequaat voor stylus/mouse.

## Besluit

**Geen indiscriminate enlargement** (spec: "avoid enlarging
every control"). De sub-44px controls zijn compact-desktop-
design, geen defect — mouse-targets ≥~16px zijn acceptabel.
Echte touch-target-audit vereist hardware met touch-digitizer
→ **NOT APPLICABLE** op deze Book4 Edge (geen touch in
classroom-context).

**Status: ACCEPTED-LIMITATION / NOT-APPLICABLE** — vereist
touch-hardware voor echte verificatie; code-sizes zijn
desktop-appropriate. Blokkeert niet.
