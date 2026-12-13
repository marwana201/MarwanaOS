# UNIVERSAL COMPATIBILITY — FASE 4E.2
## Application Dialogs — Small-Screen Compatibility

**Type:** Gerichte audit + minimale fix + regressievalidatie
**Status:** COMPLETE
**Machine:** Samsung Galaxy Book4 Edge (1536×864 logieke pixels @ 125% Windows-schaal, PMv2-aware)

---

## 1. Git-baseline

- Zware gebruikers-WIP (~450 dirty files), o.a. nieuwe `ui/connected_window.py`
  (Connected-app), math_studio-wijzigingen, whiteboard G0-E2/D7 constructs.
  **Allemaal onaangeroerd.**
- Gewijzigde productiebestanden (deze fase): `core/window_manager.py`,
  `ui/dialogs.py`. Nieuw: `tools/test_4e2_dialog_bounds.py`, dit rapport.

## 2. Inventarisatie

- **42 Python-bestanden** gebruiken `CTkToplevel`; ~10 gebruiken de gedeelde
  `ui/dialogs.py` (`open_dialog`/`confirm_dialog`, UX-audit incrementen 5.1–5.5).
- **Grootste dialogs via `open_dialog`:** model_catalog 820×560,
  marwana_ai README 780×620, releases 620×480, calendar 400–460× heights —
  allemaal ≤820 breed.
- **Bevestigingsdialogen** (`confirm_dialog` 420×180 default): passen
  overal; escape/grab-contract intact (8/8 + 8/8 tests groen).
- **App-hoofdvensters** (via `register_window`): math_studio 1360×840,
  marwana_chat 1200×780, connected_window 1180×760, owner_console
  1120×760, chat_window 1100×700, workspaces 1050×700, teacher_workspace
  1120×720, release_manager 1060×720, file_manager/notes/share ~980–1000.
- **Geadministreerde vensters** krijgen custom chrome (overrideredirect)
  + edge-resize (min 320×200) + maximize — herstelbaar, maar de
  **initiële** geometrie werd nooit-geklemd.

## 3. Kernbevinding & oorzaak

**BEVESTIGDE BUG (P2) — oversized initiële geometrie:**
`register_window` en `open_dialog` passingen de gevraagde `WxH` ongeklemd
door. Op een 1024×768-werkarea (logiek ~819×~542 bij 125% DPI) opent
bv. Math Studio 1360×840-logiek (~1700×1050 fysiek) — venster breder én
hoger dan het scherm; rechters onderhoek incl. sluit-knop onbereikbaar.
Titlebar blijfthingeefsleepbaar, maar initiële staat is defect.

**Verfijning tijdens implementatie:** `window.geometry()` rapporteert
`160x160` tot de toplevel gemapt is — de clamp op register-tijd zag dus
nog de placeholder. Oplossing: clamp in `_sync_initial_geometry`
(`after_idle`), waar de echte size al materieelt, plus direct in
`open_dialog` (daar is `geometry()` directeffectief).

## 4. Toegepaste fix (minimaal, centraal)

`core/window_manager.py`:
- Nieuwe `clamp_geometry_to_work_area(window, geom)` — parse `WxH[±X±Y]`,
  klemt size én positie in `get_work_area` (zelfde unit space), centreert
  bij shrink; **geeft input ongewijzigd terug als het past** → nul
  gedragsverschil op normale schermen; garbage-in → passthrough.
- `_sync_initial_geometry` roept de clamp éénmalig aan zodra de echte
  geometrie bekend is (én niet 160x160, én niet gemaximaliseerd) en
  corrigeert `previous_geometry` mee.

`ui/dialogs.py`:
- `open_dialog` past dezelfde clamp toe op de `geometry=`-string —
dekt alle ~10 dialog-contract callers.

**Niet aangepast:** minisizes larger dan work area (bv. marwana_ai
minsize 930×580 op 800×600) — Tk-handhaaft minsize boven geometry;
gedgeval gedocumenteerd als beperking. Raw `CTkToplevel`+`.geometry()`
buiten `open_dialog`/`register_window` (enkele sites, bv.
`settings_win.geometry("560x620")`) — uit central-clamp-pad,zie §8.

## 5. Testmatrix & werkareas

Logieke work area = fysiek/work-schaal minus 60px taskbar-reserve
(`get_work_area`). Representative checks (GEMETEN op deze machine +
CODE-VERIFIED math):

| Viewport | Logieke work area (125%) | Grootste dialog (820×560→1025×700 fys) | Verdict |
|---|---|---|---|
| 1920×1080 | 1536×~824 | past | ✅ |
| 1536×864 | 1229×~611 | past | ✅ |
| 1366×768 | 1093×~534 | 1025×700 fys = 820×560 logiek — past net in breedte; hoogte knelt | ⚠️ knel |
| 1026×768-equiv (1024 phys @125% → 819 logiek) | ~819×~430 | **overflow vóór fix** | ✅ na fix (gekrompen+gecentreerd) |
| 800×600 | ~640×~340 | alles knelt; windowed_geometry faalt al (4E.1) | ⚠️ buiten matrix |

DPI 150%: NIET fysiek getest — unit-space consistentie is CODE-VERIFIED
(`_get_window_scaling` in `get_work_area`).

## 6. Resultaten per component

