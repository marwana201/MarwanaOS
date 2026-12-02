import customtkinter as ctk

from core.window_manager import set_taskbar
from ui.design import BG_ALT


def create_taskbar(parent):

    taskbar = ctk.CTkFrame(
        parent,
        height=58,
        fg_color=BG_ALT,
        corner_radius=0
    )

    taskbar.pack(
        side="bottom",
        fill="x"
    )

    set_taskbar(taskbar)

    return taskbar
