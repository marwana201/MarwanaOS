"""Shared Tk lifecycle helpers for Connected windows.

Tk ``after`` events are interpreter-level: they still fire after the
toplevel they were scheduled on has been destroyed, and scheduling on a
dead widget raises ``TclError``. Every Connected window therefore needs
the same two guards:

* schedule-time — don't call ``after`` on a dead window;
* fire-time — don't run the callback when the window died in between
  (the race S4 reproduced as ``TclError: bad window path name``).

``post``/``later`` implement both in one place so windows stop growing
ad-hoc ``winfo_exists`` wrappers. Window-specific state (``_closed``
flags, stream tokens, generation counters) stays in the window — this
module only answers "is this widget still alive?" and "deliver this
callback only while it is".
"""

from __future__ import annotations

from typing import Any, Callable


def alive(widget: Any) -> bool:
    """True while ``widget`` (or its toplevel) still exists."""
    try:
        return bool(widget is not None and widget.winfo_exists())
    except Exception:
        return False


def post(window: Any, fn: Callable[..., Any], *args: Any) -> bool:
    """Run ``fn(*args)`` on the Tk thread, only if ``window`` survives.

    Returns False when the callback could not be scheduled at all
    (dead window). A callback scheduled while the window was alive is
    skipped at fire time if the window has since been destroyed.
    """
    if not alive(window):
        return False

    def _guarded(*a: Any) -> None:
        if alive(window):
            fn(*a)

    try:
        window.after(0, _guarded, *args)
    except Exception:
        return False
    return True


def later(window: Any, ms: int, fn: Callable[..., Any],
          *args: Any) -> bool:
    """``post`` with a delay — same fire-time liveness guarantee."""
    if not alive(window):
        return False

    def _guarded(*a: Any) -> None:
        if alive(window):
            fn(*a)

    try:
        window.after(ms, _guarded, *args)
    except Exception:
        return False
    return True
