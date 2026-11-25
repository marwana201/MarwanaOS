import customtkinter as ctk
import winsound

from core.window_manager import register_window

PRESETS = (5, 10, 15, 20, 30)


def open_classroom_timer(app):
    window = ctk.CTkToplevel(app); window.title("MarwanaOS // TIJDENS"); window.geometry("620x500"); window.configure(fg_color="#09111D"); register_window(window, "TIJDENS")
    state = {"seconds": 300, "running": False, "stopwatch": False, "job": None,
             "total": 300, "alarm_job": None, "alarm_on": False}
    display = ctk.CTkLabel(window, text="05:00", font=("Consolas", 72, "bold"), text_color="#58D6E8"); display.pack(pady=(24, 10))
    progress = ctk.CTkProgressBar(window, width=420, height=10, progress_color="#58D6E8"); progress.pack(pady=(0, 10)); progress.set(1.0)
    preset_row = ctk.CTkFrame(window, fg_color="transparent"); preset_row.pack(pady=(0, 8))
    duration = ctk.CTkEntry(window, placeholder_text="Minuten", width=110); duration.insert(0, "5"); duration.pack(pady=4)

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
        display.configure(text_color="#FF6B6B")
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
        display.configure(text_color="#58D6E8")

    def tick():
        if not state["running"]: return
        state["seconds"] += 1 if state["stopwatch"] else -1
        if state["seconds"] <= 0 and not state["stopwatch"]:
            state["seconds"] = 0; state["running"] = False; start.configure(text="START")
            alarm()
        paint()
        if state["running"]: state["job"] = window.after(1000, tick)

    def set_minutes(minutes):
        stop_alarm()
        state["stopwatch"] = False
        state["seconds"] = minutes * 60
        state["total"] = state["seconds"]
        state["running"] = False
        start.configure(text="START")
        paint()

    def start_pause():
        if state["alarm_on"]:
            stop_alarm()
        state["running"] = not state["running"]
        start.configure(text="PAUZE" if state["running"] else "HERVAT")
        if state["running"]: tick()

    def reset():
        state["running"] = False; start.configure(text="START"); stop_alarm()
        try: minutes = int(float(duration.get()))
        except ValueError: minutes = 5
        set_minutes(minutes)

    def stopwatch():
        stop_alarm()
        state["stopwatch"] = True; state["seconds"] = 0; state["total"] = 3600
        state["running"] = False
        start.configure(text="START"); paint()

    for minutes in PRESETS:
        ctk.CTkButton(preset_row, text=f"{minutes}m", width=52, height=30,
                      fg_color="#16263A", command=lambda m=minutes: set_minutes(m)).pack(side="left", padx=3)
    row=ctk.CTkFrame(window,fg_color="transparent"); row.pack(pady=14)
    start=ctk.CTkButton(row,text="START",command=start_pause); start.pack(side="left",padx=4)
    ctk.CTkButton(row,text="RESET",command=reset).pack(side="left",padx=4)
    ctk.CTkButton(row,text="STOPWATCH",command=stopwatch).pack(side="left",padx=4)
    def present():
        screen=ctk.CTkToplevel(window); screen.attributes("-fullscreen",True); screen.configure(fg_color="#07101B")
        from ui.motion import fade_in; fade_in(screen, steps=8)
        label=ctk.CTkLabel(screen,text=display.cget("text"),font=("Consolas",160,"bold"),text_color="#58D6E8"); label.pack(expand=True)
        bar=ctk.CTkProgressBar(screen,width=900,height=18,progress_color="#58D6E8"); bar.pack(pady=30); bar.set(1.0)
        def update():
            if screen.winfo_exists():
                label.configure(text=display.cget("text"), text_color=display.cget("text_color"))
                bar.set(progress.cget("value"))
                screen.after(200,update)
        screen.bind("<Escape>",lambda _e: screen.destroy()); update()
    ctk.CTkButton(window,text="PRESENTATIEMODE",command=present).pack(pady=(8,0))
    return window
