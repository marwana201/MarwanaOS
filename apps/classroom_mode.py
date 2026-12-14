from core.i18n import tr
import customtkinter as ctk

from apps.classroom_timer import open_classroom_timer
from apps.display_guard import open_display_guard
from apps.math_toolbox import open_math_toolbox
from apps.whiteboard import open_whiteboard
from core.window_manager import SnapPosition, register_window, snap_window
from ui.design import (
    ACCENT, BG, BORDER, MUTED, PANEL, PANEL_HOVER, TEXT, font, primary,
)


def open_classroom_mode(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // " + tr("classroom_mode.title"))
    window.geometry("820x500")
    window.minsize(640, 420)
    window.configure(fg_color=BG)
    register_window(window, "LES MODUS")

    ctk.CTkLabel(window, text="▻", font=font("display", "bold"),
                 text_color=ACCENT).pack(pady=(48, 4))
    ctk.CTkLabel(window, text=tr("classroom_mode.title"), font=font("title", "bold"),
                 text_color=TEXT).pack()
    status = ctk.CTkLabel(window, text=tr("classroom_mode.ready"),
                          font=font("body"), text_color=MUTED,
                          wraplength=560, justify="center")
    status.pack(pady=(8, 20))

    def _window_of(result):
        for attr in ("root", "window"):
            candidate = getattr(result, attr, None)
            if candidate is not None and hasattr(candidate, "after"):
                return candidate
        return result if hasattr(result, "after") else None

    def snap_later(win, pos, delay=250):
        try:
            win.after(delay, lambda: snap_window(win, pos))
        except Exception:
            pass

    def start_lesson():
        """Open the projection toolchain and tile it for classroom use."""
        opened = []
        try:
            guard = _window_of(open_display_guard(app))
            if guard is not None:
                opened.append(guard); snap_later(guard, SnapPosition.BOTTOM)
        except Exception:
            pass
        try:
            timer = _window_of(open_classroom_timer(app))
            if timer is not None:
                opened.append(timer); snap_later(timer, SnapPosition.TOP_RIGHT)
        except Exception:
            pass
        try:
            toolbox = _window_of(open_math_toolbox(app))
            if toolbox is not None:
                opened.append(toolbox); snap_later(toolbox, SnapPosition.RIGHT)
        except Exception:
            pass
        try:
            board = _window_of(open_whiteboard(app))
            if board is not None:
                opened.append(board); snap_later(board, SnapPosition.LEFT)
        except Exception:
            pass
        status.configure(text=f"Lesmodus actief — {len(opened)} tool(s) geopend en ingedeeld.",
                         text_color=ACCENT)

    row = ctk.CTkFrame(window, fg_color="transparent")
    row.pack(pady=16)
    primary(row, "START LES", start_lesson, kind="accent", width=210, height=56,
            font=font("body", "bold")).pack(side="left", padx=6)
    for text, command in (("TIJDENS", lambda: open_classroom_timer(app)),
                          ("MATH TOOLBOX", lambda: open_math_toolbox(app)),
                          ("DISPLAY GUARD", lambda: open_display_guard(app)),
                          ("WHITEBOARD", lambda: open_whiteboard(app))):
        primary(row, text, command, width=160, height=56,
                fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
                border_color=BORDER, text_color=TEXT,
                font=font("small", "bold")).pack(side="left", padx=6)
    return window
