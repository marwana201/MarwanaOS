# OPEN_FINDINGS — Increment 4.0

## Gecorrigeerd

- **F-09 model_catalog unregistered → FALSE POSITIVE** —
  `open_model_catalog(parent)` is een transient dialog, geen
  app-venster. Dialogen krijgen correct geen taskbar/chrome.
  Geen fix nodig; register gecorrigeerd.

## Open (niet 4.0-fixbaar)

| ID | Bevinding | Status | Vereist |
|---|---|---|---|
| F-03 | Startup 11.6s cold | ⏳ | frozen-exe meting — dev-venv niet representatief |
| F-07-rest | Dialog/modal contract | 🟡 | per-app audit + aparte increment (medium risk) |
| F-10 | Whiteboard ~613MB | 📋 | platform-cost; idle-unload = complex, unjustified |
| F-12 | Touch-target consistency | ⏳ | GUI per-widget meting |
| F-13 | Screen-reader limitation | 📋 | Tkinter platform-constraint; geen simple fix |
| HW-03 | GUI-verification gaps | ⏳ | handmatige acceptatie (classroom_manual_acceptance/) |
| — | Live-performance | ⏳ | frozen-build of GUI-sessie |
| — | Multi-monitor | 🚫 | externe display vereist |
| — | Soak/stability | ⏳ | ~30min live-sessie |

## Geen nieuwe P0–P2 defecten

4.0-audit vond geen objectief defect dat een code-fix
rechtvaardigde. System-wide UX is coherent; resterende
openingen zijn verificatie- of platform-gebonden.

## Prioriteit-voorstel

1. **Handmatige GUI-acceptatie** (classroom checklist) —
   hoogste waarde, ontgrendelt HW-03.
2. **Frozen-build startup-meting** (F-03) — als frozen exe
   beschikbaar is.
3. **F-07-rest dialog-contract** — aparte increment met
   per-app audit.
4. **F-12 touch-targets** — GUI-auditsessie.
