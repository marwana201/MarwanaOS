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

logger = get_logger("WindowManager")

OPEN_WINDOWS: dict[Any, dict[str, Any]] = {}
_taskbar: Any = None
_focused_window: Any = None
_pending_fullscreen = False


def request_fullscreen(flag: bool) -> None:
    """Ask the next registered window to start maximized (per-app opt-in)."""
    global _pending_fullscreen
    _pending_fullscreen = bool(flag)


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
    global _focused_window
    if _focused_window is window:
        _focused_window = None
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


# ---------------------------------------------------------------------------
# Custom window chrome: drag bar with min / max / close + edge resize
# ---------------------------------------------------------------------------

_CHROME_HEIGHT = 34
_RESIZE_EDGE = 5
_MIN_W, _MIN_H = 320, 200

# edges bitmask: 1=left 2=right 4=top 8=bottom
_CURSOR_MAP = {
    1: "left_side", 2: "right_side", 4: "top_side", 8: "bottom_side",
    5: "top_left_corner", 6: "top_right_corner",   # left+top, right+top
    9: "bottom_left_corner", 10: "bottom_right_corner",
}


def _chrome_edges(window: Any, x: int, y: int) -> int:
    x0, y0 = window.winfo_rootx(), window.winfo_rooty()
    x1, y1 = x0 + window.winfo_width(), y0 + window.winfo_height()
    edges = 0
    if x - x0 <= _RESIZE_EDGE:
        edges |= 1
    if x1 - x <= _RESIZE_EDGE:
        edges |= 2
    if y - y0 <= _RESIZE_EDGE:
        edges |= 4
    if y1 - y <= _RESIZE_EDGE:
        edges |= 8
    return edges


def _inside_button(widget: Any, stop: Any) -> bool:
    """True when ``widget`` lives inside a CTkButton (walk the master chain)."""
    while widget is not None and widget is not stop:
        if isinstance(widget, ctk.CTkButton):
            return True
        widget = getattr(widget, "master", None)
    return False


def _sync_chrome_max_button(window: Any) -> None:
    data = OPEN_WINDOWS.get(window)
    btn = data.get("chrome_max_btn") if data else None
    if btn is not None:
        try:
            btn.configure(text="❐" if data["maximized"] else "□")
        except Exception:
            pass


