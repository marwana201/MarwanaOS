# VLOEIENDHEID 1.0 — CLASSROOM EXPERIENCE AUDIT

Audit-only. Evaluatie van les-gerelateerde apps uit het perspectief van
een docent die presenteert. Geen code-wijzigingen, geen redesign.

---

## 1. Inventaris les-gerelateerde apps

| App | Regels | Rol | fullscreen_start | Motion-adoptie |
|---|---:|---|---|---|
| Teacher Workspace | 322 | Hub/launcher voor les-tools | ✅ | 1 call |
| Teaching Library | 221 | Lesmateriaal bibliotheek | ✅ | 1 call |
| Lesson Planner | 186 | Lesplanning per datum | ✅ | 0 |
| Classroom Mode | 85 | Les-start preset (window arrangement) | ✅ | 0 |
| Classroom Timer | 176 | Countdown/stopwatch/presentatie | ✅ | 0 |
| Math Studio | 2053 | Werkbladen/toetsen/antwoorden | ✅ | 4 calls |
| Math Toolbox | ~? | Wiskunde-tools | ✅ | 0 |
| Whiteboard | 633+421 | Presentatie-bord (pywebview) | ✅ | n.v.t. (web) |
| Lesson Assistant | 335 | Les-assistentie | ? | ? |

## 2. Teacher Workspace (hub)

**Structuur (code-verified):**
- Tool-cards per les-app (`_tool_card`) met statussen;
- `_todays_lesson_index()` — today's lesson in lessons.json →
  lesson_planner opent **direct op de juiste les** (goede integratie);
- `_latest_math_document_id()` — doorverwijzing naar Math Studio doc;
- `_run_preset` — window-arrangement presets (SnapPosition combinaties:
  lesson_planner LEFT, classroom_timer BOTTOM_RIGHT/TOP, RIGHT, …);
