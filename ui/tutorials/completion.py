"""Tutorial completion presentation (Phase 6, glass-aligned Phase 8).

Calm, minimal CTk dialog shown when a tutorial or tour finishes.
All text via tr() keys; never launches apps.  Surface colors come from
ui.glass tokens via ui.tutorials._style so the dialog follows the user's
accent and theme.
"""
from __future__ import annotations

import customtkinter as ctk

from core.i18n import tr
from ui.tutorials import _style


def show_completion(tutorial_title_key: str | None = None,
                    is_tour: bool = False, parent=None) -> None:
    win = ctk.CTkToplevel(parent) if parent else ctk.CTkToplevel()
    win.title(tr("tutorial.completion.title"))
    win.geometry("360x200+80+80")
    win.configure(**_style.surface_kwargs())
    win.attributes("-topmost", True)

    heading_key = ("tutorial.completion.tour_done"
                   if is_tour else "tutorial.completion.done")
    ctk.CTkLabel(win, text=tr(heading_key),
                 font=("Segoe UI", 14, "bold"), text_color=_style.TEXT
                 ).pack(pady=(20, 6))
    if tutorial_title_key:
        ctk.CTkLabel(win, text=tr(tutorial_title_key),
                     font=("Segoe UI", 11), text_color=_style.MUTED
                     ).pack()
    ctk.CTkLabel(win, text=tr("tutorial.completion.repeat_hint"),
                 font=("Segoe UI", 10), text_color=_style.MUTED,
                 wraplength=320, justify="center"
                 ).pack(pady=(10, 4))
    ctk.CTkButton(win, text=tr("tutorial.completion.close"),
                  width=120, height=32,
                  fg_color=_style.accent(),
                  hover_color=_style.accent_hover(),
                  text_color="#FFFFFF",
                  command=win.destroy).pack(pady=(8, 16))
    win.protocol("WM_DELETE_WINDOW", win.destroy)
