import customtkinter as ctk

from apps.classroom_timer import open_classroom_timer
from apps.display_guard import open_display_guard
from apps.math_toolbox import open_math_toolbox
from apps.whiteboard import open_whiteboard
from core.window_manager import SnapPosition, register_window, snap_window


def open_classroom_mode(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // LESMODUS")
    window.geometry("780x470")
    window.configure(fg_color="#07101B")
    register_window(window, "LES MODUS")
    status = ctk.CTkLabel(window, text="Klaar voor de les. Start de lesmodus om de projector-tools te openen.",
                          text_color="#91AABD", wraplength=560, justify="center")
    status.pack(pady=(40, 10))
    ctk.CTkLabel(window, text="LES MODUS", font=("Segoe UI", 28, "bold"), text_color="#EAF8FF").pack(pady=(0, 8))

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
        status.configure(text=f"Lesmodus actief — {len(opened)} tool(s) geopend en ingedeeld.", text_color="#58D6E8")

    row = ctk.CTkFrame(window, fg_color="transparent"); row.pack(pady=20)
    ctk.CTkButton(row, text="START LES", width=200, height=58, command=start_lesson).pack(side="left", padx=6)
    for text, command in (("TIJDENS", lambda: open_classroom_timer(app)),
                          ("MATH TOOLBOX", lambda: open_math_toolbox(app)),
                          ("DISPLAY GUARD", lambda: open_display_guard(app)),
                          ("WHITEBOARD", lambda: open_whiteboard(app))):
        ctk.CTkButton(row, text=text, width=150, height=58, command=command).pack(side="left", padx=6)
    return window