- `_show_shortcuts` — shortcut-overlay (Escape = "Dialogen en
  presentatiemodus sluiten" — **goede les-gedachte**);
- `open_teacher_workspace(app)` — CTkToplevel + register_window.

**Bevindingen:**
- **Sterk:** dag-gebaseerde les-context (today's lesson auto-open),
  preset window-layouts, shortcut-documentatie zichtbaar.
- **Check:** tool-cards tonen status (`_tool_stat`) — Statusering
  consistent? presets herschikken windows — conflicteert met
  user-manual arrangement? (P3, by-design?)

## 3. Classroom Mode (85 regels — smallest)

- `start_lesson()` — triggert preset window-arrangement;
- `snap_later(win, pos, delay=250)` — **delayed snap** met 250ms —
  geniale les-UX: windows snap-en na open without blocking;
- preset configuratie per tool+position.

**Bevinding:** Classroom Mode is een **window-arrangement preset**,
geen kiosk/lock — dit is **bewust minimaal** (geen fake
"classroom-mode" die niets doet). Positief: voorspelbaar, geen
complexiteit. Let op: "classroom mode" veronderstelt meer bij users
dan het is (geen lock-down, geen student-view) — **naming/expectation
gap** (P3).

## 4. Classroom Timer

- Countdown + stopwatch + presentatiemodus (uit Teacher Workspace
  description);
- fullscreen_start=True;
- 2 hardcoded hex literals (kleine drift).

**Check:** timer visibility tijdens prezentatie — is de timer
altijd-op-top? zoom-level voor projector- leesbaarheid? (niet
geverifieerd — code-read only).

## 5. Math Studio (2053 regels — grootste les-app)

- CTkToplevel + register_window + fullscreen_start;
- 13 hardcoded hex literals;
- 4 motion.py calls;
- screen = CTkToplevel fullscreen (`attributes("-fullscreen", True)`)
  — aparte presentation-screen;
- dialogs via CTkToplevel.

**Bevindingen:**
- Grootste les-app, custom fullscreen-screen pad — **consistent met
  "presentatie"-gedachte**;
- scrolling/pan-speed in worksheets niet gemeten (live-GUI
  limitation);
- answer-model + worksheets integratie met lesson_planner via
  `_latest_math_document_id` — **goede cross-app continuity**.

## 6. Whiteboard (pywebview)

- Eigen host-proces + WebView2 + static server + fallback browser;
- localStorage documents; insert-IPC;
- **Ander rendering-pad** dan alle andere apps — canvas-based web-UI;
- fullscreen_start=True.

**Bevindingen:**
- Voor presentaties **technisch superieur** (canvas rendering,
  smooth strokes) maar **visueel inconsistent** met CTkToplevel-glass
  apps — chrome is WebView2-native, niet MarwanaOS-glass;
- touch/pointer: web-canvas → goed voor touch (infer, niet getest);
- dependency: pywebview+WebView2 — degradeert naar browser fallback
  (consistent contract via /app/ server).

## 7. Lesson Planner & Teaching Library

- Lesson Planner: datum-gebaseerd, opent op today's lesson index —
  **goede temporal context**;
- Teaching Library: records met favorites/categories/open/edit/remove
  — CRUD consistent, `persist()` + `visible_records()` filters.

**Bevinding:** Both zijn **admin/prep** apps, geen live-presentatie —
fullscreen_start is hier **twijfelachtig** (een planner bibliotheek
fullscreen starten feels heavy voor prep-werk) — **P3 UX-check**.

## 8. Cross-app les-flow (geïntegreerd?)

```
Teacher Workspace (hub)
  ├─ today's lesson → Lesson Planner (auto-index)
  ├─ preset → window arrangement (snap combo)
  ├─ Classroom Timer (countdown/stopwatch)
  ├─ Math Studio (worksheets, fullscreen screen)
  ├─ Whiteboard (pywebview canvas)
  └─ Teaching Library (materials)
```

**Sterk:** Teacher Workspace is echte **hub** met context-aware
deep-links (today's lesson, latest math doc). Window-presets via
Classroom Mode. Dit is **goede classroom-architectuur**.

**Gap:** geen **single "Les-modus"** die alle tools coherent in
presentatie zet — presets zijn window-layout, geen content-mode.
Een "Start les" die planner+timer+whiteboard in één flow opent
bestaat als preset maar niet als guided-flow (P2 UX-kans).

## 9. Presentatie-geschiktheid (code-level assessment)

| Behoefte | Dekking | Opmerking |
|---|---|---|
| Low interaction complexity | ✅ Theme | presets minimaliseren setup |
| Predictable navigation | ✅ | hub + deep-links |
| Readable content | ? | fonts/tokens consistent; projector-contrast niet gemeten |
| Minimal distractions | ⚠️ | widgets/taskbar visible; geen "presentatie-focus" mode die chrome verbergt |
| Keyboard/pointer | ✅ | shortcuts documented (Escape) |
| Touch | ? | whiteboard web-canvas goed; CTk apps touch-onbekend |
| Consistent lesson-mode | ⚠️ | presets = window-layout; geen content-level lesson-mode |

**bevinding:** MarwanaOS heeft **goede les-infrastructuur** (hub,
presets, deep-links) maar **geen expliciete presentatie-modus** die
UI-chrome/widgets minimaliseert voor een projector-context. Dit is
een **P2 UX-kans** (geen defect — feature-gap).

## 10. Findings (classroom)

| ID | Ernst | Bevinding |
|---|---|---|
| C-01 | P2 | Geen guided "Start les"-flow — presets zijn window-layout, geen content-orchestratie |
| C-02 | P3 | "Classroom Mode" naam belooft meer dan window-snapping (expectation gap) |
| C-03 | P2 | Geen presentatie-focus mode (chrome/widgets minimaliseren voor projector) |
| C-04 | P3 | fullscreen_start op prep-apps (Teaching Library, Lesson Planner) feels heavy |
| C-05 | P3 | Touch-ondersteuning CTk-apps onbekend; whiteboard is enige web-canvas |
| C-06 | ✅ | Teacher Workspace hub + today's-lesson deep-link + presets = sterke basis |
| C-07 | ✅ | Classroom Timer countdown/stopwatch/presentatie-mode aanwezig |

## 11. Wat NIET is gedaan

- Geen live classroom-scenario getest (geen projector, geen live les).
- Geen scroll/zoom-metingen in Math Studio worksheets.
- Geen touch-hardware test (machine heeft touch? onbekend).
- Geen esthetische beoordeling van les-UI's (geen image-input).