def _install_window_chrome(window: Any, title: str) -> None:
    """Replace native decorations with a slim MarwanaOS titlebar.

    Adds drag-to-move, minimize / maximize-restore / close buttons and
    manual edge resizing (overrideredirect removes native resize borders).
    """
    data = OPEN_WINDOWS.get(window)
    if data is None or data.get("chrome"):
        return
    try:
        from ui.design import (
            BG_ALT, BORDER, MUTED, PANEL_HOVER, TEXT, WARNING, DANGER,
            animated_hover, font,
        )
    except Exception:
        return
    data["chrome"] = True

    try:
        window.overrideredirect(True)
    except Exception:
        return

    bar = ctk.CTkFrame(window, fg_color=BG_ALT, height=_CHROME_HEIGHT,
                       corner_radius=0)
    slaves = window.pack_slaves()
    if slaves:
        try:
            bar.pack(side="top", fill="x", before=slaves[0])
        except Exception:
            bar.pack(side="top", fill="x")
    else:
        bar.pack(side="top", fill="x")

    drag_zone = {"x": 0, "y": 0, "active": False}

    def _bar_rect():
        # The window-level <ButtonPress-1> binding can outlive the bar
        # (window rebuild / close in progress) — a destroyed widget raises
        # TclError "bad window path name", so treat it as "no bar".
        try:
            return (bar.winfo_rootx(), bar.winfo_rooty(),
                    bar.winfo_rootx() + bar.winfo_width(),
                    bar.winfo_rooty() + bar.winfo_height())
        except Exception:
            return None

    def _in_bar(px, py):
        rect = _bar_rect()
        return (rect is not None
                and rect[0] <= px <= rect[2] and rect[1] <= py <= rect[3])

    def _drag_start(event):
        try:
            if data.get("maximized"):
                return
            if not _in_bar(event.x_root, event.y_root):
                return
            if _inside_button(getattr(event, "widget", None), window):
                return
            drag_zone.update(x=event.x_root - window.winfo_x(),
                             y=event.y_root - window.winfo_y(), active=True)
        except Exception:
            drag_zone["active"] = False

    def _drag_move(event):
        if drag_zone["active"] and not data.get("maximized"):
            try:
                window.geometry(
                    f"+{event.x_root - drag_zone['x']}+{event.y_root - drag_zone['y']}")
            except Exception:
                pass

    def _drag_end(_event=None):
        drag_zone["active"] = False

    window.bind("<ButtonPress-1>", _drag_start, add="+")
    window.bind("<B1-Motion>", _drag_move, add="+")
    window.bind("<ButtonRelease-1>", _drag_end, add="+")
    bar.bind("<Double-Button-1>", lambda _e: _toggle_maximize(window), add="+")

    ctk.CTkLabel(
        bar, text=f"◈  {title}", font=font("micro", "bold", mono=True),
        text_color=MUTED,
    ).pack(side="left", padx=(10, 0))

    controls = ctk.CTkFrame(bar, fg_color="transparent")
    controls.pack(side="right", padx=(0, 6), pady=5)

    def _chrome_button(text, command, hover):
        btn = ctk.CTkButton(
            controls, text=text, width=42, height=24, corner_radius=6,
            fg_color="transparent", hover_color=hover,
            text_color=MUTED, font=font("small", "bold"),
            command=command,
        )
        btn.pack(side="left", padx=1)
        return btn

    _chrome_button("–", lambda: minimize_window(window), PANEL_HOVER)
    max_btn = _chrome_button("□", lambda: _toggle_maximize(window), PANEL_HOVER)
    data["chrome_max_btn"] = max_btn
    close_btn = _chrome_button("×", lambda: close_managed_window(window), "#5A2B36")
    close_btn.configure(text_color="#FF6B6B")
    try:
        animated_hover(close_btn, "transparent", "#5A2B36")
    except Exception:
        pass

    # --- Manual edge resize (overrideredirect removed native borders) ---
    resize = {"active": False, "edges": 0, "x": 0, "y": 0, "geom": None}

    def _resizable():
        return (not data.get("maximized")
                and data.get("snap_position", SnapPosition.NONE) == SnapPosition.NONE)

    def _parse_geom():
        # "WxH+X+Y" -> (x, y, w, h)
        parts = window.geometry().replace("x", " ").replace("+", " ").split()
        return int(parts[2]), int(parts[3]), int(parts[0]), int(parts[1])

    def _on_motion(event):
        try:
            if not _resizable():
                window.configure(cursor="arrow")
                return
            edges = _chrome_edges(window, event.x_root, event.y_root)
            window.configure(cursor=_CURSOR_MAP.get(edges, "arrow"))
        except Exception:
            pass

    def _resize_start(event):
        try:
            if event.num != 1 or not _resizable():
                return
            edges = _chrome_edges(window, event.x_root, event.y_root)
            if not edges:
                return
            if _inside_button(getattr(event, "widget", None), window):
                return
            resize.update(active=True, edges=edges, x=event.x_root,
                          y=event.y_root, geom=_parse_geom())
        except Exception:
            resize["active"] = False

    def _resize_move(event):
        if not resize["active"]:
            return
        edges = resize["edges"]
        gx, gy, gw, gh = resize["geom"]
        x, y, w, h = gx, gy, gw, gh
        dx, dy = event.x_root - resize["x"], event.y_root - resize["y"]
        if edges & 2:
            w = max(_MIN_W, gw + dx)
        if edges & 1:
            w = max(_MIN_W, gw - dx)
            x = gx + gw - w
        if edges & 8:
            h = max(_MIN_H, gh + dy)
        if edges & 4:
            h = max(_MIN_H, gh - dy)
            y = gy + gh - h
        try:
            window.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

    def _resize_end(_event=None):
        resize["active"] = False

    window.bind("<Motion>", _on_motion, add="+")
    window.bind("<ButtonPress-1>", _resize_start, add="+")
    window.bind("<B1-Motion>", _resize_move, add="+")
    window.bind("<ButtonRelease-1>", _resize_end, add="+")


def _toggle_maximize(window: Any) -> None:
    if window not in OPEN_WINDOWS or not _window_alive(window):
        return
    if OPEN_WINDOWS[window]["maximized"]:
        restore_window_geometry(window)
    else:
        maximize_window(window)
    _sync_chrome_max_button(window)


# ---------------------------------------------------------------------------
# In-window switcher bar: HOME + buttons for every open window
# ---------------------------------------------------------------------------

def _install_window_switcher(window: Any) -> None:
    """Slim bottom bar inside every managed window for quick switching."""
    data = OPEN_WINDOWS.get(window)
    if data is None or data.get("switcher"):
        return
    try:
        from ui.design import BG_DEEPEST, BORDER
    except Exception:
        return
    outer = ctk.CTkFrame(window, fg_color=BORDER, height=33, corner_radius=0)
    inner = ctk.CTkFrame(outer, fg_color=BG_DEEPEST, height=32, corner_radius=0)
    inner.pack(side="bottom", fill="x")  # leaves a 1px line on top
    row = ctk.CTkFrame(inner, fg_color="transparent")
    row.pack(side="left", fill="x", expand=True, padx=6, pady=3)
    outer.pack(side="bottom", fill="x")
    data["switcher_outer"] = outer
    data["switcher_row"] = row


