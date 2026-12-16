# VLOEIENDHEID INCREMENT 3.0 — CLASSROOM UX AUDIT

**Status:** audit-only — geen code-wijzigingen, geen implementatie.
**Scope:** Classrom-ervaring van MarwanaOS als dagelijkse
les-werkomgeving (voorbereiding → presentatie → evaluatie).
**Machine-context:** Samsung Galaxy Book4 Edge (Snapdragon X Plus
ARM64, 16GB, Win11) — codebevindingen, geen hardware-validatie.

---

## Methode

Code-level audit van de actuele repository (post-Increment-2.0),
gebruik makend van de VLOEIENDHEID 1.0-audit
(`../CLASSROOM_UX_AUDIT.md`), Increment 1+2 rapporten, en directe
inspectie van lesson_controller, lesson_workflow, desktop-widgets,
notification_service, window_manager en de classroom-apps.

**Eerlijkheidsverklaring:** geen live-GUI-metingen (instance-churn),
geen image-input (geen visuele beoordeling), geen hardware-tests
(geen digibord/stylus aanwezig). Alle bevindingen zijn
code-objectief of uitdrukkelijk gelabeld als hypothese.

## Samenvatting — de  bevinding

MarwanaOS heeft **meer classroom-infrastructuur dan de eerdere
audit veronderstelde**:

1. **`core/lesson_controller/`** — een echte les-state machine
   (IDLE→PREPARING→ACTIVE⇄PAUSED→ENDING→IDLE) met
   EnvironmentMode (LAPTOP/PRESENTATION/INTERACTIVE_BOARD),
   transition-guards, display/math/combined context en een
   recommendations-engine (~2500 regels). **Fase 2.1 WIP.**
2. **`core/lesson_workflow.py`** — deterministische lespipeline in
   MarwanaAI Chat: request→plan→generate→preview→
   `whiteboard.add_lesson`→deliver. **Bestaande chat→whiteboard
   integratie.**
3. **Desktop widgets** inclusief `_build_classroom_timer` —
   les-context kan al op de home staan.
4. **Notification infra** met quiet_hours/min_priority/app_filters —
   context-bewuste basis bestaat.

**De gap is geen ontbrekende functionaliteit maar
orchestratie:** de pieces bestaan (hub, presets, state machine,
workflow, IPC) maar zijn **losse eilanden** — geen guided flow,
geen presentation-focus, geen unified lesson-context over
apps heen.

## Documenten

| Doc | Inhoud |
|---|---|
| `CLASSROOM_HOME.md` | Home-ervaring analyse |
| `LESSON_FLOW.md` | Volledige lesworkflow |
| `PRESENTATION_FOCUS.md` | Presentatie/focus-mogelijkheden |
| `CROSS_APP_INTEGRATION.md` | Samenwerking tussen apps |
| `TOUCH_CLASSROOM_HARDWARE.md` | Touch/stylus/digibord |
| `CLASSROOM_NOTIFICATIONS.md` | Contextgevoelige notificaties |
| `DESIGN_SYSTEM_REVIEW.md` | Post-Increment-2 review |
| `FINDINGS_REGISTER.md` | Geïntegreerde bevindingen P0–P3 |
| `IMPLEMENTATION_ROADMAP.md` | Gefaseerd voorstel |

## Prioriteitsoverzicht (zie FINDINGS_REGISTER voor details)

- **P0:** geen — geen blockers aangetoond.
- **P1:** geen unified lesson-flow (C-01); geen presentation-focus
  mode (C-03); lesson_controller WIP integratie-afhankelijk.
- **P2:** classroom-mode naming (C-02), fullscreen op prep-apps
  (C-04), touch-targets onbekend (C-05), notifications niet
  presentation-aware.
- **P3:** polish-items.
