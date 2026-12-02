"""Password entry with an integrated show/hide eye toggle.

Wraps a :class:`customtkinter.CTkEntry` in a transparent holder frame:
the entry keeps its normal look and a small eye button sits flush against
its right edge. Toggling only flips the entry's ``show`` option — the
value, cursor position and form state are never touched.

Keyboard: the toggle is a real ``tk.Canvas`` with ``takefocus`` — Tab
to it and press Space or Return; the mouse works via <Button-1>.

Root cause note: ``entry.configure(show=None)`` is a *silent no-op* in
Tkinter — the mask stays in place. The mask must be a string; use ``""``
to reveal. That was the defect behind the broken "Toon wachtwoord"
checkbox in the account window.

Usage::

    holder = password_entry(parent, placeholder_text="…")
    holder.pack(fill="x", padx=16, pady=3)
    entry = holder.password_entry          # the CTkEntry inside
    text_limits.guard_paste(entry, "password")
"""

from __future__ import annotations

import tkinter as tk
from typing import Any, Callable

import customtkinter as ctk

from ui.design import ACCENT, MUTED


def _resolve_color(color: Any) -> str:
    """CTk theme colors are [light, dark] pairs — pick by appearance."""
    if isinstance(color, (list, tuple)):
        try:
            idx = 1 if str(ctk.get_appearance_mode()).lower() == "dark" else 0
            return str(color[idx])
        except Exception:
            return str(color[-1])
    return str(color or "")


class _EyeToggle(tk.Canvas):
    """Canvas-drawn eye / eye-off button (no emoji/font dependency)."""

    def __init__(self, master: Any, command: Callable[[], None], *,
                 size: int = 30, bg: str, **kwargs: Any) -> None:
        super().__init__(
            master, width=size, height=size,
            bg=bg, highlightthickness=0, bd=0,
            cursor="hand2", takefocus=1, **kwargs)
        self._command = command
        self.visible = False
        self._bind_events()
        self._draw()

    def _bind_events(self) -> None:
        self.bind("<Button-1>", lambda _e: self._invoke())
        self.bind("<space>", lambda _e: (self._invoke(), "break")[1])
        self.bind("<Return>", lambda _e: (self._invoke(), "break")[1])
        self.bind("<Configure>", lambda _e: self._draw())

    def _invoke(self) -> None:
        try:
            self._command()
        except Exception:
            pass

    def set_visible(self, visible: bool) -> None:
        self.visible = bool(visible)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        cx, cy = w / 2, h / 2
        rx, ry = w * 0.30, h * 0.22
        color = ACCENT if self.visible else MUTED
        # Eye outline (almond shape).
        self.create_oval(cx - rx, cy - ry, cx + rx, cy + ry,
                         outline=color, width=1.6)
        if self.visible:
            r = min(w, h) * 0.10
            self.create_oval(cx - r, cy - r, cx + r, cy + r,
                             fill=color, outline="")
        else:
            # Slash across the eye = hidden state.
            self.create_line(w * 0.24, h * 0.76, w * 0.76, h * 0.24,
                             fill=color, width=1.8)


def password_entry(parent: Any, *, mask: str = "•",
                   eye_bg: str | None = None, **entry_kwargs: Any
                   ) -> ctk.CTkFrame:
    """Create an entry + eye toggle; returns the holder frame.

    The inner :class:`CTkEntry` is available as ``holder.password_entry``.
    ``mask`` is the character shown while hidden (default bullet).
    ``eye_bg`` overrides the toggle background; by default the entry's
    own ``fg_color`` is reused so the button blends with the field.
    """
    holder = ctk.CTkFrame(parent, fg_color="transparent")
    entry = ctk.CTkEntry(holder, show=mask, **entry_kwargs)
    entry.pack(side="left", fill="both", expand=True)

    try:
        bg = _resolve_color(entry.cget("fg_color"))
        if bg in ("", "transparent"):
            bg = ""
    except Exception:
        bg = ""
    if not bg:
        bg = _resolve_color(eye_bg) if eye_bg else "#0D1724"
    elif eye_bg:
        bg = _resolve_color(eye_bg)

    state = {"visible": False}

    def _toggle() -> None:
        state["visible"] = not state["visible"]
        # "" reveals — never None (silent no-op, mask stays).
        entry.configure(show="" if state["visible"] else mask)
        try:
            toggle.set_visible(state["visible"])
        except Exception:
            pass

    toggle = _EyeToggle(holder, _toggle, bg=bg)
    toggle.pack(side="left", padx=(4, 2))

    holder.password_entry = entry
    holder.eye_toggle = toggle
    return holder
