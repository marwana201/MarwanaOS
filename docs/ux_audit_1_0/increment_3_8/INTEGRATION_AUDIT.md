# INTEGRATION_AUDIT — Increment 3.8 Phase A

Beoordeling van de classroom-ervaring als **één** systeem
(3.1→3.7), niet als losse features.

## Workflow-dekkingsmatrix

| Stap | Systeem | Status | Opmerking |
|---|---|---|---|
| 1. Desktop starten | ui/desktop + mutex | ✅ | single-instance protected |
| 2. Classroom Home | desktop_layout preset + widgets | ✅ | spec-data, geen window-code |
| 3. Les voorbereiden | orchestrator.prepare → controller PREPARING + workflow | ✅ | controller = lifecycle-authority |
| 4. Lescontext | lesson_context.snapshot/subscribe_lifecycle | ✅ | read-only facade, event-driven |
| 5. Content genereren | lesson_workflow (M6-5 profiles + generic fallback) | ✅ | user-WIP, buiten 3.8-scope |
| 6. Preview | workflow.preview (text) | ✅ | teacher-controlled |
| 7. Bevestiging | orchestrator delivery → whiteboard IPC | ✅ | explicit confirm (3.5) |
| 8. Math→Whiteboard | math_whiteboard_transfer contract | ✅ | preview→deliver, insertLesson=nieuw doc |
| 9. Focus/Presentation | presentation_mode + notification_floor | ✅ | 3.3, most-restrictive-wint |
| 10. Notifications | notification_service + lesson_floor | ✅ | 3.6, history-preserverend |
| 11. App-wissel | window_manager | ✅ | geen duplicate/orphan (code+tests) |
| 12. Pauze/hervat | lesson_status widget → controller | ✅ | zie hieronder |
| 13. Les beëindigen | orchestrator.end/finish/abort | ✅ | `_ended`-flag + workflow-status |
| 14. Desktop normal | context → idle → floors "low" | ✅ | geen stale-state |

## Special review: pause/resume-route (3.4-vraagstuk)

**Vraag:** widget roept `ctl.pause_lesson()`/`resume_lesson()`
direct aan i.p.v. `orchestrator.pause()`/`resume()` — inconsistent?

**Bewijs:**
- `lesson_orchestrator.pause()` = `_lifecycle("pause", c.pause_lesson)`
  — letterlijke thin-delegate; OrchestrationResult is alleen een
  rijkere return-wrapper.
- Voor pause/resume voegt de orchestrator **nul** extra state toe:
  `_ended`/`_workflow`/`_session_id` worden alleen bij
  end/finish/abort/prepare aangeraakt.
- `snapshot()` delegeert direct naar `get_controller().snapshot()`
  — orchestrator cachet bewust géén lifecycle-state (regel 79).
- Controller is de **enige** lifecycle-authority; lesson_context
  publiceert vanuit diezelfde state → widget en orchestrator zien
  identieke snapshots.
- Geen enkele andere caller gebruikt orchestrator.pause/resume —
  de delegate bestaat voor symmetry, niet voor eigen state.

**Conclusie:** directe controller-calls zijn **intentional en
consistent**. De orchestrator is een session/workflow-facade;
pause/resume zijn pure lifecycle-workwoorden zonder
orchestration-side-effects. **Geen refactor** — esthetische
architectuurwijziging zou complexiteit toevoegen zonder
functioneel verschil (spec §4: "only if a real consistency
problem is demonstrated" — die is er niet).

## Ontbrekende links / inconsistenties

| Link | Beoordeling |
|---|---|
| lesson_status widget ↔ orchestrator session_id | widget toont context-mode, niet session-id — **acceptabel**: widget is status-UX, geen session-manager |
| M6-5 profiles (user WIP) ↔ SPEC_VERSION "1.0" | `validate_lesson_spec` accepteert optionele theme/profile/background/format additief — **backward-compatible** (generic spec zonder velden blijft geldig, getest in lesson-ipc-test.js) |
| app_filters (HW-01) | **was** broken → **FIXED in 3.8** (toast-gate) |
| Config quarantine (HW-02) | **was** recursion-storm → **FIXED in 3.8** (re-entrancy guard) |
| Notification actions op suppressed toasts | history behoudt action_data; toast-actie ontoegankelijk tijdens suppressie — **documented limitation**, consistent met suppressie-contract |

## Conclusie

De classroom-pipeline is **architecturaal coherent**: één
lifecycle-authority (controller), één context-facade, één
orchestrator voor session/workflow, één transfer-contract, één
notification-service met combined floors. Geen tweede state-
machine, geen competing authorities gevonden. Twee echte
defects (HW-01, HW-02) zijn in 3.8 opgelost.
