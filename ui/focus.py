"""Lifecycle-safe focus helpers for transient Tk and CustomTkinter widgets."""

from tkinter import TclError


def safe_focus(widget, *, force=False):
    """Focus a live widget only; return False when its Tcl command has vanished."""
    if widget is None:
        return False
    try:
        if not widget.winfo_exists():
            return False
        root = widget.winfo_toplevel()
        if not root.winfo_exists():
            return False
        (widget.focus_force if force else widget.focus_set)()
        return True
    except TclError:
        # Widgets may be destroyed between winfo_exists() and the focus request.
        return False


def schedule_focus(widget, delay=0, *, force=False):
    """Schedule one cancellable focus request and cancel it on widget destruction."""
    state = {"job": None}

    def cancel(_event=None):
        job = state.get("job")
        if job:
            try:
                widget.after_cancel(job)
            except TclError:
                pass
            state["job"] = None

    def apply():
        state["job"] = None
        safe_focus(widget, force=force)

    try:
        widget.bind("<Destroy>", cancel, add="+")
        state["job"] = widget.after(delay, apply)
    except TclError:
        return None
    return state["job"]
