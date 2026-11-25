"""MarwanaOS Whiteboard — V2.0 Official Application Integration."""
from pathlib import Path
from tkinter import messagebox

from apps.whiteboard_shell_v2 import ModernWhiteboardApp
from core.whiteboard.persistence import WhiteboardPersistence

_active_whiteboard = None


def _existing_whiteboard():
    """Return the live whiteboard instance, or None if it was closed."""
    global _active_whiteboard
    wb = _active_whiteboard
    if wb is None:
        return None
    try:
        if wb.root.winfo_exists():
            return wb
    except Exception:
        pass
    _active_whiteboard = None
    return None


def open_whiteboard(app, path=None, objects=None):
    """Launch or reuse the official MarwanaOS Whiteboard V2.0 application.

    If a whiteboard window is already open it is reused (raised to front)
    instead of spawning a duplicate — this makes "send to whiteboard" behave
    like a drop target. ``objects`` is an optional list of ``WhiteboardObject``
    instances inserted onto the active page.
    """
    global _active_whiteboard
    wb = _existing_whiteboard()
    if wb is None:
        wb = ModernWhiteboardApp(parent=app)
        _active_whiteboard = wb
    else:
        try:
            wb.root.deiconify()
            wb.root.lift()
            wb.root.focus_force()
        except Exception:
            pass
    if path:
        loaded_doc, message = WhiteboardPersistence.load_document(path)
        if loaded_doc:
            wb._set_document(loaded_doc, Path(path))
        else:
            messagebox.showerror("Whiteboard", f"Kon bestand niet openen.\n{message}", parent=wb.root)
    if objects:
        wb.add_objects(list(objects), description="Math Studio werkblad")
    return wb
