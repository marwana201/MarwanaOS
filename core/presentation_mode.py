"""core.presentation_mode — desktop presentation/focus environments.

Headless mode authority for MarwanaOS Classroom UX Increment 3.3.
Layers over the existing desktop — no second window manager, no
parallel notification system, no new lesson state machine.

Three environments:

- ``NORMAL``        — standard desktop (unchanged).
- ``PRESENTATION``  — student-facing: target window maximized,
                      non-target windows optionally minimized,
                      desktop widgets hidden, notifications
                      suppressed to CRITICAL only.
- ``FOCUS``         — teacher-focused: windows untouched,
                      widgets optionally hidden, notifications
                      suppressed to HIGH+.

The controller snapshots window/widget state on entry and
restores it on exit. It never closes applications, never
discards workspace, and every transition is reversible.

Notification suppression is exposed via
``notification_floor()`` — the notification service consults it
before showing toasts. Notifications are NEVER deleted; they
still persist to history. Preferences are untouched.

UI integration is callback-based: the desktop passes
``widget_controller`` callables so this module stays headless
and testable without tkinter.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

try:
    from core.logger import get_logger
    _log = get_logger("presentation_mode")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("presentation_mode")


class DesktopMode(str, Enum):
    NORMAL = "normal"
    PRESENTATION = "presentation"
    FOCUS = "focus"


@dataclass(frozen=True)
class ModeResult:
    """Outcome of an enter/exit/toggle attempt."""
    ok: bool
    mode: str
    previous: str
    action: str
    reason: str = ""
    warnings: tuple[str, ...] = ()


@dataclass
class _WindowSnapshot:
    """Per-window state captured on mode entry."""
    minimized: bool = False
    maximized: bool = False
    minimized_by_us: bool = False   # we minimized it → we restore it


class PresentationController:
    """Singleton-friendly mode controller.

    One instance per process is the intent (like the lesson
    controller), but the class is instantiable for tests.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._mode = DesktopMode.NORMAL
        self._window_snap: dict[Any, _WindowSnapshot] = {}
        self._widget_states: dict[str, bool] | None = None
        self._target_window: Any = None
        self._snap_target: Any = None
        # UI callbacks — set by the desktop on first use
        self._hide_widgets_cb: Callable[[], bool] | None = None
        self._show_widgets_cb: Callable[[], bool] | None = None
        self._hide_taskbar_cb: Callable[[], bool] | None = None
        self._show_taskbar_cb: Callable[[], bool] | None = None

    # ---------------------------------------------------------------
    # State queries
    # ---------------------------------------------------------------

    @property
    def mode(self) -> DesktopMode:
        with self._lock:
            return self._mode

    @property
    def is_presentation(self) -> bool:
        return self.mode == DesktopMode.PRESENTATION

    @property
    def is_focus(self) -> bool:
        return self.mode == DesktopMode.FOCUS

    @property
    def is_active(self) -> bool:
        return self.mode != DesktopMode.NORMAL

    @property
    def target_window(self):
        with self._lock:
            return self._target_window

    def notification_floor(self) -> str:
        """Minimum priority that may show a toast in this mode.

        Returns a NotificationPriority value string:
        - NORMAL       → "low"   (existing behavior)
        - FOCUS        → "high"  (suppress low+normal)
        - PRESENTATION → "critical" (suppress everything but critical)
        """
        if self._mode == DesktopMode.PRESENTATION:
            return "critical"
        if self._mode == DesktopMode.FOCUS:
            return "high"
        return "low"

    # ---------------------------------------------------------------
    # UI callback registration (desktop wires these once)
    # ---------------------------------------------------------------

    def set_widget_hooks(self, hide: Callable[[], bool] | None,
                         show: Callable[[], bool] | None) -> None:
        self._hide_widgets_cb = hide
        self._show_widgets_cb = show

    def set_taskbar_hooks(self, hide: Callable[[], bool] | None,
                          show: Callable[[], bool] | None) -> None:
        self._hide_taskbar_cb = hide
        self._show_taskbar_cb = show

    # ---------------------------------------------------------------
    # Transitions
    # ---------------------------------------------------------------

    def enter(self, mode: DesktopMode | str,
              target_window: Any = None,
              *,
              minimize_others: bool = False,
              hide_widgets: bool = True,
              hide_taskbar: bool = False) -> ModeResult:
        """Enter PRESENTATION or FOCUS mode.

        ``target_window`` — the window to maximize in PRESENTATION.
        ``minimize_others`` — minimize all other managed windows
            (default False: z-order already keeps target on top;
            minimizing is opt-in for beamers that show the whole
            desktop).
        ``hide_widgets`` — hide desktop widgets (default True).
        ``hide_taskbar`` — hide taskbar (default False; the
            acrylic twin makes this risky, so opt-in only).
        """
        try:
            mode = DesktopMode(mode)
        except (ValueError, TypeError):
            return ModeResult(False, str(mode), self._mode.value,
                              "enter", f"unknown mode {mode!r}")
        if mode == DesktopMode.NORMAL:
            return self.exit(action="enter-normal")

        with self._lock:
            prev = self._mode
            if prev == mode:
                return ModeResult(True, mode.value, prev.value,
                                  "enter", "already in mode")
            if prev != DesktopMode.NORMAL:
                # Switch modes: exit first, then enter
                self._exit_locked()

            warnings: list[str] = []
            self._snapshot_windows(target_window)
            self._window_snap = self._window_snap  # keep for exit

            if mode == DesktopMode.PRESENTATION:
                self._enter_presentation(
                    target_window, minimize_others,
                    hide_widgets, hide_taskbar, warnings)
            else:
                self._enter_focus(hide_widgets, warnings)

            self._mode = mode
            self._target_window = target_window
            return ModeResult(
                True, mode.value, prev.value, "enter",
                warnings=tuple(warnings))

    def exit(self, *, action: str = "exit") -> ModeResult:
        """Return to NORMAL desktop. Always safe to call."""
        with self._lock:
            prev = self._mode
            if prev == DesktopMode.NORMAL:
                return ModeResult(True, "normal", "normal",
                                  action, "already normal")
            self._exit_locked()
            return ModeResult(True, "normal", prev.value, action)

    def toggle(self, mode: DesktopMode | str, **kwargs) -> ModeResult:
        """Enter ``mode`` or exit if already in it."""
        try:
            mode = DesktopMode(mode)
        except (ValueError, TypeError):
            return ModeResult(False, str(mode), self._mode.value,
                              "toggle", f"unknown mode {mode!r}")
        if self._mode == mode:
            return self.exit(action="toggle-off")
        return self.enter(mode, **kwargs)

    # ---------------------------------------------------------------
    # Internals — called under _lock
    # ---------------------------------------------------------------

    def _snapshot_windows(self, target: Any) -> None:
        """Capture managed-window states before we touch them."""
        try:
            from core.window_manager import OPEN_WINDOWS, _window_alive
        except Exception:
            return
        snap: dict[Any, _WindowSnapshot] = {}
        for win, data in list(OPEN_WINDOWS.items()):
            if not _window_alive(win):
                continue
            snap[win] = _WindowSnapshot(
                minimized=bool(data.get("minimized")),
                maximized=bool(data.get("maximized")))
        self._window_snap = snap
        self._snap_target = target

    def _enter_presentation(self, target, minimize_others,
                            hide_widgets, hide_taskbar,
                            warnings: list[str]) -> None:
        try:
            from core.window_manager import (
                OPEN_WINDOWS, _window_alive, _activate_window,
                maximize_window, minimize_window)
        except Exception as e:
            warnings.append(f"window_manager unavailable: {e}")
            return

        # Maximize + focus the target window
        if target is not None and _window_alive(target):
            try:
                maximize_window(target)
                _activate_window(target)
            except Exception as e:
                warnings.append(f"maximize target failed: {e}")

        # Optionally minimize non-target windows
        if minimize_others:
            for win in list(OPEN_WINDOWS.keys()):
                if win is target or not _window_alive(win):
                    continue
                data = OPEN_WINDOWS.get(win)
                if data and not data.get("minimized"):
                    try:
                        minimize_window(win)
                        if win in self._window_snap:
                            self._window_snap[win].minimized_by_us = True
                    except Exception as e:
                        warnings.append(f"minimize {win} failed: {e}")

        self._apply_widget_visibility(False, hide_widgets, warnings)
        self._apply_taskbar_visibility(False, hide_taskbar, warnings)

    def _enter_focus(self, hide_widgets, warnings: list[str]) -> None:
        # Focus mode: windows stay as they are — the teacher works
        # with multiple apps. Only chrome + notifications change.
        self._apply_widget_visibility(False, hide_widgets, warnings)
        # Taskbar stays — teacher needs window switching.

    def _exit_locked(self) -> None:
        """Restore everything we changed. Runs under _lock."""
        # 1. Restore windows we minimized
        try:
            from core.window_manager import (
                OPEN_WINDOWS, _window_alive, restore_window,
                restore_window_geometry)
            for win, snap in list(self._window_snap.items()):
                if not _window_alive(win):
                    continue
                if snap.minimized_by_us:
                    try:
                        restore_window(win)
                    except Exception as e:
                        _log.debug("restore_window failed: %s", e)
                # Restore pre-maximize geometry if we maximized
                if snap.maximized is False and win is self._snap_target:
                    try:
                        restore_window_geometry(win)
                    except Exception:
                        pass
        except Exception as e:
            _log.debug("window restore failed: %s", e)

        self._window_snap = {}
        self._snap_target = None
        self._target_window = None

        # 2. Restore widgets + taskbar
        self._apply_widget_visibility(True, True, [])
        self._apply_taskbar_visibility(True, True, [])
        self._widget_states = None
        self._mode = DesktopMode.NORMAL

    def _apply_widget_visibility(self, show: bool,
                                 enabled: bool,
                                 warnings: list[str]) -> None:
        if not enabled:
            return
        cb = self._show_widgets_cb if show else self._hide_widgets_cb
        if cb is None:
            return
        try:
            cb()
        except Exception as e:
            warnings.append(f"widget {'show' if show else 'hide'} failed: {e}")

    def _apply_taskbar_visibility(self, show: bool,
                                  enabled: bool,
                                  warnings: list[str]) -> None:
        if not enabled:
            return
        cb = self._show_taskbar_cb if show else self._hide_taskbar_cb
        if cb is None:
            return
        try:
            cb()
        except Exception as e:
            warnings.append(f"taskbar {'show' if show else 'hide'} failed: {e}")

    # ---------------------------------------------------------------
    # Widget state helpers (called by desktop callbacks)
    # ---------------------------------------------------------------

    def hide_all_widgets(self, instances: list[dict],
                         render=None) -> bool:
        """Hide every visible widget instance. Returns True if any
        were hidden. Stores prior visibility for restore."""
        try:
            from core.desktop_layout import set_widget_visible
        except Exception:
            return False
        hidden = False
        states: dict[str, bool] = {}
        for inst in instances:
            iid = inst.get("iid")
            if iid and inst.get("visible", True):
                states[iid] = True
                if set_widget_visible(instances, iid, False):
                    hidden = True
        if hidden:
            self._widget_states = states
            if render is not None:
                try:
                    render()
                except Exception:
                    pass
        return hidden

    def show_all_widgets(self, instances: list[dict],
                         render=None) -> bool:
        """Restore widgets hidden by ``hide_all_widgets``."""
        if self._widget_states is None:
            return False
        try:
            from core.desktop_layout import set_widget_visible
        except Exception:
            return False
        restored = False
        for iid in self._widget_states:
            if set_widget_visible(instances, iid, True):
                restored = True
        self._widget_states = None
        if restored and render is not None:
            try:
                render()
            except Exception:
                pass
        return restored


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_controller: PresentationController | None = None
_controller_lock = threading.Lock()


def get_controller() -> PresentationController:
    """Process-wide PresentationController (lazy singleton)."""
    global _controller
    if _controller is None:
        with _controller_lock:
            if _controller is None:
                _controller = PresentationController()
    return _controller


def reset_controller() -> None:
    """Test helper: drop the singleton."""
    global _controller
    with _controller_lock:
        if _controller is not None:
            try:
                _controller.exit()
            except Exception:
                pass
        _controller = None


__all__ = [
    "DesktopMode", "ModeResult", "PresentationController",
    "get_controller", "reset_controller",
]
