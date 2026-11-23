import customtkinter as ctk
from PIL import Image
from PIL import ImageOps

from core.config import WALLPAPER_PATH, load_config
from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.notification_service import notification_service
from core.window_manager import set_taskbar
from ui.notification_center import NotificationCenter
from ui.start_menu import StartMenu
from ui.toast import ToastManager


class WallpaperCache:
    """Keep a few recently scaled backgrounds so a size can be shown again immediately."""

    def __init__(self, limit=4):
        self.limit = limit
        self._images = {}
        self._order = []
        self.hits = 0
        self.misses = 0

    def clear(self):
        self._images.clear()
        self._order.clear()

    def get(self, source, width, height, mode, token):
        key = (token, int(width), int(height), mode)
        cached = self._images.get(key)
        if cached is not None:
            self.hits += 1
            return cached
        self.misses += 1
        image = scale_wallpaper(source, width, height, mode)
        self._images[key] = image
        self._order.append(key)
        while len(self._order) > self.limit:
            self._images.pop(self._order.pop(0), None)
        return image


def scale_wallpaper(source, width, height, mode):
    """Scale one background the same way the desktop always has, at most once per size."""
    target = (max(1, int(width)), max(1, int(height)))
    if mode == "fill":
        return ImageOps.fit(source, target, method=Image.Resampling.LANCZOS)
    if mode == "fit":
        image = source.copy()
        image.thumbnail(target, Image.Resampling.LANCZOS)
        return image
    if mode == "stretch":
        return source.resize(target, Image.Resampling.LANCZOS)
    return source.copy()


