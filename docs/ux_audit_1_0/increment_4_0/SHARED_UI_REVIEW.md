# SHARED_UI_REVIEW — Increment 4.0 Phase C

## Bestaande shared-foundation (inventaris)

| Laag | Modules | Status |
|---|---|---|
| Design tokens | `ui/design.py` | ✅ colors/spacing/radius tokens |
| Glass surfaces | `ui/glass.py` | ✅ Elegant Floating Glass |
| Motion | `ui/motion.py` + `animation_engine.py` | ✅ unified (1.0) |
| State-components | empty_state/status_badge/list_row factories | ✅ (2.0) |
| Accent | `accent_soft()`/`color()` live-derivation | ✅ (2.0) |
| Window chrome | `window_manager.register_window` | ✅ |
| Notifications | `notification_service`+ToastManager | ✅ (3.6/3.8) |

## Wat NIET gedeeld is (en of dat justified is)

| Area | Huidige staat | Beoordeling |
|---|---|---|
| Dialog/modal contract | per-app CTkToplevel custom | 🟡 F-07-rest — medium refactor-risk; **geen** generieke helper zonder per-app audit |
| Loading indicators | per-app (spinner/progress) | context-specifiek — justified |
| Error states | per-app banners/dialogs | context-specifiek — justified |
| App navigation | per-app rails/sidebars | app-identiteit — justified |

## Conclusie

Shared-infra dekt tokens/glass/motion/state/window/notifications.
**Geen nieuwe shared component gerechtvaardigd** in 4.0 —
de resterende divergentie (dialogs, loading, navigation) is
of app-specifiek of vereist een aparte increment met per-app
audit (F-07-rest blijft candidate, niet geforceerd).

**Geen code-wijzigingen** — spec: "only when real benefit".
