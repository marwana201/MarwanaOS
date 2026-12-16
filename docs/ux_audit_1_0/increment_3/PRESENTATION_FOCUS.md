# PRESENTATION & FOCUS MODE — Analyse

**Onderzoeksgebied C:** Gedrag bij presenteren voor een klas.

## Huidige situatie (BEWEZEN via code)

### Bestaande fullscreen/presentatie-mechanismen

| Mechanisme | Apps | Soort |
|---|---|---|
| `fullscreen_start` flag | 11 apps (settings, file_manager, etc.) | Window-level |
| `classroom_timer` "present mode" | timer app | App-level overlay |
| `classroom_mode` presets | mode app | Window-arrangement |
| Whiteboard canvas | pywebview | App-specifiek |
| Window overview (Win+Tab) | OS | Systeem |
| Alt-snap hotkeys | OS | Systeem |
| `LessonMode.ACTIVE` + `EnvironmentMode.PRESENTATION` | lesson_controller | **State, geen UI** |

### Drie modi — bestaand vs. nodig

| Modus | Bestaat? | Soort |
|---|---|---|
| App-specifieke lesmodus | ✅ classroom_timer present, whiteboard canvas | Werkt |
| Systeemwijde focusmodus | ❌ | **Ontbreekt** |
| Presentatie extern scherm | ⚠️ display_guard detects, geen "present to external" | Deels |

## Sterke punten

1. **LessonController heeft PRESENTATION/INTERACTIVE_BOARD** —
   architectuur voor focus bestaat, mist alleen UI-binding.
2. **Fullscreen_start op 11 apps** — consistente window-level
   "focus" entry-point.
3. **Classroom Mode presets** — "les"-indeling is een preset.
4. **Whiteboard is canvas-first** — lesmateriaal staat centraal.
5. **Alt-snap + overview** — snelle app-wissel tijdens les.

## Tekortkomingen

| # | Tekortkoming | Impact |
|---|---|---|
| P-01 | **Geen "Focus Mode"** — geen single-gesture "alles verbergen behalve les" | Docent moet handmatig windows beheren |
| P-02 | **Notifications niet presentation-aware** — quiet_hours/min_priority/app_filters bestaan maar niet "during lesson" | Meldingen kunnen les verstoren |
| P-03 | **LessonMode.ACTIVE heeft geen UI-effect** — state machine stuurt geen "hide chrome" | Architectuur zonderManifestatie |
| P-04 | **Geen "present to external" flow** — display_guard detecteert extern scherm maar geen gerichte presentatie | Docent kan niet bewust "op digibord" |
| P-05 | **Window overview is OS-niveau** — geen les-context ("welke window is les-materiaal") | Wisselen is generiek |
| P-06 | **Geen "return to workspace" concept** — geen snapshot/restore van pre-les layout | Na les = handmatig herschikken |
| P-07 | **Taskbar blijft zichtbaar** — geen "presentation taskbar" variant | Chrome kost canvas-ruimte |
| P-08 | **Multi-monitor onduidelijk** — geen "les op scherm A,(notes) op B" preset | Docent moet zelf indelen |

## Conceptueel voorstel (VOORGESTELD, niet geïmplementeerd)

### Focus Mode — drielaags

```
┌─────────────────────────────────────┐
│  LOW:   LessonMode.ACTIVE event     │
│         → apps verbergen chrome     │
│  MID:   "Les-modus" preset          │
│         → hide taskbar+desktop      │
│         → spotlight les-windows     │
│  HIGH:  "Present" action            │
│         → fullscreen canvas +       │
│           external-screen route     │
└─────────────────────────────────────┘
```

**Lagen:**
1. **Notification suppression** — LessonMode.ACTIVE → suppress
   non-critical toasts (uses existing app_filters).
2. **Chrome reduction** — taskbar auto-hide + desktop widgets
   hidden (config-gated).
3. **Window spotlight** — only les-relevante windows visible;
   others minimized to a "restore" tray.

### Interactie tussen modi

- **App-lesmodus** (whiteboard canvas) = content focus
- **System-focus** = chrome suppression
- **External-present** = display_guard → route primary canvas
- Alle drie respecteren LessonController.state.

## Risico's

- Focus mode mag niet "gevangen" voelen — escape moet altijd
  zichtbaar zijn.
- Window-state snapshot/restore is complex (z-index, focus,
  multi-monitor).
- Don't break window_manager's snap/overview.

## Acceptatiecriteria

- Één actie → "les-modus" → chrome minimised, les-windows spotlight.
- Één actie → terug naar normale workspace.
- Geen notificatie-onderbreking tijdens ACTIVE.
- Werkt met existing classroom_mode presets (geen vervanging).
