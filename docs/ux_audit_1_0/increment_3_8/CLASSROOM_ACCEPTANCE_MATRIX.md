# CLASSROOM_ACCEPTANCE_MATRIX — Increment 3.8 Phase B

Statussen: ✅ VERIFIED · ❌ FAILED · 🚫 BLOCKED · ⏳ PENDING-MANUAL · N/A

## Classroom UX (3.1–3.6)

| Item | Status | Bewijs |
|---|---|---|
| Lesson lifecycle (prepare→active→pause→end) | ✅ | 41 tests op ARM64 |
| Lesson context facade (read-only, safe UNKNOWN) | ✅ | subscription-tests |
| Classroom Home preset + lesson_status widget | ✅ code/integration | 16 tests; GUI ⏳ |
| Pause/resume widget-route | ✅ architectuur-beoordeeld | INTEGRATION_AUDIT §special |
| Presentation Mode (CRITICAL-only floor) | ✅ | 23 tests |
| Focus Mode (HIGH+ floor) | ✅ | 23 tests |
| Mode-transities + restoration | ⏳ | code+tests; GUI-open |
| Classroom notifications (lesson floor) | ✅ | 15 tests incl. app_filters |
| app_filters handhaven | ✅ **FIXED 3.8** | HW-01 resolved |
| Math↔Whiteboard transfer contract+IPC | ✅ | 60 tests |
| Preview→confirm flow | ✅ | cancel/confirm tested |
| Document-integriteit (insert=nieuw doc) | ✅ | contract + JS-validation |
| Notification history bij suppressie | ✅ | suppression≠deletion |
| Geen replay/storm na mode-exit | ✅ | stateless floor |
| classroom_quiet toggle + reversibiliteit | ✅ | settings + config |
| GUI-verificatie (alle zichtbare gedragingen) | ⏳ | checklist-only, geen GUI-run |
| Multi-monitor | 🚫 | geen externe display aanwezig |
| Live-performance (CPU/GPU/RAM idle+load) | ⏳ | code-efficiënt; geen live-meting |
| Langdurende stabiliteit (soak) | ⏳ | checklist-only |
| Windows-schaal 100/125/150% | ⏳ | niet veilig testbaar |
| Echte notification-events (OS-level) | ⏳ | vereist draaiende desktop |

## Issue-register status

| ID | 3.7-status | 3.8-status |
|---|---|---|
| HW-01 app_filters | P3 OPEN | ✅ **RESOLVED** — toast-gate + test |
| HW-02 config-quarantine test | P3 OPEN (pre-existing) | ✅ **RESOLVED** — echte P2-bug gevonden+gedreun; test aligned |
| HW-03 GUI-gaps | P2 OPEN | ⏳ PENDING-MANUAL (checklists) |

## Acceptatie-eigenaar

- **Geautomatiseerd:** alle code/policy/data-paden — groen op
  ARM64 (273+ tests).
- **Handmatig (gebruiker):** GUI-acceptatie-checklist in
  OPEN_HARDWARE_VERIFICATION.md — vereist échte desktop-sessie.
- **Niet van toepassing:** multi-monitor (geen hardware),
  GPU-frame-timing (geen profiler).
