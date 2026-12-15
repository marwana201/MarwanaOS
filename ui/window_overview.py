"""Desktop 3.4 — Window Overview: live cards for OPEN_WINDOWS.

Read-only projection of core.window_manager state — no second window
manager. Actions reuse the existing public lifecycle functions.
"""
from __future__ import annotations

import customtkinter as ctk

from core.window_manager import (
    OPEN_WINDOWS, _activate_window, _window_alive, close_managed_window,
    minimize_window, restore_window,
)
from ui import a11y, glass
from core.i18n import tr
from ui.design import (
    ACCENT, BG, BORDER, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, TEXT,
    font, primary, section_label, style_scroll,
)


class WindowOverview:
    """Overlay panel listing every managed window with real actions."""

    def __init__(self, desktop):
        self.desktop = desktop
        self.panel = None
        self._win = None

    # ------------------------------------------------------------ panel

    def toggle(self):
        if self.panel is not None and self.panel.winfo_exists():
            self.close()
        else:
            self.open()

    def open(self):
        if self.panel is not None and self.panel.winfo_exists():
            return
        frame = self.desktop.frame
        self._win, self.panel = glass.popup_window(
            frame, level="elevated", width=380,
            radius=18, highlight=True)
        panel = self.panel

        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 8))
        ctk.CTkLabel(header, text="OPEN VENSTERS",
                     font=font("micro", "bold", mono=True),
                     text_color=ACCENT).pack(side="left")
        _wo_close = ctk.CTkButton(header, text="✕", width=28, height=24, corner_radius=6,
                      fg_color="transparent", hover_color=PANEL_HOVER,
                      text_color=MUTED, font=font("small"),
                      command=self.close)
        a11y.label_icon_button(_wo_close, tr("a11y.close"), tr("a11y.close_tip"))
        _wo_close.pack(side="right")

        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        style_scroll(scroll)
        scroll.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self._cards = []
        self._sel = 0
        self._render(scroll)

        # Bind on the toplevel, not the glass panel: CTkFrame.bind proxies
        # to a focusless canvas, so these keys never fired. The toplevel is
        # in every descendant's bindtags.
        self._win.bind("<Escape>", lambda _e: self.close())
        self._win.bind("<Up>", self._nav)
        self._win.bind("<Down>", self._nav)
        self._win.bind("<Return>", self._activate_selected)

        # Centered on the monitor, clamped inside bounds and shifted up
        # when it would cover the taskbar — physical px via the shared
        # floating-panel helper.
        try:
            bounds = self.desktop.panel_bounds()
            avoid = self.desktop.taskbar_phys_rect()
        except Exception:
            bounds = avoid = None
        glass.position_floating_panel(
            self._win, panel, anchor="center",
            gap=10, margin=16, bounds=bounds, avoid=avoid,
            width=glass.ctk_px(panel, 380), radius=18)
        try:
            self.desktop.raise_taskbar()
        except Exception:
            pass

    def close(self):
        win = self._win
        self._win = None
        self.panel = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    # ------------------------------------------------------------ render

    def _render(self, scroll):
        live = [(w, d) for w, d in list(OPEN_WINDOWS.items())
                if _window_alive(w)]
        self._cards = []
        self._sel = 0
        if not live:
            ctk.CTkLabel(scroll, text="Geen open vensters",
                         font=font("body"), text_color=MUTED).pack(pady=30)
            return
        focused = getattr(self.desktop.master, "_focused_window", None)
        for window, data in live:
            minimized = bool(data.get("minimized"))
            active = window is focused or (
                not minimized and self._is_active(window))
            self._card(scroll, window, data, minimized, active)
        self._paint_selection()

    # ------------------------------------------------------- keyboard nav

    def _nav(self, event):
        if not self._cards:
            return "break"
        step = 1 if event.keysym == "Down" else -1
        self._sel = (self._sel + step) % len(self._cards)
        self._paint_selection()
        try:
            self._cards[self._sel][0].focus_set()
        except Exception:
            pass
        return "break"

    def _paint_selection(self):
        for i, (card, _w, _min) in enumerate(self._cards):
            try:
                card.configure(
                    border_color=ACCENT if i == self._sel else BORDER,
                    fg_color=PANEL_ACTIVE if i == self._sel else card._ov_bg)
            except Exception:
                pass

    def _activate_selected(self, _event=None):
        if not (0 <= self._sel < len(self._cards)):
            return "break"
        _card, window, minimized = self._cards[self._sel]
        try:
            if minimized:
                restore_window(window)
            else:
                _activate_window(window)
        except Exception:
            pass
        self.close()
        return "break"

    def _is_active(self, window):
        try:
            return bool(window.winfo_exists() and
                        str(window.state()) != "iconic" and
                        window.winfo_viewable())
        except Exception:
            return False

    # ---------------------------------------------------------- thumbnails

    _THUMB_W, _THUMB_H = 120, 68

    def _thumbnail(self, window, minimized):
        """Screen-capture thumbnail for visible windows.

        Minimized windows have no pixels to grab; occluded windows show
        whatever is on top — acceptable approximation for a quick overview.
        """
        if minimized:
            return None
        try:
            x, y = window.winfo_rootx(), window.winfo_rooty()
            w, h = window.winfo_width(), window.winfo_height()
            if w < 40 or h < 40:
                return None
            from PIL import Image, ImageGrab
            img = ImageGrab.grab(bbox=(x, y, x + w, y + h)).convert("RGB")
            img.thumbnail((self._THUMB_W, self._THUMB_H))
            # Letterbox onto a fixed-size canvas so every card aligns.
            canvas = Image.new("RGB", (self._THUMB_W, self._THUMB_H), BG)
            canvas.paste(img, ((self._THUMB_W - img.width) // 2,
                               (self._THUMB_H - img.height) // 2))
            return ctk.CTkImage(light_image=canvas,
                                size=(self._THUMB_W, self._THUMB_H))
        except Exception:
            return None

    def _card(self, parent, window, data, minimized, active):
        title = data.get("title") or "Venster"
        card = ctk.CTkFrame(parent, fg_color=PANEL_ACTIVE if active else PANEL,
                            corner_radius=10, border_width=1,
                            border_color=ACCENT if active else BORDER)
        card._ov_bg = PANEL_ACTIVE if active else PANEL
        card.pack(fill="x", pady=3)
        if hasattr(self, "_cards"):
            self._cards.append((card, window, minimized))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=8)

        state = "geminimaliseerd" if minimized else ("actief" if active else "open")
        thumb = self._thumbnail(window, minimized)
        if thumb is not None:
            card._thumb_img = thumb  # keep CTkImage alive
            ctk.CTkLabel(inner, image=thumb, text="").pack(
                side="left", padx=(0, 10))
        col = ctk.CTkFrame(inner, fg_color="transparent")
        col.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(col, text=title, font=font("small", "bold"),
                     text_color=TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(col, text=state, font=font("micro", mono=True),
                     text_color=ACCENT if active else MUTED,
                     anchor="w").pack(anchor="w")

        if minimized:
            primary(inner, "Herstellen",
                    lambda w=window: self._act(w, restore_window),
                    height=26, width=78).pack(side="right", padx=3)
        else:
            primary(inner, "Focus",
                    lambda w=window: self._act(w, _activate_window),
                    height=26, width=56).pack(side="right", padx=3)
            primary(inner, "Min",
                    lambda w=window: self._act(w, minimize_window),
                    height=26, width=44, fg_color=PANEL,
                    hover_color=PANEL_HOVER, text_color=TEXT).pack(side="right", padx=3)
        primary(inner, "Sluit",
                lambda w=window: self._act(w, close_managed_window),
                height=26, width=52, fg_color="#3A2230", hover_color="#4A2A3C",
                text_color="#FF9B9B").pack(side="right", padx=3)

        # Drag-to-move: pulling a card moves the real window with the
        # cursor (like PowerToys FancyZones-lite). Minimized windows
        # have no on-screen geometry — they stay click-only.
        if not minimized:
            self._bind_card_drag(card, window)

    def _bind_card_drag(self, card, window):
        """Bind drag on the card and its non-button descendants."""
        state = {"start": None, "moved": False, "orig": None}

        def _press(event):
            state["start"] = (event.x_root, event.y_root)
            state["moved"] = False
            state["orig"] = None

        def _motion(event):
            st = state["start"]
            if st is None:
                return
            dx, dy = event.x_root - st[0], event.y_root - st[1]
            if not state["moved"] and abs(dx) + abs(dy) < 6:
                return
            state["moved"] = True
            try:
                if str(window.state()) == "iconic":
                    return
                if state["orig"] is None:
                    state["orig"] = (window.winfo_rootx(),
                                     window.winfo_rooty())
                ox, oy = state["orig"]
                w, h = window.winfo_width(), window.winfo_height()
                nx = max(0, min(window.winfo_screenwidth() - w, ox + dx))
                ny = max(0, min(window.winfo_screenheight() - h, oy + dy))
                window.geometry(f"{w}x{h}+{nx}+{ny}")
                try:
                    window.lift()
                except Exception:
                    pass
            except Exception:
                pass

        def _release(event):
            state["start"] = None
            moved = state["moved"]
            state["moved"] = False
            state["orig"] = None
            if not moved:
                # Plain click on the card body = focus the window.
                try:
                    _activate_window(window)
                except Exception:
                    pass
                self.close()

        def walk(widget):
            try:
                if isinstance(widget, ctk.CTkButton):
                    return  # buttons keep their own click behavior
                widget.bind("<Button-1>", _press)
                widget.bind("<B1-Motion>", _motion)
                widget.bind("<ButtonRelease-1>", _release)
            except Exception:
                pass
            for child in widget.winfo_children():
                walk(child)

        walk(card)

    def _act(self, window, fn):
        try:
            fn(window)
        except Exception:
            pass
        # Re-render to reflect new state; close when nothing is left.
        try:
            if self.panel is not None and self.panel.winfo_exists():
                for child in self.panel.winfo_children():
                    child.destroy()
                header = ctk.CTkFrame(self.panel, fg_color="transparent")
                header.pack(fill="x", padx=16, pady=(14, 8))
                ctk.CTkLabel(header, text="OPEN VENSTERS",
                             font=font("micro", "bold", mono=True),
                             text_color=ACCENT).pack(side="left")
                _wo_close2 = ctk.CTkButton(header, text="✕", width=28, height=24,
                              corner_radius=6, fg_color="transparent",
                              hover_color=PANEL_HOVER, text_color=MUTED,
                              font=font("small"),
                              command=self.close)
                a11y.label_icon_button(_wo_close2, tr("a11y.close"), tr("a11y.close_tip"))
                _wo_close2.pack(side="right")
                scroll = ctk.CTkScrollableFrame(self.panel, fg_color="transparent")
                style_scroll(scroll)
                scroll.pack(fill="both", expand=True, padx=12, pady=(0, 12))
                self._render(scroll)
        except Exception:
            pass
