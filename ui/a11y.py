"""Application-level accessibility naming + icon tooltips (5.3, F-13).

Honest scope: CustomTkinter widgets are canvas-drawn and Tkinter
exposes NO Windows UI Automation accessible-name API for them.
This module therefore provides *application-level* semantics:

- ``accessible_name(widget, name)`` — stores a semantic name on
  the widget (``_marwanaos_accessible_name``) so tests, future
  bridges and assistive tooling can read it. It does NOT create
  a native UIA name — documented platform limitation.
- ``icon_tip(widget, text)`` — a lightweight hover tooltip for
  icon-only controls (mouse discoverability). A tooltip alone
  is not screen-reader accessibility.
- ``label_icon_button(widget, name, tip=None)`` — convenience:
  name + optional tooltip in one call.

Names describe the ACTION, never the glyph.
"""
from __future__ import annotations

import tkinter as tk

_ATTR = "_marwanaos_accessible_name"


def accessible_name(widget, name: str):
    """Attach an application-level accessible name; returns widget."""
    try:
        setattr(widget, _ATTR, name)
    except Exception:
        pass
    return widget


def get_accessible_name(widget) -> str:
    return getattr(widget, _ATTR, "") or ""


class _Tooltip:
    """Minimal override-redirect hover label, owned by the widget."""

    __slots__ = ("_win", "_label")

    def __init__(self, widget, text: str):
        self._win = None
        self._label = None
        try:
            widget.bind("<Enter>", lambda _e: self.show(), add="+")
            widget.bind("<Leave>", lambda _e: self.hide(), add="+")
            widget.bind("<Destroy>", lambda _e: self.hide(), add="+")
        except Exception:
            return
        self._widget = widget
        self._text = text

    def show(self):
        w = getattr(self, "_widget", None)
        if self._win is not None or w is None:
            return
        try:
            if not w.winfo_exists():
                return
            top = tk.Toplevel(w.winfo_toplevel())
            top.overrideredirect(True)
            top.attributes("-topmost", True)
            top.configure(bg="#0E1622")
            lbl = tk.Label(top, text=self._text, bg="#0E1622",
                           fg="#D7E3F4", font=("Segoe UI", 9),
                           padx=8, pady=4)
            lbl.pack()
            x = w.winfo_rootx() + w.winfo_width() // 2
            y = w.winfo_rooty() + w.winfo_height() + 6
            top.geometry(f"+{x}+{y}")
            self._win, self._label = top, lbl
        except Exception:
            self._win = None

    def hide(self):
        win = self._win
        self._win = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass


def icon_tip(widget, text: str):
    """Attach a hover tooltip; returns the widget."""
    if not text:
        return widget
    try:
        _Tooltip(widget, text)
    except Exception:
        pass
    return widget


def label_icon_button(widget, name: str, tip: str | None = None):
    """Name an icon-only control (application-level) + tooltip."""
    accessible_name(widget, name)
    icon_tip(widget, tip if tip is not None else name)
    return widget