| Component | Resultaat |
|---|---|
| `confirm_dialog` (420×180) | past overal; contract 8/8 OK |
| `open_dialog`-family | geklemd; contract 8/8 + escape 8/8 OK |
| App-vensters via `register_window` | initiële oversized → gekrompen+gecentreerd (GEMETEN: 1360×840→1360×804) |
| Start Menu / floating panels | reeds geklemd via `position_floating_panel` (4E.1 GEMETEN) |
| Taskbar contextmenu's | past; geen wijziging |
| Math Studio dialogen | user-WIP (`wm_maxsize` + geometry re-assert) complementair; nu óók via register-clamp gedekt |
| Whiteboard (pywebview) | eigen venster, buiten Tk-chrome; NIET GETEST in deze fase |

## 7. Bevestigde bugs

| # | Bug | Ernst | Status |
|---|---|---|---|
| D-1 | Oversized initiële geometrie app-vensters (tot 1360×840) op ≤~1100px-werkbreedte | P2 | **OPGELOST — GEMETEN** |
| D-2 | `open_dialog`-dialogen >~700 logiek-hoogte op kleine work areas | P3 | **OPGELOST — CODE-VERIFIED + test** |

## 8. Vermoedelijke bugs / resterende gaten

- **V-1 (P3) — OPGELOST in vervolg-sweep:** raw `CTkToplevel`+`.geometry()`
  sites buiten `open_dialog`/`register_window` nagelopen. Hoofdvensters
  (22 files via `register_window`) en `open_dialog`-dialogen waren al
  gedekt; de sweep voegde de clamp toe aan de resterende secundaire
  vensters met reële overflowkans: `quality.py` (560×640),
  `math_studio.py` ×2 (980×700, 760×640), `settings.py` (680×560),
  `marwana_chat.py` ×2 (560×620, 420×400), `notification_center.py`
  (480×420), `command_palette.py` (700×500), `marwana_ai.py`
  MarwanaAIChat (820×660, unmanaged). Kleine dialogen ≤460×380
  (lesson_flow, providers, connected_window, owner_console,
  teaching_library, desktop_widgets, tutorials) passen binnen elke
  ondersteunde werkarea — bewust niet aangeraakt. Position-only
  `geometry("+x+y")`-updates (motion, toast, window_overview, a11y,
  chat_window menu) ongextraakt — geen size-component.
- **V-2 (P4):** `minsize` > work area kan Tk-minsize afdwigen boven de
  clamp (marwana_ai 930×580 op 800×600). Zeldzaam, buiten matrix.
- **V-3 (P4):** 2px taskbar-reserve mismatches (4E.1 D-3) — ongewijzigd.

## 9. Bekende beperkingen

- 800×600 en kleiner: structureel nietsondersteund (4E.1); dialogs
  krimpen nu maar minsize kan knellen.
- DPI 125–200% fysiek: NIET GETEST (geen hardware-pad).
- Multi-monitor dialog-plaatsing: `get_work_area` gebruikt
  MonitorFromWindow → correct monitor; niet fysiek getest.

## 10. Gewijzigde bestanden

- `core/window_manager.py` — `clamp_geometry_to_work_area()` +
  clamp in `_sync_initial_geometry`.
- `ui/dialogs.py` — clamp in `open_dialog`.
- V-1-sweep (zelfde clamp, directe call sites):
  `apps/marwana_chat_parts/quality.py`, `apps/math_studio.py` (×2),
  `apps/settings.py`, `apps/marwana_chat.py` (×2),
  `ui/notification_center.py`, `ui/command_palette.py`,
  `apps/marwana_ai.py`.
- `tools/test_4e2_dialog_bounds.py` — **nieuw**, 8 tests.
- `docs/UNIVERSAL_COMPATIBILITY_PHASE_4E_2.md` — dit rapport.

## 11. Regressietests

| Test | Resultaat |
|---|---|
| `test_4e2_dialog_bounds.py` (nieuw) | **8/8 PASS** |
| `test_window_manager.py` | 16/16 OK |
| `test_dialog_contract_51.py` | 8/8 OK |
| `test_escape_bindings_52.py` | 8/8 OK |
| `test_display_geometry.py` | PASS |
| `test_desktop_layout.py` | 10/10 OK |
| `test_dialog_consistency_54/55` | FAIL — **pre-existing WIP**: untracked `ui/connected_window.py` introduceert raw `grab_set` buiten allowlist; niet door deze fase veroorzaakt (files `??` untracked, testlickt op inventarisatie) |

Volledige ~2.256-testsuite NIET gedraaid (scope). Geen tests verwijderd
of verzwakt.

## 12. Niet-geteste configuraties

DPI 150% fysiek · 800×600 runtime · multi-monitor · Whiteboard/Math
Studio web-vensters · elke individuele app-dialoog handmatig (inventaris
via code, niet per-dialog geklikt) · frozen exe.

## 13. Resterende risico's

- R-1: ~~raw-toplevel dialogen~~ — V-1-sweep uitgevoerd; alleen
  ≤460×380-dialogen unclamped (passend in alle ondersteunde
  werkareas).
- R-2:Consistency-testen 54/55 vereisen allowlist-update zodra de
  Connected-WIP committed wordt (eigenaarsbeslissing).

## 14. WIP-bescherming

Bevestigd: alle user-WIP-bestanden onaangeroerd; de twee
consistency-failures zijn **door** de WIP zelf (nieuwe
connected_window.py), niet door deze fix — evidenced door `??`
untracked status en afwezige overlap met gewijzigde files.

---

## Eindoordeel

De structurele dialoog-laag had één systemische fout: **ontbrekende
werkarea-clamp op initiële geometrie** — nu centraal verholpen in
beide creatie-paden (`register_window` voor app-vensters,
`open_dialog` voor contract-dialogen) met een passthrough-ontwerp dat
op normale schermen exact nul gedragsverschil geeft. 8/8 nieuwe tests
groen, 48/48 relevante existing tests groen. STOP — wacht op
beoordeling.