class Desktop:

    def __init__(
        self,
        master,
        registry,
        animation
    ):

        self.master = master

        self.registry = registry
        self.start_menu_controller = StartMenu(self.frame if hasattr(self, "frame") else master, registry, animation)
        self.toast_manager = ToastManager(master)
        self.notification_center: NotificationCenter | None = None

        # ====================================================
        # DESKTOP FRAME
        # ====================================================

        self.frame = ctk.CTkFrame(
            master,
            fg_color="#080808",
            corner_radius=0
        )

        self.frame.pack(
            fill="both",
            expand=True
        )
        # The menu must be parented by the desktop frame, created just above.
        self.start_menu_controller.desktop = self.frame

        # ====================================================
        # WALLPAPER
        # ====================================================

        self.wallpaper = None
        self._wallpaper_source = None
        self._wallpaper_resize_job = None
        self._wallpaper_cache = WallpaperCache()
        self._wallpaper_token = 0
        self._wallpaper_shown = None
        self._wallpaper_applying = False
        self._wallpaper_rerun = False

        self.load_wallpaper()
        self.master.bind("<Configure>", self._queue_wallpaper_resize, add="+")

        # ====================================================
        # DESKTOP
        # ====================================================

        self.build_desktop()


    # ========================================================
    # WALLPAPER
    # ========================================================

    def load_wallpaper(self):
        config = load_config()
        chosen = config.get("personalization", {}).get("wallpaper_path")
        wallpaper_path = WALLPAPER_PATH if not chosen else __import__("pathlib").Path(chosen)
        if not wallpaper_path.exists():

            print(
                "[MarwanaOS] Wallpaper not found:"
                f" {wallpaper_path}"
            )

            return

        try:

            self._wallpaper_source = Image.open(wallpaper_path).copy()

            self.wallpaper_label = ctk.CTkLabel(
                self.frame,
                text="",
                image=None
            )

            self.wallpaper_label.place(
                x=0,
                y=0,
                relwidth=1,
                relheight=1
            )

            # It is created before every desktop control, so it already sits
            # behind the UI. Calling ``lower`` here can put it below CTkFrame's
            # internal canvas, which made selected backgrounds disappear.

            self._apply_wallpaper_size()

        except Exception as error:

            print(
                f"[MarwanaOS] Wallpaper error: {error}"
            )

    def reload_wallpaper(self):
        self._wallpaper_cache.clear()
        self._wallpaper_token += 1
        self._wallpaper_shown = None
        if hasattr(self, "wallpaper_label"):
            self.wallpaper_label.destroy()
        self.load_wallpaper()

    def _queue_wallpaper_resize(self, _event=None):
        if self._wallpaper_resize_job:
            try: self.master.after_cancel(self._wallpaper_resize_job)
            except Exception: pass
        self._wallpaper_resize_job = self.master.after(120, self._apply_wallpaper_size)

    def _apply_wallpaper_size(self):
        """Scale the existing image to the actual client size after F11/DPI changes."""
        self._wallpaper_resize_job = None
        if self._wallpaper_applying:
            self._wallpaper_rerun = True
            return
        self._wallpaper_applying = True
        try:
            self._scale_wallpaper()
        finally:
            self._wallpaper_applying = False
            if self._wallpaper_rerun:
                self._wallpaper_rerun = False
                self._queue_wallpaper_resize()

    def _scale_wallpaper(self):
        if self._wallpaper_source is None or not hasattr(self, "wallpaper_label"):
            return
        try:
            if not self.wallpaper_label.winfo_exists():
                return
        except Exception:
            return
        width, height = max(1, self.frame.winfo_width()), max(1, self.frame.winfo_height())
        if width <= 1 or height <= 1:
            return
        mode = load_config().get("personalization", {}).get("wallpaper_mode", "fill")
        key = (self._wallpaper_token, width, height, mode)
        if key == self._wallpaper_shown and self.wallpaper is not None:
            return
        image = self._wallpaper_cache.get(
            self._wallpaper_source, width, height, mode, self._wallpaper_token
        )
        self.wallpaper = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
        self.wallpaper_label.configure(image=self.wallpaper)
        self._wallpaper_shown = key


    # ========================================================
    # DESKTOP UI
    # ========================================================

    def build_desktop(self):

        # ====================================================
        # TITLE
        # ====================================================

        title = ctk.CTkLabel(
            self.frame,
            text="MarwanaOS",
            font=ctk.CTkFont(
                size=32,
                weight="bold"
            ),
            text_color="#FFFFFF"
        )

        title.place(
            x=35,
            y=30
        )


        subtitle = ctk.CTkLabel(
            self.frame,
            text="SYSTEM ONLINE",
            font=ctk.CTkFont(
                size=12
            ),
            text_color="#777777"
        )

        subtitle.place(
            x=38,
            y=72
        )


        # ====================================================
        # SYSTEM STATUS
        # ====================================================

        status = ctk.CTkFrame(
            self.frame,
            width=230,
            height=120,
            fg_color="#0D0D0D",
            corner_radius=15
        )

        status.place(
            relx=1.0,
            x=-35,
            y=30,
            anchor="ne"
        )


        ctk.CTkLabel(
            status,
            text="SYSTEM STATUS",
            font=ctk.CTkFont(
                size=13,
                weight="bold"
            ),
            text_color="#777777"
        ).pack(
            anchor="w",
            padx=18,
            pady=(15, 8)
        )


        ctk.CTkLabel(
            status,
            text="●  CORE ONLINE",
            text_color="#55CC88",
            font=("Consolas", 11)
        ).pack(
            anchor="w",
            padx=18,
            pady=2
        )


        ctk.CTkLabel(
            status,
            text="●  DISPLAY ONLINE",
            text_color="#55CC88",
            font=("Consolas", 11)
        ).pack(
            anchor="w",
            padx=18,
            pady=2
        )


        ctk.CTkLabel(
            status,
            text="●  PYTHON ONLINE",
            text_color="#55CC88",
            font=("Consolas", 11)
        ).pack(
            anchor="w",
            padx=18,
            pady=2
        )


        # ====================================================
        # TASKBAR
        # ====================================================

        self.taskbar = ctk.CTkFrame(
            self.frame,
            height=58,
            fg_color="#0B0B0B",
            corner_radius=0
        )

        self.taskbar.place(
            relx=0,
            rely=1,
            anchor="sw",
            relwidth=1
        )


        # ====================================================
        # MARWANAOS START BUTTON
        # ====================================================

        self.start_button = ctk.CTkButton(
            self.taskbar,
            text="MarwanaOS",
            width=150,
            height=40,
            corner_radius=8,
            fg_color="#151515",
            hover_color="#252525",
            font=ctk.CTkFont(
                size=14,
                weight="bold"
            ),
            command=self.toggle_start_menu
        )

        self.start_button.pack(
            side="left",
            padx=10,
            pady=9
        )

        ctk.CTkButton(self.taskbar, text="⌕  Search", width=110, height=40, corner_radius=8,
                      fg_color="#151515", hover_color="#252525", command=self.master.open_command_palette).pack(side="left", padx=2, pady=9)

        set_taskbar(self.taskbar)

        # ====================================================
        # NOTIFICATION CENTER TRAY BUTTON & INDICATOR
        # ====================================================
        self.notification_center = NotificationCenter(self.frame, on_state_change=self._on_notif_center_toggle)
        self.notif_button = ctk.CTkButton(
            self.taskbar,
            text="🔔  0",
            width=70,
            height=40,
            corner_radius=8,
            fg_color="#151515",
            hover_color="#252525",
            font=("Segoe UI", 12),
            command=self.toggle_notification_center,
        )
        self.notif_button.pack(side="right", padx=10, pady=9)

        # Update notification badge on events
        self._update_notif_badge()
        event_bus.subscribe(SystemEvents.NOTIFICATION_CREATED, lambda _e: self._update_notif_badge())
        event_bus.subscribe(SystemEvents.NOTIFICATION_READ, lambda _e: self._update_notif_badge())
        event_bus.subscribe(SystemEvents.NOTIFICATION_DISMISSED, lambda _e: self._update_notif_badge())
        event_bus.subscribe(SystemEvents.NOTIFICATION_CLEARED, lambda _e: self._update_notif_badge())

    def _on_notif_center_toggle(self, is_open: bool) -> None:
        if hasattr(self, "notif_button") and self.notif_button.winfo_exists():
            self.notif_button.configure(fg_color="#223145" if is_open else "#151515")

    def _update_notif_badge(self) -> None:
        if not hasattr(self, "notif_button") or not self.notif_button.winfo_exists():
            return
        unread = notification_service.get_unread_count()
        if unread > 0:
            self.notif_button.configure(
                text=f"🔔  {unread}",
                text_color="#58D6E8",
            )
        else:
            self.notif_button.configure(
                text="🔔",
                text_color="#888888",
            )

    def toggle_notification_center(self) -> None:
        if self.notification_center:
            self.notification_center.toggle()


    # ========================================================
    # START MENU
    # ========================================================

    def toggle_start_menu(self):
        self.start_menu_controller.toggle()
        return

        # ----------------------------------------------------
        # MENU BESTAAT → SLUITEN
        # ----------------------------------------------------

        if self.start_menu is not None:

            try:

                if self.start_menu.winfo_exists():

                    self.start_menu.destroy()
                    self.start_menu = None

                    return

            except Exception:

                self.start_menu = None


        # ----------------------------------------------------
        # MENU OPENEN
        # ----------------------------------------------------

        self.start_menu = ctk.CTkFrame(
            self.frame,
            width=300,
            height=500,
            fg_color="#0D0D0D",
            corner_radius=15,
            border_width=1,
            border_color="#252525"
        )

        self.start_menu.place(
            x=20,
            rely=1.0,
            y=-70,
            anchor="sw"
        )


        # ====================================================
        # TITLE
        # ====================================================

        ctk.CTkLabel(
            self.start_menu,
            text="MarwanaOS",
            font=ctk.CTkFont(
                size=24,
                weight="bold"
            ),
            text_color="#FFFFFF"
        ).pack(
            anchor="w",
            padx=22,
            pady=(20, 2)
        )


        ctk.CTkLabel(
            self.start_menu,
            text="APPLICATIONS",
            font=ctk.CTkFont(
                size=11,
                weight="bold"
            ),
            text_color="#666666"
        ).pack(
            anchor="w",
            padx=23,
            pady=(0, 15)
        )


        # ====================================================
        # APPLICATIONS
        # ====================================================

        for definition in self.registry.apps:
            if definition.hidden:
                continue
            self.create_start_button(f"{definition.icon}  {definition.name}", definition)


        # ====================================================
        # STATUS
        # ====================================================

        ctk.CTkLabel(
            self.start_menu,
            text="SYSTEM READY  ●",
            font=("Consolas", 10),
            text_color="#55CC88"
        ).pack(
            anchor="w",
            padx=27,
            pady=15
        )


    # ========================================================
    # START MENU BUTTON
    # ========================================================

    def create_start_button(
        self,
        text,
        definition
    ):

        button = ctk.CTkButton(
            self.start_menu,
            text=text,
            height=40,
            corner_radius=8,
            fg_color="#111111",
            hover_color="#1D1D1D",
            anchor="w",
            command=lambda: self.open_app(definition)
        )

        button.pack(
            fill="x",
            padx=15,
            pady=3
        )


    # ========================================================
    # OPEN APP
    # ========================================================

    def open_app(
        self,
        definition
    ):

        if self.start_menu is not None:

            try:
                self.start_menu.destroy()
            except Exception:
                pass

            self.start_menu = None

        self.registry.launch(definition)


    # ========================================================
    # FRAME
    # ========================================================

    def get_frame(self):

        return self.frame

    def close_menu_on_outside_click(self, event):
        menu = self.start_menu_controller
        if menu.is_open():
            x, y = event.x_root, event.y_root
            inside_menu = (menu.menu.winfo_rootx() <= x <= menu.menu.winfo_rootx() + menu.menu.winfo_width()
                           and menu.menu.winfo_rooty() <= y <= menu.menu.winfo_rooty() + menu.menu.winfo_height())
            inside_start = (self.start_button.winfo_rootx() <= x <= self.start_button.winfo_rootx() + self.start_button.winfo_width()
                            and self.start_button.winfo_rooty() <= y <= self.start_button.winfo_rooty() + self.start_button.winfo_height())
            if not inside_menu and not inside_start:
                menu.close()

        # Also close notification center if clicked outside
        if self.notification_center and self.notification_center.is_open():
            panel = self.notification_center.panel
            if panel and panel.winfo_exists():
                x, y = event.x_root, event.y_root
                inside_panel = (panel.winfo_rootx() <= x <= panel.winfo_rootx() + panel.winfo_width()
                                and panel.winfo_rooty() <= y <= panel.winfo_rooty() + panel.winfo_height())
                inside_notif_btn = (hasattr(self, "notif_button") and self.notif_button.winfo_exists()
                                    and self.notif_button.winfo_rootx() <= x <= self.notif_button.winfo_rootx() + self.notif_button.winfo_width()
                                    and self.notif_button.winfo_rooty() <= y <= self.notif_button.winfo_rooty() + self.notif_button.winfo_height())
                if not inside_panel and not inside_notif_btn:
                    self.notification_center.close()


# ============================================================
# PUBLIC DESKTOP ENTRY POINT
# ============================================================

def create_desktop(master, registry, animation):

    desktop = Desktop(
        master, registry, animation
    )

    return desktop
