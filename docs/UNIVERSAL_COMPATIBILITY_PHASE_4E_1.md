# UNIVERSAL COMPATIBILITY — FASE 4E.1
## Display, DPI & Responsive Layout Compatibility Audit

**Type:** Audit + gecontroleerde runtime-validatie (gesimuleerde viewport-bounds, geen fysiek DPI-wijzigingsscenario)
**Status:** COMPLETE — geen productiewijzigingen
**Machine:** Samsung Galaxy Book4 Edge (enige fysieke testmachine)
**Gemeten basis:** 1536×864 @ 96 DPI (100%), Windows-schaal, CPython 3.13, CustomTkinter

> **Belangrijke methodologische noot:** Tk/CTk scheidt "logical" (geometry-string,
> `winfo_*`) en "physical" (Win32 `GetWindowRect`) pixels op deze machine
> (`tk scaling` = 1.3346). Alle popup-posities in deze audit zijn via
> `glass.window_phys_rect()` (physical) geverifieerd. DPI-scenario's 125–200%
> zijn **alleen code-verified** — er is geen fysiek multitouch/DPI-wijzigingspad
> gesimuleerd.

---

## 1. Git-baseline

- Working tree: ~450 dirty files (zware gebruikers-WIP, o.a. recente
  calendar.py, math_gen_engine.py, math_render.py, whiteboard math-constructs
  tangentAt/tangentFromPoint — **onaangeroerd**).
- Geen commits, pushes, releases. Geen productiebestanden gewijzigd in deze fase.
- Enige nieuwe file: dit rapport. Geen nieuwe testcode nodig (bestaande
  dekking + inline-probe voldeed).

## 2. Ondersochte componenten

| Component | Bestand |
|---|---|
| Monitor/work-area detectie, DPI-awareness | `core/display_geometry.py` |
| Venster lifecycle, sleep, snap, chrome, resize | `core/window_manager.py` |
| Desktop layout, widgets, taskbar-integratie | `ui/desktop.py`, `ui/desktop_widgets.py`, `ui/taskbar.py` |
| Popup-positioneringssysteem (alle floating panels) | `ui/glass.py` (`position_floating_panel`, `set_physical_geometry`, `ctk_px`) |
| Start Menu (vaste 620×640) | `ui/start_menu.py` |
| Schermstartup/fullscreen-herstel | `main.py` |
| Toegankelijkheidsschaal (tekst 100/115/130%) | `apps/settings.py`, `main.py:58` |

## 3. Testomgeving & runresultaten

Bestaande tests (uitgevoerd op deze machine):

| Test | Resultaat |
|---|---|
| `tools/test_window_manager.py` | 16/16 OK (16.2s) |
| `tools/test_display_geometry.py` | PASS |
| `tools/test_desktop_layout.py` | 10/10 OK |
| `tools/test_taskbar_82.py` | 16/16 OK |
| `tools/test_taskbar_83.py` | 15/15 OK |
| `tools/test_taskbar_physical_geometry.py` | 6/6 OK |
| `tools/test_desktop4_taskbar.py` | 34/34 OK |

**Totaal: 107 tests groen.** Volledige ~2.256-testsuite NIET gedraaid (buiten scope).

## 4. Resolutiematrix — `windowed_geometry` (startup, niet-fullscreen)

`MonitorGeometry.windowed_geometry`: `w=max(1000,min(1280,0.88·work_w))`,
`h=max(650,min(820,0.88·work_h))`, gecentreerd. Work area veronderstelt
Windows-taakbalk ~40px.

| Viewport | Work area | Berekende venster | Past? |
|---|---|---|---|
| 1366×768 | 1366×728 | 1202×650 @82,39 | ✅ |
| 1536×864 | 1536×824 | 1280×725 @128,49 | ✅ |
| 1920×1080 | 1920×1040 | 1280×820 @320,110 | ✅ |
| 2560×1440 | 2560×1400 | 1280×820 @640,290 | ✅ |
| 1280×800 | 1280×760 | 1126×668 @77,46 | ✅ |
| 1024×768 | 1024×728 | **1000×650 @12,39** | ✅ (marginaal: 12px zijkant) |
| 800×600 | 800×560 | 1000×650 @-100,-45 | ❌ **CODE-VERIFIED overflow** |

**BEVESTIGDE BEPERKING (P3):** onder ~1130px werkbreedte of ~740px
werkhoogteProduced `windowed_geometry` een venster dat breder/hoger is dan
de monitor — venster komt links/boven afgekapt op het scherm. De ondersteunde
matrix (≥1024×768) past net. 800×600 is buiten de *</b>gestelde matrix maar is een
realistischeVM-configuratie. Label: **BEKENDE BEPERKING**, CODE-VERIFIED.
Minimale fix (niet uitgevoerd): `w=min(w, work_w-8)`, `h=min(h, work_h-8)`
vóór de max()-klemmen.

