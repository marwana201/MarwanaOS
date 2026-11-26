"""Central Window Management Engine for MarwanaOS.
Responsible for:
- Window lifecycle tracking (register, minimize, restore, focus, close)
- Snap layouts: Left (50%), Right (50%), Quadrants (TL, TR, BL, BR)
- Maximize and restore to original geometry
- Per-monitor and work-area awareness respecting taskbar and screen bounds
- Keyboard shortcuts for productivity (Alt+Left/Right/Up/Down and Alt+Shift quadrants)
- Event Bus integration for window state notifications
"""

from __future__ import annotations

import enum
from tkinter import TclError
from typing import Any

import customtkinter as ctk

from core.config import load_config
from core.display_geometry import primary_monitor_geometry
from core.event_bus import event_bus
from core.event_catalog import WindowEvents
from core.logger import get_logger
from ui.animation_engine import AnimationEngine
from ui.focus import safe_focus
from ui.motion import fade_in as _motion_fade_in

logger = get_logger("WindowManager")

OPEN_WINDOWS: dict[Any, dict[str, Any]] = {}
_taskbar: Any = None
_active_window: Any = None


def _window_alive(window: Any) -> bool:
    """Return True only while the Tk window path still exists.

    ``winfo_exists()`` itself is safe on destroyed widgets, but other Tk
    calls (``withdraw``, ``geometry``, ...) raise ``TclError`` with
    "bad window path name" once the underlying window is gone.
    """
    try:
        return bool(window.winfo_exists())
    except TclError:
        return False


def _discard_window(window: Any) -> None:
    """Remove a destroyed window from the registry and release its resources."""
    info = OPEN_WINDOWS.pop(window, None)
    if info is None:
        return
    if info.get("focus_job"):
        try:
            window.after_cancel(info["focus_job"])
        except TclError:
            pass
    info["animation"].shutdown()
    button = info.get("taskbar_button")
    if button is not None:
        try:
            button.destroy()
        except TclError:
            pass
    event_bus.publish(
        WindowEvents.CLOSED,
        data={"title": info["title"]},
        publisher="WindowManager",
    )


class SnapPosition(enum.Enum):
    NONE = "none"
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"
    TOP_LEFT = "top_left"
    TOP_RIGHT = "top_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_RIGHT = "bottom_right"


def get_work_area(window: Any) -> tuple[int, int, int, int]:
    """Return (left, top, width, height) of the usable screen work area in Tk/CustomTkinter units.
    Converts physical Windows pixel dimensions to Tk logical coordinates via window scaling.
    """
    scale = 1.0
    if hasattr(window, "_get_window_scaling"):
        try:
            scale = float(window._get_window_scaling()) or 1.0
        except Exception:
            scale = 1.0

    geom = primary_monitor_geometry(window)
    phys_left = geom.work_left if geom.work_left is not None else geom.left
    phys_top = geom.work_top if geom.work_top is not None else geom.top

    left = int(round(phys_left / scale))
    top = int(round(phys_top / scale))
    width = int(round(geom.work_width / scale))
    height = int(round(geom.work_height / scale))

    # Reserve 60 logical pixels for bottom taskbar
    taskbar_height = 60
    if height > 200:
        height -= taskbar_height

    return left, top, max(400, width), max(300, height)


