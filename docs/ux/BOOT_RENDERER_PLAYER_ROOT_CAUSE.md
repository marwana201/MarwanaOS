# Boot Renderer Player Lifecycle — Root Cause

Date: 2026-11-27 · FIXED

## Root cause
`BootRenderer.cleanup()` set `self.player = None` but left the
`<Configure>` binding active. Tkinter delivers Configure events that
were already queued (window resize during/after shutdown) →
`_on_configure` → `self.player.is_valid` → AttributeError.
`draw()` had the same unguarded access at the frame-fetch path.

## Why player could be None
Only via `cleanup()` (the sole place assigning None). The binding was
never removed, so post-cleanup Configure events reached dead state.
Not an init-order bug — player is created in `__init__` before the
bind.

## Fix (ui/boot_renderer.py)
- `_configure_funcid` stores the bind funcid; `cleanup()` unbinds
  `<Configure>` (guarded by `winfo_exists`) before releasing player.
- `_player_is_valid()` helper guards both `_on_configure` and `draw`.
- `cleanup()` idempotent; `player.stop()` wrapped defensively.