## 5. DPI-matrix

- **100% (GEMETEN, deze machine):** alles functioneel; popups exact
  physical-gepositioneerd (zie §6).
- **PER_MONITOR_AWARE_V2** wordt vóór Tk-initialisatie gezet
  (`main.py:28` → `enable_per_monitor_dpi_awareness`) — CODE-VERIFIED.
  Windows schaalt niet blind; CTk past widget-scaling toe.
- **Interface scale-instelling** (100/115/130%) is live via
  `ctk.set_widget_scaling` — CODE-VERIFIED, NIET GETEST op 115/130%.
- **125/150/175/200% Windows-DPI: NIET GETEST** — geen fysiek
  DPI-wijzigingsscenario uitgevoerd. `set_physical_geometry` is
  self-calibrating (meet `GetWindowRect`, corrigeert per as) → CODE-VERIFIED
  robuust ontwerppatroon, maar convergentie op alle schalen NIET GEMETEN.
- **DPI-wijziging tijdens sessie: RISICO** — geen `WM_DPICHANGED`-handler
  gevonden (grep over main/ui/core: 0 hits). Tk 8.6 reageert deels
  automatisch; CTk-scaling is bij startup gezet. Verantwoorde labeling:
  **herstart waarschijnlijk nodig** — NIET GETEST.

## 6. Dynamisch venstergedrag

- **Popup-positionering (GEMETEN):** `position_floating_panel` zet
  physical-px rect via `set_physical_geometry` (self-calibrating, 3 passes)
  en **hard clampt binnen monitorbounds** (glass.py:381-383). Startmenu
  620×640:

  | Bounds | Resultaat physical rect | In bounds? |
  |---|---|---|
  | 1024×768 | 620×640 @202,48 | ✅ |
  | 1280×800 | 620×640 @330,80 | ✅ |
  | 800×600 | **620×512** @90,8 (hoogte gekrompen) | ✅ |

  Panelen worden dus Smaller i.p.v. onbereikbaar — goed ontwerp.
- **Snap/maximize/restore:** `get_work_area` → `MonitorFromWindow` =
  **monitor onder het venster** (multi-monitor correct, Despite de naam
  "primary"). Snap naar 8 posities + maximize dek.ent work area minus
  60-logieke-px taskbar-reservering. CODE-VERIFIED + 16 window_manager-tests OK.
- **Handmatig resizen:** `_MIN_W,_MIN_H = 320×200` (window_manager.py:137);
  edge-resize klempt op minimum. CODE-VERIFIED.
- **Drag buiten scherm:** `_drag_move` (window_manager.py:305) heeft **geen
  clamp** — maar analyse toont dat de cursor-binding de titlebar-sliver altijd
  grotendeels op scherm houdt (zelfde mechaniek als native Windows).
  Taskbar-rechtsklikmenu heeft Focus/Minimeren/Sluiten (+Herstellen) —
  **geen "Maximaliseren"-optie**. Scenario's waarin een venster practically
  ongrijpbaar wordt, zijn alleen theoretisch (sleep-offset ≤ cursor-grens).
  Label: **BEKENDE BEPERKING** (P3), RISICO laag. Minimal fix-kandidaat:
  "Maximaliseren" toevoegen aan `_window_tab_menu`.
- **Taakbalk-reservering:** `get_work_area` reserveert vaste 60 logieke px;
  echte taskbar is 58 → **~2px dode strook** onder gemaximaliseerde vensters.
  Cosmetisch. BEKENDE BEPERKING, CODE-VERIFIED.
- **Venster herald:** `_geometry_on_screen` (main.py) detecteert
  hoofdpast-vensterherstel na resolutiewijziging; fullscreen gebruikt
  actuele monitorbounds. CODE-VERIFIED.

## 7. Invoercompatibiliteit

- **Muis/toetsenbord:** volledig (sleep, edge-resize, chrome-knoppen,
  Escape-handling in dialogs uit UX-audit 5.x).
- **Touchscreen: NIET GETEST** — geen touch-hardware op testmachine.
  Hit targets: taskbar-tabs/chrome ~20-30px, calendar-rijknoppen 24×22px —
  **onder de 44px touch-richtlijn** → BEKENDE BEPERKING voor touch-gebruik.
- **Schaalconsistentie:** popup-systemen en glass-schaduwen schalen via
  `ctk_px`/`_get_widget_scaling` (physical-px conversie) — CODE-VERIFIED.

## 8. Bevestigde bugs

| # | Bug | Ernst | Status |
|---|---|---|---|
| D-1 | `windowed_geometry` overflow <~1130×740 werkarea | P3 | BEKENDE BEPERKING (CODE-VERIFIED) |
| D-2 | Geen "Maximaliseer"-herstelpad via taskbar-tabmenu bij theoretisch ongrijpbaar venster | P3 | BEKENDE BEPERKING |
| D-3 | 2px dode strook door vaste 60px taskbar-reservering | P4 cosmetisch | BEKENDE BEPERKING |

