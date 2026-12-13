"""Shared dialog contract — Increment 5.1 (F-07-rest).

One reusable contract for CTkToplevel dialogs: ownership,
transient, explicit modality, safe grab release, Escape
handling, focus restoration and cleanup. Application code
keeps full control of content/layout — this module only owns
the *window contract*.

Modality is classified explicitly — never inferred:

- ``modal=True``  → decision dialogs that require an answer
  (confirm/warning/input). grab_set + focus_force + Escape
  closes as *cancel* (never silently discards: callers pass
  ``on_escape`` for unsaved-work guards).
- ``modal=False`` → modeless utility/info windows. No grab;
  Escape closes only when ``escape_closes=True``.

Escape never destroys data by itself — it routes through
``on_escape`` (default: close-as-cancel). Callers with
unsaved work pass a guard that decides.
"""
from __future__ import annotations

import customtkinter as ctk


class DialogResult:
    """Lightweight result marker for migrated dialogs."""

    def __init__(self, accepted: bool = False):
        self.accepted = accepted


def _alive(widget) -> bool:
    try:
        return bool(widget is not None and widget.winfo_exists())
    except Exception:
        return False


def open_dialog(parent, *, title: str, geometry: str | None = None,
                modal: bool = True, escape_closes: bool = True,
                on_escape=None, resizable: bool = False,
                minsize=None, transient: bool = True,
                on_close=None, **toplevel_kwargs):
    """Create a contract-conform CTkToplevel dialog.

    Returns the toplevel. The caller packs content into it.

    - ``modal=True`` grabs input, forces focus, releases the
      grab on *every* destroy path (close button, Escape,
      programmatic destroy, parent destruction).
    - ``on_escape``: optional callable invoked on Escape
      *instead of* a plain close — return True to suppress
      the close (unsaved-work guard).
    - ``on_close``: optional callable invoked once on destroy
      (cleanup hook) — fires for every close path.
    """
    dlg = ctk.CTkToplevel(parent)
    dlg.title(title)
    if geometry:
        dlg.geometry(geometry)
        # Small screens: a fixed dialog size can exceed the work
        # area (titlebar/close off-screen). Shrink + centre once —
        # same clamp managed app windows get in register_window.
        try:
            from core.window_manager import clamp_geometry_to_work_area
            dlg.geometry(clamp_geometry_to_work_area(dlg, geometry))
        except Exception:
            pass
    if minsize:
        try:
            dlg.minsize(*minsize)
        except Exception:
            pass
    if not resizable:
        try:
            dlg.resizable(False, False)
        except Exception:
            pass
    try:
        dlg.configure(fg_color="transparent")
    except Exception:
        pass

    # Ownership/transient — keep the dialog owned by the shell so
    # it cannot orphan activation or outlive the parent silently.
    if transient:
        try:
            dlg.transient(parent.winfo_toplevel())
        except Exception:
            try:
                dlg.transient(parent)
            except Exception:
                pass

    state = {"grabbed": False, "closed": False, "on_close": on_close}

    def _release_grab():
        if not state["grabbed"]:
            return
        state["grabbed"] = False
        try:
            dlg.grab_release()
        except Exception:
            pass

    def _finish():
        """Single cleanup path — idempotent, safe on any destroy."""
        if state["closed"]:
            return
        state["closed"] = True
        try:
            dlg.unbind("<KeyPress-Escape>")
        except Exception:
            pass
        _release_grab()
        cb = state["on_close"]
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def _request_close():
        if state["closed"] or not _alive(dlg):
            return
        try:
            dlg.destroy()
        except Exception:
            pass

    # Escape → on_escape guard or plain close-as-cancel.
    def _on_escape(_event=None):
        if state["closed"]:
            return "break"
        if on_escape is not None:
            try:
                if on_escape():
                    return "break"  # guard suppressed the close
            except Exception:
                pass
        _request_close()
        return "break"

    if escape_closes:
        # CTkToplevel does not deliver the <Escape> event alias to
        # widget bindings; <KeyPress-Escape> is the same physical
        # key event and does reach them (and matches synthetic
        # event_generate('<Escape>') too).
        try:
            dlg.bind("<KeyPress-Escape>", _on_escape)
        except Exception:
            pass

    # Destroy hook — covers close button, WM close, parent destroy,
    # programmatic destroy: grab is always released, on_close fires
    # exactly once.
    try:
        dlg.bind("<Destroy>", lambda _e: _finish())
    except Exception:
        pass
    # Parent destruction must not leave a live dialog behind.
    try:
        parent.bind("<Destroy>", lambda _e: _request_close(),
                    add="+")
    except Exception:
        pass

    if modal:
        # grab after the window is mapped; deferred so the dialog is
        # actually visible before it takes input.
        def _grab():
            if state["closed"] or not _alive(dlg):
                return
            try:
                dlg.grab_set()
                state["grabbed"] = True
            except Exception:
                pass
            try:
                dlg.focus_force()
            except Exception:
                pass
        try:
            dlg.after(50, _grab)
        except Exception:
            pass

    return dlg


def confirm_dialog(parent, *, title: str, message: str,
                   confirm_text: str = "OK",
                   cancel_text: str = "Annuleren",
                   destructive: bool = False,
                   geometry: str = "420x180"):
    """Standard modal confirmation — returns True on confirm.

    Blocking-free: result delivered via ``on_result`` callback
    (``on_result(bool)``) OR return value when used synchronously
    is not possible with CTk — callers should use the callback.
    For a synchronous feel use ``result = {"v": False}`` pattern.
    """
    result = {"value": False, "done": False}

    def _build():
        dlg = open_dialog(parent, title=title, geometry=geometry,
                          modal=True, escape_closes=True)
        body = ctk.CTkFrame(dlg, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=16)
        ctk.CTkLabel(body, text=message, wraplength=360,
                     justify="left").pack(anchor="w", pady=(0, 14))
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")

        def _ok():
            result["value"] = True
            result["done"] = True
            try:
                dlg.destroy()
            except Exception:
                pass

        def _cancel():
            result["done"] = True
            try:
                dlg.destroy()
            except Exception:
                pass

        try:
            from ui.design import primary, DANGER
            btn = primary(row, confirm_text, _ok, height=32)
            if destructive:
                try:
                    btn.configure(fg_color=DANGER)
                except Exception:
                    pass
            btn.pack(side="right", padx=(8, 0))
        except Exception:
            ctk.CTkButton(row, text=confirm_text, command=_ok,
                          height=32).pack(side="right", padx=(8, 0))
        ctk.CTkButton(row, text=cancel_text, command=_cancel,
                      fg_color="transparent", height=32,
                      border_width=1).pack(side="right")

    _build()
    return result


__all__ = ["open_dialog", "confirm_dialog", "DialogResult"]
