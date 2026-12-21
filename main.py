# MS-06ae: opt-in startup tracing — first import so python_entry is the
# earliest measurable point; zero-cost when MARWANAOS_STARTUP_TRACE unset.
from core.startup_trace import mark as _startup_mark
_startup_mark("python_entry")

import customtkinter as ctk
import sys
from tkinter import TclError

from core.hotkeys import ShortcutManager
from core.app_registry import AppRegistry
from core.config import load_config
from core.display_geometry import enable_per_monitor_dpi_awareness, primary_monitor_geometry
from core.ai_runtime import AIRuntimeManager
from core.event_bus import event_bus
from core.logger import get_logger

from ui.desktop import create_desktop
from ui.boot import create_boot_screen
from ui.command_palette import CommandPalette
from ui.animation_engine import AnimationEngine

_startup_mark("imports_done")


# Thema_keuze uit config["appearance"] ("dark"|"light") — de
# first-run-keuze en/of SettingsAppearance schrijven deze waarde;
# ongeldige/ontbrekende waarden vallen terug op dark.
try:
    _boot_appearance = str(load_config().get("appearance", "dark")
                           or "dark").strip().lower()
except Exception:
    _boot_appearance = "dark"
ctk.set_appearance_mode("light" if _boot_appearance == "light" else "dark")
ctk.set_default_color_theme("dark-blue")

_log = get_logger("Shell")