Geen BEVESTIGDE BUG requiring fix gevonden in de drag/popup/windowing-paden;
geen REGRESSIES gedetecteerd.

## 9. Vermoedelijke bugs

- **V-1:** `set_physical_geometry` kan bij oneven scale-factoren oscilleren
  tussen angrenzende physical-px (waargenomen 639↔641 oscillatie in
  synthese-probe zonder `overrideredirect`; met echte `popup_window` exact).
  True floating panels convergeren correct (GEMETEN). Alleen relevant als
  `position_floating_panel` ooit op een niet-overrideredirect toplevel wordt
  gebruikt → VERMOEDELIJKE BUG, P4, NIET GOTEST in productiepad.
- **V-2:** DPI-wijziging mid-session + heropenen van app-vensters met
  opgeslagen logieke geometrie → mogelijk verdraaide sizes. NIET GETEST.

## 10. Bekende beperkingen / niet-onderzochte configuraties

- Alle app-vensters (±30 apps) met eigen `geometry()`-calls: **NIET
  exhaustief ge-audit** — alleen chrome/window_manager-paden + representative
  panels. Grote fixed-size app-dialoogvensters op 1024×768 = NIET GETEST.
- Multi-monitor: code-path (`MonitorFromWindow`) is correct, maar
  **fysieke multi-monitor NIET GETEST** (één monitor op testmachine).
- Schermrotatie / hot-plug / resolutie-wijziging runtime: alleen
  `_geometry_on_screen`-guard code-verified; runtime-scenario NIET GETEST.
- Window Overview, Quick Settings, Notification Center,
  Recommendation Panel: delen `position_floating_panel` (GEMETEN clamping
  generiek correct) maar zijn niet individueel in elke resolutie getest.
- Whiteboard/MathStudio (pywebview): viewport = venster-grootte; chrome
  gedekt, web-inhoud niet apart geaudit.

## 11. Regressiecontrole

- Bestaande gerichte tests: 107/107 groen (§3).
- Geen productiewijzigingen → regressierisico nul.
- `position_floating_panel`-contract onaangeroerd.

## 12. Eventuele minimale fixes (niet uitgevoerd — audit-fase)

1. `display_geometry.py`: `w=min(w, work_w-8)`, `h=min(h, work_h-8)` —
   2 regels, dekt D-1.
2. `window_manager._window_tab_menu`: "Maximaliseren"-entry — dekt D-2.
3. `get_work_area`: taskbar-hoogte uit `_taskbar.winfo_height()` i.p.v.
   vaste 60 — dekt D-3.

Alle drie klein en veilig, maarfasebeleid = eerst rapport → wacht op
bevestiging.

## 13. Niet-geteste configuraties (samenvatting)

DPI 125–200% fysiek · touch-hardware · multi-monitor · runtime
resolutie/DPI-wijziging · 800×600 en kleinere viewports (buiten matrix) ·
individuele app-dialoogvensters op kleine schermen · volledige testsuite.

## 14. Resterende risico's

- **R-1 (Middel):** Onbekende fixed-size dialogen in ~30 apps kunnen op
  1024×768 afkappen — vereist gerichte app-dialoog-audit (toekomstige fase).
- **R-2 (Laag):** Mid-session DPI-wijziging — waarschijnlijk herstart nodig;
  documenteren in release notes.
- **R-3 (Laag):** Touch-targets <44px — alleen relevant bij touchscreen-
  hardware (Galaxy Book4 Edge heeft er geen).

## 15. Gewijzigde bestanden

- `docs/UNIVERSAL_COMPATIBILITY_PHASE_4E_1.md` (nieuw, alleen file).
- **Geen productiecode, geen testcode gewijzigd.** Gebruikers-WIP onaangeroerd.

## 16. WIP-bescherming

Bevestigd: git-status vóór/na identiek (afgezien van dit rapport); alle
bestanden uit de user_actions (calendar, math_gen_engine, math_render,
whiteboard math) onaangeroerd.

---

## Eindoordeel

De display/DPI-laag is **structureel gezond**: physical-px positioneringssysteem
met self-calibrating geometrie, monitor-aware work areas, hard clamping voor
alle floating panels, en een toegankelijke tekstschaal. De volledige
voorgestelde resolutiematrix (1024×768 t/m 2560×1440) past — 1024×768 is
marginaal maar werkt. Geen enkele BEVESTIGDE BUG die een fix in deze fase
rechtvaardigt; drie P3/P4-bekende-beperkingen zijn gedocumenteerd met
minimale fix-voorstellen. ANSIcht de auditSluit met **0 productiewijzigingen**.
