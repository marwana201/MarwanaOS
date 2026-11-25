"""Public entry point for the MarwanaOS Signature Boot 1.0."""

from __future__ import annotations

from typing import Any, Callable
import customtkinter as ctk

from ui.boot_controller import BootController
from ui.boot_renderer import BootRenderer


def create_boot_screen(app: Any, on_complete: Callable[[], None]) -> BootController:
    """Create the Signature Boot overlay and hand off to the desktop starter safely."""
    frame = ctk.CTkFrame(app, fg_color=BootRenderer.OBSIDIAN, corner_radius=0)
    frame.pack(fill="both", expand=True)
    frame.focus_set()

    renderer = BootRenderer(frame)

    def prepare_desktop() -> None:
        # Construct the desktop under the boot overlay
        on_complete()
        try:
            frame.lift()
        except Exception:
            pass

    def transition_to_desktop() -> None:
        # Reveal the prepared desktop with an iOS-style slide-up, then destroy
        # the boot overlay. Falls back to an instant destroy when motion is off.
        try:
            from core.config import load_config
            motion = load_config().get("motion", {})
            animated = motion.get("enabled", True)
        except Exception:
            animated = True

        if not animated:
            try:
                frame.destroy()
            except Exception:
                pass
            return

        try:
            frame.pack_forget()
            frame.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
            frame.lift()
        except Exception:
            try:
                frame.destroy()
            except Exception:
                pass
            return

        steps, step_ms = 24, 20  # ~480 ms butter-smooth slide
        state = {"i": 0}

        def tick() -> None:
            try:
                if not frame.winfo_exists():
                    return
                state["i"] += 1
                i = state["i"]
                t = min(1.0, i / steps)
                eased = t * t * t * (t * (t * 6.0 - 15.0) + 10.0)  # smootherstep
                frame.place_configure(rely=round(-1.06 * eased, 4))
                if i < steps:
                    app.after(step_ms, tick)
                else:
                    frame.destroy()
            except Exception:
                try:
                    frame.destroy()
                except Exception:
                    pass

        app.after(step_ms, tick)

    controller = BootController(app, renderer, transition_to_desktop, prepare_desktop)
    app.boot_controller = controller
    controller.start()
    return controller
