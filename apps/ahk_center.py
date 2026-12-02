import customtkinter as ctk

from core.window_manager import register_window
from ui.design import BG, BORDER, MUTED, PANEL, SUCCESS, TEXT, font


def open_ahk_center(app):

    window = ctk.CTkToplevel(app)

    window.title(
        "MarwanaOS // AHK CENTER"
    )

    window.geometry(
        "700x500"
    )
    window.minsize(560, 440)

    window.configure(
        fg_color=BG
    )

    register_window(
        window,
        "AHK CENTER"
    )

    # ========================================================
    # TITLE
    # ========================================================

    title = ctk.CTkLabel(
        window,
        text="AHK CENTER",
        font=font("title", "bold"),
        text_color=TEXT
    )

    title.pack(
        anchor="w",
        padx=30,
        pady=(30, 5)
    )

    subtitle = ctk.CTkLabel(
        window,
        text="AutoHotkey integration",
        font=font("body"),
        text_color=MUTED
    )

    subtitle.pack(
        anchor="w",
        padx=30,
        pady=(0, 25)
    )

    # ========================================================
    # STATUS
    # ========================================================

    status_frame = ctk.CTkFrame(
        window,
        fg_color=PANEL,
        corner_radius=12,
        border_width=1,
        border_color=BORDER
    )

    status_frame.pack(
        padx=30,
        fill="x"
    )

    status = ctk.CTkLabel(
        status_frame,
        text="●  AHK ENGINE READY",
        font=font("body", "bold", mono=True),
        text_color=SUCCESS
    )

    status.pack(
        anchor="w",
        padx=20,
        pady=20
    )

    # ========================================================
    # INFO
    # ========================================================

    info = ctk.CTkLabel(
        window,
        text=(
            "AutoHotkey integration will be managed here.\n\n"
            "Future features:\n"
            "• Script management\n"
            "• Start / stop scripts\n"
            "• Hotkey profiles\n"
            "• Macro management\n"
            "• MarwanaOS automation"
        ),
        justify="left",
        font=font("body"),
        text_color=MUTED
    )

    info.pack(
        anchor="w",
        padx=30,
        pady=25
    )