def register_window(window: Any, title: str) -> None:
    """Register an application window with the Window Management Engine."""
    global _active_window

    animation = AnimationEngine(window, lambda: load_config().get("motion", {}))

    initial_geom = window.geometry()
    OPEN_WINDOWS[window] = {
        "title": title,
        "minimized": False,
        "maximized": False,
        "snap_position": SnapPosition.NONE,
        "previous_geometry": initial_geom,
        "taskbar_button": None,
        "animation": animation,
        "focus_job": None,
    }

    # Subtle fade-in on first map — every registered app window gets the
    # same calm entrance. Respects the user's motion settings.
    try:
        window.after_idle(lambda w=window: _motion_fade_in(w, steps=8, step_ms=22))
    except Exception:
        pass

    def _sync_initial_geometry() -> None:
        if window not in OPEN_WINDOWS:
            return
        try:
            geom = window.geometry()
        except TclError:
            _discard_window(window)
            return
        # If previous_geometry was the uninitialized 160x160 default, update it
        if OPEN_WINDOWS[window]["previous_geometry"].startswith("160x160") and not geom.startswith("160x160"):
            OPEN_WINDOWS[window]["previous_geometry"] = geom

    try:
        window.after_idle(_sync_initial_geometry)
    except Exception:
        pass

    _active_window = window

    try:
        window.transient(window.master)
        window.deiconify()
        OPEN_WINDOWS[window]["focus_job"] = window.after_idle(lambda: _bring_to_front(window))
    except Exception:
        pass

    # Window fade-in animation
    try:
        window.attributes("-alpha", 0.0)
        animation.run("window-alpha", lambda p: window.attributes("-alpha", p))
    except Exception:
        pass

    window.protocol("WM_DELETE_WINDOW", lambda: close_managed_window(window))

    # Bind focus tracking and window management keyboard shortcuts
    _bind_window_controls(window)

    # Publish lifecycle event
    event_bus.publish(
        WindowEvents.CREATED,
        data={"title": title, "geometry": window.geometry()},
        publisher="WindowManager",
    )

    update_taskbar()


def _bind_window_controls(window: Any) -> None:
    """Bind focus and snap hotkeys to the window."""
    def _on_focus_in(_event: Any) -> None:
        global _active_window
        _active_window = window
        event_bus.publish(
            WindowEvents.FOCUSED,
            data={"title": OPEN_WINDOWS.get(window, {}).get("title", "")},
            publisher="WindowManager",
        )

    window.bind("<FocusIn>", _on_focus_in, add="+")

    # Keyboard Snapping Shortcuts (Alt + Arrows and Alt + Shift + Arrows)
    window.bind("<Alt-Left>", lambda _e: (snap_window(window, SnapPosition.LEFT), "break"))
    window.bind("<Alt-Right>", lambda _e: (snap_window(window, SnapPosition.RIGHT), "break"))
    window.bind("<Alt-Up>", lambda _e: (maximize_or_snap_top(window), "break"))
    window.bind("<Alt-Down>", lambda _e: (restore_or_minimize(window), "break"))

    # Quadrant hotkeys (Alt + Shift + Arrows)
    window.bind("<Alt-Shift-Left>", lambda _e: (snap_window(window, SnapPosition.TOP_LEFT), "break"))
    window.bind("<Alt-Shift-Right>", lambda _e: (snap_window(window, SnapPosition.TOP_RIGHT), "break"))
    window.bind("<Alt-Shift-Down>", lambda _e: (snap_window(window, SnapPosition.BOTTOM_LEFT), "break"))
    window.bind("<Alt-Shift-Up>", lambda _e: (snap_window(window, SnapPosition.BOTTOM_RIGHT), "break"))


def _bring_to_front(window: Any) -> None:
    if window in OPEN_WINDOWS and _window_alive(window):
        try:
            window.lift()
            safe_focus(window, force=True)
        except Exception:
            pass


def get_active_window() -> Any | None:
    """Return currently focused managed window."""
    global _active_window
    if _active_window in OPEN_WINDOWS and _window_alive(_active_window):
        return _active_window
    for w in OPEN_WINDOWS:
        if _window_alive(w):
            return w
    return None


