import customtkinter as ctk
from apps.classroom_timer import open_classroom_timer
from apps.math_toolbox import open_math_toolbox
from apps.display_guard import open_display_guard
from core.window_manager import register_window

def open_classroom_mode(app):
    window=ctk.CTkToplevel(app); window.title("MarwanaOS // CLASSROOM MODE"); window.geometry("760x430"); window.configure(fg_color="#07101B"); register_window(window,"CLASSROOM MODE")
    ctk.CTkLabel(window,text="CLASSROOM MODE",font=("Segoe UI",28,"bold"),text_color="#EAF8FF").pack(pady=(55,8))
    ctk.CTkLabel(window,text="Focused tools for projection. Open Display Guard before sharing a screen.",text_color="#91AABD").pack(pady=(0,28))
    row=ctk.CTkFrame(window,fg_color="transparent");row.pack()
    for text,command in (("CLASSROOM TIMER",lambda:open_classroom_timer(app)),("MATH TOOLBOX",lambda:open_math_toolbox(app)),("DISPLAY GUARD",lambda:open_display_guard(app))): ctk.CTkButton(row,text=text,width=180,height=58,command=command).pack(side="left",padx=6)
