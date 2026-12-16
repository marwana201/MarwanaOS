# TOUCH & CLASSROOM HARDWARE — Analyse

**Onderzoeksgebied E:** Bruikbaarheid op laptops, touchscreens,
digiborden, stylus, externe schermen.

## Huidige situatie

### Testmachine
Samsung Galaxy Book4 Edge — Snapdragon X Plus (ARM64),
16GB, Win11, ** touchscreen + stylus-ondersteuning**.

### Codebevindingen

| Aspect | Bevinding | Status |
|---|---|---|
| Touch-events (CTk) | CTk opent touch als muis-events — **geen aparte touch-laag** | GEDEELTELIJK |
| Whiteboard (pywebview) | HTML-canvas → browser touch-events (pointer events) | ANDERS dan CTk |
| Touch-targets | Geen systematische ≥44px audit gedocumenteerd | ONBEKEND |
| Stylus | Geen expliciete pen-pressure/palm-rejection handling gevonden | ONBEKEND |
| Multi-touch | Geen pinch/zoom of gesture handling in CTk apps | ONBEKEND |
| Display scaling | `display_context.py` (475 regels) monitort displays | BEWEZEN infra |
| External screens | `display_guard` detecteert externe monitoren | BEWEZEN |
| Window snapping | Alt-snap hotkeys, snap presets | BEWEZEN |
| Fullscreen | `fullscreen_start` op 11 apps | BEWEZEN |

### Display infrastructure (BEWEZEN)
`core/lesson_controller/display_context.py` — 475 regels,
monitors/windows/events. `display_guard` — privacy/external
monitor detectie. Dit is een **sterke basis** voor
multi-screen les-scenario's.

## Sterke punten

1. **Display-context is first-class** — les_controller monitort
   schermen als context, niet als bijzaak.
2. **External monitor detectie** (display_guard) — basis voor
   "present to board".
3. **Fullscreen op veel apps** — canvas-ruimte is reachable.
4. **Whiteboard is pointer-native** (web canvas) — touch werkt
   in principe via browser events.
5. **Snap/window management** — multitouch Windows-gebaren
   (snap layouts) werken op Win11.

## Tekortkomingen

| # | Tekortkoming | Impact |
|---|---|---|
| T-01 | **Geen touch-target audit** — zijn buttons/controls ≥44px? | Onbekend of classroom-tasks_touchbaar zijn |
| T-02 | **Geen stylus-flow** — pen vs muis, pressure, palm-reject | Whiteboard kan pen niet "voelen" |
| T-03 | **CTk vs pywebview touch verschilt** — CTk=muis-events, web=pointer-events | Inconsistente touch-UX tussen apps |
| T-04 | **Geen "touch mode"** — geen large-target layout variant | Docent op digibord = kleine targets |
| T-05 | **Display scaling onduidelijk** — hoe gedraagt UI zich op 150%/200%? | Tekst/knoppen kunnen breken |
| T-06 | **Geen multi-monitor les-preset** — "les op bord, notes op laptop" | Docent moet zelf indelen |
| T-07 | **Gesture conflicts** — Windows-gestures vs app-interacties | Onbekend |
| T-08 | **Fysieke hardware NIET gevalideerd** — geen digibord/stylus test | Alles is code-hypothese |

## Onderscheid: code vs. fysiek

- **BEWEZEN (code):** display_context, external-monitor detectie,
  fullscreen, snap, whiteboard-canvas.
- **GEDEELTELIJK (code):** CTk touch-as-mouse, web pointer-events.
- **ONBEKEND (vereist hardware):** touch-target sizes, stylus
  pressure, palm-rejection, gesture conflicts, display-scaling
  breaches, digibord latency.

## Mogelijke verbeteringen

1. **Touch-target audit** — meet control sizes, flag <44px.
2. **"Touch-friendly" density preset** — larger targets, spacing.
3. **Stylus support in whiteboard** — pointer-type detection,
   pressure curve (webapp-side).
4. **Multi-monitor lesson preset** — display_context → layout.
5. **Hardware testplan** — digibord + stylus validatie-script.

## Risico's

- **Fysieke validatie is verplicht** — code-only audit is
  onvoldoende voor touch claims.
- Whiteboard is webapp — stylus-werk is web-side, niet Python.
- Windows-gestures kunnen app-interacties breken — test vereist.

## Acceptatiecriteria

- Alle primaire classroom-controls ≥44px of gedocumenteerde
  uitzondering.
- Whiteboard pen/stylus werkt (web-side).
- Multi-monitor preset werkt op externe digibord.
- Fysieke test op tenminste één touchscreen + één stylus.
