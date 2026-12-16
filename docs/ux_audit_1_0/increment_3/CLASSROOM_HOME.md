# CLASSROOM HOME — Analyse

**Onderzoeksgebied A:** Hoe hervat een docent werk na het starten?

## Huidige situatie (BEWEZEN via code)

### Desktop home-componenten
| Component | Bestaat? | Les-relevantie |
|---|---|---|
| Welcome header + date + greeting | ✅ | Laag — generiek |
| **Widgets** (`ui/desktop_widgets.py`) | ✅ WidgetFrame-systeem | **Hoog** — `_build_classroom_timer` bestaat al |
| Quick-access widget | ✅ | **Hoog** — één-knop app-launcher |
| Today's lesson deep-link | ✅ | **Hoog** — teacher_workspace preset |
| Recent apps (Start Menu) | ✅ `recent_apps` + `recent_apps_ts` | Middel — tijdgebaseerd |
| Favorites (Start Menu) | ✅ | Middel |
| Desktop icons + wallpaper | ✅ | — |

### Widget-typen (uit `desktop_widgets.py`)
- Clock (tick-builder)
- Quick-access app launcher
- `_build_classroom_timer` — countdown/timer op home
- Weather, notes, etc. (meerdere types)

### Teacher Workspace als "home"
- Hub met tool-cards, workspace-presets, today's-lesson
  deep-link, shortcuts — **sterk**, maar een *app*, niet de
  desktop-home.

## Sterke punten

1. **Widget-infrastructuur is klaar** — WidgetFrame met drag,
   context-menu, tick-refresh, cleanup-hooks. Een "Today's
   lesson"-widget past in bestaande architectuur.
2. **Classroom Timer widget bestaat al** — les-tijd op home is
   geen nieuwe functie maar een bestaand widget-type.
3. **Quick-access launcher** — docente kan /les favored maken.
4. **Today's lesson deep-link** in teacher_workspace — er is al
   een "vandaag"-concept.
5. **Start Menu recents zijn timestamped** — kan "gisteren-used"
   sorteren.

## Tekortkomingen

| # | Tekortkoming | Impact |
|---|---|---|
| H-01 | Geen "vandaag's les" als **eerste-class desktop-element** — het zit in teacher_workspace (app), niet op home | Docent moet app openen om les te hervatten |
| H-02 | Recents zijn app-level, niet **document/les-level** — "open de les van gisteren" vereist app→bestanden→hervatten | Meer handelingen dan nodig |
| H-03 | Geen les-context op desktop (wellicht weekend/week-indeling) | Docent mist "wat staat er vandaag" |
| H-04 | Widget-catalogus is generiek — geen les-specifieke widgets (agenda, klas-tijd,-materialen) | Home voelt niet "onderwijs" |
| H-05 | Teacher Workspace is een aparte app — geen "home = workspace" integratie | Twee "startpunten" |

## Afweging: aparte Classroom Home?

**Niet nodig als aparte app.** De desktop + widgets + teacher_
workspace dekken het. De gap is **integratie**, niet een nieuw
dashboard. Een aparte "Classroom Home"-app zou:
- Workspace dupliceren (C-06 bevond hub al sterk)
- Nog een window-manager-context vereisen
- De desktop_homeStatus al elegant KEEP

**Aanbeveling:** verrijk bestaande widget-laag met 1–2 les-
widgets ("vandaag's les", "snelle les-open") en versterk de
deep-link van desktop→teacher_workspace. Geen nieuwe app.

## Risico's

- Widgets zijn drag-drop — les-widgets moeten niet "vast"voelen.
- Info-dichtheid: home moet rusten (Elegant Floating Glass).
- Don't make home a dashboard — widgets moeten optioneel zijn.

## Acceptatiecriteria (toekomstige implementatie)

- Docent ziet "vandaag's les" op home zonder app te openen.
- Snelle-toegang tot whiteboard/lesplanner is ≤2 clicks.
- Geen permanente panelen die les-ruimte innemen.
