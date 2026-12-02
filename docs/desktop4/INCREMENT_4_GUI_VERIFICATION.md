# Increment 4 — GUI Verification Matrix (MANUAL — not yet executed)

Status: ALL ITEMS PENDING — headless environment, nothing marked passed.

## Desktop
| ID | Test | Expected | Status |
|----|------|----------|--------|
| D1 | Startup | Boot → wallpaper + greeting visible | ☐ |
| D2 | Widgets | Default layout EMPTY (user change); starter via editor | ☐ |
| D3 | Widget edit/move/resize/remove/persist | Works, survives restart | ☐ |
| D4 | Desktop right-click menu | 6 items incl. Bureaublad aanpassen | ☐ |

## Taskbar (floating capsule — NEW)
| ID | Test | Expected | Status |
|----|------|----------|--------|
| T1 | Bar floats 10px above bottom, 10px side margins, rounded | Capsule visible over wallpaper | ☐ |
| T2 | Pins launch/unpin/reorder (drag + menu) | Works, persists | ☐ |
| T3 | Window tabs: active accent, running normal, minimized ◦+muted | Three states distinct | ☐ |
| T4 | Tab right-click → Focus/Min/Sluit | Works | ☐ |
| T5 | Empty-bar right-click menu | Works | ☐ |
| T6 | Density presets change bar height live | 48/58/68 + margins | ☐ |
| T7 | Resize window → capsule re-fits, widgets stay above bar | No overlap | ☐ |
| T8 | Small width (<~260px) → flush fallback | No crash | ☐ |

## Panels
| ID | Test | Expected | Status |
|----|------|----------|--------|
| P1 | QS ⚙ opens; Escape/outside-click closes | Single instance | ☐ |
| P2 | Panel exclusivity: open QS while notif open | Notif closes | ☐ |
| P3 | Overview ↑↓/Enter/Esc | Nav + activate + close | ☐ |
| P4 | Notif center clears above floating bar | No overlap at spacious | ☐ |

## Display/lifecycle
| ID | Test | Expected | Status |
|----|------|----------|--------|
| L1 | 125%/150% scaling | No clipping | ☐ |
| L2 | Fullscreen F11 | Bar + panels reflow | ☐ |
| L3 | Repeated open/close panels | No leaked timers/menus | ☐ |
| L4 | Boot → desktop transition | No renderer exceptions | ☐ |
