# RECOVERY & ACCESSIBILITY

**Fase G — herstel en toegankelijkheid.**

## Recovery paths

| Path | Mechanism | Reliability |
|---|---|---|
| Taskbar menu → "Kaart af" | `exit_presentation_mode()` | Always visible (taskbar stays) |
| Taskbar menu → toggle off | `toggle_presentation_mode()` when active | Same menu, toggle behavior |
| `pm.exit()` programmatic | Direct call | Idempotent, always safe |
| `pm.enter("normal")` | Delegates to exit | Same as exit |
| App restart | In-memory mode lost → NORMAL | Automatic |
| `reset_controller()` | Calls `exit()` first | Test/dev helper |

**No trap possible** — `exit()` is idempotent, always returns
NORMAL, never raises (all effects are best-effort).

## Edge-case recovery (tested)

| Scenario | Recovery |
|---|---|
| Target window closes mid-mode | `_window_alive` skips on restore; mode persists until manual exit |
| All windows closed | Snapshot empty; exit restores nothing; safe |
| Widget hook fails on enter | Warning logged; mode still active; exit still restores |
| Widget hook fails on exit | Warning logged; mode still → NORMAL |
| window_manager import fails | Warning; mode enters without window effects |
| Partial transition (crash mid-enter) | Mode commits LAST → stays NORMAL |
| Controller shutdown while active | `reset_controller()` → `exit()` first |

## Keyboard accessibility

| Need | Status |
|---|---|
| Global exit shortcut | ❌ Not added — Escape conflicts with apps/menus |
| Menu navigation | ✅ Standard Tk Menu — arrow keys work |
| Focus indication | ✅ Existing window chrome |

**Rationale for no global shortcut:** `<Escape>` is used by
dialogs, menus, and apps. `<Control-Escape>` is not a standard
Windows shortcut but could conflict. The taskbar menu is the
safe, always-accessible exit path. A dedicated shortcut could
be added later via ShortcutManager if desired.

## Accessibility compliance

| Requirement | Status |
|---|---|
| Keyboard navigation | ✅ Taskbar menu is keyboard-navigable |
| Visible focus | ✅ Window chrome focus indicators unchanged |
| Sufficient contrast | ✅ No visual changes to text/colors |
| Reduced-motion | ✅ No animations added; instant transitions |
| Mode labels | ✅ Text labels ("Presentatiemodus", "Focusmodus") |
| Not color-only | ✅ Menu checkmark + text, not just color |
| Screen reader | ⚠️ Tk Menu labels are accessible; no custom widgets added |

## State communication

Mode state is communicated via:
1. **Visual:** maximized window (presentation), hidden widgets
2. **Menu:** ✓ checkmark on active mode
3. **Programmatic:** `pm.mode`, `pm.is_presentation`,
   `pm.is_focus`, `pm.notification_floor()`

**Not color-only** — the checkmark is a text symbol, and the
mode effects (maximized window, hidden widgets) are
structural, not just color.

## Safety invariants

1. `exit()` can ALWAYS be called — never raises, never traps.
2. Mode commits AFTER effects — crash mid-transition = NORMAL.
3. Windows are minimized/restored, NEVER closed.
4. Notifications are suppressed for toast only — never deleted.
5. User preferences are never modified.
6. Widget visibility is restored from snapshot.
