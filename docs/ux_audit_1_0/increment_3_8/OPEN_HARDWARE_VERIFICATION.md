# OPEN_HARDWARE_VERIFICATION — Increment 3.8 Phase B

Overgebleven hardware-gaten uit 3.7 + wat 3.8 eraan deed.

## Wat 3.8 heeft gedaan

- **HW-01 (app_filters)** → OPGELOST: toast-gate + regressietest.
- **HW-02 (config-quarantine)** → OPGELOST: echte P2-bug
  (recursion-storm + backup-verlies) gevonden en gefixt;
  test aligned met committed contract.
- **HW-03 (GUI-gaps)** → niet automatiseerbaar; checklist
  hieronder is de acceptatie-route.

## Handmatige acceptatie-checklist (vereist voor volledige claim)

### A. Desktop + Classroom Home
1. MarwanaOS starten → widgets zichtbaar, geen duplicaten.
2. `classroom`-preset activeren → `Lesstatus`-widget verschijnt.
3. Preset deactiveren → vorige layout hersteld.
4. Widget updaten bij les-start/pauze/einde zonder CPU-piek.

### B. Les-flow end-to-end
5. Les voorbereiden (MarwanaAI/lesson_workflow) → PREPARING.
6. Les starten → ACTIVE; widget toont status.
7. Pauzeren via widget → PAUSED; hervatten → ACTIVE.
8. Les beëindigen → IDLE; desktop normal, géén stale-state.

### C. Presentation + Focus
9. Presentation Mode → target-app, rest minimized, widgets weg.
10. Focus Mode → widgets weg, HIGH+ toast verschijnt.
11. Overgangen NORMAL↔FOCUS↔PRESENTATION → alles hersteld.
12. Les + Presentation → alleen critical-toasts.

### D. Math Studio ↔ Whiteboard
13. Math Studio → preview → Annuleren → niets verandert.
14. Opnieuw → Bevestigen → whiteboard NIEUW document, items
    correct, bron onaangeroerd.
15. >380 items → meervoudige pagina's.
16. Bestaand whiteboard-document blijft intact.

### E. Notifications
17. `classroom_quiet` = AAN (default) in Settings.
18. Actieve les → ordinary toast suppressed, HIGH/CRITICAL door.
19. Meldingscentrum toont suppressed items (history intact).
20. Les beëindigen → normale meldingen, géén burst.
21. `app_filters` uitzetten voor een app → toast suppressed,
    history blijft (3.8-fix verifiëren).
22. Toggle `classroom_quiet` uit → pre-3.6 gedrag.

### F. Display + performance
23. Schaal 100% → toast/widget-positie correct.
24. Schaal 125%/150% → leesbaar, geen overlap.
25. ~30 min les-sessie → RAM/CPU stabiel, geen window-dupes.
26. (Optioneel) externe monitor → multi-monitor-pad.

## Regels

- Geen actieve MarwanaOS-instantie forceren/herstarten.
- Config-wijzigingen voor test → restore + verifiëren.
- Geen echte user-documenten voor destructieve tests.
- Elke ✅ in de checklist = handmatig bewijs vereist.
