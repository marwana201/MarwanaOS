"""App-launch loading card — a quiet professional splash shown while a
managed app builds its UI synchronously.

Apps construct hundreds of CTk widgets inside ``open_*`` on the UI
thread; until now the user stared at nothing (or a half-built window)
for that whole time. ``AppRegistry.launch`` now shows this card first —
only for apps whose builds actually take long enough to notice
(learned per app, ~400 ms threshold) — so the wait reads as
"deliberate loading" instead of "frozen".
"""
from __future__ import annotations

import customtkinter as ctk

from core.i18n import tr
from ui import glass
from ui.design import (
    BG_DEEPEST, BORDER, MUTED, PANEL, TEXT, font, icon_badge,
)

WIDTH, HEIGHT = 340, 80


class AppLoader:
    """Borderless, topmost, rounded loading card centered on screen."""

    def __init__(self, master, name: str, icon: str) -> None:
        self.win = ctk.CTkToplevel(master)
        w = self.win
        try:
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.transient(master.winfo_toplevel())
        except Exception:
            pass
        try:
            sw, sh = master.winfo_screenwidth(), master.winfo_screenheight()
            w.geometry(f"{WIDTH}x{HEIGHT}+{(sw - WIDTH) // 2}"
                       f"+{(sh - HEIGHT) // 2}")
        except Exception:
            pass
        try:
            glass.apply_round_region(w, 14)
        except Exception:
            pass

        card = ctk.CTkFrame(w, fg_color=PANEL, corner_radius=14,
                            border_width=1, border_color=BORDER)
        card.pack(fill="both", expand=True)

        try:
            icon_badge(card, icon or "◈", size=36).pack(
                side="left", padx=(14, 12), pady=14)
        except Exception:
            pass

        col = ctk.CTkFrame(card, fg_color="transparent")
        col.pack(side="left", fill="both", expand=True, pady=10)
        ctk.CTkLabel(col, text=tr("app_loader.eyebrow"),
                     font=font("micro", "bold"), text_color=MUTED,
                     anchor="w").pack(anchor="w")
        ctk.CTkLabel(col, text=name, font=font("body", "bold"),
                     text_color=TEXT, anchor="w").pack(anchor="w")

        ctk.CTkLabel(card, text=tr("app_loader.loading"),
                     font=font("small"), text_color=MUTED).pack(
            side="right", padx=(0, 16))

        # Paint immediately: the caller blocks on the app build right
        # after this — without update_idletasks the card would only
        # appear once the build (and the freeze) already ended.
        try:
            w.update_idletasks()
        except Exception:
            pass

    def close(self) -> None:
        try:
            self.win.destroy()
        except Exception:
            pass


def maybe_show_loader(master, name: str, icon: str):
    """Show the card; returns it (or None on any failure — the launch
    must never break because the splash did)."""
    try:
        return AppLoader(master, name, icon)
    except Exception:
        return None
