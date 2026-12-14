"""Task Manager: live process list with memory usage, styled for MarwanaOS."""
import customtkinter as ctk
import psutil

from core.i18n import tr
from core.window_manager import register_window
from ui.design import (
    ACCENT, BG, BG_ALT, BORDER, MUTED, PANEL, PANEL_HOVER, TEXT,
    font, primary, section_label, style_scroll,
)


def open_task_manager(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // " + tr("task_manager.title"))
    window.geometry("860x620")
    window.minsize(640, 420)
    window.configure(fg_color=BG)
    register_window(window, "TASK MANAGER")

    header = ctk.CTkFrame(window, fg_color="transparent")
    header.pack(fill="x", padx=24, pady=(20, 4))
    ctk.CTkLabel(header, text="▣", font=font("heading", "bold"),
                 text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(header, text=tr("task_manager.title"), font=font("heading", "bold"),
                 text_color=TEXT).pack(side="left")
    section_label(header, tr("task_manager.processes"), text_color=MUTED).pack(side="right", pady=8)

    process_frame = ctk.CTkScrollableFrame(window, fg_color=BG_ALT,
                                          corner_radius=14,
                                          border_width=1, border_color=BORDER)
    style_scroll(process_frame)
    process_frame.pack(padx=24, pady=(4, 8), fill="both", expand=True)

    def refresh():
        if not window.winfo_exists():
            return
        for widget in process_frame.winfo_children():
            widget.destroy()

        processes = []
        try:
            for process in psutil.process_iter(["pid", "name", "memory_info"]):
                try:
                    memory = process.info["memory_info"].rss / (1024 * 1024)
                    processes.append({
                        "pid": process.info["pid"],
                        "name": process.info["name"] or tr("task_manager.unknown"),
                        "memory": memory,
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue
        except Exception:
            return

        processes.sort(key=lambda x: x["memory"], reverse=True)

        for process in processes[:60]:
            row = ctk.CTkFrame(process_frame, fg_color=PANEL, corner_radius=9,
                               border_width=1, border_color=BORDER, height=40)
            row.pack(fill="x", pady=2, padx=6)
            row.pack_propagate(False)

            ctk.CTkLabel(row, text=process["name"], font=font("small"),
                         text_color=TEXT, anchor="w").pack(
                side="left", padx=12, fill="x", expand=True)
            ctk.CTkLabel(row, text=f"PID {process['pid']}", font=font("micro", mono=True),
                         text_color=MUTED).pack(side="left", padx=8)
            ctk.CTkLabel(row, text=f"{process['memory']:.1f} MB",
                         font=font("small", mono=True), text_color=MUTED,
                         width=100, anchor="e").pack(side="right", padx=12)

    refresh_button = primary(
        window, "⟳  " + tr("task_manager.refresh"), refresh, height=38, width=200,
        fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
        border_color=BORDER, text_color=TEXT, font=font("small", "bold"))
    refresh_button.pack(pady=(0, 16))

    refresh()
    # Gentle auto-refresh every 5s while the window is alive.
    def _auto():
        if window.winfo_exists():
            refresh()
            window.after(5000, _auto)
    window.after(5000, _auto)
    return window
