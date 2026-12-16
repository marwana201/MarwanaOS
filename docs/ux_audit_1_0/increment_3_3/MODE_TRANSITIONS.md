# MODE TRANSITIONS & SESSION SAFETY

**Fase C — veilige overgangen.**

## Transition model

```
NORMAL ──enter(presentation)──→ PRESENTATION
NORMAL ──enter(focus)────────→ FOCUS
PRESENTATION ──enter(focus)──→ FOCUS   (exit+enter intern)
FOCUS ──enter(presentation)──→ PRESENTATION
ANY ──exit()─────────────────→ NORMAL
ANY ──toggle(mode)───────────→ mode of NORMAL
```

## Guarantees (BEWEZEN via tests)

| Guarantee | Implementation | Test |
|---|---|---|
| Reversible | `exit()` always → NORMAL | test_exit_returns_normal |
| Idempotent enter | same mode → "already in mode" | test_enter_same_mode_idempotent |
| Idempotent exit | NORMAL → "already normal" | test_exit_when_normal_idempotent |
| Toggle | enter if different, exit if same | test_toggle_enter_exit |
| Mode switch | exit_locked() then enter | test_switch_modes |
| Invalid rejected | unknown mode → success=False | test_invalid_mode_rejected |
| enter("normal") | delegates to exit | test_enter_normal_exits |

## Workspace preservation

### Window snapshot (`_snapshot_windows`)
- Captures ALL `OPEN_WINDOWS` states on entry:
  `minimized`, `maximized` per window.
- `_snap_target` remembers which window was target.

### Restore (`_exit_locked`)
- `minimized_by_us` windows → `restore_window()`
- Target window that wasn't maximized → `restore_window_geometry()`
- Dead windows skipped (`_window_alive` check)
- Widget states restored via `show_all_widgets`
- Taskbar restored via `show_taskbar` hook

### What is NOT preserved (documented)
- Window z-order/focus — OS-level, not restorable
- Scroll positions, app internals — out of scope
- Applications are NEVER closed — only minimized/restored

## Session safety

| Scenario | Behavior |
|---|---|
| Mode active + lesson ends | Mode persists (independent); teacher exits manually |
| Lesson ACTIVE + enter presentation | Works — mode is desktop-level |
| Lesson PAUSED + enter focus | Works — no conflict |
| Controller shutdown | `reset_controller()` calls `exit()` first |
| App crash mid-mode | In-memory state lost → NORMAL on restart |
| Partial init failure | Widget/taskbar hook failures → warnings, not fatal |

## Failure recovery

| Failure | Behavior |
|---|---|
| window_manager import fails | warnings appended, mode still enters |
| maximize_window fails | warning, other effects continue |
| minimize_window fails | warning per-window, continues |
| widget hide fails | warning, mode still enters |
| widget show fails on exit | warning, state still NORMAL |
| exit() with dead windows | skipped via `_window_alive` |

## Thread safety

- Single `threading.RLock` guards mode + snapshots.
- `_exit_locked` runs under lock — atomic restore.
- Window operations are best-effort (warnings, not exceptions).
- Notification floor reads `_mode` — set under lock.

## Ordering guarantee

```
enter():
  1. validate mode
  2. if switching: _exit_locked() (restore previous)
  3. _snapshot_windows() (capture current state)
  4. apply mode effects (maximize/minimize/widgets/taskbar)
  5. self._mode = mode (commit LAST)

exit():
  1. _exit_locked() (restore windows/widgets/taskbar)
  2. self._mode = NORMAL (commit LAST)
```

Mode is committed AFTER effects — a mid-transition crash leaves
mode=NORMAL (safe default) rather than a half-applied mode.
