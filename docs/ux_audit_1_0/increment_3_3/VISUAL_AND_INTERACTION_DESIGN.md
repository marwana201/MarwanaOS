# VISUAL & INTERACTION DESIGN

**Fase F — Elegant Floating Glass consistentie.**

## Design principles applied

| Principle | Implementation |
|---|---|
| Calm, minimal | Only chrome reduction + notification floor — no new UI surfaces |
| Teacher control | Taskbar menu is the only control surface — no floating toolbar |
| Student priority | Maximized target + hidden widgets + CRITICAL-only toasts |
| Recoverable | Always-visible exit path (taskbar menu) |
| Consistent | Uses existing taskbar Menu, existing window chrome |

## Visual hierarchy during modes

### PRESENTATION

```
┌─────────────────────────────────┐
│  Maximized target window        │  ← student-facing content
│  (whiteboard/math/lesson)       │
├─────────────────────────────────┤
│  Taskbar (visible, exit access) │  ← teacher controls
└─────────────────────────────────┘
```

- Desktop widgets: hidden
- Notifications: CRITICAL toasts only (rare, small)
- Window chrome: normal (drag/min/max/close available)

### FOCUS

```
┌─────────────────────────────────┐
│  Multiple app windows           │  ← teacher multitasking
│  (normal z-order)               │
├─────────────────────────────────┤
│  Taskbar (visible)              │  ← full switching
└─────────────────────────────────┘
```

- Desktop widgets: hidden (less noise)
- Notifications: HIGH+ toasts only
- Windows: completely normal

## What was NOT added

- ❌ No new panels/overlays/toolbars
- ❌ No mode indicator widget (menu state shows ✓)
- ❌ No animations/transitions for mode change
- ❌ No color-only status (menu text labels)
- ❌ No decorative elements

## Motion & accessibility

| Requirement | Status |
|---|---|
| `motion.enabled` respected | ✅ No animations added |
| Reduced motion | ✅ Mode changes are instant state changes |
| Keyboard exit | ⚠️ Taskbar menu only — no global shortcut (Escape conflicts) |
| Focus indication | ✅ Existing window chrome focus |
| Contrast | ✅ Existing design tokens unchanged |
| Touch targets | ⚠️ Taskbar menu items are standard size |

## Mode indicator

The taskbar context menu shows state:

```
✓ Presentatiemodus        ← when active
   Focusmodus
Kaart af — normale bureaublad   ← exit option (only when active)
```

**No persistent on-screen indicator** — the mode is
self-evident (maximized window, hidden widgets). The menu
checkmark confirms state on demand.

## i18n

Menu labels are Dutch (consistent with existing taskbar menu):
- "Presentatiemodus"
- "Focusmodus"
- "Kaart af — normale bureaublad"

**Note:** These are hardcoded Dutch strings matching the
existing `_taskbar_menu` style (which also uses hardcoded
Dutch labels like "Bureaublad aanpassen"). Full i18n
migration is a separate concern.