def snap_window(window: Any, position: SnapPosition) -> None:
    """Snap a window to a defined screen region (half or quadrant)."""
    if window not in OPEN_WINDOWS or not _window_alive(window):
        return

    data = OPEN_WINDOWS[window]

    # Save original restored geometry before first snap or maximize
    if data["snap_position"] == SnapPosition.NONE and not data["maximized"]:
        current_geom = window.geometry()
        # Avoid storing transient 160x160 default if window has actual dimension
        if not current_geom.startswith("160x160"):
            data["previous_geometry"] = current_geom

    left, top, width, height = get_work_area(window)
    half_w = width // 2
    half_h = height // 2

    if position == SnapPosition.LEFT:
        x, y, w, h = left, top, half_w, height
    elif position == SnapPosition.RIGHT:
        x, y, w, h = left + half_w, top, half_w, height
    elif position == SnapPosition.TOP_LEFT:
        x, y, w, h = left, top, half_w, half_h
    elif position == SnapPosition.TOP_RIGHT:
        x, y, w, h = left + half_w, top, half_w, half_h
    elif position == SnapPosition.BOTTOM_LEFT:
        x, y, w, h = left, top + half_h, half_w, half_h
    elif position == SnapPosition.BOTTOM_RIGHT:
        x, y, w, h = left + half_w, top + half_h, half_w, half_h
    elif position == SnapPosition.TOP:
        x, y, w, h = left, top, width, half_h
    elif position == SnapPosition.BOTTOM:
        x, y, w, h = left, top + half_h, width, half_h
    else:
        restore_window_geometry(window)
        return

    try:
        window.geometry(f"{w}x{h}+{x}+{y}")
    except TclError:
        _discard_window(window)
        update_taskbar()
        return
    data["snap_position"] = position
    data["maximized"] = False
    data["minimized"] = False

    logger.debug("Window '%s' snapped to %s (%dx%d+%d+%d)", data["title"], position.value, w, h, x, y)
    event_bus.publish(
        WindowEvents.SNAPPED,
        data={"title": data["title"], "position": position.value, "geometry": f"{w}x{h}+{x}+{y}"},
        publisher="WindowManager",
    )


def maximize_or_snap_top(window: Any) -> None:
    """If already snapped to top or maximized, toggle restore; otherwise maximize."""
    if window not in OPEN_WINDOWS:
        return
    data = OPEN_WINDOWS[window]
    if data["maximized"]:
        restore_window_geometry(window)
    else:
        maximize_window(window)


def restore_or_minimize(window: Any) -> None:
    """If snapped or maximized, restore; otherwise minimize."""
    if window not in OPEN_WINDOWS:
        return
    data = OPEN_WINDOWS[window]
    if data["maximized"] or data["snap_position"] != SnapPosition.NONE:
        restore_window_geometry(window)
    else:
        minimize_window(window)


def maximize_window(window: Any) -> None:
    """Maximize window to cover the complete work area."""
    if window not in OPEN_WINDOWS or not _window_alive(window):
        return

    data = OPEN_WINDOWS[window]
    if not data["maximized"]:
        current_geom = window.geometry()
        if not current_geom.startswith("160x160"):
            data["previous_geometry"] = current_geom

    left, top, width, height = get_work_area(window)
    try:
        window.geometry(f"{width}x{height}+{left}+{top}")
    except TclError:
        _discard_window(window)
        update_taskbar()
        return
    data["maximized"] = True
    data["snap_position"] = SnapPosition.NONE
    data["minimized"] = False

    event_bus.publish(
        WindowEvents.MAXIMIZED,
        data={"title": data["title"], "geometry": f"{width}x{height}+{left}+{top}"},
        publisher="WindowManager",
    )
    update_taskbar()


def restore_window_geometry(window: Any) -> None:
    """Restore window to its pre-snapped / pre-maximized dimensions."""
    if window not in OPEN_WINDOWS or not _window_alive(window):
        return

    data = OPEN_WINDOWS[window]
    prev_geom = data.get("previous_geometry")
    try:
        if prev_geom:
            window.geometry(prev_geom)
        restored_geom = window.geometry()
    except TclError:
        _discard_window(window)
        update_taskbar()
        return

    data["maximized"] = False
    data["snap_position"] = SnapPosition.NONE
    data["minimized"] = False

    event_bus.publish(
        WindowEvents.RESTORED,
        data={"title": data["title"], "geometry": restored_geom},
        publisher="WindowManager",
    )
    update_taskbar()


def toggle_maximize(window: Any, master: Any | None = None) -> None:
    """Toggle between maximized and restored states."""
    if window not in OPEN_WINDOWS:
        return
    data = OPEN_WINDOWS[window]
    if data["maximized"]:
        restore_window_geometry(window)
    else:
        maximize_window(window)


