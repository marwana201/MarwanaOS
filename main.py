import customtkinter as ctk
import sys

from core.hotkeys import ShortcutManager
from core.app_registry import AppRegistry
from core.config import load_config
from core.display_geometry import enable_per_monitor_dpi_awareness, primary_monitor_geometry
from core.ai_runtime import AIRuntimeManager

from ui.desktop import create_desktop
from ui.boot import create_boot_screen
from ui.command_palette import CommandPalette
from ui.animation_engine import AnimationEngine


ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


class MarwanaOS(ctk.CTk):

    def __init__(self):
        enable_per_monitor_dpi_awareness()
        super().__init__()

        # Keep the root hidden until Windows has applied its fullscreen style.
        # This prevents the boot overlay ever being exposed at the old default
        # window size before it occupies the primary display.
        self.withdraw()
        self.fullscreen_active = True
        self._windowed_geometry = None
        self._fullscreen_geometry_job = None

        self.title(
            "MarwanaOS"
        )

        self.minsize(
            1000,
            650
        )

        self._windowed_geometry = primary_monitor_geometry(self).windowed_geometry
        self._apply_fullscreen_geometry()
        self.bind("<F11>", self.toggle_fullscreen)

        self.configure(
            fg_color="#050505"
        )

        # ====================================================
        # STATE
        # ====================================================

        self.desktop_started = False
        self.registry = AppRegistry(self)
        self.palette = None
        self.animation = AnimationEngine(self, lambda: load_config().get("motion", {}))
        self.desktop = None
        self.ai_runtime = AIRuntimeManager()
        self.ai_runtime.ensure_running_background()


        # ====================================================
        # GLOBAL HOTKEY
        # ====================================================

        self.hotkey_manager = ShortcutManager(
            self,
            self.toggle_marwanaos
        )


        # ====================================================
        # BOOT SCREEN
        # ====================================================

        create_boot_screen(
            self,
            self.start_desktop
        )

        # Deiconify only after boot content and fullscreen geometry exist.
        self.after_idle(self._show_fullscreen)

    def _show_fullscreen(self):
        """Show the already-fullscreen root without a transient small window."""
        try:
            if self.fullscreen_active:
                self._apply_fullscreen_geometry()
            self.deiconify()
            self.lift()
        except Exception:
            # A normal decorated window remains a safe platform fallback.
            self.deiconify()

    def toggle_fullscreen(self, _event=None):
        """Retain F11 as a reversible fullscreen toggle for the main shell."""
        if self.fullscreen_active:
            self._cancel_fullscreen_geometry_job()
            self.fullscreen_active = False
            self.attributes("-fullscreen", False)
            # Let Windows restore decorations before applying the remembered
            # client bounds; doing it in the reverse order causes the old
            # fullscreen size to win on some DPI-scaled displays.
            self.after_idle(self._restore_windowed_geometry)
        else:
            self._windowed_geometry = self.geometry()
            self.fullscreen_active = True
            self._apply_fullscreen_geometry()
        return "break"

    def _restore_windowed_geometry(self):
        if not self.fullscreen_active and self._windowed_geometry:
            self.geometry(self._windowed_geometry)

    def _cancel_fullscreen_geometry_job(self):
        if self._fullscreen_geometry_job:
            try:
                self.after_cancel(self._fullscreen_geometry_job)
            except Exception:
                pass
            self._fullscreen_geometry_job = None

    def _apply_fullscreen_geometry(self):
        """Apply current-monitor bounds before and after the fullscreen style."""
        bounds = primary_monitor_geometry(self)
        self.geometry(bounds.fullscreen_geometry)
        self.attributes("-fullscreen", True)
        # Tk applies the Windows style asynchronously; repeating the geometry
        # on idle avoids a stale pre-fullscreen client size winning the race.
        self._cancel_fullscreen_geometry_job()
        self._fullscreen_geometry_job = self.after_idle(self._refresh_fullscreen_geometry)

    def _refresh_fullscreen_geometry(self):
        self._fullscreen_geometry_job = None
        if self.fullscreen_active:
            self.geometry(primary_monitor_geometry(self).fullscreen_geometry)


    # ========================================================
    # TOGGLE MARWANAOS
    # ========================================================

    def toggle_marwanaos(self):

        # ----------------------------------------------------
        # Nog aan het booten?
        # ----------------------------------------------------

        if not self.desktop_started:

            return


        # ----------------------------------------------------
        # MarwanaOS zichtbaar?
        # ----------------------------------------------------

        if self.state() == "withdrawn":

            self.deiconify()

            self.lift()

            self.focus_force()

        else:

            self.withdraw()


    # ========================================================
    # START DESKTOP
    # ========================================================

    def start_desktop(self):

        if self.desktop_started:

            return


        self.desktop_started = True


        self.desktop = create_desktop(self, self.registry, self.animation)
        self.bind_all("<Control-space>", self.open_command_palette)
        self.bind_all("<Control-n>", lambda _e: self.toggle_notification_center())
        self._easter_progress = []
        self._craft_hold_job = None
        self.bind_all("<KeyPress>", self._handle_easter_egg, add="+")
        self.bind_all("<KeyPress-m>", self._start_craft_hold, add="+")
        self.bind_all("<KeyRelease-m>", self._cancel_craft_hold, add="+")
        self.bind("<Button-1>", self._close_menu_on_outside_click, add="+")

        # Background update check & broadcast poll at startup (non-blocking)
        self.after(3000, self._run_startup_checks)

    def _run_startup_checks(self):
        """Asynchronously check for official updates and incoming broadcasts without stalling desktop."""
        try:
            from core.auto_update import auto_update_service
            from core.broadcast_service import broadcast_service
            auto_update_service.check_for_updates_async(manual=False)
            broadcast_service.fetch_and_apply_new_broadcasts()
        except Exception:
            pass

    def _handle_easter_egg(self, event):
        """Launch MarwanaCraft only after the classic hidden Konami sequence."""
        sequence = ("up", "up", "down", "down", "left", "right", "left", "right", "b", "a")
        key = event.keysym.casefold()
        expected = sequence[len(self._easter_progress)] if len(self._easter_progress) < len(sequence) else None
        self._easter_progress = self._easter_progress + [key] if key == expected else ([key] if key == sequence[0] else [])
        if len(self._easter_progress) == len(sequence):
            self._easter_progress = []
            game = self.registry.by_name("MarwanaCraft", include_hidden=True)
            if game:
                self.registry.launch(game)

    def _start_craft_hold(self, event):
        """Start the hidden game after Ctrl+M remains held for ten seconds."""
        if not event.state & 0x0004 or self._craft_hold_job:
            return
        self._craft_hold_job = self.after(10_000, self._launch_held_marwanacraft)

    def _cancel_craft_hold(self, _event=None):
        if self._craft_hold_job:
            try:
                self.after_cancel(self._craft_hold_job)
            except Exception:
                pass
            self._craft_hold_job = None

    def _launch_held_marwanacraft(self):
        self._craft_hold_job = None
        game = self.registry.by_name("MarwanaCraft", include_hidden=True)
        if game:
            self.registry.launch(game)

    def _close_menu_on_outside_click(self, event):
        if self.desktop:
            self.desktop.close_menu_on_outside_click(event)

    def toggle_notification_center(self):
        if self.desktop and hasattr(self.desktop, "toggle_notification_center"):
            self.desktop.toggle_notification_center()
        return "break"

    def open_command_palette(self, _event=None):
        if not self.desktop_started:
            return "break"
        if self.palette and self.palette.winfo_exists():
            self.palette.focus_force()
        else:
            self.palette = CommandPalette(self, self.registry)
        return "break"


    # ========================================================
    # CLOSE
    # ========================================================

    def destroy(self):

        if hasattr(self, "boot_controller"):
            self.boot_controller.cancel()

        if hasattr(
            self,
            "hotkey_manager"
        ):

            self.hotkey_manager.stop()

        if hasattr(self, "animation"):
            self.animation.shutdown()

        super().destroy()


def main():
    if "--marwanacraft" in sys.argv:
        from apps.marwanacraft.game import run
        run()
        return
    app = MarwanaOS()

    app.mainloop()


if __name__ == "__main__":

    main()
