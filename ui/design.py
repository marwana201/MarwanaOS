"""Shared Scientific Minimalism palette and compact CTk component helpers."""
import customtkinter as ctk

from core.config import accent_color

NAVY="#09111D"; PANEL="#101B2A"; PANEL_ACTIVE="#193149"; CYAN=accent_color(); TEXT="#EAF3F8"; MUTED="#8FA9BB"

def primary(parent, text, command, **kwargs):
    kwargs.setdefault("fg_color", PANEL_ACTIVE)
    kwargs.setdefault("hover_color", "#24455E")
    kwargs.setdefault("text_color", TEXT)
    kwargs.setdefault("corner_radius", 8)
    return ctk.CTkButton(parent,text=text,command=command,**kwargs)

def menu_button(parent, text, command):
    return ctk.CTkButton(parent,text=text,command=command,fg_color="transparent",hover_color=PANEL_ACTIVE,anchor="w",height=32,text_color=TEXT,corner_radius=7)
