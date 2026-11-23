import customtkinter as ctk
from core.window_manager import register_window

def open_classroom_timer(app):
    window = ctk.CTkToplevel(app); window.title("MarwanaOS // CLASSROOM TIMER"); window.geometry("620x440"); window.configure(fg_color="#09111D"); register_window(window, "CLASSROOM TIMER")
    state = {"seconds": 300, "running": False, "stopwatch": False, "job": None}
    display = ctk.CTkLabel(window, text="05:00", font=("Consolas", 72, "bold"), text_color="#58D6E8"); display.pack(pady=(60, 15))
    duration = ctk.CTkEntry(window, placeholder_text="Minutes", width=120); duration.insert(0,"5"); duration.pack()
    def paint(): display.configure(text=f"{state['seconds']//60:02d}:{state['seconds']%60:02d}")
    def tick():
        if not state["running"]: return
        state["seconds"] += 1 if state["stopwatch"] else -1
        if state["seconds"] <= 0 and not state["stopwatch"]: state["seconds"] = 0; state["running"] = False
        paint()
        if state["running"]: state["job"] = window.after(1000, tick)
    def start_pause():
        state["running"] = not state["running"]
        start.configure(text="PAUSE" if state["running"] else "RESUME")
        if state["running"]: tick()
    def reset():
        state["running"] = False; start.configure(text="START")
        try: state["seconds"] = int(float(duration.get())*60)
        except ValueError: state["seconds"] = 300
        paint()
    def stopwatch(): state["stopwatch"] = True; state["seconds"] = 0; paint(); start.configure(text="START")
    row=ctk.CTkFrame(window,fg_color="transparent"); row.pack(pady=18)
    start=ctk.CTkButton(row,text="START",command=start_pause); start.pack(side="left",padx=4)
    ctk.CTkButton(row,text="RESET",command=reset).pack(side="left",padx=4)
    ctk.CTkButton(row,text="STOPWATCH",command=stopwatch).pack(side="left",padx=4)
    def present():
        screen=ctk.CTkToplevel(window); screen.attributes("-fullscreen",True); screen.configure(fg_color="#07101B")
        label=ctk.CTkLabel(screen,text=display.cget("text"),font=("Consolas",160,"bold"),text_color="#58D6E8"); label.pack(expand=True)
        def update():
            if screen.winfo_exists(): label.configure(text=display.cget("text")); screen.after(200,update)
        screen.bind("<Escape>",lambda _e: screen.destroy()); update()
    ctk.CTkButton(window,text="OPEN PRESENTATION VIEW",command=present).pack()