class MarwanaOS(ctk.CTk):

    def __init__(self):
        _startup_mark("app_init_enter")
        enable_per_monitor_dpi_awareness()
        super().__init__()
        _startup_mark("ctk_root_created")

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
        _startup_mark("registry_ready")
        try:
            from core.app_lifecycle import register_app_instance
            register_app_instance(self)
        except Exception:
            pass
        _startup_mark("app_lifecycle_done")
        try:
            from core.tutorials.engine import set_app_launcher
            set_app_launcher(self._launch_app_for_tutorial)
        except Exception:
            pass
        _startup_mark("tutorials_launcher_done")
        # Whiteboard host: warmed ~20s after boot (see _run_startup_checks)
        # so first open is instant; still lazy-spawned on demand if the
        # warmup hasn't landed yet. Job Objects prevent orphans (B1).
        self.palette = None
        self.animation = AnimationEngine(self, lambda: load_config().get("motion", {}))
        _startup_mark("animation_engine_ready")
        self.desktop = None
        self.ai_runtime = AIRuntimeManager()
        _startup_mark("ai_runtime_constructed")
        self.ai_runtime.ensure_running_background()
        _startup_mark("ai_runtime_background_started")


        # ====================================================
        # GLOBAL HOTKEY
        # ====================================================

        self.hotkey_manager = ShortcutManager(
            self,
            self.toggle_marwanaos
        )
        _startup_mark("hotkeys_ready")

        # ====================================================
        # BOOT SCREEN
        # ====================================================

        create_boot_screen(
            self,
            self.start_desktop
        )
        _startup_mark("boot_screen_created")

        # Deiconify only after boot content and fullscreen geometry exist.
        self.after_idle(self._show_fullscreen)
        _startup_mark("window_show_scheduled")

        # Windows can iconify the fullscreen shell without any Python
        # call (Win+D, Win+M, show-desktop click, taskbar gestures) and
        # Tk does not reliably emit <Unmap> for it — the window just
        # silently drops to the Windows desktop with no way back for a
        # mouse-only user. Poll the state and restore automatically:
        # withdraw() (Alt-a hide) reports "withdrawn", not "iconic",
        # so the intended hide path is unaffected.
        self._iconic_watch_job = None
        self._shell_state_last = None
        self.after(500, self._watch_iconic_state)

    def _watch_iconic_state(self):
        """Shell-state watchdog: catch EVERY abnormal root state.

        Withdraw (Alt-a) reports "withdrawn" and is intentional. Anything
        else — iconic (Windows minimize), unmapped while supposedly
        visible, off-screen geometry — is logged with full state so the
        next reproduction names the culprit instead of guessing.
        """
        try:
            if not self.winfo_exists():
                return
            state = self.state()
            mapped = self.winfo_ismapped()
            geom = self.geometry()
            abnormal = None
            if state == "iconic" and not getattr(self, "_shutting_down", False):
                abnormal = "iconic"
                _log.warning(
                    "Root became iconic (Windows minimize) — restoring")
                self.deiconify()
                self.lift()
                if self.fullscreen_active:
                    self._apply_fullscreen_geometry()
                if self.desktop is not None:
                    self.desktop.raise_taskbar()
                self.focus_force()
            elif (self.desktop_started
                    and state not in ("withdrawn", "iconic")
                    and not mapped):
                abnormal = f"unmapped(state={state})"
            elif (self.desktop_started
                    and state not in ("withdrawn", "iconic")
                    and not self._geometry_on_screen()):
                abnormal = f"offscreen(geom={geom})"
            # The acrylic taskbar twin is an owned window: Windows can
            # hide it together with the root (withdraw/restore cycles)
            # and lift() alone cannot remap it — heal it here so no code
            # path can leave the shell visible without its taskbar.
            if (self.desktop_started
                    and state not in ("withdrawn", "iconic")
                    and self.desktop is not None):
                twin = getattr(self.desktop, "_taskbar_win", None)
                # WP-04: tijdens foreign-fullscreen-suppressie is de twin
                # bewust Win32-hidden (ShowWindow SW_HIDE) — de heal mag
                # 'm dan NIET deiconify'en, dat zou de capsule boven het
                # fullscreen-venster terugzetten. raise_taskbar() is al
                # guarded; deiconify() hier niet.
                if twin is not None and not getattr(
                        self.desktop, "_taskbar_suppressed", False):
                    try:
                        if not twin.winfo_exists():
                            pass
                        elif not self.desktop.taskbar_win_visible():
                            abnormal = abnormal or "taskbar-unmapped"
                            _log.warning(
                                "Acrylic taskbar hidden while shell "
                                "visible — deiconify + raise")
                            twin.deiconify()
                            self.desktop.raise_taskbar()
                    except Exception:
                        pass
            # DWM can silently drop the acrylic accent policy while the
            # twin stays Win32-visible — the capsule then renders as an
            # invisible rectangle (buttons float, no backdrop). raise_
            # taskbar() re-applies the policy, so run it on a slow cadence
            # (~10s) as a heal for any drop that no event path caught.
            if (self.desktop_started
                    and state not in ("withdrawn", "iconic")
                    and self.desktop is not None):
                self._acrylic_tick = getattr(self, "_acrylic_tick", 0) + 1
                if self._acrylic_tick >= 20:
                    self._acrylic_tick = 0
                    try:
                        self.desktop.raise_taskbar()
                    except Exception:
                        pass
            snapshot = (state, mapped, geom)
            if snapshot != self._shell_state_last:
                _log.info("Shell state: state=%s mapped=%s geom=%s%s",
                          state, mapped, geom,
                          f" [ABNORMAL: {abnormal}]" if abnormal else "")
                self._shell_state_last = snapshot
        except Exception:
            pass
        try:
            self._iconic_watch_job = self.after(
                500, self._watch_iconic_state)
        except Exception:
            pass

    def _geometry_on_screen(self) -> bool:
        """True when the root rect intersects the primary monitor."""
        try:
            import re as _re
            m = _re.match(r"(\d+)x(\d+)([+-]\d+)?([+-]\d+)?", self.geometry())
            if not m:
                return True
            w, h = int(m.group(1)), int(m.group(2))
            x = int(m.group(3) or 0)
            y = int(m.group(4) or 0)
            bounds = primary_monitor_geometry(self)
            return (x < bounds.left + bounds.width
                    and x + w > bounds.left
                    and y < bounds.top + bounds.height
                    and y + h > bounds.top)
        except Exception:
            return True

    def _show_fullscreen(self):
        """Show the already-fullscreen root without a transient small window."""
        _startup_mark("window_show_enter")
        try:
            if self.fullscreen_active:
                self._apply_fullscreen_geometry()
            _startup_mark("window_geometry_applied")
            _startup_cfg = load_config()
            _startup_mark("window_config_read")
            if not _startup_cfg.get("startup", {}).get("minimized"):
                # <Map> binds only now: the transient pre-withdraw map was
                # already drained before this idle callback ran, so the next
                # <Map> is the real deiconify mapping (MS-06az).
                self._window_map_funcid = self.bind(
                    "<Map>", self._on_root_map_once, add="+")
                self.deiconify()
                _startup_mark("window_deiconify_done")
                self.lift()
                _startup_mark("window_lift_done")
                _startup_mark("window_shown")
                if self.desktop is not None:
                    self.desktop.raise_taskbar()
            else:
                # Started hidden: leave a toast hint so the user knows
                # MarwanaOS is alive and how to bring it back.
                try:
                    self.after(1500, self._notify_minimized_start)
                except Exception:
                    pass
        except Exception:
            # A normal decorated window remains a safe platform fallback.
            self.deiconify()

    def _on_root_map_once(self, _event=None):
        """MS-06az: first <Map> after deiconify — OS-level mapping evidence.

        Bound lazily inside ``_show_fullscreen`` so the transient map from
        root creation (before ``withdraw()``) can never consume the one-shot.
        Mark-only callback: it runs no startup work and the window lifecycle
        never depends on it.
        """
        if getattr(self, "_window_map_fired", False):
            return
        self._window_map_fired = True
        try:
            _startup_mark("window_map_event")
            funcid = getattr(self, "_window_map_funcid", None)
            if funcid is not None:
                try:
                    self.unbind("<Map>", funcid)
                except Exception:
                    pass
                self._window_map_funcid = None
        except Exception:
            pass

    def _notify_minimized_start(self):
        """Toast shown when MarwanaOS boots into startup.minimized —
        otherwise there is no visible sign the shell is running."""
        try:
            if self.state() not in ("withdrawn", "iconic"):
                return
            from core.notification_service import notification_service
            notification_service.notify(
                "MarwanaOS draait op de achtergrond",
                "Druk op Alt+A om MarwanaOS te tonen.",
                source_app="System", priority="normal",
                category="system", persistent=False)
        except Exception:
            pass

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
        # MarwanaOS verborgen? (withdraw via Alt-a, of iconic
        # als Windows zelf minimaliseerde — bijv. Win+D of de
        # show-desktop hoek)
        # ----------------------------------------------------

        if self.state() in ("withdrawn", "iconic"):

            _log.info("Alt-a hotkey: restoring shell (state=%s)", self.state())
            self.deiconify()

            self.lift()

            # An iconic restore can lose the fullscreen style on some
            # Windows builds — re-assert monitor bounds.
            if self.fullscreen_active:
                self._apply_fullscreen_geometry()

            if self.desktop is not None:
                self.desktop.raise_taskbar()
                # Windows can re-hide the OWNED acrylic twin a beat
                # AFTER the owner's deiconify — re-assert once the
                # event queue settles, and once more for slow machines.
                for _ms in (250, 800):
                    try:
                        self.after(_ms, self._reassert_taskbar)
                    except Exception:
                        pass

            self.focus_force()

        else:

            _log.info("Alt-a hotkey: hiding shell (withdraw)")
            self.withdraw()
            # De acrylic taskbar is een owned window en verdwijnt met de
            # owner — expliciet SW_HIDE als garantie zodat de capsule
            # nooit op het kale Windows-bureaublad blijft staan.
            try:
                if self.desktop is not None:
                    self.desktop.hide_taskbar()
            except Exception:
                pass


    def _reassert_taskbar(self):
        """Delayed taskbar re-raise after an Alt+A restore — cheap
        no-op when the twin is already visible."""
        try:
            d = getattr(self, "desktop", None)
            if d is not None and self.state() not in ("withdrawn",):
                d.raise_taskbar()
        except Exception:
            pass

    # ========================================================
    # START DESKTOP
    # ========================================================

    def start_desktop(self):

        if self.desktop_started:

            return


        self.desktop_started = True
        _startup_mark("desktop_build_start")


        self.desktop = create_desktop(self, self.registry, self.animation)
        _startup_mark("desktop_created")
        # Restore the persisted Connected session in the background so the
        # access token is validated/refreshed before account-dependent
        # components make their first call. Never blocks desktop startup.
        try:
            from core.connected.auth import account_auth
            account_auth.kickoff_restore()
        except Exception:
            pass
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

        # Pre-build the start menu hidden shortly after the desktop
        # appears — the first open() then hits the keep-alive warm path
        # and is instant instead of building ~500 widgets on demand.
        self.after(3500, self._warm_start_menu)

        # Test/automation hook: MARWANAOS_AUTOOPEN="App A,App B" launches the
        # named registry apps shortly after startup, staggered so each window
        # can finish building. Inert unless the env var is set — no effect on
        # normal users or the update channel.
        try:
            import os as _os
            _auto = _os.environ.get("MARWANAOS_AUTOOPEN", "")
            _names = [n.strip() for n in _auto.split(",") if n.strip()]
            for _i, _name in enumerate(_names):
                self.after(6000 + _i * 9000,
                           lambda n=_name: self._launch_app_for_tutorial(n))
        except Exception:
            pass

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

    def _warm_start_menu(self):
        """Hidden pre-build of the launcher (see warmup()).

        E-04R.3: warms the ECLIPSE launcher; falls back to the legacy
        StartMenu warmup when the launcher mount failed."""
        try:
            desk = getattr(self, "desktop", None)
            launcher = getattr(desk, "launcher", None)
            if launcher is not None:
                launcher.warmup()
                return
            menu = getattr(desk, "start_menu_controller", None)
            if menu is not None:
                menu.warmup()
        except Exception:
            pass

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
        try:
            # Only consume the one-shot once the marker is actually
            # written: the after(1200) fallback can fire while the root is
            # still unmapped (boot animation), and unbinding <Map> there
            # would lose the marker forever on slow boots.
            if self.winfo_ismapped():
                from core.boot_marker import write_boot_marker
                write_boot_marker()
                _startup_mark("boot_marker_written")
                # Same desktop-ready proof registers one successful boot in
                # the install/usage history (Phase 1).  Never raises; a
                # history problem must not affect startup or the marker.
                try:
                    from core.install_history import record_boot
                    record_boot()
                except Exception:
                    pass
                self._boot_marker_fired = True
                # Phase 5: evaluate onboarding/update-intro eligibility once
                # the desktop is proven ready.  Deferred + fully guarded —
                # tutorial UI must never affect boot or the marker.
                try:
                    self.after(800, self._maybe_show_tutorial_intro)
                except Exception:
                    pass
                funcid = getattr(self, "_boot_marker_funcid", None)
                if funcid is not None:
                    try:
                        self.unbind("<Map>", funcid)
                    except Exception:
                        pass
        except Exception:
            pass

    def _maybe_show_tutorial_intro(self):
        """Phase 5 coordinator entry point — runs once per desktop-ready
        boot, fully guarded.  Decides between update intro and first-use
        onboarding; never blocks startup."""
        try:
            from core.tutorials import coordinator
            decision = coordinator.evaluate()
            kind = decision.get("kind")
            if kind == coordinator.KIND_UPDATE_INTRO:
                from ui.tutorials.welcome import show_update_intro
                show_update_intro(decision["releases"])
            elif kind == coordinator.KIND_ONBOARDING:
                from core.tutorials import onboarding
                onboarding.offer_onboarding()
                from ui.tutorials.welcome import show_first_run, show_welcome
                # WP-INSTALLER-PREMIUM-01: eerste start = compacte
                # taal/thema-keuze, daarna de tour-keuze (of direct
                # overslaan). DeChoices landen in dezelfde config-sleutels
                # als Settings — niets wordt dubbelgevraagd.
                def _after_first_run(accepted):
                    if accepted:
                        show_welcome()
                    else:
                        try:
                            coordinator.choose_onboarding("skip")
                        except Exception:
                            pass
                show_first_run(on_done=_after_first_run)
        except Exception:
            pass

    def _open_settings(self):
        app_def = self.registry.by_name("Settings", include_hidden=True)
        if app_def:
            self.registry.launch(app_def)

    def _launch_app_for_tutorial(self, app_id: str) -> bool:
        """Open the app an app-bound tutorial guides through.

        Injected into the tutorial engine via ``set_app_launcher`` —
        called only when the tutorial has targeted steps and none of
        its targets are live (i.e. the window is not open).  Returns
        False when the app cannot be launched; the engine then lets
        steps block honestly instead of failing."""
        try:
            definition = self.registry.by_name(app_id,
                                               include_hidden=True)
            if definition is None or getattr(definition, "hidden", False):
                return False
            self.registry.launch(definition)
            return True
        except Exception:
            return False

    def _run_startup_checks(self):
        """Asynchronously check for official updates and incoming broadcasts without stalling desktop."""
        try:
            from core.auto_update import auto_update_service
            from core.broadcast_service import broadcast_service
            if load_config().get("updates", {}).get("auto_check_on_startup", True):
                auto_update_service.check_for_updates_async(manual=False)
            broadcast_service.fetch_and_apply_new_broadcasts()
        except Exception:
            pass
        # aparte try: een falende broadcast-fetch mag de backup niet skippen
        try:
            self._maybe_auto_backup()
        except Exception:
            pass
        # Immediate remote pull + recurring poll every ~60s (network off-thread)
        try:
            self._broadcast_sync_tick()
        except Exception:
            pass
        # Whiteboard warmup (opzettelijk vertraagd): de pywebview+
        # WebView2-host doet er seconden over om te spawnen — therefore
        # the first open felt like a full load. Warming ~20s after boot
        # keeps startup snappy AND makes the first open instant.
        # Orphan-risk uit PERFORMANCE_AUDIT B1 is opgelost: de host zit
        # in een kill-on-close Job Object.
        try:
            self.after(20000, lambda: __import__(
                "apps.whiteboard", fromlist=["warmup"]).warmup())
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
    # GRACEFUL SHUTDOWN / RESTART
    # ========================================================

    def restart(self):
        """Graceful restart: same close path as shutdown(), then the
        process relaunches itself once the old instance is gone."""
        if getattr(self, "_shutting_down", False):
            return
        import os
        if getattr(sys, "frozen", False):
            self._restart_argv = [sys.executable] + list(sys.argv[1:])
        else:
            self._restart_argv = [
                sys.executable, os.path.abspath(__file__)
            ] + list(sys.argv[1:])
        self.shutdown()

    def shutdown(self):
        """Graceful MarwanaOS shutdown (taskbar power button).

        Desktop panels close instantly, every managed window runs its own
        WM_DELETE_WINDOW path (each fades itself out), the desktop fades,
        and only then does the root get destroyed — nothing is torn down
        mid-animation.
        """
        if getattr(self, "_shutting_down", False):
            return
        self._shutting_down = True

        try:
            if self.desktop is not None:
                self.desktop._close_sibling_panels("shutdown")
        except Exception:
            pass

        # Dispatch every window's close path NOW — apps run their cleanup
        # and start their own close fade. destroy() skips re-dispatching.
        self._windows_close_dispatched = True
        try:
            from core import window_manager as _wm
            _wm.close_all_managed_windows()
        except Exception:
            pass

        motion = bool(load_config().get("motion", {}).get("enabled", True))
        steps, step_ms = (10, 30) if motion else (1, 1)

        def tick():
            i = getattr(self, "_shutdown_step", 0) + 1
            self._shutdown_step = i
            try:
                if i <= steps:
                    self.attributes("-alpha", round(1.0 - i / steps, 3))
                    self.after(step_ms, tick)
                else:
                    # Per-window close fades take ~190-300ms; give them
                    # room to finish before the interpreter is torn down.
                    self.after(320 if motion else 0, self.destroy)
            except Exception:
                try:
                    self.destroy()
                except Exception:
                    pass

        self.after(step_ms, tick)

    # ========================================================
    # CLOSE
    # ========================================================

    @staticmethod
    def _is_dead_widget_focus(tb) -> bool:
        """True when the traceback ends inside tkinter's ``Misc.focus``.

        That is the signature of CustomTkinter's deferred focus-restore
        (``after(1|10ms, saved_widget.focus)`` after every
        withdraw/deiconify cycle): the captured widget can belong to a
        window that teardown already destroyed. The match is a name
        prefix: it covers ``focus`` AND any sibling whose name starts
        with ``focus`` inside ``tkinter/__init__.py`` (e.g. ``focus_set``,
        ``focus_force``, ``focus_displayof``). It is still bounded to
        dead-widget ``TclError: invalid command name`` /
        ``bad window path name`` reports, so genuine non-Tcl focus bugs
        in app code still surface.
        """
        while tb is not None:
            code = tb.tb_frame.f_code
            if code.co_name.startswith("focus") and code.co_filename.replace(
                    "\\", "/").endswith("tkinter/__init__.py"):
                return True
            tb = tb.tb_next
        return False

    def report_callback_exception(self, exc, val, tb):
        """Keep benign dead-widget focus noise off stderr.

        CustomTkinter schedules a delayed ``.focus`` restore after every
        withdraw/deiconify cycle; when the target widget was destroyed
        first (per-window close AND app shutdown), Tkinter prints
        ``TclError: invalid command name`` via the callback reporter.
        Suppress ONLY that exact pattern — TclError + ``invalid command
        name`` raised through ``Misc.focus``. Every other callback
        exception, including other TclErrors and all focus_set bugs,
        keeps default reporting. This FILTERS framework teardown noise;
        it does not fix the underlying CTk race (third-party code).
        """
        if isinstance(val, TclError) \
                and ("invalid command name" in str(val)
                     or "bad window path name" in str(val)) \
                and self._is_dead_widget_focus(tb):
            return
        super().report_callback_exception(exc, val, tb)

    def destroy(self):

        self._shutting_down = True

        if hasattr(self, "boot_controller"):
            self.boot_controller.cancel()

        # Let every managed window run its own close path first — Notes
        # joins its autosave write there, other apps run cleanup hooks.
        # Without this, root teardown skips WM_DELETE_WINDOW entirely.
        # Skipped when shutdown() already dispatched the close paths.
        if not getattr(self, "_windows_close_dispatched", False):
            try:
                from core import window_manager as _wm
                _wm.close_all_managed_windows()
            except Exception:
                pass

        if hasattr(
            self,
            "hotkey_manager"
        ):

            self.hotkey_manager.stop()

        if hasattr(self, "animation"):
            self.animation.shutdown()

        # Stop owned child processes BEFORE interpreter teardown: the
        # whiteboard pywebview host and the local uvicorn backend must
        # not outlive the shell (Job Objects cover crashes; this covers
        # the clean path).
        try:
            from apps.whiteboard import shutdown_whiteboard
            shutdown_whiteboard()
        except Exception:
            pass
        try:
            from apps.geogebra_studio import shutdown_geogebra_studio
            shutdown_geogebra_studio()
        except Exception:
            pass
        try:
            from core.connected.backend_host import shutdown_backend
            shutdown_backend()
        except Exception:
            pass

        super().destroy()

        # Restart handoff: the process is still alive here (destroy()
        # only tears down widgets), so spawning now relaunches MarwanaOS
        # right after this instance exits — the single-instance mutex is
        # already released by then.
        restart_argv = getattr(self, "_restart_argv", None)
        if restart_argv:
            try:
                import subprocess
                subprocess.Popen(restart_argv, close_fds=True)
            except Exception:
                pass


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
    if "--marwanai-web" in sys.argv:
        # R4f: frozen-build entry for the spawned WebView2 workspace —
        # same role as `python -m apps.marwanai_web.host --workspace`.
        from apps.marwanai_web.host import workspace_main
        workspace_main()
        return
    if "--boot-audio-helper-spike" in sys.argv:
        # MS-06bf-1 spike: headless self-spawn helper entry — must run
        # before mutex/UI startup. Temporary; removed with the spike.
        from boot_audio_spike import helper_main
        helper_main()
        return
    if "--boot-audio-helper" in sys.argv:
        # MS-06bf-3: production boot-audio helper process — owns all
        # pygame/SDL mixer calls so mixer.init's ~8s GIL block can never
        # starve the UI process. Runs before mutex/UI startup.
        from ui.boot_audio_helper import helper_main
        helper_main()
        return

    _INSTANCE_MUTEX = _acquire_single_instance()
    _startup_mark("mutex_done")
    if _INSTANCE_MUTEX is None:
        import tkinter as tk
        from tkinter import messagebox
        # MS-06d.1 P3b: identify the running channel when reliably known;
        # never expose paths, mutex names or internal identifiers.
        try:
            from core.distribution_channel import read_channel_marker
            _ch = read_channel_marker()
        except Exception:
            _ch = ""
        _suffix = {
            "github": " (GitHub-versie)",
            "store": " (Microsoft Store-versie)",
        }.get(_ch, "")
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(
            "MarwanaOS",
            "MarwanaOS draait al" + _suffix + ".\n\n"
            "Sluit eerst het openstaande MarwanaOS-venster, of werk "
            "verder in dat venster.\n\n"
            "MarwanaOS kan niet tweemaal tegelijk starten — dit voorkomt "
            "dat instellingen en gegevens door elkaar lopen.")
        root.destroy()
        return

    # MS-06d.1 P3b: record this instance's channel for second launches.
    try:
        from core.distribution_channel import write_channel_marker
        write_channel_marker()
    except Exception:
        pass
    _startup_mark("channel_marker_done")

    _startup_mark("app_construct_start")
    app = MarwanaOS()
    _startup_mark("app_construct_done")

    # Warm the Connected backend in the background (dev/local only —
    # backend_host no-ops for remote URLs, packaged builds and tests).
    try:
        from core.connected.backend_host import warm_start
        warm_start()
    except Exception:
        pass

    _startup_mark("mainloop_enter")
    app.mainloop()


if __name__ == "__main__":

    main()