def _active_window() -> Any | None:
    """Focused window, or first non-minimized as fallback (mirrors taskbar)."""
    candidates = [w for w in OPEN_WINDOWS
                  if _window_alive(w) and not OPEN_WINDOWS[w]["minimized"]]
    if _focused_window in candidates:
        return _focused_window
    return candidates[0] if candidates else None


def _activate_window(window: Any) -> None:
    """Bring a managed window forward (restore first when minimized)."""
    if window not in OPEN_WINDOWS or not _window_alive(window):
        return
    if OPEN_WINDOWS[window]["minimized"]:
        restore_window(window)
    else:
        _bring_to_front(window)
        update_taskbar()


def go_home() -> None:
    """Minimize every open window so the desktop is fully visible."""
    for window in list(OPEN_WINDOWS):
        if _window_alive(window) and not OPEN_WINDOWS[window]["minimized"]:
            minimize_window(window)


def _refresh_switchers() -> None:
    """Rebuild the window buttons inside every in-app switcher bar."""
    try:
        from ui.design import (
            BORDER, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, TEXT, font,
        )
    except Exception:
        return
    active = _active_window()
    for window, data in OPEN_WINDOWS.items():
        row = data.get("switcher_row")
        if row is None or not _window_alive(window):
            continue
        try:
            for child in row.winfo_children():
                child.destroy()
        except Exception:
            continue

        ctk.CTkButton(
            row, text="⌂  HOME", width=78, height=24, corner_radius=7,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_HOVER,
            border_width=1, border_color=BORDER,
            text_color=TEXT, font=font("micro", "bold"),
            command=go_home,
        ).pack(side="left", padx=(0, 6))

        for other, other_data in OPEN_WINDOWS.items():
            if not _window_alive(other):
                continue
            is_active = other is active
            ctk.CTkButton(
                row,
                text=other_data["title"][:18],
                width=118, height=24, corner_radius=7,
                fg_color=PANEL_ACTIVE if is_active else PANEL,
                hover_color=PANEL_HOVER,
                border_width=1,
                border_color=BORDER,
                text_color=TEXT if is_active else MUTED,
                font=font("micro", "bold" if is_active else None),
                command=lambda w=other: _activate_window(w),
            ).pack(side="left", padx=2)


def register_window(window: Any, title: str) -> None:
    """Register an application window with the Window Management Engine."""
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

    _install_window_chrome(window, title)
    _install_window_switcher(window)

    global _pending_fullscreen
    want_fullscreen = _pending_fullscreen
    _pending_fullscreen = False
    if want_fullscreen:
        try:
            window.after_idle(lambda w=window: maximize_window(w))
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
        global _focused_window
        if _focused_window is window:
            return
        _focused_window = window
        event_bus.publish(
            WindowEvents.FOCUSED,
            data={"title": OPEN_WINDOWS.get(window, {}).get("title", "")},
            publisher="WindowManager",
        )
        update_taskbar()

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
    _sync_chrome_max_button(window)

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
    _sync_chrome_max_button(window)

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
    _sync_chrome_max_button(window)

    event_bus.publish(
        WindowEvents.RESTORED,
        data={"title": data["title"], "geometry": restored_geom},
        publisher="WindowManager",
    )
    update_taskbar()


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

    from ui.design import (
        ACCENT, BORDER, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, TEXT,
        animated_hover, font,
    )

    # The "active" tab is the focused window; fall back to the first
    # non-minimized window so exactly one tab always looks active.
    candidates = [w for w in OPEN_WINDOWS
                  if _window_alive(w) and not OPEN_WINDOWS[w]["minimized"]]
    active_window = (_focused_window if _focused_window in candidates
                     else (candidates[0] if candidates else None))

    for window, data in OPEN_WINDOWS.items():
        if not _window_alive(window):
            continue

        active = window is active_window
        normal = PANEL_ACTIVE if active else PANEL
        hover = "#28536F" if active else PANEL_HOVER
        button = ctk.CTkButton(
            taskbar,
            text=data["title"],
            width=150,
            height=38,
            corner_radius=8,
            fg_color=normal,
            # Neutralize the native instant hover; animated_hover owns it.
            hover_color=normal,
            border_width=1,
            border_color=ACCENT if active else BORDER,
            font=font("small", "bold" if active else None),
            text_color=TEXT if active else MUTED,
            command=lambda w=window: toggle_window(w),
        )
        animated_hover(button, normal, hover)
        button._marwana_window_button = True
        button.pack(side="left", padx=3, pady=11)
        data["taskbar_button"] = button

    _refresh_switchers()


def set_taskbar(widget: Any) -> None:
    """Attach the desktop taskbar widget."""
    globals()["_taskbar"] = widget
