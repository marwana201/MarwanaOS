import customtkinter as ctk
from datetime import datetime
from PIL import Image
from PIL import ImageDraw
from PIL import ImageEnhance
from PIL import ImageFilter
from PIL import ImageFont
from PIL import ImageOps

from core.config import WALLPAPER_PATH, load_config
from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.notification_service import notification_service
from core.window_manager import set_taskbar
from ui.design import (
    ACCENT, BG_ALT, BG_DEEPEST, BORDER, MUTED, PANEL, PANEL_ACTIVE,
    PANEL_HOVER, TEXT, animated_hover, font,
)
from ui.motion import motion_enabled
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


_GREETING_FONT_CACHE: dict = {}


def _greeting_font(size: int, bold: bool = False):
    key = (size, bold)
    cached = _GREETING_FONT_CACHE.get(key)
    if cached is not None:
        return cached
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    try:
        font_obj = ImageFont.truetype(name, size)
    except Exception:
        try:
            font_obj = ImageFont.truetype("arial.ttf", size)
        except Exception:
            font_obj = ImageFont.load_default()
    _GREETING_FONT_CACHE[key] = font_obj
    return font_obj


def scale_wallpaper(source, width, height, mode):
    """Scale one background the same way the desktop always has, at most once per size."""
    target = (max(1, int(width)), max(1, int(height)))
    if mode == "fill":
        return ImageOps.fit(source, target, method=Image.Resampling.LANCZOS)
    if mode == "stretch":
        return source.resize(target, Image.Resampling.LANCZOS)
    if mode in ("fit", "center"):
        # Whole image stays visible; the letterbox area is filled with a
        # blurred, dimmed copy of the same wallpaper so no black bars show.
        canvas = source.resize(target, Image.Resampling.LANCZOS)
        canvas = canvas.filter(ImageFilter.GaussianBlur(30))
        canvas = ImageEnhance.Brightness(canvas).enhance(0.9)
        fitted = source.copy()
        fitted.thumbnail(target, Image.Resampling.LANCZOS)
        canvas.paste(
            fitted,
            ((target[0] - fitted.width) // 2, (target[1] - fitted.height) // 2),
        )
        return canvas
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
            fg_color=BG_DEEPEST,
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
        self._wallpaper_base = image
        self._set_wallpaper(self._compose_greeting(image))
        self._wallpaper_shown = key

    def _set_wallpaper(self, image) -> None:
        try:
            if not self.wallpaper_label.winfo_exists():
                return
        except Exception:
            return
        try:
            scaling = self.wallpaper_label._get_widget_scaling()
        except Exception:
            scaling = 1.0
        if not scaling or scaling <= 0:
            scaling = 1.0
        # Tk reports physical pixels while CTkImage multiplies `size` by the
        # DPI factor — divide it back out, otherwise the photo overflows the
        # label and the wallpaper renders zoomed/cropped (greeting off-screen).
        disp_size = (max(1, round(image.width / scaling)),
                     max(1, round(image.height / scaling)))
        self.wallpaper = ctk.CTkImage(light_image=image, dark_image=image, size=disp_size)
        self.wallpaper_label.configure(image=self.wallpaper)

    def _compose_greeting(self, image, y_offset: int = 0):
        """Burn the greeting/date line into the wallpaper.

        CustomTkinter labels can never be truly transparent over an image —
        their internal canvas always paints a solid bg — so the text is
        composited into the wallpaper pixels instead.
        """
        try:
            now = datetime.now()
            hour = now.hour
            greeting = ("Goedemorgen" if hour < 12
                        else "Goedemiddag" if hour < 18 else "Goedenavond")
            date_line = now.strftime("%A %d %B %Y").capitalize()
            img = image.copy()
            draw = ImageDraw.Draw(img)
            title_font = _greeting_font(30, True)
            sub_font = _greeting_font(12)
            ty = 30 + y_offset
            draw.text((42, ty + 2), greeting, font=title_font, fill=(3, 5, 9))
            draw.text((40, ty), greeting, font=title_font, fill=(255, 255, 255))
            sy = 75 + y_offset
            line = f"{date_line}  ·  MARWANAOS"
            draw.text((45, sy + 1), line, font=sub_font, fill=(3, 5, 9))
            draw.text((44, sy), line, font=sub_font, fill=(143, 169, 187))
            return img
        except Exception:
            return image

    def _play_greeting_entrance(self) -> None:
        """Slide the baked-in greeting upward once (motion-config aware)."""
        base = getattr(self, "_wallpaper_base", None)
        if base is None or not motion_enabled():
            return
        steps = 10
        for i in range(1, steps + 1):
            t = i / steps
            eased = 1 - (1 - t) ** 3
            offset = round(20 * (1 - eased))
            self.master.after(
                500 + i * 18,
                lambda o=offset: self._set_wallpaper(self._compose_greeting(base, o)),
            )


    # ========================================================
    # DESKTOP UI
    # ========================================================

    def build_desktop(self):

        # ====================================================
        # GREETING
        # ====================================================
        # Drawn into the wallpaper itself (see _compose_greeting) — a
        # CustomTkinter label can never be truly transparent over an image.
        self.master.after(500, self._play_greeting_entrance)


        # ====================================================
        # TASKBAR
        # ====================================================

        self.taskbar = ctk.CTkFrame(
            self.frame,
            height=58,
            fg_color=BG_ALT,
            corner_radius=0
        )

        self.taskbar.place(
            relx=0,
            rely=1,
            anchor="sw",
            relwidth=1
        )

        # Hairline accent edge on top of the taskbar
        ctk.CTkFrame(self.taskbar, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x")


        # ====================================================
        # MARWANAOS START BUTTON
        # ====================================================

        self.start_button = ctk.CTkButton(
            self.taskbar,
            text="✦  MarwanaOS",
            width=150,
            height=40,
            corner_radius=10,
            fg_color=PANEL,
            hover_color=PANEL,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=font("small", "bold"),
            command=self.toggle_start_menu
        )
        animated_hover(self.start_button, PANEL, PANEL_HOVER)

        self.start_button.pack(
            side="left",
            padx=(10, 4),
            pady=9
        )

        ctk.CTkButton(self.taskbar, text="⌕  Search", width=110, height=40, corner_radius=10,
                      fg_color="transparent", hover_color=PANEL_HOVER, border_width=1,
                      border_color=BORDER, text_color=MUTED, font=font("small"),
                      command=self.master.open_command_palette).pack(side="left", padx=2, pady=9)

        set_taskbar(self.taskbar)

        # ====================================================
        # NOTIFICATION CENTER TRAY BUTTON & INDICATOR
        # ====================================================
        self.notification_center = NotificationCenter(self.frame, on_state_change=self._on_notif_center_toggle)
        self.toast_manager._detail_opener = self.notification_center._open_detail
        self.notif_button = ctk.CTkButton(
            self.taskbar,
            text="🔔",
            width=46,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            hover_color=PANEL_HOVER,
            border_width=1,
            border_color=BORDER,
            font=("Segoe UI", 13),
            command=self.toggle_notification_center,
        )
        self.notif_button.pack(side="right", padx=(0, 10), pady=9)

        # Clock + date, right side before the notification button
        clock_frame = ctk.CTkFrame(self.taskbar, fg_color="transparent")
        clock_frame.pack(side="right", padx=(0, 4), pady=9)
        self.clock_label = ctk.CTkLabel(clock_frame, text="", font=font("small", "bold"), text_color=TEXT)
        self.clock_label.pack(side="left", padx=(10, 0))
        self.date_label = ctk.CTkLabel(clock_frame, text="", font=font("micro"), text_color=MUTED)
        self.date_label.pack(side="left", padx=(10, 0))
        self._tick_clock()

        # Update notification badge on events
        self._update_notif_badge()
        event_bus.subscribe(SystemEvents.NOTIFICATION_CREATED, lambda _e: self._update_notif_badge())
        event_bus.subscribe(SystemEvents.NOTIFICATION_READ, lambda _e: self._update_notif_badge())
        event_bus.subscribe(SystemEvents.NOTIFICATION_DISMISSED, lambda _e: self._update_notif_badge())
        event_bus.subscribe(SystemEvents.NOTIFICATION_CLEARED, lambda _e: self._update_notif_badge())

    def _tick_clock(self):
        """Refresh the taskbar clock and short date once per minute."""
        try:
            now = datetime.now()
            self.clock_label.configure(text=now.strftime("%H:%M"))
            self.date_label.configure(text=now.strftime("%d %b"))
        except Exception:
            pass
        try:
            self.master.after(15000, self._tick_clock)
        except Exception:
            pass

    def _on_notif_center_toggle(self, is_open: bool) -> None:
        if hasattr(self, "notif_button") and self.notif_button.winfo_exists():
            self.notif_button.configure(
                fg_color=PANEL_ACTIVE if is_open else "transparent",
                border_color=ACCENT if is_open else BORDER,
            )

    def _update_notif_badge(self) -> None:
        if not hasattr(self, "notif_button") or not self.notif_button.winfo_exists():
            return
        unread = notification_service.get_unread_count()
        if unread > 0:
            self.notif_button.configure(
                text=f"🔔 {unread}",
                width=64,
                text_color=ACCENT,
            )
        else:
            self.notif_button.configure(
                text="🔔",
                width=46,
                text_color=MUTED,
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
