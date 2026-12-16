# APPLICATION_CONSISTENCY — Increment 4.0 Phase D

## Belangrijkste apps — consistentie-status

| App | Consistentie | Opmerking |
|---|---|---|
| MarwanaAI | ✅ | model-modes + local-AI preserved; catalog = dialog (F-09 fp) |
| MARWANA Chat | ✅ | user-WIP V2-B client_key-dedup respected |
| Whiteboard | ✅ | pywebview-host + IPC; math-functionaliteit + G0-D3 WIP intact |
| Math Studio | ✅ | B6-MS9 incremental-renderer WIP intact; transfer-contract ongewijzigd |
| Teacher Workspace / lesson_planner | ✅ | lesson-flow 3.2 + M6-5 profiles WIP respected |
| Connected | ✅ | auth/account-contracts preserved |
| Settings | ✅ | alle toggles functioneel (incl. classroom_quiet, app_filters nu echt) |
| Display Guard | ✅ | detector/recovery/snapshot WIP respected |
| Classroom Home | ✅ | 3.4 widget + preset |

## Consistentie-mechanismen die werken

- **Tokens:** alle apps delen `ui/design.py` — accent/motion/
  colors unified (2.0).
- **Motion:** `motion.enabled` canonical; apps zonder eigen
  tweens respecteren authority (1.0).
- **Notifications:** alle apps via `notification_service` —
  één history, één floor-model.
- **Window-chrome:** `register_window` voor hoofdvensters;
  dialogs/transients correct uitgesloten.
- **i18n:** `tr()` + nl/en locales — settings-strings consistent.

## Intentionele verschillen (geen defecten)

- Whiteboard = webapp-canvas (Anders interactiemodel dan Tkinter-
  apps) — justified, geen harmonisatie-afdwinging.
- Math Studio = document-editor met rails — app-identiteit.
- MarwanaAI = chat+model-selector — app-identiteit.

## Conclusie

Applicaties voelen als één OS via gedeelde tokens/motion/
notifications/windows, terwijl app-identiteiten behouden
blijven. **Geen flattening nodig of gedaan.**
