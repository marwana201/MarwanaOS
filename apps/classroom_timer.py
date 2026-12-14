from core.i18n import tr
import customtkinter as ctk
import winsound

from core.window_manager import register_window
from ui.design import (ACCENT,
    BG,
    BG_DEEPEST,
    BORDER,
    DANGER,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    TEXT,
    font,
    primary,
    style_entry,
    PANEL_ACTIVE_HOVER,)

PRESETS = (5, 10, 15, 20, 30)


def open_classroom_timer(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // " + tr("classroom_timer.title"))
    window.geometry("620x520")
    window.minsize(480, 460)
    window.configure(fg_color=BG)
    register_window(window, "TIJDENS")
    state = {"seconds": 300, "running": False, "stopwatch": False, "job": None,
             "total": 300, "alarm_job": None, "alarm_on": False}

    header = ctk.CTkFrame(window, fg_color="transparent")
    header.pack(fill="x", padx=24, pady=(20, 4))
    ctk.CTkLabel(header, text="◷", font=font("title", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(header, text=tr("classroom_timer.title"), font=font("heading", "bold"), text_color=TEXT).pack(side="left")

    display = ctk.CTkLabel(window, text="05:00", font=font(84, "bold", mono=True),
                           text_color=ACCENT)
    display.pack(pady=(14, 6))
    progress = ctk.CTkProgressBar(window, width=420, height=8, corner_radius=4,
                                  progress_color=ACCENT, fg_color=PANEL_HOVER)
    progress.pack(pady=(0, 12))
    progress.set(1.0)

    preset_row = ctk.CTkFrame(window, fg_color="transparent")
    preset_row.pack(pady=(0, 8))
    duration = ctk.CTkEntry(window, placeholder_text=tr("classroom_timer.minutes_placeholder"), width=110, height=34)
    style_entry(duration, font=font("small"))
    duration.insert(0, "5")
    duration.pack(pady=4)
    from core import text_limits
    text_limits.guard_paste(duration, "title")

    def paint():
        display.configure(text=f"{state['seconds']//60:02d}:{state['seconds']%60:02d}")
        total = max(1, state["total"])
        if state["stopwatch"]:
            progress.set(min(1.0, state["seconds"] / 3600.0))
        else:
            progress.set(max(0.0, min(1.0, state["seconds"] / total)))

    def alarm():
        """Audible + visual alarm when the countdown reaches zero."""
        state["alarm_on"] = True
        display.configure(text_color=DANGER)

        def beep():
            if not state["alarm_on"] or not window.winfo_exists():
                return
            try:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            except Exception:
                pass
            state["alarm_job"] = window.after(1200, beep)
        beep()

    def stop_alarm():
        state["alarm_on"] = False
        if state["alarm_job"] is not None:
            try:
                window.after_cancel(state["alarm_job"])
            except Exception:
                pass
            state["alarm_job"] = None
        display.configure(text_color=ACCENT)

    def tick():
        if not state["running"]:
            return
        state["seconds"] += 1 if state["stopwatch"] else -1
        if state["seconds"] <= 0 and not state["stopwatch"]:
            state["seconds"] = 0
            state["running"] = False
            start.configure(text=tr("classroom_timer.start"))
            alarm()
        paint()
        if state["running"]:
            state["job"] = window.after(1000, tick)

    def set_minutes(minutes):
        stop_alarm()
        state["stopwatch"] = False
        state["seconds"] = minutes * 60
        state["total"] = state["seconds"]
        state["running"] = False
        start.configure(text=tr("classroom_timer.start"))
        paint()

    def start_pause():
        if state["alarm_on"]:
            stop_alarm()
        state["running"] = not state["running"]
        start.configure(text=tr("classroom_timer.pause") if state["running"] else tr("classroom_timer.resume"))
        if state["running"]:
            tick()

    def reset():
        state["running"] = False
        start.configure(text=tr("classroom_timer.start"))
        stop_alarm()
        try:
            minutes = int(float(duration.get()))
        except ValueError:
            minutes = 5
        set_minutes(minutes)

    def stopwatch():
        stop_alarm()
        state["stopwatch"] = True
        state["seconds"] = 0
        state["total"] = 3600
        state["running"] = False
        start.configure(text=tr("classroom_timer.start"))
        paint()

    for minutes in PRESETS:
        primary(preset_row, f"{minutes}m", lambda m=minutes: set_minutes(m),
                height=30, width=54, fg_color=PANEL, hover_color=PANEL_HOVER,
                border_width=1, border_color=BORDER, text_color=MUTED,
                font=font("small", "bold")).pack(side="left", padx=3)

    row = ctk.CTkFrame(window, fg_color="transparent")
    row.pack(pady=14)
    start = primary(row, "START", start_pause, kind="accent", height=42, width=130,
                    font=font("body", "bold"))
    start.pack(side="left", padx=4)
    primary(row, "RESET", reset, height=42, width=110).pack(side="left", padx=4)
    primary(row, "STOPWATCH", stopwatch, height=42, width=130).pack(side="left", padx=4)

    def present():
        screen = ctk.CTkToplevel(window)
        screen.attributes("-fullscreen", True)
        screen.configure(fg_color=BG_DEEPEST)
        from ui.motion import fade_in
        fade_in(screen, steps=8)
        label = ctk.CTkLabel(screen, text=display.cget("text"),
                             font=font(120, "bold", mono=True),
                             text_color=display.cget("text_color"))
        label.pack(expand=True)
        bar = ctk.CTkProgressBar(screen, width=900, height=14, corner_radius=7,
                                 progress_color=ACCENT, fg_color="#1B2836")
        bar.pack(pady=30)
        bar.set(1.0)

        def update():
            if screen.winfo_exists():
                label.configure(text=display.cget("text"),
                                text_color=display.cget("text_color"))
                bar.set(progress.get())
                screen.after(200, update)
        screen.bind("<Escape>", lambda _e: screen.destroy())
        update()

    primary(window, "PRESENTATIEMODE", present, height=38, width=220,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER).pack(pady=(10, 0))
    return window
