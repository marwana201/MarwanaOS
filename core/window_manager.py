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
    was_focused = _focused_window is window
    if was_focused:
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
    if was_focused:
        # _discard_window also runs from the toplevel's own <Destroy>
        # callback — defer the focus move until destruction completes.
        master = getattr(window, "master", None)
        try:
            if master is not None and master.winfo_exists():
                master.after_idle(lambda: _restore_desktop_focus(master))
        except Exception:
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


def clamp_geometry_to_work_area(window: Any, geom: str) -> str:
    """Clamp a ``WxH[+X+Y]`` geometry string into the work area.

    Returns the input unchanged when the window already fits — zero
    behaviour change on adequately sized screens. When the window
    exceeds the work area it is shrunk and (re)centred inside it; an
    explicit position that lands outside is pulled back inside.
    Same unit space as ``get_work_area`` / ``window.geometry()``.
    """
    try:
        import re
        m = re.match(r"^(\d+)x(\d+)([+-]\d+)?([+-]\d+)?$",
                     str(geom).strip())
        if not m:
            return geom
        w, h = int(m.group(1)), int(m.group(2))
        lx, ty, lw, lh = get_work_area(window)
        nw, nh = min(w, lw), min(h, lh)
        has_pos = m.group(3) is not None and m.group(4) is not None
        if has_pos:
            x = max(lx, min(int(m.group(3)), lx + lw - nw))
            y = max(ty, min(int(m.group(4)), ty + lh - nh))
            if (nw, nh, x, y) == (w, h, int(m.group(3)),
                                  int(m.group(4))):
                return geom
            return f"{nw}x{nh}+{x}+{y}"
        if nw == w and nh == h:
            return geom
        x = lx + max(0, (lw - nw) // 2)
        y = ty + max(0, (lh - nh) // 2)
        return f"{nw}x{nh}+{x}+{y}"
    except Exception:
        return geom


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


def _install_round_region(window: Any) -> None:
    """Round the real OS window via Win32 ``SetWindowRgn``.

    CTk's ``corner_radius`` only rounds the *drawn* surface — the
    toplevel itself stays rectangular and its dark background shows in
    the corners as ugly black wedges. ``SetWindowRgn`` clips the actual
    window so the corners are truly transparent. Re-applied (debounced
    via after_idle) on every <Configure> so resize / maximize / snap
    keep the region in sync with the physical pixel size.
    """
    state = {"job": None}

    def _apply():
        state["job"] = None
        try:
            from ui.glass import apply_round_region
            apply_round_region(window, radius=16)
        except Exception:
            pass

    def _schedule(_event=None):
        if state["job"] is None:
            try:
                state["job"] = window.after_idle(_apply)
            except Exception:
                pass

    _schedule()
    try:
        window.bind("<Configure>", _schedule, add="+")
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

    # Thin frame around the whole window: side strips first so they span
    # the full height/width, then top/bottom between them — a clean 2px
    # border that survives content re-renders (see clear_window_content).
    # Tinted ACCENT on the active window by _refresh_chrome_states().
    chrome_frame = []
    for pack_kw, size_kw in (
        ({"side": "left", "fill": "y"}, {"width": 2}),
        ({"side": "right", "fill": "y"}, {"width": 2}),
        ({"side": "top", "fill": "x"}, {"height": 2}),
        ({"side": "bottom", "fill": "x"}, {"height": 2}),
    ):
        strip = ctk.CTkFrame(window, fg_color=BORDER, corner_radius=0,
                             **size_kw)
        try:
            strip.pack(**pack_kw)
        except Exception:
            try:
                strip.destroy()
            except Exception:
                pass
            continue
        chrome_frame.append(strip)
    data["chrome_frame"] = chrome_frame

    bar = ctk.CTkFrame(window, fg_color=BG_ALT, height=_CHROME_HEIGHT,
                       corner_radius=0)
    data["chrome_bar"] = bar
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

    title_lbl = ctk.CTkLabel(
        bar, text=f"◈  {title}", font=font("micro", "bold", mono=True),
        text_color=MUTED,
    )
    title_lbl.pack(side="left", padx=(10, 0))
    data["chrome_title"] = title_lbl
    # Active-window affordance: a 2px accent rule on the titlebar's bottom
    # edge, toggled by _refresh_chrome_states(). Inactive = transparent.
    accent_line = ctk.CTkFrame(bar, fg_color="transparent", height=2)
    accent_line.pack(side="bottom", fill="x")
    data["chrome_accent"] = accent_line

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


def clear_window_content(window: Any) -> None:
    """Destroy every direct child EXCEPT the window-chrome widgets.

    Apps that re-render their whole UI (auth-gated windows, theme
    rebuilds) must use this instead of a plain
    ``for child in window.winfo_children(): child.destroy()`` — that
    also kills the titlebar (min/max/close), the frame border and the
    in-window switcher installed by ``register_window``.
    """
    data = OPEN_WINDOWS.get(window) or {}
    protected = set()
    for widget in [data.get("chrome_bar"), data.get("switcher_outer")]:
        if widget is not None:
            protected.add(str(getattr(widget, "_w", widget)))
    for widget in data.get("chrome_frame") or []:
        protected.add(str(getattr(widget, "_w", widget)))
    for child in window.winfo_children():
        if str(getattr(child, "_w", child)) in protected:
            continue
        try:
            child.destroy()
        except Exception:
            pass


def _toggle_maximize(window: Any) -> None:
    if window not in OPEN_WINDOWS or not _window_alive(window):
        return
    if OPEN_WINDOWS[window]["maximized"]:
        restore_window_geometry(window)
    else:
        maximize_window(window)
    _sync_chrome_max_button(window)


# ---------------------------------------------------------------------------
# Window switching lives in the desktop taskbar tabs + Window Overview —
# the old per-window bottom switcher bar was removed (duplicated UI).
# ---------------------------------------------------------------------------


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
    _install_round_region(window)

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
        # Small screens: geometry() still reports the 160x160
        # placeholder at register time — the requested size only
        # materialises after mapping. Now that it is real, shrink +
        # centre once when it exceeds the work area, so the titlebar
        # and close button can never open off-screen.
        if not geom.startswith("160x160") and not OPEN_WINDOWS[window]["maximized"]:
            clamped = clamp_geometry_to_work_area(window, geom)
            if clamped != geom:
                try:
                    window.geometry(clamped)
                    OPEN_WINDOWS[window]["previous_geometry"] = clamped
                except Exception:
                    pass

    try:
        window.after_idle(_sync_initial_geometry)
    except Exception:
        pass

    try:
        # Tk transient() + overrideredirect() (installed by the window
        # chrome above) makes the toplevel non-activatable on Windows:
        # clicks never give it the foreground, so no widget can receive
        # keyboard input. Win32 ownership (GWLP_HWNDPARENT) keeps the
        # same stay-above-the-desktop behaviour without breaking
        # activation — same trick the acrylic taskbar uses.
        master = getattr(window, "master", None)
        owned = False
        try:
            import ctypes
            u32 = ctypes.windll.user32
            if master is not None and master.winfo_exists():
                child_hwnd = u32.GetAncestor(int(window.winfo_id()), 2) \
                    or int(window.winfo_id())
                root_hwnd = u32.GetAncestor(int(master.winfo_id()), 2) \
                    or int(master.winfo_id())
                if child_hwnd and root_hwnd and child_hwnd != root_hwnd:
                    u32.SetWindowLongPtrW(child_hwnd, -8, root_hwnd)
                    u32.SetWindowPos(child_hwnd, 0, 0, 0, 0, 0,
                                     0x0001 | 0x0002 | 0x0010 | 0x0200)
                    owned = True
        except Exception:
            owned = False
        if not owned:
            window.transient(window.master)
        window.deiconify()
        OPEN_WINDOWS[window]["focus_job"] = window.after_idle(lambda: _bring_to_front(window))
    except Exception:
        pass

    # Window fade-in animation
    try:
        window.attributes("-alpha", 0.0)

        def _fade(p):
            # Window may be destroyed mid-animation — never touch a dead widget.
            try:
                if window.winfo_exists():
                    window.attributes("-alpha", p)
            except Exception:
                pass
        animation.run("window-alpha", _fade)
    except Exception:
        pass

    window.protocol("WM_DELETE_WINDOW", lambda: close_managed_window(window))

    # Apps may override WM_DELETE_WINDOW after registering (notes,
    # whiteboard, chat...) and destroy the toplevel directly, bypassing
    # close_managed_window — leaking the registry entry and, worse,
    # leaving Tk focus on a dead widget so every bind_all hotkey dies.
    # <Destroy> fires for descendants too, so only the toplevel's own
    # event counts.
    def _on_destroy(event):
        ew = getattr(event, "widget", None)
        ew_path = getattr(ew, "_w", None)
        if ew_path is not None and ew_path != window._w:
            return
        _discard_window(window)

    window.bind("<Destroy>", _on_destroy, add="+")

    # Bind focus tracking and window management keyboard shortcuts
    _bind_window_controls(window)

    # Publish lifecycle event
    event_bus.publish(
        WindowEvents.CREATED,
        data={"title": title, "geometry": window.geometry()},
        publisher="WindowManager",
    )

    # Paint the (still mostly empty) window frame NOW: apps call
    # register_window() right after creating the toplevel but BEFORE
    # packing their content, so without this the OS shows nothing until
    # the whole synchronous build finishes — perceived "slow open".
    # update_idletasks() flushes geometry + the first repaint only;
    # it does not process events, so it is safe inside the caller's
    # event handler. Content keeps streaming in afterwards.
    try:
        window.update_idletasks()
    except Exception:
        pass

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

    def _on_focus_out(_event: Any) -> None:
        # FocusOut also fires for child-to-child moves; only clear when
        # the toplevel truly lost focus (focus widget outside it → None).
        global _focused_window
        try:
            window.after_idle(_maybe_release_focus)
        except Exception:
            pass

    def _maybe_release_focus() -> None:
        global _focused_window
        try:
            if (_focused_window is window and _window_alive(window)
                    and window.focus_get() is None):
                _focused_window = None
                update_taskbar()
        except Exception:
            pass

    window.bind("<FocusIn>", _on_focus_in, add="+")
    window.bind("<FocusOut>", _on_focus_out, add="+")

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


def _restore_desktop_focus(master: Any) -> None:
    """Return Tk focus to the desktop after the focused window closes.

    Destroying a toplevel that owns Tk focus leaves the focus path
    dangling: subsequent keystrokes raise ``invalid command name``
    inside the event callback and every ``bind_all`` hotkey (command
    palette, settings) silently stops working until a widget happens
    to take focus again.
    """
    try:
        for other in list(OPEN_WINDOWS):
            info = OPEN_WINDOWS.get(other) or {}
            if (_window_alive(other) and not info.get("minimized")
                    and safe_focus(other, force=True)):
                return
    except Exception:
        pass
    try:
        if master is not None and master.winfo_exists():
            safe_focus(master, force=True)
    except Exception:
        pass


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
        global _focused_window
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
        master = getattr(window, "master", None)
        was_focused = _focused_window is window
        if was_focused:
            _focused_window = None
        try:
            window.destroy()
        except Exception:
            pass
        if was_focused:
            _restore_desktop_focus(master)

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


def _refresh_chrome_states(active_window: Any = None) -> None:
    """Paint the active-window affordance on every managed titlebar.

    Active window: accent underline + brighter title glyph. Inactive:
    neutral. Called from ``update_taskbar`` which already resolves the
    active window; safe to call with ``None`` (nothing highlighted).
    """
    try:
        from ui.design import ACCENT, BORDER, MUTED, TEXT
    except Exception:
        return
    for window, data in OPEN_WINDOWS.items():
        line = data.get("chrome_accent")
        frame = data.get("chrome_frame") or []
        if (line is None and not frame) or not _window_alive(window):
            continue
        active = window is active_window
        try:
            if line is not None:
                line.configure(fg_color=ACCENT if active else "transparent")
            for strip in frame:
                strip.configure(fg_color=ACCENT if active else BORDER)
            title_lbl = data.get("chrome_title")
            if title_lbl is not None:
                title_lbl.configure(text_color=TEXT if active else MUTED)
        except Exception:
            pass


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
    _refresh_chrome_states(active_window)

    # Density-aware metrics — same config the desktop taskbar uses.
    try:
        from core.taskbar_style import metrics as _tb_metrics
        m = _tb_metrics()
    except Exception:
        m = {"btn_h": 38, "pady": 11}

    for window, data in OPEN_WINDOWS.items():
        if not _window_alive(window):
            continue

        active = window is active_window
        minimized = bool(data.get("minimized"))
        normal = PANEL_ACTIVE if active else PANEL
        hover = "#28536F" if active else PANEL_HOVER
        # Long titles clip inside the fixed-width tab; match the switcher
        # bar's 18-char convention so chrome stays tidy.
        label = data["title"]
        if len(label) > 18:
            label = label[:17] + "…"
        # State distinction: active = accent border + bold; running =
        # normal text; minimized = muted + ◦ marker (not confusable).
        if minimized:
            label = "◦ " + label
        button = ctk.CTkButton(
            taskbar,
            text=label,
            width=150,
            height=m["btn_h"],
            corner_radius=8,
            fg_color=normal,
            # Neutralize the native instant hover; animated_hover owns it.
            hover_color=normal,
            border_width=1,
            border_color=ACCENT if active else BORDER,
            font=font("small", "bold" if active else None),
            text_color=TEXT if (active or not minimized) else MUTED,
            command=lambda w=window: toggle_window(w),
        )
        animated_hover(button, normal, hover)
        button._marwana_window_button = True
        button.bind("<Button-3>", lambda _e, w=window: _window_tab_menu(button, w))
        button.pack(side="left", padx=3, pady=m["pady"])
        data["taskbar_button"] = button


def _window_tab_menu(anchor: Any, window: Any) -> None:
    """Right-click on a taskbar window tab — real window actions only."""
    from tkinter import Menu
    data = OPEN_WINDOWS.get(window) or {}
    old = getattr(anchor, "_marwana_tab_ctx", None)
    if old is not None:
        try:
            old.destroy()
        except Exception:
            pass
    menu = Menu(anchor, tearoff=False)
    if data.get("minimized"):
        menu.add_command(label="Herstellen",
                         command=lambda: _safe_window_action(restore_window, window))
    else:
        menu.add_command(label="Focus",
                         command=lambda: _safe_window_action(_activate_window, window))
        menu.add_command(label="Minimeren",
                         command=lambda: _safe_window_action(minimize_window, window))
    menu.add_separator()
    menu.add_command(label="Sluiten",
                     command=lambda: _safe_window_action(close_managed_window, window))
    menu.tk_popup(anchor.winfo_pointerx(), anchor.winfo_pointery())
    anchor._marwana_tab_ctx = menu
    try:
        menu.bind("<Deactivate>", lambda _e: _destroy_tab_ctx(anchor, menu))
    except Exception:
        pass


def _safe_window_action(fn, window) -> None:
    try:
        fn(window)
    except Exception:
        pass
    try:
        update_taskbar()
    except Exception:
        pass


def _destroy_tab_ctx(anchor, menu) -> None:
    try:
        menu.destroy()
    except Exception:
        pass
    if getattr(anchor, "_marwana_tab_ctx", None) is menu:
        anchor._marwana_tab_ctx = None


def set_taskbar(widget: Any) -> None:
    """Attach the desktop taskbar widget."""
    globals()["_taskbar"] = widget


_SHELL_HWND: int = 0
_SHELL_HWND_SEEN: bool = False


def shell_owner_hwnd() -> int:
    """HWND of the MarwanaOS shell top-level window (exact title match).

    Used to hand Win32 ownership (GWLP_HWNDPARENT) to subprocess
    windows — pywebview hosts such as Whiteboard and MarwanAI cannot
    call ``register_window`` (they live in their own process), so the
    parent passes this handle via ``MARWANA_OWNER_HWND`` and the child
    applies it to its own top-level window. Returns 0 when the shell
    window cannot be found (non-Windows, tests, early boot)."""
    global _SHELL_HWND, _SHELL_HWND_SEEN
    if _SHELL_HWND_SEEN:
        return _SHELL_HWND
    try:
        import ctypes
        # Frisse DLL-instance: argtypes op windll.user32 zijn globaal
        # gedeeld en zouden andere EnumWindows-callers kunnen breken.
        u32 = ctypes.WinDLL("user32")
        hits: list[int] = []
        hidden_hits: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                            ctypes.c_void_p)
        def _cb(hwnd, _lp):
            n = u32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == "MarwanaOS":
                # De shell kan legitimately onzichtbaar zijn (fullscreen
                # desktop withdrawn / verborgen state) — ownership vereist
                # géén zichtbaarheid. Zichtbare match heeft voorrang.
                (hits if u32.IsWindowVisible(hwnd)
                 else hidden_hits).append(int(hwnd))
            return True

        u32.EnumWindows.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u32.EnumWindows.restype = ctypes.c_bool
        u32.EnumWindows(ctypes.cast(_cb, ctypes.c_void_p), 0)
        _SHELL_HWND = (hits or hidden_hits or [0])[0]
        _SHELL_HWND_SEEN = bool(_SHELL_HWND)
    except Exception:
        _SHELL_HWND = 0
    return _SHELL_HWND


# ---------------------------------------------------------------------------
# Gedeelde werkgebied-geometrie voor native (pywebview) app-vensters
# ---------------------------------------------------------------------------
# Whiteboard en MarwanAI draaien als subprocess met een eigen Win32-venster.
# ``maximize()`` vult hooguit het Windows-werkgebied (rcWork) — het dekt de
# interne MarwanaOS-taakbalk. Dit blok is de éne geometriebron: de shell
# meet zijn échte werkgebied (monitor rcWork, onderrand op de bovenkant van
# de gemeten interne taakbalk) en geeft hem aan de children mee via
# ``MARWANA_WORK_RECT`` (spawn) en ``/<app>_geometry`` (live pushes).

_geometry_sinks: dict[str, tuple[int, str]] = {}
_geometry_pushed: dict[str, tuple[int, int, int, int]] = {}
_geometry_next_try: dict[str, float] = {}
_geometry_app = None  # laatste app-context voor rect-berekening
_foreign_fs = False   # foreign OS-fullscreen venster owns het scherm


def app_work_rect_phys(app=None) -> tuple[int, int, int, int] | None:
    """Fysiek-pixel rect ``(x, y, w, h)`` die native app-vensters exact
    moeten vullen: het monitor-werkgebied (rcWork — de Windows-taakbalk
    blijft vrij) met de onderrand op de bovenkant van de interne
    MarwanaOS-taakbalk.

    Returns None als de taakbalk niet betrouwbaar gemeten kan worden —
    beter geen rect doorgeven dan een gok op de taakbalkhoogte (de WP
    eist exacte uitlijning, geen aannames). De caller valt dan terug op
    het klassieke maximize-gedrag tot een push de echte rect levert.
    """
    try:
        mon = primary_monitor_geometry(app)
        left = mon.work_left if mon.work_left is not None else mon.left
        top = mon.work_top if mon.work_top is not None else mon.top
        right = left + mon.work_width
        bottom = top + mon.work_height
        # Interne taakbalk: echte HWND/widget-rect van de desktop-taakbalk
        # (acrylic capsule of solid frame — beide meten fysiek).
        tb_top = None
        desktop = getattr(app, "desktop", None)
        fn = getattr(desktop, "taskbar_phys_rect", None)
        if callable(fn):
            try:
                r = fn()
                if r and len(r) >= 4:
                    _x, ty, tw, th = (int(v) for v in r[:4])
                    if tw > 0 and th > 0 and ty > top:
                        tb_top = ty
            except Exception:
                tb_top = None
        if tb_top is None:
            return None
        bottom = min(bottom, tb_top)
        w, h = right - left, bottom - top
        if w < 200 or h < 200:
            return None
        return (int(left), int(top), int(w), int(h))
    except Exception:
        return None


def work_rect_env(app=None) -> str | None:
    """``MARWANA_WORK_RECT``-waarde ``"x,y,w,h"`` of None."""
    global _geometry_app
    if app is not None:
        _geometry_app = app
    elif _geometry_app is not None:
        app = _geometry_app
    rect = app_work_rect_phys(app)
    return ",".join(str(v) for v in rect) if rect else None


def register_geometry_sink(key: str, port: int | None,
                           path: str) -> None:
    """Registreer een native app-host die geometrie-pushes kan ontvangen.

    ``key`` identificeert de app ("whiteboard" / "marwanai") zodat een
    herstart met een nieuwe poort de oude registratic vervangt. De
    pushed-state wordt gereset zodat de volgende ``push_work_rect`` de
    rect opnieuw aanbiedt — een verse host kent de rect nog niet.
    """
    if port:
        _geometry_sinks[key] = (int(port), path)
        _geometry_pushed.pop(key, None)
        _geometry_next_try.pop(key, None)


def set_foreign_fullscreen(active: bool) -> None:
    """Gedeelde fullscreenstatus voor de geometriebron (WP-03).

    De desktop-taskbar-poll (_poll_fullscreen_taskbar →
    _foreign_fullscreen_active) detecteert of een venster uit een
    ánder proces (Whiteboard/MarwanAI F11, browser, game) het scherm
    fullscreen bedekt — hetzelfde signaal dat de interne taakbalk
    verbergt. Zolang dat zo is mag de werkgebied-rect niet gepusht
    worden: een fullscreen-venster mag nooit naar de kleinere
    werkgebied-rect snapsen. De child zelf bewaakt '_fs_on' als
    tweede verdedigingslinie.
    """
    global _foreign_fs
    _foreign_fs = bool(active)


def foreign_fullscreen_active() -> bool:
    return _foreign_fs


def push_work_rect(app=None) -> bool:
    """POST de actuele werkgebied-rect naar alle geregistreerde
    native-app-hosts. Per sink gededupliceerd op rect-wijziging;
    netwerkfouten worden stil geswallowd (de hosts falen elegant terug
    op hun eigen fallback)."""
    global _geometry_app
    if _foreign_fs:
        return False
    if app is not None:
        _geometry_app = app
    elif _geometry_app is not None:
        app = _geometry_app
    if not _geometry_sinks:
        return False
    rect = app_work_rect_phys(app)
    if rect is None:
        return False
    import time as _time
    now = _time.monotonic()
    sent = False
    for key, (port, path) in list(_geometry_sinks.items()):
        if _geometry_pushed.get(key) == rect:
            continue
        if _geometry_next_try.get(key, 0.0) > now:
            continue
        try:
            import json
            import urllib.request
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}",
                data=json.dumps({"rect": list(rect)}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST")
            # Korte timeout: push draait op de Tk-thread (1s relayout-
            # poll); een hangende host mag de desktop niet seconds laten
            # stallen. Mislukt → retry over ~4s, niet elke poll.
            urllib.request.urlopen(req, timeout=0.75).read()
            _geometry_pushed[key] = rect
            _geometry_next_try.pop(key, None)
            sent = True
        except Exception:
            _geometry_next_try[key] = now + 4.0
    return sent


def reset_geometry_for_tests() -> None:
    global _geometry_app, _foreign_fs
    _geometry_sinks.clear()
    _geometry_pushed.clear()
    _geometry_next_try.clear()
    _geometry_app = None
    _foreign_fs = False


def close_all_managed_windows() -> None:
    """Run every open window's own WM_DELETE_WINDOW handler.

    Called once during application shutdown so apps get their normal
    close path (autosave joins, cleanup hooks) instead of being torn
    down silently with the root. Handlers that animate their close only
    schedule the final destroy — the imminent root destroy performs the
    actual teardown; what matters here is the synchronous cleanup each
    handler performs first. Never raises.
    """
    for window in list(OPEN_WINDOWS):
        try:
            if not _window_alive(window):
                continue
            proto = window.protocol("WM_DELETE_WINDOW")
            if proto:
                window.tk.call(proto)
        except Exception:
            pass
