"""MarwanaOS Whiteboard — V2.0 Official Application Integration."""
from apps.whiteboard_shell_v2 import ModernWhiteboardApp, build_initial_notebook
from core.window_manager import register_window

def open_whiteboard(app):
    """Launch the official MarwanaOS Whiteboard V2.0 application."""
    wb = ModernWhiteboardApp(parent=app)
    return wb
