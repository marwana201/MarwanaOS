"""Public entry point for the MarwanaOS Signature Boot 1.0."""

from __future__ import annotations

from typing import Any, Callable
import customtkinter as ctk

from ui.boot_controller import BootController
from ui.boot_renderer import BootRenderer


def create_boot_screen(app: Any, on_complete: Callable[[], None]) -> BootController:
    """Create the Signature Boot overlay and hand off to the desktop starter safely."""
    from core.startup_trace import mark as _startup_mark
    _startup_mark("boot_screen_frame_enter")
    frame = ctk.CTkFrame(app, fg_color=BootRenderer.OBSIDIAN, corner_radius=0)
    frame.pack(fill="both", expand=True)
    frame.focus_set()

    renderer = BootRenderer(frame)
    _startup_mark("boot_renderer_ready")

    def prepare_desktop() -> None:
        # Construct the desktop under the boot overlay
        on_complete()
        try:
            frame.lift()
        except Exception:
            pass

    def transition_to_desktop() -> None:
        # Destroy boot overlay revealing the prepared desktop cleanly
        try:
            from core.startup_trace import mark as _startup_mark
            _startup_mark("boot_overlay_destroyed")
        except Exception:
            pass
        try:
            frame.destroy()
        except Exception:
            pass

    controller = BootController(app, renderer, transition_to_desktop, prepare_desktop)
    _startup_mark("boot_controller_constructed")
    app.boot_controller = controller
    controller.start()
    _startup_mark("boot_controller_started")
    return controller
