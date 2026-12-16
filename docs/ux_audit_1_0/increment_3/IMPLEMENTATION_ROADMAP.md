# IMPLEMENTATION ROADMAP — Classroom UX

**VOORGESTELD, geen permissie om te starten.** Gefaseerd
voorstel voor de route naar MarwanaOS 1.0.0, voortbouwend op
bestaande implementaties en WIP-bescherming.

---

## Principes

1. **les_controller eerst** — de state machine is de kern;
   apps eromheen integreren.
2. **Kleine, controleerbare fases** — elke fase independently
   shippable + testbaar.
3. **WIP-bescherming** — math_studio, whiteboard, glass,
   owner, display_guard, lesson_controller niet overschrijven.
4. **Geen nieuwe app** — Classroom Home = widgets + deep-links.
5. **Hardware-validatie apart** — touch/stylus/digibord is
   een eigen testfase, geen code-assumptie.

---

## Fase 3.1 — LESSON CONTEXT FOUNDATION (P1, unblockt alles)

**Doel:** LessonController events + context voor apps
beschikbaar maken.

| Taak | Acceptatie |
|---|---|
| Expose `LessonState` snapshot + subscribe API voor apps | App kan LessonMode lezen |
| `open_lesson(lesson_id)` deep-link router (planner/chat/whiteboard) | Één call opent juiste context |
| LessonMode → notification suppression hook (infra) | ACTIVE underdrukt low/medium |
| Tests: state transitions, event emission, context refresh | Bestaande lesson_controller tests + nieuwe |

**Risico:** lesson_controller is WIP — fase eist eerst
"is de state machine stabiel?" check.

**Vereist:** lesson_controller Fase 2.1+ stabilisatie.

## Fase 3.2 — UNIFIED LESSON FLOW (P1)

**Doel:** "Nu les starten" → orchestrated flow.

| Taak | Acceptatie |
|---|---|
| Teacher Workspace "Start les" action → LessonController PREPARING→ACTIVE | Één click start flow |
| Chat lesson_workflow respecteert LessonMode | Chat weiss "mid-les" |
| Whiteboard docs gelinkt aan lesson_id | Doc ↔ les mapping |
| Planner → Chat deep-link ("open in chat") | Materiaal verhuizen = 1 click |

**Risico:** te veel integratie in één fase — splits per app
indien nodig.

## Fase 3.3 — PRESENTATION & FOCUS MODE (P1)

**Doel:** Één "les-modus" → chrome reduction + spotlight.

| Taak | Acceptatie |
|---|---|
| "Focus mode" preset (chrome-hide + spotlight les-windows) | Één actie, één terugkeer |
| Taskbar auto-hide during ACTIVE (config-gated) | Canvas-ruimte |
| Window-state snapshot/restore | Pre-les layout hersteld |
| Notification suppression during ACTIVE | Geen toast-storing |

**Risico:** window_manager complex — snapshot/restore is de
moeilijkste piece. Overweeg "minimize non-les" i.p.v. full
snapshot.

## Fase 3.4 — CLASSROOM HOME RICHNESS (P2)

**Doel:** "Vandaag's les" op desktop-home.

| Taak | Acceptatie |
|---|---|
| "Vandaag's les" widget (teacher_workspace data) | Zichtbaar zonder app |
| Les-specifieke quick-access widget(s) | ≤2 clicks naar les |
| Start Menu: les-level recents (documenten) | "Gisteren's les" snel |

**Risico:** widgets zijn drag-drop — les-widgets moeten optioneel
blijven, niet "vast"voelen.

## Fase 3.5 — CROSS-APP INTEGRATION (P2)

**Doel:** Math→Whiteboard, Library→Planner transfers.

| Taak | Acceptatie |
|---|---|
| Math content → whiteboard lesson spec | Geen copy-paste |
| Library "voeg toe aan les" | 1 click |
| Recommendations → app UI (teacher_workspace) | Suggesties zichtbaar |
| Unified "les"-concept (assistant/workflow/planner) | Duidelijk ownership |

**Risico:** math_content_model WIP — wacht tot stabiel.

## Fase 3.6 — NOTIFICATIONS & AWARENESS (P2)

**Doel:** Contextgevoelige notifications.

| Taak | Acceptatie |
|---|---|
| LessonMode → notification filter (ACTIVE suppress low/med) | Geen les-verstoring |
| "Les-uren" profile (apart van quiet_hours) | Docent-specifiek |
| Post-lesson digest (optioneel) | Geen verloren context |

**Risico:** niet alle meldingen onderdrukken — errors/backup-fail
altijd zichtbaar.

## Fase 3.7 — TOUCH & HARDWARE VALIDATION (P2, apart)

**Doel:** Fysieke classroom-hardware test.

| Taak | Acceptatie |
|---|---|
| Touch-target audit (≥44px) | Alle primary controls compliant |
| Stylus test (whiteboard webapp) | Pen pressure/palm-reject |
| Multi-monitor preset test | Les op bord + notes op laptop |
| Display-scaling test (150%/200%) | Geen layout-breuk |
| Gesture-conflict test | Windows-gestures vs apps |

**Risico:** vereist físico digibord/stylus — code-only is
onvoldoende. **Dit is een testfase, geen implementatie.**

## Fase 3.8 — DESIGN SYSTEM CLASSROOM POLISH (P3)

**Doel:** Les-specifieke componenten + readability.

| Taak | Acceptatie |
|---|---|
| FAINT contrast ≥4.5:1 verify | Long-lesson readable |
| Whiteboard palette → token alignment (web-side) | Visuele consistentie |
| Optional shared timer/progress component | Alleen als multi-app need |
| "Presentation density" preset (optioneel) | Canvas-ruimte vs controls |

---

## Afhankelijkheden grafiek

```
3.1 (context) ──→ 3.2 (flow) ──→ 3.3 (focus) ──→ 3.6 (notif)
                     │              │
                     └──→ 3.4 (home)┘
                     │
3.5 (cross-app) ────┘ (blocked door math_studio WIP)
3.7 (hardware) ──── independent, parallel
3.8 (polish) ────── after 3.3
```

## WIP-bescherming

| WIP | Impact op roadmap |
|---|---|
| `lesson_controller` | 3.1 blocked tot state machine stabiel |
| `math_studio`/`math_content_model` | 3.5 blocked |
| `display_guard` | 3.3/3.7 partially blocked |
| `whiteboard` | 3.5/3.7 — web-side, geen Python-wijzigingen |
| `glass` | geen impact — token-compliant |

## Open beslissingen voor user

1. **LessonController stabiliteit** — is Fase 2.1 "klaar genoeg"
   om apps te laten consumeren, of eerst afronden?
2. **Focus mode scope** — full snapshot/restore of "minimize
   non-les"? (complexiteit vs. robuustheid)
3. **Hardware test** — is er een digibord/stylus beschikbaar
   voor Fase 3.7, of is touchscreen-only genoeg?
4. **Math Studio WIP** — blokkeren 3.5 of 기다 for stable?

---

## EIND

**Stopconditie:** deze roadmap is een voorstel ter beoordeling.
Geen implementatie gestart. Wacht op expliciete goedkeuring
van bevindingen + fase-volgorde.
