# SYSTEM_WIDE_UX_AUDIT — Increment 4.0 Phase A

Scope: volledige MarwanaOS, niet alleen classroom. Methode:
register-review + code-inspectie + test-baseline. Geen GUI-
meting (geen desktop actief; spec non-disturbance).

## Increment-status verificatie

| Increment | Status | Bewijs |
|---|---|---|
| 1.0 Motion-unification | ✅ COMPLETE | `test_motion_unification.py` groen; canonical `motion.enabled` |
| 2.0 Visual Consistency | ✅ COMPLETE | `increment_2/` 8 docs + final report; tokens/accent/shared-components |
| 3.x Classroom UX | ✅ code-verified | 3.1–3.8; GUI = PENDING-USER |
| 4.0 (deze) | audit + docs | — |

## Bevindingen-register evaluatie (PRIORITIZED_FINDINGS)

| Finding | Status | 4.0-actie |
|---|---|---|
| F-01 reduced-motion authority | ✅ resolved (1.0) | verified intact |
| F-02 motion-adoptie | ✅ resolved (1.0) | verified |
| F-03 startup 11.6s cold | ⏳ open | vereist frozen-exe meting — **niet executeerbaar** in dev-venv |
| F-04 tween-duplicatie | ✅ resolved (1.0) | verified |
| F-05 hardcoded hex ~85 | ✅ resolved (2.0) | residual app-specific documented |
| F-06 ACCENT_SOFT | ✅ resolved (2.0) | verified |
| F-07 dialog/modal contract | 🟡 resolved (2.0) | rest = per-app custom dialogs — medium risk, candidate |
| F-08 empty/loading/error states | ✅ resolved-as-contract (2.0) | shared components bestaan |
| **F-09 model_catalog unregistered** | ❌→✅ **FALSE POSITIVE** | zie hieronder |
| F-10 whiteboard ~613MB | 📋 platform-cost | geen fix justified; Job Objects orphan-safe |
| F-11 presentation-focus mode | ✅ resolved (3.3) | Presentation Mode bestaat |
| F-12 touch-target consistency | ⏳ open | vereist GUI-meeting per widget |
| F-13 screen-reader | 📋 platform-limitation | documented, geen simple fix |

## F-09 herclassificatie (belangrijke correctie)

`apps/model_catalog.py::open_model_catalog(parent)` maakt een
`CTkToplevel(parent)` met `transient(parent)` — het is een
**dialog** (gelanceerd vanuit Settings + chat-providers),
geen hoofd-app-venster. Dialogen krijgen correct géén
taskbar-knop/chrome — dat is window-manager-semantiek, geen
defect. **F-09 is een false positive** — geen fix nodig;
register wordt gecorrigeerd.

## System-wide observaties

- **Shared infraARENT is volwassen:** `ui/design.py` tokens,
  `ui/glass.py`, `ui/motion.py`+`animation_engine.py` (1.0),
  `desktop_layout.py` presets, `window_manager`, `notification_
  service`+floors (3.3/3.6/3.8), shared state-components
  (empty_state/status_badge/list_row factories).
- **Geen P0/P1 defects** gevonden in shared code.
- **3.8 fixes** (app_filters, config-guard) improved
  notification+config reliability system-wide.
- **User-WIP is massief** (392 porcelain entries: release R6,
  M6-5 profiles, B6-MS9, G0-D3, chat V2-B) — 4.0 raakt die
  niet.

## Conclusie

De system-wide UX is **volwassener dan de audit verwac misunderstand
had**: registers zijn grotendeels resolved, shared-infra bestaat,
enige open items zijn platform/hardware-gebonden. Geen nieuwe
P0–P2 defecten objectief aangetoond in deze audit-ronde.
