"""System Monitor: CPU/RAM/disk gauges and top processes for MarwanaOS."""
import customtkinter as ctk

from core.i18n import tr
from core.system import get_system_stats, format_uptime, get_processes
from core.window_manager import register_window
from ui.design import (
    ACCENT, BG, BG_ALT, BORDER, DANGER, MUTED, PANEL, PANEL_HOVER, TEXT,
    WARNING, font, primary, section_label, style_scroll,
)

GAUGE_COLORS = {"cpu": ACCENT, "ram": "#7AA2FF", "disk": WARNING}


def _bar_color(percent):
    if percent >= 90:
        return DANGER
    if percent >= 70:
        return WARNING
    return None  # keep default accent


def open_system_monitor(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // " + tr("system_monitor.title"))
    window.geometry("880x700")
    window.minsize(700, 500)
    window.configure(fg_color=BG)
    register_window(window, "SYSTEM MONITOR")

    # ---------------------------------------------------------------
    # Header
    # ---------------------------------------------------------------
    header = ctk.CTkFrame(window, fg_color="transparent")
    header.pack(fill="x", padx=24, pady=(20, 6))
    ctk.CTkLabel(header, text="◫", font=font("heading", "bold"),
                 text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(header, text=tr("system_monitor.title"), font=font("heading", "bold"),
                 text_color=TEXT).pack(side="left")
    section_label(header, tr("system_monitor.live"), text_color=MUTED).pack(side="right", pady=8)

    # ---------------------------------------------------------------
    # Overview card
    # ---------------------------------------------------------------
    info_frame = ctk.CTkFrame(window, fg_color=BG_ALT, corner_radius=14,
                              border_width=1, border_color=BORDER)
    info_frame.pack(padx=24, pady=(4, 10), fill="x")

    gauges = {}
    for key, label in (("cpu", "CPU"), ("ram", "RAM"), ("disk", "DISK")):
        row = ctk.CTkFrame(info_frame, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(12, 0))
        value = ctk.CTkLabel(row, text=f"{label}      —", font=font("small", "bold", mono=True),
                             text_color=TEXT, anchor="w", width=180)
        value.pack(side="left")
        bar = ctk.CTkProgressBar(row, height=8, corner_radius=4,
                                 progress_color=GAUGE_COLORS[key], fg_color=PANEL_HOVER)
        bar.pack(side="left", fill="x", expand=True, padx=(10, 0))
        bar.set(0)
        gauges[key] = (value, bar)

    uptime_value = ctk.CTkLabel(info_frame, text="UPTIME    —", anchor="w",
                                font=font("small", mono=True), text_color=MUTED)
    uptime_value.pack(anchor="w", padx=20, pady=(10, 16))

    # ---------------------------------------------------------------
    # Processes
    # ---------------------------------------------------------------
    section_label(window, tr("system_monitor.processes")).pack(anchor="w", padx=26, pady=(6, 6))

    process_frame = ctk.CTkScrollableFrame(window, fg_color=BG_ALT, corner_radius=14,
                                          border_width=1, border_color=BORDER)
    style_scroll(process_frame)
    process_frame.pack(padx=24, fill="both", expand=True, pady=(0, 8))

    def refresh_processes():
        if not window.winfo_exists():
            return
        for widget in process_frame.winfo_children():
            widget.destroy()
        for process in get_processes()[:30]:
            row = ctk.CTkFrame(process_frame, fg_color=PANEL, corner_radius=9,
                               border_width=1, border_color=BORDER, height=38)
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

    def _gauge(key, percent, text):
        value, bar = gauges[key]
        value.configure(text=text)
        bar.set(max(0.0, min(1.0, percent / 100)))
        bar.configure(progress_color=_bar_color(percent) or GAUGE_COLORS[key])

    def update_stats():
        if not window.winfo_exists():
            return
        stats = get_system_stats()
        cpu, ram, disk, uptime = (stats["cpu"], stats["ram"], stats["disk"], stats["uptime"])
        _gauge("cpu", cpu, f"CPU      {cpu:.1f}%")
        _gauge("ram", ram.percent,
               f"RAM      {ram.percent:.1f}%   ({ram.used / 1024**3:.1f} / {ram.total / 1024**3:.1f} GB)")
        if disk:
            _gauge("disk", disk.percent, f"DISK     {disk.percent:.1f}%")
        uptime_value.configure(text=f"UPTIME   {format_uptime(uptime)}")
        window.after(1000, update_stats)

    primary(window, "⟳  " + tr("system_monitor.refresh"), refresh_processes, height=36, width=240,
            fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
            border_color=BORDER, text_color=TEXT,
            font=font("small", "bold")).pack(pady=(0, 14))

    refresh_processes()
    update_stats()
    return window
