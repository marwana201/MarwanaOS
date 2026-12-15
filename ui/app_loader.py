"""App-launch loading card — a quiet professional splash shown while a
managed app builds its UI synchronously.

Apps construct hundreds of CTk widgets inside ``open_*`` on the UI
thread; until now the user stared at nothing (or a half-built window)
for that whole time. ``AppRegistry.launch`` now shows this card first —
only for apps whose builds actually take long enough to notice
(learned per app, ~400 ms threshold) — so the wait reads as
"deliberate loading" instead of "frozen".

WP-UNIFIED-APP-EXPERIENCE-01: subprocess-based launches (Whiteboard,
MarwanAI WebView2) pump the Tk event loop during their handshake, so
the card stays alive and can show REAL startup phases via
``report_status()`` — never a faked "ready".
"""
from __future__ import annotations

import customtkinter as ctk

from core.i18n import tr
from ui import glass
from ui.design import (
    BG_DEEPEST, BORDER, MUTED, PANEL, TEXT, font, icon_badge,
)

WIDTH, HEIGHT = 340, 80

_active: "AppLoader | None" = None


class AppLoader:
    """Borderless, topmost, rounded loading card centered on screen."""

    def __init__(self, master, name: str, icon: str) -> None:
        global _active
        self.win = ctk.CTkToplevel(master)
        w = self.win
        self._closed = False
        self._status_text = ""
        self._dots = 0
        self._loading_base = tr("app_loader.loading")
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
        self._status_lbl = ctk.CTkLabel(
            col, text="", font=font("small"), text_color=MUTED,
            anchor="w")
        # Verborgen tot de eerste echte statusfase binnenkomt.
        self._loading_lbl = ctk.CTkLabel(
            card, text=self._loading_base,
            font=font("small"), text_color=MUTED)
        self._loading_lbl.pack(side="right", padx=(0, 16))
        self._animate_dots()

        # Paint immediately: the caller blocks on the app build right
        # after this — without update_idletasks the card would only
        # appear once the build (and the freeze) already ended.
        try:
            w.update_idletasks()
        except Exception:
            pass
        _active = self

    # -- status ------------------------------------------------------

    def set_status(self, text: str) -> None:
        """Toon een echte startup-fase (bijv. 'Window created').
        Thread-safe: marshal naar de Tk-thread via after()."""
        if self._closed:
            return
        try:
            self.win.after(0, self._apply_status, str(text or ""))
        except Exception:
            pass

    def _apply_status(self, text: str) -> None:
        try:
            self._status_text = text
            if text:
                self._status_lbl.configure(text=text)
                self._status_lbl.pack(anchor="w")
        except Exception:
            pass

    def _animate_dots(self) -> None:
        """Subtiele ellipsis op 'Laden…' — alleen zichtbaar terwijl de
        loader leeft; stopt vanzelf bij destroy."""
        try:
            if self._closed:
                return
            self._dots = (self._dots + 1) % 4
            self._loading_lbl.configure(
                text=self._loading_base + "." * self._dots)
            self.win.after(350, self._animate_dots)
        except Exception:
            pass

    def close(self) -> None:
        global _active
        self._closed = True
        if _active is self:
            _active = None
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


def report_status(text: str) -> None:
    """Update de e-tekst van de actieve loader — thread-safe.
    No-op als er geen loader zichtbaar is."""
    loader = _active
    if loader is not None:
        loader.set_status(text)
