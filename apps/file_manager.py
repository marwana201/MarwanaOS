import os
import subprocess
import customtkinter as ctk

from core.window_manager import (
    register_window,
    minimize_window,
    toggle_maximize,
    close_managed_window
)


def open_files(app):

    window = ctk.CTkToplevel(app)

    window.title(
        "MarwanaOS // FILE MANAGER"
    )

    window.geometry(
        "750x500"
    )

    window.configure(
        fg_color="#090909"
    )

    register_window(
        window,
        "FILE MANAGER"
    )

    label = ctk.CTkLabel(
        window,
        text=os.path.expanduser("~"),
        font=("Consolas", 12),
        text_color="#777777"
    )

    label.pack(
        anchor="w",
        padx=30,
        pady=20
    )

    frame = ctk.CTkScrollableFrame(
        window,
        fg_color="#0D0D0D"
    )

    frame.pack(
        padx=30,
        fill="both",
        expand=True
    )

    try:

        home = os.path.expanduser("~")
        for file in sorted(os.listdir(home), key=str.casefold):
            path = os.path.join(home, file)

            button = ctk.CTkButton(
                frame,
                text=f"📄  {file}",
                anchor="w",
                fg_color="#111111",
                hover_color="#1D1D1D",
                command=lambda selected=path: open_in_explorer(selected)
            )

            button.pack(
                fill="x",
                pady=3
            )

    except Exception as error:

        ctk.CTkLabel(
            frame,
            text=f"ERROR: {error}",
            text_color="#FF5555"
        ).pack()


def open_in_explorer(path):
    """Use the native Windows handler; this is more capable than a file clone."""
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - intended native shell integration
        else:
            subprocess.Popen(["xdg-open", path])
    except OSError as error:
        print(f"[MarwanaOS] Could not open {path}: {error}")
