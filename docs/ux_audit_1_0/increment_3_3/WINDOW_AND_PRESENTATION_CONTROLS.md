# WINDOW & PRESENTATION CONTROLS

**Fase D — window management integratie.**

## Window management during modes

### PRESENTATION

| Control | Mechanism | Effect |
|---|---|---|
| Target window | `maximize_window(target)` + `_activate_window(target)` | Work-area maximize + focus |
| Other windows | z-order natural (target on top) | Hidden behind maximized target |
| `minimize_others=True` (opt-in) | `minimize_window(win)` per non-target | True hide — beamer-safe |
| Window switching | Alt+Tab / taskbar / overview | Still works |
| Exit | Taskbar menu → "Kaart af" | `exit()` → restore |

**Default `minimize_others=False`** — z-order is sufficient for
most cases; minimizing is opt-in for projectors that show the
full desktop including taskbar area.

### FOCUS

| Control | Mechanism | Effect |
|---|---|---|
| Windows | Unchanged | Teacher multitasks freely |
| Widgets | Hidden (optional) | Less visual noise |
| Taskbar | Visible | Full window switching |
| Notifications | Floor=HIGH | Fewer interruptions |

## Application visibility — accidental exposure prevention

**Problem:** during presentation, unrelated windows could
appear in front of lesson content.

**Solution layers:**

1. **Maximized target** — work-area maximize covers most of
   screen; other windows are behind it in z-order.
2. **`minimize_others` opt-in** — for beamers showing full
   desktop, minimizes all non-target windows.
3. **Notification floor=CRITICAL** — no toast overlays.
4. **Widgets hidden** — desktop icons/widgets don't show
   through.
5. **Taskbar stays** — teacher can still switch if needed;
   this is intentional (teacher control > absolute lockdown).

**What is NOT done:**
- No forced fullscreen (window chrome stays — teacher can
  still drag/close).
- No window pinning/always-on-top tricks.
- No app killing — all apps keep running.

## Window snapshot & restore

```python
_snapshot_windows(target):
    for win in OPEN_WINDOWS:
        snap[win] = {minimized, maximized}

_exit_locked():
    for win, snap in _window_snap:
        if snap.minimized_by_us: restore_window(win)
        if snap.maximized is False and win is target:
            restore_window_geometry(win)
```

**Safety:** dead windows skipped; restore failures logged not
raised; apps never closed.

## Teacher controls during modes

| Need | Control |
|---|---|
| Exit presentation | Taskbar right-click → "Kaart af — normale bureaublad" |
| Switch apps | Taskbar click / Alt+Tab / Win+Tab overview |
| Adjust window | Window chrome (drag, min/max/close) |
| Notifications | Ctrl+N notification center (still accessible) |
| Start Menu | Taskbar Start button / Win key |

**No floating toolbar** — existing taskbar menu is the control
surface. No second window overview. No new Start Menu.

## Edge cases

| Case | Behavior |
|---|---|
| Target window closes mid-presentation | `_window_alive` check on exit skips it; mode stays until manual exit |
| No target window (desktop only) | `target=None` → no maximize; widgets still hidden; notifications suppressed |
| All windows minimized | `_active_window` returns None → target=None → safe |
| Enter with no windows | Snapshot empty → exit restores nothing → safe |
