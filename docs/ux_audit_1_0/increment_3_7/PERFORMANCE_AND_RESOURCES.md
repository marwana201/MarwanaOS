# PERFORMANCE_AND_RESOURCES — Increment 3.7 Phase F

## Methode (eerlijk)

Geen live-desktop was actief (`tasklist`: geen python/MarwanaOS) →
**geen** real-time CPU/GPU/RAM-metingen van de draaiende desktop
mogelijk. Metingen zijn daarom **code-gebaseerd + test-gebaseerd**,
uitgevoerd op de ARM64-machine. Geen verzonnen cijfers.

## Wat is gemeten op de X1P-42100

| Meting | Waarde | Betekenis |
|---|---|---|
| Test-suite wall-time (273 tests) | ~54 s totaal | verwaarloosbaar; geen ARM64-penalty waargenomen |
| `test_classroom_notifications_36` | 0.295 s / 14 tests | les-floor is O(1) dict-lookup + snapshot |
| `test_math_whiteboard_transfer_35` | <1 s / 16 tests | contract-build is pure-Python, géén native calls |
| `test_presentation_mode` | <2 s / 23 tests | mode-floor is config-read |

## Code-gebaseerde resource-beoordeling

| Pad | Polling? | Threads? | Cleanup? | Risico |
|---|---|---|---|---|
| `lesson_status`-widget | **Nee** — `subscribe_lifecycle` event-driven | 0 extra | widget-destructie volgt lifecycle | ✅ laag |
| `_lesson_floor()` | **Nee** — per-notify() call, O(1) | 0 | stateless | ✅ verwaarloosbaar |
| Math→Whiteboard deliver | async thread per transfer | 1 transient | request/result timeout | ✅ bounded |
| Toast stacking | `after()`-gebaseerd, existing | 0 | cleanup bij destroy | ✅ existing |
| `subscribe_lifecycle` | event-sub, géén `_TICKS` | 0 | unsubscribe on destroy | ✅ geen leak (3.4-ontwerp) |

## Bevindingen

- **Geen** permanent hoge-frequentie polling geïntroduceerd —
  3.6's `_lesson_floor` is stateless per-call; 3.4's widget is
  event-driven.
- **Geen** achtergrond-monitoringservice toegevoegd (spec-verbod
  gerespecteerd).
- **Geen** thread-leak: transfer-deliver is transient;
  lesson_context-subscriptions hebben unsubscribe-pad.
- **Geen** temp-file-leak: transfer gebruikt request/result-IPC,
  geen temp-bestanden; config-quarantine is apart (bestaand).

## Wat NIET is gemeten (eerlijk)

- **Idle-desktop CPU/RAM** — vereist draaiende GUI.
- **GPU-gebruik** (Adreno X1-45 frame-timing) — geen profiler
  beschikbaar; **niet gemeten**.
- **Langdurige memory-growth** (uren) — vereist live-sessie.
- **Thermische throttling** onder classroom-load.
- **WebView2 GPU-acceleratie** — Software-vs-Hardware-render is
  visueel-open.

## Conclusie

**Code-laag: VERIFIEDefficient op ARM64** (geen polling, geen
leaks, bounded threads). **Live-resource-profiel: NOT
MEASURED** — vereist draaiende desktop; checklist in
STABILITY_AND_RECOVERY.md.