def close_managed_window(window: Any) -> None:
    """Close window with safe animation and deregistration."""
    if window not in OPEN_WINDOWS:
        return
    if not _window_alive(window):
        _discard_window(window)
        update_taskbar()
        return

    data = OPEN_WINDOWS[window]
    title = data["title"]

    def finish_close() -> None:
        if window not in OPEN_WINDOWS:
            return
        info = OPEN_WINDOWS.pop(window)
        if info.get("focus_job"):
            try:
                window.after_cancel(info["focus_job"])
            except Exception:
                pass
        info["animation"].shutdown()
        if info.get("taskbar_button") is not None:
            try:
                info["taskbar_button"].destroy()
            except Exception:
                pass
        try:
            window.destroy()
        except Exception:
            pass

        event_bus.publish(
            WindowEvents.CLOSED,
            data={"title": title},
            publisher="WindowManager",
        )
        update_taskbar()

    if load_config().get("motion", {}).get("enabled", True):
        try:
            data["animation"].run("window-close", lambda p: window.attributes("-alpha", 1 - p), finish_close)
            return
        except Exception:
            pass

    finish_close()


def minimize_window(window: Any) -> None:
    """Minimize window to taskbar."""
    if window not in OPEN_WINDOWS:
        return
    if not _window_alive(window):
        _discard_window(window)
        update_taskbar()
        return
    data = OPEN_WINDOWS[window]
    data["minimized"] = True
    try:
        window.withdraw()
    except TclError:
        _discard_window(window)
        update_taskbar()
        return
    event_bus.publish(
        WindowEvents.MINIMIZED,
        data={"title": data["title"]},
        publisher="WindowManager",
    )
    update_taskbar()


def restore_window(window: Any) -> None:
    """Restore a minimized window."""
    if window not in OPEN_WINDOWS:
        return
    if not _window_alive(window):
        _discard_window(window)
        update_taskbar()
        return
    data = OPEN_WINDOWS[window]
    data["minimized"] = False
    try:
        window.deiconify()
        window.lift()
    except TclError:
        _discard_window(window)
        update_taskbar()
        return
    safe_focus(window, force=True)
    update_taskbar()


def toggle_window(window: Any) -> None:
    """Toggle between minimized and active states from taskbar clicks."""
    if window not in OPEN_WINDOWS:
        return
    if not _window_alive(window):
        _discard_window(window)
        update_taskbar()
        return
    if OPEN_WINDOWS[window]["minimized"]:
        restore_window(window)
    else:
        minimize_window(window)


def update_taskbar() -> None:
    """Refresh active window tabs in the desktop taskbar."""
    taskbar = globals().get("_taskbar")
    if taskbar is None or not _window_alive(taskbar):
        return

    # Prune windows that were destroyed outside close_managed_window so
    # stale taskbar callbacks can never reach a dead Tk path again.
    for window in list(OPEN_WINDOWS):
        if not _window_alive(window):
            _discard_window(window)

    for widget in taskbar.winfo_children():
        if getattr(widget, "_marwana_window_button", False):
            widget.destroy()

    from ui.design import ACCENT, BORDER, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, TEXT, font

    for window, data in OPEN_WINDOWS.items():
        if not _window_alive(window):
            continue

        active = not data["minimized"]
        button = ctk.CTkButton(
            taskbar,
            text=data["title"],
            width=150,
            height=38,
            corner_radius=8,
            fg_color=PANEL_ACTIVE if active else PANEL,
            hover_color=PANEL_HOVER,
            border_width=1,
            border_color=ACCENT if active else BORDER,
            font=font("small", "bold" if active else None),
            text_color=TEXT if active else MUTED,
            command=lambda w=window: toggle_window(w),
        )
        button._marwana_window_button = True
        button.pack(side="left", padx=3, pady=11)
        data["taskbar_button"] = button


def set_taskbar(widget: Any) -> None:
    """Attach the desktop taskbar widget."""
    globals()["_taskbar"] = widget
