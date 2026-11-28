import customtkinter as ctk
import sys

from core.hotkeys import ShortcutManager
from core.app_registry import AppRegistry
from core.config import load_config
from core.display_geometry import enable_per_monitor_dpi_awareness, primary_monitor_geometry
from core.ai_runtime import AIRuntimeManager
from core.event_bus import event_bus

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
            fg_color="#070B12"
        )

        # Accessibility: user-chosen interface scale (applies to all CTk widgets live).
        try:
            ctk.set_widget_scaling(
                float(load_config().get("accessibility", {}).get("text_scale", 1.0))
            )
        except Exception:
            pass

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
            if not load_config().get("startup", {}).get("minimized"):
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
        # Lets event_bus subscribers requesting on_gui_thread=True dispatch
        # through root.after() instead of running on the publisher's thread.
        event_bus.set_gui_root(self)
        self._palette_sequence = load_config().get("palette_hotkey", "<Control-space>")
        self.bind_all(self._palette_sequence, self.open_command_palette)
        self.bind_all("<Control-n>", lambda _e: self.toggle_notification_center())
        self.bind_all("<Control-comma>", lambda _e: self._open_settings())
        self._easter_progress = []
        self._craft_hold_job = None
        self.bind_all("<KeyPress>", self._handle_easter_egg, add="+")
        self.bind_all("<KeyPress-m>", self._start_craft_hold, add="+")
        self.bind_all("<KeyRelease-m>", self._cancel_craft_hold, add="+")
        self.bind("<Button-1>", self._close_menu_on_outside_click, add="+")

        # Background update check & broadcast poll at startup (non-blocking)
        self.after(3000, self._run_startup_checks)

        # Tell the updater (if this launch follows an update) that the new
        # build reached a working desktop — written on the first <Map> event
        # so it proves the event loop is running and the window is actually
        # rendered, not merely that __init__ returned.  Never raises; a
        # missing marker only means the updater rolls back.
        self._boot_marker_fired = False
        self._boot_marker_funcid = self.bind(
            "<Map>", self._write_boot_marker_once, add="+")
        # <Map> already fired when the root was first deiconified (before the
        # boot animation finished), so the bind alone would never trigger.
        # A short delayed call is the reliable proof that the event loop is
        # live and the desktop is mapped; the one-shot flag keeps it single.
        self.after(1200, self._write_boot_marker_once)

    def rebind_palette_hotkey(self):
        """Apply a changed palette_hotkey from settings without restart."""
        new_sequence = load_config().get("palette_hotkey", "<Control-space>")
        old_sequence = getattr(self, "_palette_sequence", None)
        if old_sequence == new_sequence:
            return
        if old_sequence:
            try:
                self.unbind_all(old_sequence, self.open_command_palette)
            except Exception:
                pass
        self._palette_sequence = new_sequence
        if new_sequence:
            self.bind_all(new_sequence, self.open_command_palette)

    def _write_boot_marker_once(self, _event=None):
        """One-shot: write the boot marker on the first root <Map> event.

        <Map> can only fire inside the running Tk event loop after the
        toplevel is actually rendered — proof that critical desktop init
        completed and the GUI event loop is live.  It does NOT prove every
        app window or service initialized; it proves the shell reached a
        visible, event-driven state.  Marker errors never block startup.
        """
        if self._boot_marker_fired:
            return
        self._boot_marker_fired = True
        funcid = getattr(self, "_boot_marker_funcid", None)
        if funcid is not None:
            try:
                self.unbind("<Map>", funcid)
            except Exception:
                pass
        try:
            if self.winfo_ismapped():
                from core.boot_marker import write_boot_marker
                write_boot_marker()
        except Exception:
            pass

    def _open_settings(self):
        app_def = self.registry.by_name("Settings", include_hidden=True)
        if app_def:
            self.registry.launch(app_def)

    def _run_startup_checks(self):
        """Asynchronously check for official updates and incoming broadcasts without stalling desktop."""
        try:
            from core.auto_update import auto_update_service
            from core.broadcast_service import broadcast_service
            if load_config().get("updates", {}).get("auto_check_on_startup", True):
                auto_update_service.check_for_updates_async(manual=False)
            broadcast_service.fetch_and_apply_new_broadcasts()
            self._maybe_auto_backup()
        except Exception:
            pass
        # Immediate remote pull + recurring poll every ~60s (network off-thread)
        try:
            self._broadcast_sync_tick()
        except Exception:
            pass

    def _broadcast_sync_tick(self):
        """Pull remote broadcasts from the GitHub feed, then surface them."""
        import threading

        def _worker():
            try:
                from core.broadcast_sync import pull_remote_broadcasts
                added, _ = pull_remote_broadcasts()
                if added and self.winfo_exists():
                    self.after(0, lambda: self._apply_remote_broadcasts())
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()
        try:
            self.after(60_000, self._broadcast_sync_tick)
        except Exception:
            pass

    def _apply_remote_broadcasts(self):
        try:
            from core.broadcast_service import broadcast_service
            broadcast_service.fetch_and_apply_new_broadcasts()
        except Exception:
            pass

    def _maybe_auto_backup(self):
        """Create a scheduled snapshot when backups.auto is daily/weekly and overdue."""
        import time as _time
        from core.config import APP_DATA_DIR, CONFIG_FILE
        mode = str(load_config().get("backups", {}).get("auto", "off"))
        if mode not in ("daily", "weekly"):
            return
        interval = 86400 if mode == "daily" else 604800
        backup_dir = APP_DATA_DIR / "backups"
        try:
            newest = max((f.stat().st_mtime for f in backup_dir.glob("*.mbak")), default=0)
        except OSError:
            newest = 0
        if _time.time() - newest < interval:
            return
        try:
            from core.backup import BackupManager
            from core.ai_lab import CHAT_FILE
            from core.chat_sessions import SESSIONS_FILE
            sources = [
                path for path in [
                    CONFIG_FILE,
                    APP_DATA_DIR / "notifications.json",
                    SESSIONS_FILE,
                    CHAT_FILE,
                ] if path.exists()
            ]
            if sources:
                BackupManager().create_snapshot(sources, label="auto", max_retention=10)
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


_INSTANCE_MUTEX = None


def _acquire_single_instance():
    """Hold a named Windows mutex for the process lifetime.

    Returns the mutex handle when this is the only MarwanaOS, ``None`` when
    another instance already owns it, and ``True`` on non-Windows platforms
    where the guard simply does not apply.
    """
    try:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                          ctypes.c_wchar_p]
        handle = kernel32.CreateMutexW(None, False, "MarwanaOS_SingleInstance")
        if not handle:
            return True  # cannot determine -> don't block startup
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return True


def main():
    global _INSTANCE_MUTEX
    if "--marwanacraft" in sys.argv:
        from apps.marwanacraft.game import run
        run()
        return

    _INSTANCE_MUTEX = _acquire_single_instance()
    if _INSTANCE_MUTEX is None:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("MarwanaOS", "MarwanaOS draait al.")
        root.destroy()
        return

    app = MarwanaOS()

    app.mainloop()


if __name__ == "__main__":

    main()
