"""Shared menu skin — VLOEIENDHEID F-20 / V-07.

Klein contract voor CTk-gebaseerde menu- en popup-oppervlakken.
Doel: één consistente item-stijl (hover, spacing, typografie,
disabled, separators) i.p.v. per-app varianten.

Grenzen:
- ``tk.Menu`` sites (taskbar/pin/power/desktop-context, marwana_chat,
  math_studio) renderen native Win32-menu's — die zijn niet te
  skinnen via CTk-tokens en vallen buiten dit contract.
- Card/panel-UI (Start Menu, Quick Settings, Notification Center)
  gebruikt deze helpers alleen voor echte *menu-achtige* regels,
  niet voor de panelen zelf.
"""
from __future__ import annotations

import customtkinter as ctk

from ui.design import (ACCENT_SOFT, BORDER, MUTED, PANEL_ACTIVE,
                       PANEL_HOVER, TEXT, font)

# Canonical menu geometry — één plek, geen magic numbers per app.
MENU_ITEM_HEIGHT = 30
MENU_ITEM_RADIUS = 8
MENU_ITEM_PADX = 12
MENU_SEP_HEIGHT = 1
MENU_LABEL_SIZE = "micro"

# font() resolved CTkFont — dat vereist een Tk-root, dus pas lazy in
# de factories (module-import mag zonder interpreter gebeuren).
def _item_font():
    return font("small")


MENU_ITEM_STYLE = dict(
    height=MENU_ITEM_HEIGHT,
    corner_radius=MENU_ITEM_RADIUS,
    fg_color="transparent",
    hover_color=PANEL_HOVER,
    text_color=TEXT,
)

MENU_ITEM_STYLE_MUTED = dict(
    MENU_ITEM_STYLE,
    text_color=MUTED,
)

MENU_ITEM_STYLE_DANGER = dict(
    MENU_ITEM_STYLE,
    hover_color="#3A2222",
    text_color="#E8A0A0",
)


def menu_item(parent, text, command, *,
              muted: bool = False, danger: bool = False,
              disabled: bool = False, **kw) -> ctk.CTkButton:
    """Standaard menu-regel: transparant oppervlak, PANEL_HOVER op
    hover, consistente radius/hoogte/typografie.

    ``command`` wordt vertraagd aangeroepen zodat de aanroeper de
    menu-surface eerst kan destroyen (``lambda: (m.destroy(), cmd())``
    patroon blijft werken — command zelf blijft synchron).
    """
    style = (MENU_ITEM_STYLE_DANGER if danger
             else MENU_ITEM_STYLE_MUTED if muted
             else MENU_ITEM_STYLE)
    style = dict(style)
    style.setdefault("font", _item_font())
    style.update(kw)
    btn = ctk.CTkButton(parent, text=text, command=command,
                        state="disabled" if disabled else "normal",
                        **style)
    btn.pack(fill="x", padx=MENU_ITEM_PADX, pady=1)
    return btn


def menu_separator(parent) -> ctk.CTkFrame:
    """Haarline separator tussen menu-groepen."""
    sep = ctk.CTkFrame(parent, fg_color=BORDER, height=MENU_SEP_HEIGHT,
                       corner_radius=0)
    sep.pack(fill="x", padx=MENU_ITEM_PADX, pady=4)
    return sep


def menu_group_label(parent, text) -> ctk.CTkLabel:
    """Klein muted sectielabel boven een menu-groep."""
    lbl = ctk.CTkLabel(parent, text=text, font=font(MENU_LABEL_SIZE),
                       text_color=MUTED, anchor="w")
    lbl.pack(fill="x", padx=MENU_ITEM_PADX, pady=(6, 2))
    return lbl


def menu_surface_kwargs() -> dict:
    """Surface-tokens voor een menu-popup zelf (CTkToplevel/Frame)."""
    return dict(fg_color=PANEL_ACTIVE, corner_radius=10,
                border_width=1, border_color=BORDER)
