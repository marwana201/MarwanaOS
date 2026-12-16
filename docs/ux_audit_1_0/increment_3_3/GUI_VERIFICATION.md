# GUI VERIFICATION — Increment 3.3

**Fase GUI — visuele verificatie.**

## Status: NOT GUI-VERIFIED

**Reden:** De agent heeft geen image-input en kan geen
competing MarwanaOS-instantie starten (mutex + user tooling
actief). Visuele verificatie is **code/pixel-based only** —
geen screenshot-review mogelijk.

## Wat WEL is geverifieerd

| Aspect | Method | Status |
|---|---|---|
| Mode transitions | Unit tests (23/23) | ✅ BEWEZEN |
| Notification floor | Unit tests | ✅ BEWEZEN |
| Widget hide/show hooks | Unit tests (mocked) | ✅ BEWEZEN |
| Window snapshot/restore | Unit tests (mocked) | ✅ BEWEZEN |
| Syntax/imports | ast.parse + import | ✅ BEWEZEN |
| Regression | 114 tests green | ✅ BEWEZEN |
| Taskbar menu entries | Code review | ✅ GEDEELTELIJK |
| Desktop method wiring | Code review | ✅ GEDEELTELIJK |

## Wat NIET is geverifieerd

| Aspect | Reden |
|---|---|
| Visual appearance of modes | No image-input |
| Actual window maximize/minimize on screen | No live GUI |
| Widget hide/show visual result | No live GUI |
| Taskbar menu rendering | No live GUI |
| Notification suppression visual | No live GUI |
| Multi-monitor behavior | No hardware |
| Interactive board touch | No hardware |
| Reduced-motion visual | No animations added anyway |

## Handmatige verificatie — checklist voor user

### Presentation Mode
1. Open een app (bijv. Whiteboard of Marwana Chat)
2. Taskbar rechtermuisklik → "Presentatiemodus"
3. Verifieer: app is gemaximeerd, widgets verborgen,
   taskbar nog zichtbaar
4. Trigger een normale notificatie → geen toast
5. Trigger een kritieke notificatie → toast wel zichtbaar
6. Taskbar rechtermuisklik → "Kaart af" → normale desktop

### Focus Mode
1. Taskbar rechtermuisklik → "Focusmodus"
2. Verifieer: widgets verborgen, windows unchanged,
   taskbar zichtbaar
3. Trigger low-priority notificatie → geen toast
4. Trigger high-priority → toast wel zichtbaar
5. Taskbar rechtermuisklik → "Kaart af" → normale desktop

### Mode switch
1. Focus Mode → "Presentatiemodus" → controleer overgang
2. Presentation → "Focusmodus" → controleer overgang
3. Altijd "Kaart af" beschikbaar

### Edge cases
1. Sluit target app tijdens presentation → "Kaart af" werkt
2. Open meerdere apps → presentation target = actieve window
3. Widgets terug na exit → controleer visible flags

## Bekende risico's die handmatige test moet dekken

- **Acrylic taskbar twin** — taskbar-hide is opt-in (default
  off); als ingeschakeld kan twin-window inconsistent zijn
- **Window z-order** — maximized target moet echt boven alle
  andere windows blijven (Windows z-order, geen custom layering)
- **Widget restore** — `visible` flags moeten correct
  herstellen; check of widgets echt terug zijn
- **Menu state** — ✓ markering moet correct togglen

## Eerlijke verklaring

Deze increment is **unit-tested en code-reviewed** maar
**niet GUI-verified**. De visuele en interactie-effecten
op een echte desktop zijn **onbekend** tot handmatige
test. Claims over "werkt" zijn code-objectief, niet
visueel-objectief.
