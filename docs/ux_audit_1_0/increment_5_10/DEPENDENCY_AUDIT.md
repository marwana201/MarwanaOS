# Dependency Audit — lazy-load candidates

| Candidate | Vereist bij desktop-ready? | Lazy-safe? | Conclusie |
|---|---|---|---|
| App-modules (`apps.*`, `ui.*` app-windows) | Nee | **Al lazy** via `_lazy()` | Geen actie |
| Desktop widgets (taskbar, start menu, notification center, clock panel) | Ja — desktop-ready definieert ze | Neen (startup-critiek) | Correct eager |
| Wallpaper cache | Ja (eerste paint) | Bounded LRU=4 | Correct |
| Config (`load_config`) | Ja | Single load, F-22 batching | Correct |
| Signature Boot-animatie | Brand-UX, by design | Productbeslissing | Niet aangeraakt |
| `fullscreen_start` flag | Alleen bij launch | One-shot, geen init-werk | UX-keuze, niet perf |
| Notification service / toast manager | Ja (desktop-integratie) | Lichtgewicht, event-driven | Correct |
| Window manager | Ja | Core infra | Correct |

## Side-effect check

- `_lazy._call`: import-fout → messagebox + raise op launch-time;
  startup kan er niet door sneuvelen. Correct fout-grens.
- `request_fullscreen`: gezet in `launch()`, geconsumeerd in
  `register_window`, `finally`-reset → geen leak tussen apps.
- Geen candidate heeft startup-side-effects die verschoven kunnen
  worden zonder functionaliteitsrisico.
