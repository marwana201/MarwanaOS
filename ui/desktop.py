import customtkinter as ctk
from tkinter import Menu
from datetime import datetime
from PIL import Image
from PIL import ImageDraw
from PIL import ImageEnhance
from PIL import ImageFilter
from PIL import ImageFont
from PIL import ImageOps

from core.config import WALLPAPER_PATH, load_config, save_config
from core.taskbar_style import (
    ACRYLIC_TINT_PRESETS, ACRYLIC_TINT_DEFAULT,
    GLASS_EFFECTS, GLASS_EFFECT_DEFAULT,
    DENSITY, MARGIN as _TB_MARGIN, acrylic_glass as _tb_acrylic_glass,
    acrylic_tint_name as _tb_tint_name, glass_effect as _tb_effect,
    glass_effect_state as _tb_effect_state,
    clock_24h as _tb_clock_24h,
    density as _tb_density, footprint as _tb_footprint,
    metrics as _tb_metrics, show_battery as _tb_show_battery,
    show_date as _tb_show_date,
)
from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.greeting import display_name_for, greeting_text
from core.notification_service import (
    Notification, NotificationCategory, NotificationPriority,
    notification_service,
)
from core.window_manager import go_home, set_taskbar
from ui import a11y, glass
from core.i18n import tr
from ui.design import (
    ACCENT, BG_ALT, BG_DEEPEST, BORDER, DANGER, MUTED, PANEL, PANEL_ACTIVE,
    PANEL_HOVER, SUCCESS, TEXT, WARNING, animated_hover, font, style_scroll,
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


def pin_drop_target(others: list[tuple[str, int, int]], x: int) -> int:
    """Insertion index among ``others`` ((name, left, right) px rects).

    Pure function — the slot goes after every pin whose horizontal center
    lies left of the pointer. ``others`` must already exclude the dragged
    pin and be sorted left→right.
    """
    return sum(1 for _n, left, right in others if (left + right) / 2 < x)


def reorder_pin_drop(pins: list[str], name: str, target: int) -> list[str]:
    """Return pins with ``name`` removed and re-inserted at ``target``.

    ``target`` counts positions among the *remaining* pins, so it is the
    value produced by :func:`pin_drop_target`. Out-of-range targets clamp.
    Unknown names return the list unchanged.
    """
    pins = list(pins)
    if name not in pins:
        return pins
    others = [p for p in pins if p != name]
    target = max(0, min(target, len(others)))
    return others[:target] + [name] + others[target:]


def _log_tb8(msg: str) -> None:
    """Diagnostic sink for the acrylic taskbar fallback (GUI exe has no
    console — write to %TEMP%/marwana_tb8.log)."""
    try:
        import os
        import tempfile
        import time
        path = os.path.join(tempfile.gettempdir(), "marwana_tb8.log")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def pin_capacity(taskbar_w: int) -> int:
    """How many pin buttons fit beside the fixed taskbar chrome.

    ~620px is reserved for Start/Search/tray/clock; each pin button is
    ~126px (120 + padding). Degenerate widths get a sane floor — pins
    are never silently dropped, they move to the overflow menu.
    """
    if taskbar_w <= 0:
        return 8
    return max(2, int((taskbar_w - 620) // 126))


def pin_overflow_split(pins: list[str], capacity: int) -> tuple[list[str], list[str]]:
    """Split pins into (visible, overflow); reserves one slot for ⋯."""
    pins = list(pins)
    if len(pins) <= capacity:
        return pins, []
    keep = max(1, capacity - 1)
    return pins[:keep], pins[keep:]


def reorder_pins(pins: list[str], name: str, delta: int) -> list[str]:
    """Return a new pin order with ``name`` moved ``delta`` slots.

    Pure function — no Tk, no config — so ordering rules stay testable.
    Unknown names and out-of-range moves return the list unchanged.
    """
    pins = list(pins)
    try:
        idx = pins.index(name)
    except ValueError:
        return pins
    target = idx + delta
    if target < 0 or target >= len(pins):
        return pins
    pins.insert(target, pins.pop(idx))
    return pins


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
        # Lesson Controller recommendation surface (Fase 2.6): floating
        # glass panel fed by the thin UI adapter — hidden while empty,
        # never steals focus, forwards accept/dismiss to the controller.
        self.recommendation_panel = None
        try:
            from ui.recommendation_panel import RecommendationPanel
            self.recommendation_panel = RecommendationPanel(master)
            from core.logger import get_logger
            get_logger("desktop").info("RecommendationPanel ready")
        except Exception as exc:
            try:
                from core.logger import get_logger
                get_logger("desktop").warning(
                    "RecommendationPanel init failed: %s", exc)
            except Exception:
                pass
            self.recommendation_panel = None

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
        # ``_ui`` gives the menu access to the Desktop's taskbar geometry
        # helpers (panel_bounds / taskbar_phys_rect / start_button).
        self.start_menu_controller._ui = self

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

        # ====================================================
        # DESKTOP 3.0 — widget surface + edit mode
        # ====================================================
        try:
            from ui.desktop_widgets import DesktopSurface
            self.surface = DesktopSurface(self)
        except Exception as error:
            print(f"[MarwanaOS] Desktop widgets unavailable: {error}")
            self.surface = None
        # Editor failure must NOT take the widget surface down with it —
        # edit mode degrades to chrome-only without the toolbar/panel.
        self.editor = None
        if self.surface is not None:
            try:
                from ui.desktop_editor import DesktopEditor
                self.editor = DesktopEditor(self.surface)
            except Exception as error:
                print(f"[MarwanaOS] Desktop editor unavailable: {error}")

        # WP-U-5A Focus Pane — single active pane surface docked at the
        # right edge; hosts pane-capable apps (Notes pilot) via
        # activate_app(..., surface="pane"). Failure degrades to no pane.
        self.focus_pane = None
        try:
            from ui.focus_pane import FocusPane
            self.focus_pane = FocusPane(self)
        except Exception as error:
            print(f"[MarwanaOS] Focus Pane unavailable: {error}")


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

            # Ambient Light 2.0 is composited INTO the wallpaper pixels
            # (see _compose_wallpaper) — a second full-size label cannot be
            # truly transparent over the wallpaper sibling (Tk only shows
            # the parent's bg), so it painted an opaque slab and hid the
            # wallpaper entirely. The desktop context menu lives on the
            # wallpaper label itself: it is the bottom layer, so right-
            # clicks on empty desktop still reach it.
            try:
                self.wallpaper_label.bind(
                    "<Button-3>", self._desktop_context_menu)
            except Exception:
                pass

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
        self._wallpaper_mode = load_config().get(
            "personalization", {}).get("wallpaper_mode", "fill")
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
        # wallpaper_mode is read once per wallpaper (re)load rather than on
        # every Configure event; reload_wallpaper resets it.
        if not hasattr(self, "_wallpaper_mode"):
            self._wallpaper_mode = load_config().get(
                "personalization", {}).get("wallpaper_mode", "fill")
        mode = self._wallpaper_mode
        key = (self._wallpaper_token, width, height, mode)
        if key == self._wallpaper_shown and self.wallpaper is not None:
            return
        image = self._wallpaper_cache.get(
            self._wallpaper_source, width, height, mode, self._wallpaper_token
        )
        self._wallpaper_base = image
        self._set_wallpaper(self._compose_wallpaper(image))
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

    def _ambient_layer(self, width: int, height: int):
        """Ambient Light 2.0 — render the lighting overlay as RGBA.

        Returns a PIL image sized ``width`` x ``height`` or ``None`` when
        disabled. Cached in ``ui.ambient_light`` so repeat calls are
        cheap; the composite happens inside the wallpaper pixels because
        a second full-size widget can never be truly transparent over
        the wallpaper sibling.
        """
        try:
            from ui import ambient_light
            cfg = ambient_light.settings()
            if not cfg["enabled"]:
                self._ambient_img = None
                self._ambient_shown = None
                return None
            key = (int(width), int(height), cfg["style"],
                   round(cfg["intensity"] * 20) / 20, cfg["accent"])
            if key != getattr(self, "_ambient_shown", None):
                self._ambient_img = ambient_light.render(
                    int(width), int(height), style=cfg["style"],
                    intensity=cfg["intensity"], accent=cfg["accent"])
                self._ambient_shown = key
            return self._ambient_img
        except Exception:
            return getattr(self, "_ambient_img", None)

    def _compose_wallpaper(self, base, y_offset: int = 0):
        """Wallpaper + ambient lighting + baked greeting as one RGB image.

        The greeting is drawn first so the (subtle) ambient tint never
        washes out the text; ambient is then alpha-composited over the
        whole frame, which is the only way to get a real lighting layer
        without an opaque covering widget.
        """
        img = self._compose_greeting(base, y_offset).convert("RGBA")
        amb = self._ambient_layer(img.width, img.height)
        if amb is not None:
            if amb.size != img.size:
                amb = amb.resize(img.size, Image.Resampling.LANCZOS)
            img = Image.alpha_composite(img, amb)
        return img.convert("RGB")

    def apply_ambient(self) -> None:
        """Public live-apply hook for Settings (no wallpaper rebuild)."""
        try:
            self._ambient_shown = None
            base = getattr(self, "_wallpaper_base", None)
            if base is not None:
                self._set_wallpaper(self._compose_wallpaper(base))
        except Exception:
            pass

    def _account_greeting_name(self) -> str:
        """Display name of the signed-in Connected account, or ''."""
        try:
            from core.connected.auth import account_auth
            return display_name_for(
                account_auth.current_session().user)
        except Exception:
            return ""

    def _greeting_line(self, now) -> str:
        return greeting_text(now.hour, self._account_greeting_name())

    def _compose_greeting(self, image, y_offset: int = 0):
        """Burn the greeting/date line into the wallpaper.

        CustomTkinter labels can never be truly transparent over an image —
        their internal canvas always paints a solid bg — so the text is
        composited into the wallpaper pixels instead. Ambient Light 2.0
        is composited on top afterwards (see _compose_wallpaper).
        """
        try:
            now = datetime.now()
            greeting = self._greeting_line(now)
            date_line = now.strftime("%A %d %B %Y").capitalize()
            img = image.copy()
            draw = ImageDraw.Draw(img)
            # Blueprint 5.0: greeting is the primary line, the date is
            # deliberately quieter secondary text.
            title_font = _greeting_font(34, True)
            sub_font = _greeting_font(12)
            ty = 28 + y_offset
            draw.text((50, ty + 1), greeting, font=title_font, fill=(3, 5, 9))
            draw.text((49, ty), greeting, font=title_font, fill=(226, 232, 240))
            sy = 80 + y_offset
            line = f"{date_line}  ·  MARWANAOS"
            draw.text((45, sy + 1), line, font=sub_font, fill=(3, 5, 9))
            draw.text((44, sy), line, font=sub_font, fill=(138, 156, 178))
            # Remember which daypart/date this bake belongs to so
            # _tick_greeting() can detect a rollover and re-bake.
            self._greet_key = (now.strftime("%Y-%m-%d"), greeting)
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
                lambda o=offset: self._set_wallpaper(self._compose_wallpaper(base, o)),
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
        self._bind_auth_greeting()


        # ====================================================
        # TASKBAR
        # ====================================================

        _m = _tb_metrics()

        # 8.1: acrylic glass taskbar — dedicated transparent toplevel with
        # real DWM backdrop blur. Falls back to the solid 7.2 surface when
        # disabled by config or when the Win32 call is rejected.
        self._taskbar_win = None
        self._taskbar_acrylic = False
        # Set while a FOREIGN fullscreen window owns the screen (whiteboard
        # F11, browser fullscreen, …) — the acrylic twin is Win32-hidden
        # and raise_taskbar() must not remap it until focus leaves.
        self._taskbar_suppressed = False
        taskbar_parent = self.frame
        try:
            if _tb_acrylic_glass():
                twin = ctk.CTkToplevel(self.frame)
                twin.overrideredirect(True)
                try:
                    # TOPMOST: with an auto-hide Windows taskbar the
                    # capsule's bottom strip overlaps the zone
                    # Shell_TrayWnd slides into — without topmost the
                    # revealed taskbar covers the tray buttons and
                    # swallows their clicks.
                    twin.attributes("-topmost", True)
                except Exception:
                    pass
                twin.configure(fg_color=glass.ACRYLIC_KEY)
                twin.attributes("-transparentcolor", glass.ACRYLIC_KEY)
                if glass.apply_acrylic(twin, glass.acrylic_tint(),
                                       accent_state=_tb_effect_state()):
                    # Tk transient() does not reliably hold z-order for an
                    # overrideredirect toplevel created while the root is
                    # withdrawn (verified: GW_OWNER stayed 0 and the desktop
                    # root ended up ABOVE the capsule, hiding it entirely).
                    # Force Win32 ownership instead: an owned window always
                    # stays above its owner, so desktop < taskbar < apps
                    # holds structurally — root.lift() can no longer bury it.
                    try:
                        import ctypes
                        u32 = ctypes.windll.user32
                        tb_hwnd = u32.GetAncestor(int(twin.winfo_id()), 2) \
                            or int(twin.winfo_id())
                        root_hwnd = u32.GetAncestor(
                            int(self.frame.winfo_id()), 2) \
                            or int(self.frame.winfo_id())
                        # GWLP_HWNDPARENT (-8): for a top-level window this
                        # sets the OWNER, not the parent.
                        u32.SetWindowLongPtrW(tb_hwnd, -8, root_hwnd)
                        u32.SetWindowPos(tb_hwnd, 0, 0, 0, 0, 0,
                                         0x0001 | 0x0002 | 0x0010
                                         | 0x0200)  # +FRAMECHANGED
                    except Exception:
                        pass
                    try:
                        twin.transient(self.master)
                    except Exception:
                        try:
                            twin.transient(self.frame.winfo_toplevel())
                        except Exception:
                            pass
                    twin.update_idletasks()
                    self._taskbar_win = twin
                    self._taskbar_acrylic = True
                    taskbar_parent = twin
                else:
                    print("[MarwanaOS] Acrylic taskbar rejected by DWM "
                          "- using solid fallback")
                    _log_tb8("acrylic apply returned False")
                    twin.destroy()
        except Exception as exc:
            print(f"[MarwanaOS] Acrylic taskbar unavailable ({exc}) "
                  "- using solid fallback")
            _log_tb8(f"acrylic init exception: {exc!r}")
            if self._taskbar_win is not None:
                try:
                    self._taskbar_win.destroy()
                except Exception:
                    pass
            self._taskbar_win = None
            self._taskbar_acrylic = False
            taskbar_parent = self.frame

        acrylic = self._taskbar_acrylic
        if acrylic:
            # Boot-time root lifts (fullscreen apply, deiconify) can land
            # after this point; one delayed re-raise settles z-order.
            try:
                self.master.after(1200, self.raise_taskbar)
            except Exception:
                pass
        self.taskbar = ctk.CTkFrame(
            taskbar_parent,
            height=_m["taskbar_h"],
            fg_color=glass.ACRYLIC_KEY if acrylic else glass.GLASS_ELEVATED,
            corner_radius=18,
            border_width=0 if acrylic else 1,
            border_color=glass.GLASS_EDGE,
        )
        if acrylic:
            # The toplevel IS the surface; the frame is a transparent
            # hit/content layer filling it edge to edge.
            self.taskbar.pack(fill="both", expand=True)
        # 7.1 two-tone rim on the capsule: packed 1px rows claim the
        # top/bottom parcels before buttons pack — deterministic render.
        try:
            ctk.CTkFrame(self.taskbar, height=2, corner_radius=0,
                         fg_color=glass.GLASS_HIGHLIGHT).pack(
                fill="x", padx=40)
            ctk.CTkFrame(self.taskbar, height=2, corner_radius=0,
                         fg_color=glass.GLASS_RIM).pack(
                side="bottom", fill="x", padx=40)
        except Exception:
            pass
        self._layout_taskbar()

        # Hairline accent edge on top of the taskbar
        ctk.CTkFrame(self.taskbar, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x")
        # Empty taskbar space gets its own menu; child buttons have their
        # own bindings and Tk does not propagate Button-3 to parents.
        self.taskbar.bind("<Button-3>", self._taskbar_menu)
        # Keep the floating capsule geometry correct on every resize.
        # add="+" preserves DesktopSurface's own Configure binding.
        self.frame.bind("<Configure>", self._on_frame_configure, add="+")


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

        self.search_button = ctk.CTkButton(self.taskbar, text="⌕  Search", width=110, height=40, corner_radius=10,
                      fg_color="transparent", hover_color=PANEL_HOVER, border_width=1,
                      border_color=BORDER, text_color=MUTED, font=font("small"),
                      command=self.master.open_command_palette)
        self.search_button.pack(side="left", padx=2, pady=9)

        # WP-U-5A Focus Pane toggle — opens the pane for the last-used
        # pane app (Notes in the pilot) or closes it when visible.
        self.pane_button = ctk.CTkButton(
            self.taskbar,
            text="⧉",
            width=40,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            hover_color=PANEL_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED,
            font=font("body"),
            command=self.toggle_focus_pane,
        )
        self.pane_button.pack(side="left", padx=2, pady=9)

        set_taskbar(self.taskbar)

        # ====================================================
        # POWER — graceful MarwanaOS shutdown (far-right corner)
        # ====================================================
        self.power_button = ctk.CTkButton(
            self.taskbar,
            text="⏻",
            width=40,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            hover_color="#5A2B36",
            border_width=1,
            border_color=BORDER,
            text_color=MUTED,
            font=font("body"),
            command=self._power_menu,
        )
        animated_hover(self.power_button, "transparent", "#5A2B36")
        self.power_button.pack(side="right", padx=(0, 4), pady=9)

        # ====================================================
        # SHOW DESKTOP
        # ====================================================
        self.home_button = ctk.CTkButton(
            self.taskbar,
            text="⌂",
            width=40,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            hover_color=PANEL_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED,
            font=font("body"),
            command=self._show_desktop,
        )
        animated_hover(self.home_button, "transparent", PANEL_HOVER)
        self.home_button.pack(side="right", padx=(0, 6), pady=9)

        # ====================================================
        # DESKTOP CONTEXT MENU (right-click on wallpaper)
        # ====================================================
        self.frame.bind("<Button-3>", self._desktop_context_menu)
        if hasattr(self, "wallpaper_label"):
            self.wallpaper_label.bind("<Button-3>", self._desktop_context_menu)

        # ====================================================
        # NOTIFICATION CENTER TRAY BUTTON & INDICATOR
        # ====================================================
        self.notification_center = NotificationCenter(
            self.frame, on_state_change=self._on_notif_center_toggle,
            desktop=self)
        self._window_overview = None
        self.quick_settings = None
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

        # Quick Settings — real-action panel, lazily created on first use.
        self.qs_button = ctk.CTkButton(
            self.taskbar,
            text="⚙",
            width=40,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            hover_color=PANEL_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED,
            font=font("body"),
            command=self.toggle_quick_settings,
        )
        animated_hover(self.qs_button, "transparent", PANEL_HOVER)
        self.qs_button.pack(side="right", padx=(0, 4), pady=9)

        # Lesson Assistant — taskbar indicator; the floating pill is
        # suppressed (taskbar_embedded) and the count lives here.
        self.lesson_button = ctk.CTkButton(
            self.taskbar,
            text="◈",
            width=40,
            height=40,
            corner_radius=10,
            fg_color="transparent",
            hover_color=PANEL_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED,
            font=font("body"),
            command=self.toggle_lesson_assistant,
        )
        animated_hover(self.lesson_button, "transparent", PANEL_HOVER)
        self.lesson_button.pack(side="right", padx=(0, 4), pady=9)
        try:
            _rp = getattr(self, "recommendation_panel", None)
            if _rp is not None:
                _rp.taskbar_embedded = True
                _rp.on_count_change = self._update_lesson_badge
        except Exception:
            pass
        self._update_lesson_badge(0)

        # Clock + date, right side before the notification button
        clock_frame = ctk.CTkFrame(self.taskbar, fg_color="transparent")
        clock_frame.pack(side="right", padx=(0, 4), pady=9)
        # Battery glyph only appears when psutil can actually read one —
        # desktops without a battery simply never show the label.
        # Virtual-desktop indicator ("▦ 1/2") — hidden unless the COM
        # probe actually returns desktop info.
        self.workspace_label = ctk.CTkLabel(
            clock_frame, text="", font=font("micro"), text_color=MUTED)
        self.workspace_label.pack(side="left", padx=(0, 8))
        self.battery_label = ctk.CTkLabel(
            clock_frame, text="", font=font("micro"), text_color=MUTED)
        self.battery_label.pack(side="left", padx=(0, 8))
        self.clock_label = ctk.CTkLabel(clock_frame, text="", font=font("small", "bold"), text_color=TEXT)
        self.clock_label.pack(side="left", padx=(10, 0))
        self.date_label = ctk.CTkLabel(clock_frame, text="", font=font("micro"), text_color=MUTED)
        self.date_label.pack(side="left", padx=(10, 0))
        # Click on clock/date opens the agenda flyout.
        for _lbl in (self.clock_label, self.date_label):
            _lbl.configure(cursor="hand2")
            _lbl.bind("<Button-1>", lambda _e: self.toggle_clock_panel())
        self._clock_win = None
        # "Les nu"-banner — placed top-center by _tick_lesson_banner when a
        # lesson is running or starts within 30 minutes.
        self._lesson_banner = ctk.CTkLabel(
            self.frame, text="", font=font("small", "bold"),
            text_color=ACCENT, fg_color=PANEL, corner_radius=12,
            border_width=1, border_color=BORDER)
        self._lesson_banner._marwana_no_ctx = True
        self._tick_clock()
        self._fs_tb_job = self.master.after(800, self._poll_fullscreen_taskbar)
        self._render_taskbar_pins()
        # Buttons whose height follows the taskbar density preset.
        self._style_buttons = [
            self.start_button, self.search_button, self.qs_button,
            self.lesson_button, self.notif_button, self.home_button,
            self.power_button,
        ]
        self._apply_tray_visibility()

        # Tutorial targets (Phase 8) — registration only, no behavior
        # change.  These widgets live as long as the desktop itself;
        # <Destroy> auto-unregisters them if the shell ever rebuilds.
        try:
            from ui.tutorials.widget_targets import tag as _ttag
            _ttag(self.frame, "desktop.surface", app_id="Desktop",
                  role="desktop-surface")
            _ttag(self.taskbar, "desktop.taskbar", app_id="Desktop",
                  role="taskbar")
            _ttag(self.start_button, "desktop.start_button",
                  app_id="Desktop", role="start-button")
            _ttag(self.search_button, "desktop.search_button",
                  app_id="Desktop", role="search-button")
            _ttag(self.home_button, "desktop.home_button",
                  app_id="Desktop", role="show-desktop")
        except Exception:
            pass

        # Update notification badge on events — must run on the GUI thread:
        # notification_service publishes from worker threads, and calling
        # widget.configure() off-thread raises TclError and silently breaks
        # the badge update.
        self._update_notif_badge()
        for _ev in (SystemEvents.NOTIFICATION_CREATED,
                    SystemEvents.NOTIFICATION_READ,
                    SystemEvents.NOTIFICATION_DISMISSED,
                    SystemEvents.NOTIFICATION_CLEARED):
            event_bus.subscribe(_ev, lambda _e: self._update_notif_badge(),
                                on_gui_thread=True)

    def _tick_clock(self):
        """Refresh the taskbar clock and short date once per minute."""
        try:
            now = datetime.now()
            self.clock_label.configure(
                text=now.strftime("%H:%M" if _tb_clock_24h() else "%I:%M %p"))
            if _tb_show_date():
                self.date_label.configure(text=now.strftime("%d %b"))
            self._tick_greeting(now)
            self._tick_battery()
            self._tick_workspace()
            self._tick_lesson_banner(now)
        except Exception:
            pass
        try:
            # apply_taskbar_style() also calls _tick_clock — without
            # cancelling the pending job every call would spawn another
            # parallel 15s loop that never dies.
            job = getattr(self, "_clock_job", None)
            if job is not None:
                try:
                    self.master.after_cancel(job)
                except Exception:
                    pass
            self._clock_job = self.master.after(15000, self._tick_clock)
        except Exception:
            pass

    def _bind_auth_greeting(self) -> None:
        """Re-bake the wallpaper greeting whenever the account session
        changes (login, logout, account switch, session restore) — no
        restart needed. Registered once per desktop."""
        if getattr(self, "_auth_greeting_bound", False):
            return
        self._auth_greeting_bound = True
        try:
            from core.connected.auth import account_auth

            def _on_auth(_signed_in: bool) -> None:
                try:
                    self.master.after(0, self._greeting_auth_changed)
                except Exception:
                    pass

            account_auth.add_listener(_on_auth)
        except Exception:
            pass

    def _greeting_auth_changed(self) -> None:
        """Force a greeting re-bake after a session-state notification."""
        try:
            now = datetime.now()
            greeting = self._greeting_line(now)
            key = (now.strftime("%Y-%m-%d"), greeting)
            if getattr(self, "_greet_key", None) == key:
                return
            base = getattr(self, "_wallpaper_base", None)
            if base is None:
                return
            self._set_wallpaper(self._compose_wallpaper(base))
        except Exception:
            pass

    def _tick_greeting(self, now) -> None:
        """Re-bake the wallpaper greeting when the daypart or date rolls over.

        The greeting/date is composited into the wallpaper pixels, so a
        plain clock tick cannot update it — recompose once when the key
        (calendar date + morning/afternoon/evening bucket) actually
        changes. Runs off the existing 15 s clock tick; at most one
        full-wallpaper recompose per transition (12:00, 18:00, midnight).
        """
        try:
            greeting = self._greeting_line(now)
            key = (now.strftime("%Y-%m-%d"), greeting)
            if getattr(self, "_greet_key", None) == key:
                return
            base = getattr(self, "_wallpaper_base", None)
            if base is None:
                return
            self._set_wallpaper(self._compose_wallpaper(base))
        except Exception:
            pass

    def _tick_battery(self) -> None:
        """Refresh the tray battery glyph — silent when unsupported."""
        try:
            if not hasattr(self, "battery_label") or \
                    not self.battery_label.winfo_exists():
                return
            try:
                import psutil
                bat = psutil.sensors_battery()
            except Exception:
                bat = None
            # NOTE: psutil's sbattery has no ``present`` field on Windows
            # (only percent/secsleft/power_plugged) — treat a missing
            # attribute as present, otherwise the label stays empty.
            if bat is None or getattr(bat, "present", True) is False \
                    or not _tb_show_battery():
                self.battery_label.configure(text="")
                return
            pct = int(round(bat.percent))
            plugged = bool(getattr(bat, "power_plugged", False))
            # State-aware glyph + color, Windows-style:
            #   charging        -> bolt, accent
            #   <=15% on battery-> empty cell, danger red
            #   <=35%           -> battery, warning amber
            #   otherwise       -> battery, muted
            if plugged:
                icon, color = "⚡", ACCENT
            elif pct <= 15:
                icon, color = "🪫", DANGER
            elif pct <= 35:
                icon, color = "🔋", WARNING
            else:
                icon, color = "🔋", MUTED
            text = f"{icon} {pct}%"
            # Time-remaining estimate while discharging (secsleft == -1
            # means "calculating" on Windows — omit then).
            secsleft = getattr(bat, "secsleft", None)
            if not plugged and isinstance(secsleft, (int, float)) \
                    and secsleft > 60:
                hours = int(secsleft // 3600)
                mins = int((secsleft % 3600) // 60)
                text += f" · {hours}u{mins:02d}m" if hours else f" · {mins}m"
            self.battery_label.configure(text=text, text_color=color)
        except Exception:
            pass

    def _tick_workspace(self) -> None:
        """Virtual-desktop indicator — only visible when the COM probe works."""
        try:
            lbl = getattr(self, "workspace_label", None)
            if lbl is None or not lbl.winfo_exists():
                return
            from core.windows_desktops import desktops
            info = desktops()
            if info is None:
                lbl.configure(text="")
                return
            cur, total = info
            lbl.configure(text=f"▦ {cur}/{total}" if total > 1 else "")
        except Exception:
            pass

    def _tick_lesson_banner(self, now=None) -> None:
        """'Les nu'-banner: top-center label when a lesson starts soon.

        Reads the same calendar.json the agenda surfaces use; shows the
        next event starting within 30 minutes (or currently running).
        """
        try:
            lbl = getattr(self, "_lesson_banner", None)
            if lbl is None or not lbl.winfo_exists():
                return
            from core.data_store import read_json
            events = read_json("calendar.json", []) or []
            now = now or datetime.now()
            today = now.strftime("%Y-%m-%d")
            soonest, soonest_delta = None, None
            for e in events:
                if not isinstance(e, dict) or e.get("date") != today:
                    continue
                tstr = str(e.get("time", ""))
                try:
                    hh, mm = (int(p) for p in tstr.split(":")[:2])
                except Exception:
                    continue
                delta = (hh * 60 + mm) - (now.hour * 60 + now.minute)
                # -60..30 min window: running now or starting within 30 min.
                if -60 <= delta <= 30 and (soonest_delta is None
                                           or delta < soonest_delta):
                    soonest, soonest_delta = e, delta
            if soonest is None:
                lbl.place_forget()
                return
            title = str(soonest.get("title", "") or "Les").strip()
            if soonest_delta <= 0:
                text = f"● {title} — bezig"
                color = ACCENT
            elif soonest_delta <= 30:
                text = f"● {title} — over {soonest_delta} min"
                color = WARNING if soonest_delta <= 10 else ACCENT
            else:
                lbl.place_forget()
                return
            lbl.configure(text=text, text_color=color)
            if not lbl.winfo_ismapped():
                lbl.place(relx=0.5, y=14, anchor="n")
        except Exception:
            pass

    def toggle_quick_settings(self) -> None:
        """Desktop 4.0 — lazily-created Quick Settings panel."""
        if self.quick_settings is None:
            try:
                from ui.quick_settings import QuickSettings
                self.quick_settings = QuickSettings(self)
            except Exception:
                return
        if not self.quick_settings.is_open():
            self._close_sibling_panels("qs")
        self.quick_settings.toggle()

    # ========================================================
    # TASKBAR PERSONALIZATION (density / clock / tray visibility)
    # ========================================================

    def set_taskbar_option(self, key: str, value) -> None:
        """Persist one ``taskbar.*`` preference, then apply live."""
        try:
            config = load_config()
            config.setdefault("taskbar", {})[key] = value
            save_config(config)
        except Exception:
            pass
        self.apply_taskbar_style()

    def set_taskbar_tint(self, name: str) -> bool:
        """Taskbar 8.2: persist + live-apply an acrylic tint preset.

        Writes ``taskbar.acrylic_tint`` and re-applies the accent policy
        on the *existing* acrylic HWND — no transient()/recreation, so
        the z-order/ownership fix stays intact. Returns True on success.
        """
        if name not in ACRYLIC_TINT_PRESETS:
            name = ACRYLIC_TINT_DEFAULT
        try:
            config = load_config()
            config.setdefault("taskbar", {})["acrylic_tint"] = name
            save_config(config)
        except Exception:
            pass
        win = getattr(self, "_taskbar_win", None)
        if win is None or not getattr(self, "_taskbar_acrylic_final", False):
            return False
        try:
            if not win.winfo_exists():
                return False
            return bool(glass.apply_acrylic(
                win, ACRYLIC_TINT_PRESETS[name],
                accent_state=GLASS_EFFECTS.get(_tb_effect(), 4)))
        except Exception:
            return False

    def set_taskbar_effect(self, name: str) -> bool:
        """Taskbar 8.3: persist + live-apply a glass effect preset.

        ``acrylic`` (AccentState 4) or ``frosted`` (AccentState 3,
        classic BlurBehind — real DWM blur, softer look). Re-applies on
        the existing HWND; no transient()/recreation.
        """
        if name not in GLASS_EFFECTS:
            name = GLASS_EFFECT_DEFAULT
        try:
            config = load_config()
            config.setdefault("taskbar", {})["glass_effect"] = name
            save_config(config)
        except Exception:
            pass
        win = getattr(self, "_taskbar_win", None)
        if win is None or not getattr(self, "_taskbar_acrylic_final", False):
            return False
        try:
            if not win.winfo_exists():
                return False
            return bool(glass.apply_acrylic(
                win, ACRYLIC_TINT_PRESETS[_tb_tint_name()],
                accent_state=GLASS_EFFECTS[name]))
        except Exception:
            return False

    def apply_taskbar_style(self) -> None:
        """Re-apply density + visibility without restart.

        Updates the taskbar height, every style-managed button, the pin
        strip and the window tabs (window_manager reads the same metrics),
        then refreshes clock/date/battery text.
        """
        try:
            m = _tb_metrics()
            self.taskbar.configure(height=m["taskbar_h"])
            self._layout_taskbar()
            for btn in getattr(self, "_style_buttons", []):
                try:
                    if btn.winfo_exists():
                        btn.configure(height=m["btn_h"])
                except Exception:
                    pass
            self._render_taskbar_pins()
            try:
                from core.window_manager import update_taskbar
                update_taskbar()
            except Exception:
                pass
            self._apply_tray_visibility()
            self._tick_clock()
        except Exception:
            pass

    def _apply_tray_visibility(self) -> None:
        """Show/hide date + battery labels per taskbar.* config.

        Re-pack all three in fixed order — pack_forget+pack on a single
        label would move it to the end of the left parcel (battery would
        jump right of the date label).
        """
        try:
            for lbl in (self.battery_label, self.clock_label,
                        self.date_label):
                try:
                    lbl.pack_forget()
                except Exception:
                    pass
            if _tb_show_battery():
                self.battery_label.pack(side="left", padx=(0, 8))
            self.clock_label.pack(side="left", padx=(10, 0))
            if _tb_show_date():
                self.date_label.pack(side="left", padx=(10, 0))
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
        # Subtle bell pulse when the unread count grows — quiet visual
        # cue on the taskbar itself (no toast, so classroom_quiet is
        # unaffected: it only gates notification delivery, not the badge).
        prev = getattr(self, "_notif_badge_last", None)
        self._notif_badge_last = unread
        grew = prev is not None and unread > prev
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
        if grew:
            self._pulse_notif_button()

    def _pulse_notif_button(self, steps: int = 3) -> None:
        """Three soft border-color pulses on the bell — non-blocking."""
        btn = getattr(self, "notif_button", None)
        if btn is None or not btn.winfo_exists() or steps <= 0:
            return
        try:
            btn.configure(border_color=ACCENT if steps % 2 else BORDER)
        except Exception:
            return
        try:
            self.master.after(220, lambda: self._pulse_notif_button(steps - 1))
        except Exception:
            pass

    # ---------------------------------------------------- lesson assistant

    def toggle_focus_pane(self, app_id=None) -> None:
        """WP-U-5A: open/close the Focus Pane (taskbar ⧉ button).

        With no pane host (init failed) this is a no-op; with a host it
        toggles — showing ``app_id`` or the last-used pane app.
        """
        pane = getattr(self, "focus_pane", None)
        if pane is None:
            return
        try:
            pane.toggle(self.master, app_id)
        except Exception as error:
            print(f"[MarwanaOS] Focus Pane toggle failed: {error}")

    def toggle_lesson_assistant(self) -> None:
        rp = getattr(self, "recommendation_panel", None)
        if rp is None:
            self._lesson_assistant_toast(
                "Lesassistent is niet beschikbaar.")
            return
        try:
            if not rp.has_open_items():
                self._lesson_assistant_toast(
                    "Er zijn nu geen suggesties.")
                return
            if not rp.is_open():
                self._close_sibling_panels("lesson")
            rp.toggle_taskbar()
        except Exception as exc:
            try:
                from core.logger import get_logger
                get_logger("desktop").warning(
                    "Lesson assistant toggle failed: %s", exc)
            except Exception:
                pass
            self._lesson_assistant_toast(
                "Lesassistent kon niet worden geopend.")

    def _lesson_assistant_toast(self, message: str) -> None:
        """Transient taskbar-assistant feedback — never enters history."""
        try:
            import uuid
            self.toast_manager.show_toast(Notification(
                id=uuid.uuid4().hex[:12],
                title=tr("desktop.lesson_assistant"),
                message=message,
                source_app="Lesassistent",
                priority=NotificationPriority.LOW.value,
                category=NotificationCategory.SYSTEM.value,
                persistent=False,
            ))
        except Exception:
            pass

    def _update_lesson_badge(self, count: int) -> None:
        btn = getattr(self, "lesson_button", None)
        if btn is None or not btn.winfo_exists():
            return
        try:
            if count:
                btn.configure(text=f"◈ {count}", width=56,
                              text_color=ACCENT, border_color=ACCENT)
            else:
                btn.configure(text="◈", width=40, text_color=MUTED,
                              border_color=BORDER)
        except Exception:
            pass

    # ------------------------------------------------------- clock flyout

    def toggle_clock_panel(self) -> None:
        win = getattr(self, "_clock_win", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.destroy()
            except Exception:
                pass
            self._clock_win = None
            return
        self._open_clock_panel()

    def _open_clock_panel(self) -> None:
        """Agenda flyout above the taskbar: today + tomorrow's events."""
        win, panel = glass.popup_window(
            self.frame, level="elevated", width=340, radius=16,
            highlight=False)
        self._clock_win = win
        # Bind on the toplevel, not the glass panel frame: CTkFrame.bind
        # proxies to a focusless canvas, so panel-level key bindings never
        # fire. Toplevel bindings sit in every descendant's bindtags.
        win.bind("<Escape>", lambda _e: self.toggle_clock_panel())

        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 8))
        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left")
        ctk.CTkLabel(titles, text=tr("desktop.agenda_header"), font=font("micro", "bold", mono=True),
                     text_color=ACCENT).pack(anchor="w")
        _nl = {0: "maandag", 1: "dinsdag", 2: "woensdag", 3: "donderdag",
               4: "vrijdag", 5: "zaterdag", 6: "zondag"}
        _months = ["januari", "februari", "maart", "april", "mei", "juni",
                   "juli", "augustus", "september", "oktober",
                   "november", "december"]
        _now = datetime.now()
        ctk.CTkLabel(titles,
                     text=f"{_nl[_now.weekday()]} {_now.day} "
                          f"{_months[_now.month - 1]}",
                     font=font("micro"), text_color=MUTED).pack(anchor="w")
        _clock_close = ctk.CTkButton(header, text="✕", width=26, height=22, corner_radius=6,
                      fg_color="transparent", hover_color=PANEL_HOVER,
                      text_color=MUTED, font=font("small"),
                      command=self.toggle_clock_panel)
        a11y.label_icon_button(_clock_close, tr("a11y.close"), tr("a11y.close_tip"))
        _clock_close.pack(side="right")

        body = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        try:
            style_scroll(body)
        except Exception:
            pass

        try:
            from core.data_store import read_json
            events = read_json("calendar.json", []) or []
        except Exception:
            events = []

        def _day_events(day_offset: int):
            from datetime import timedelta
            d = _now.date() + timedelta(days=day_offset)
            stamp = d.strftime("%Y-%m-%d")
            return [e for e in events if e.get("date") == stamp]

        for offset, label_text in ((0, "VANDAAG"), (1, "MORGEN")):
            ctk.CTkLabel(body, text=label_text, font=font("micro", "bold", mono=True),
                         text_color=MUTED).pack(anchor="w", padx=8, pady=(8, 4))
            day_events = _day_events(offset)
            if not day_events:
                ctk.CTkLabel(body, text=tr("desktop.no_appointments"),
                             font=font("small"), text_color=MUTED,
                             anchor="w").pack(anchor="w", padx=10, pady=2)
                continue
            for ev in day_events[:6]:
                row = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=8,
                                   border_width=1, border_color=BORDER)
                row.pack(fill="x", padx=4, pady=2)
                ctk.CTkLabel(row, text="▦", font=font("small"),
                             text_color=ACCENT).pack(side="left", padx=(8, 6), pady=6)
                tstr = str(ev.get("time", "") or "")
                # Δ-time for today's events: "over 15 min" / "nu" /
                # "gestart" — quiet relative hint next to the clock time.
                delta_txt = ""
                if offset == 0 and tstr:
                    try:
                        hh, mm = (int(p) for p in tstr.split(":")[:2])
                        delta = (hh * 60 + mm) - \
                            (_now.hour * 60 + _now.minute)
                        if delta > 0:
                            delta_txt = f"over {delta} min"
                        elif delta == 0:
                            delta_txt = "nu"
                        elif delta > -60:
                            delta_txt = "gestart"
                    except Exception:
                        pass
                ctk.CTkLabel(row,
                             text=(f"{tstr} · {delta_txt}" if delta_txt
                                   else (tstr or "—")),
                             font=font("micro", mono=True),
                             text_color=ACCENT if delta_txt else MUTED,
                             anchor="w").pack(side="left", padx=(0, 6), pady=6)
                ctk.CTkLabel(row, text=str(ev.get("title", "Afspraak")),
                             font=font("small"), text_color=TEXT,
                             anchor="w").pack(side="left", fill="x", expand=True, padx=2, pady=6)

        ctk.CTkButton(panel, text=tr("desktop.open_agenda"), height=32, corner_radius=10,
                      fg_color=PANEL_ACTIVE, hover_color=PANEL_HOVER,
                      border_width=1, border_color=BORDER, text_color=TEXT,
                      font=font("small", "bold"),
                      command=self._open_calendar_app).pack(fill="x", padx=12, pady=(4, 12))

        try:
            bounds = self.panel_bounds()
            avoid = self.taskbar_phys_rect()
        except Exception:
            bounds = avoid = None
        glass.position_floating_panel(
            win, panel, anchor="bottom_right", gap=10, margin=16,
            bounds=bounds, avoid=avoid,
            width=glass.ctk_px(panel, 340),
            height=glass.ctk_px(panel, 420), radius=16)
        try:
            glass.bind_panel_scroll(panel, body._parent_canvas)
        except Exception:
            pass

    def _open_calendar_app(self) -> None:
        self.toggle_clock_panel()
        try:
            app_def = self.registry.by_name("Calendar")
            if app_def is not None:
                self.registry.launch(app_def)
        except Exception:
            pass

    def _toggle_edit_mode(self) -> None:
        surface = getattr(self, "surface", None)
        if surface is None:
            return
        if surface.editing:
            surface.exit_edit(commit=True)
        else:
            surface.enter_edit()

    # ========================================================
    # TASKBAR 2.0 — PINNED APPLICATIONS
    # ========================================================

    def _taskbar_pins(self) -> list[str]:
        try:
            pins = load_config().get("taskbar_pins", [])
            return [p for p in pins if isinstance(p, str)]
        except Exception:
            return []

    def _set_taskbar_pins(self, pins: list[str]) -> None:
        try:
            from core.config import save_config
            config = load_config()
            config["taskbar_pins"] = pins
            save_config(config)
        except Exception:
            pass
        self._render_taskbar_pins()

    def pin_app(self, name: str) -> None:
        pins = self._taskbar_pins()
        if name not in pins:
            pins.append(name)
            self._set_taskbar_pins(pins)

    def unpin_app(self, name: str) -> None:
        pins = [p for p in self._taskbar_pins() if p != name]
        self._set_taskbar_pins(pins)

    def _render_taskbar_pins(self) -> None:
        """Rebuild pinned-app buttons left of the window tabs.

        Only touches children tagged ``_marwana_pin_button`` so the
        window-manager's own tab refresh stays authoritative.
        """
        if not hasattr(self, "taskbar"):
            return
        for widget in self.taskbar.winfo_children():
            if getattr(widget, "_marwana_pin_button", False):
                try:
                    widget.destroy()
                except Exception:
                    pass
        try:
            tw = self.taskbar.winfo_width()
        except Exception:
            tw = 0
        self._pins_width = tw
        pins = self._taskbar_pins()
        # Window tabs (~156px each) sit between pins and the tray cluster —
        # capacity must reserve them or pins+tabs overflow into the
        # right-side buttons and get clipped at the capsule edge.
        try:
            from core.window_manager import OPEN_WINDOWS
            tabs_w = 156 * sum(
                1 for w in OPEN_WINDOWS
                if getattr(w, "winfo_exists", lambda: False)())
        except Exception:
            tabs_w = 0
        visible, overflow = pin_overflow_split(
            pins, pin_capacity(max(0, tw - tabs_w)))
        for name in visible:
            app_def = self.registry.by_name(name, include_hidden=True)
            if app_def is None:
                continue  # stale pin — skipped, not fatal
            _m = _tb_metrics()
            btn = ctk.CTkButton(
                self.taskbar,
                text=f"{app_def.icon or '◈'} {app_def.name}",
                width=120, height=_m["btn_h"], corner_radius=8,
                fg_color=PANEL, hover_color=PANEL_HOVER,
                border_width=1, border_color=BORDER,
                text_color=MUTED, font=font("small"),
                command=lambda d=app_def: self.registry.launch(d),
            )
            animated_hover(btn, PANEL, PANEL_HOVER)
            btn._marwana_pin_button = True
            btn._marwana_pin_name = name
            btn.bind("<Button-3>", lambda _e, n=name: self._pin_menu(_e, n))
            # Drag-to-reorder: press records a candidate; motion past the
            # threshold disables the button (CTk checks state != DISABLED
            # before firing command, so no accidental launch); release
            # computes the drop slot. Tk's implicit pointer grab keeps
            # motion/release events on this widget even outside it.
            btn.bind("<Button-1>", lambda e, n=name, b=btn: self._pin_drag_press(e, n, b))
            btn.bind("<B1-Motion>", self._pin_drag_motion)
            btn.bind("<ButtonRelease-1>", self._pin_drag_release)
            btn.pack(side="left", padx=3, pady=_m["pady"])

        if overflow:
            self._render_pin_overflow(overflow, _m)

        # Pins were just re-packed — window tabs must be re-packed AFTER
        # them or the tabs end up left of the pins (pack order = visual
        # order for side="left"). update_taskbar() is idempotent.
        try:
            from core.window_manager import update_taskbar
            update_taskbar()
        except Exception:
            pass

    def _render_pin_overflow(self, names: list[str], m: dict) -> None:
        """⋯ overflow button — every hidden pin stays reachable."""
        btn = ctk.CTkButton(
            self.taskbar, text=f"⋯ {len(names)}", width=64,
            height=m["btn_h"], corner_radius=8,
            fg_color=PANEL, hover_color=PANEL_HOVER,
            border_width=1, border_color=BORDER,
            text_color=MUTED, font=font("small", "bold"),
            command=lambda: self._pin_overflow_menu(names),
        )
        animated_hover(btn, PANEL, PANEL_HOVER)
        btn._marwana_pin_button = True  # cleaned up with the pin strip
        btn.pack(side="left", padx=3, pady=m["pady"])

    def _pin_overflow_menu(self, names: list[str]) -> None:
        menu = Menu(self.taskbar, tearoff=False)
        for name in names:
            app_def = self.registry.by_name(name, include_hidden=True)
            if app_def is None:
                continue  # stale pin — not shown, not fatal
            sub = Menu(menu, tearoff=False)
            sub.add_command(
                label=f"{app_def.name} openen",
                command=lambda d=app_def: self.registry.launch(d))
            sub.add_command(
                label="Losmaken",
                command=lambda n=name: self.unpin_app(n))
            menu.add_cascade(
                label=f"{app_def.icon or '◈'} {app_def.name}", menu=sub)
        if not menu.index("end"):
            return
        menu.tk_popup(self.taskbar.winfo_pointerx(),
                      self.taskbar.winfo_pointery())
        try:
            menu.bind("<Deactivate>", lambda _e: menu.destroy())
        except Exception:
            pass

    # ------------------------------------------------------------ pin drag

    _PIN_DRAG_THRESHOLD = 6  # px of horizontal travel before it is a drag

    def _pin_drag_press(self, event, name: str, btn) -> None:
        self._pin_drag = {
            "name": name, "btn": btn, "x0": event.x_root,
            "active": False, "indicator": None,
        }

    def _pin_drag_motion(self, event) -> None:
        drag = getattr(self, "_pin_drag", None)
        if not drag or drag["active"]:
            return
        if abs(event.x_root - drag["x0"]) < self._PIN_DRAG_THRESHOLD:
            return
        btn = drag["btn"]
        try:
            if not btn.winfo_exists():
                self._pin_drag_cleanup()
                return
            btn.configure(state="disabled")  # suppress launch on release
        except Exception:
            pass
        try:
            th = max(24, self.taskbar.winfo_height())
            iy = max(4, (th - 30) // 2)
            # place() coords are CTk-scaled; x_root deltas are physical.
            try:
                scale = float(self.frame._get_widget_scaling() or 1.0)
            except Exception:
                scale = 1.0
            indicator = ctk.CTkFrame(self.taskbar, width=3, height=30,
                                     fg_color=ACCENT, corner_radius=2)
            indicator.place(
                x=self._drag_indicator_x(event.x_root) / scale, y=iy / scale)
            drag["indicator"] = indicator
        except Exception:
            pass
        drag["active"] = True

    def _drag_indicator_x(self, x_root: int) -> int:
        try:
            return max(0, x_root - self.taskbar.winfo_rootx())
        except Exception:
            return 0

    def _pin_drag_release(self, event) -> None:
        drag = getattr(self, "_pin_drag", None)
        if drag is None:
            return
        was_active = bool(drag.get("active"))
        self._pin_drag = None
        try:
            if not was_active:
                return  # plain click — command already handled the launch
            pins = self._taskbar_pins()
            name = drag["name"]
            others = []
            for child in self.taskbar.winfo_children():
                if getattr(child, "_marwana_pin_button", False) \
                        and child is not drag["btn"]:
                    try:
                        if child.winfo_exists():
                            others.append(
                                (getattr(child, "_marwana_pin_name", ""),
                                 child.winfo_rootx(),
                                 child.winfo_rootx() + child.winfo_width()))
                    except Exception:
                        pass
            # Only rects that map to real pins, sorted left→right.
            known = [p for p in pins if p != name]
            others = [r for r in others if r[0] in known]
            others.sort(key=lambda r: r[1])
            target = pin_drop_target(others, event.x_root)
            new = reorder_pin_drop(pins, name, target)
            if new != pins:
                self._set_taskbar_pins(new)
            else:
                self._render_taskbar_pins()
        except Exception:
            pass
        finally:
            self._pin_drag_cleanup()
            # Rebuild restores enabled state — but only after a real drag;
            # a plain click must not tear down and repack the pin strip.
            if was_active:
                try:
                    self._render_taskbar_pins()
                except Exception:
                    pass

    def _pin_drag_cleanup(self) -> None:
        drag = getattr(self, "_pin_drag", None)
        if drag is not None:
            ind = drag.get("indicator")
            if ind is not None:
                try:
                    ind.destroy()
                except Exception:
                    pass
            self._pin_drag = None

    def move_pin(self, name: str, delta: int) -> None:
        pins = self._taskbar_pins()
        new = reorder_pins(pins, name, delta)
        if new != pins:
            self._set_taskbar_pins(new)

    def _pin_menu(self, event, name: str) -> None:
        old = getattr(self, "_pin_ctx", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        pins = self._taskbar_pins()
        idx = pins.index(name) if name in pins else -1
        app_def = self.registry.by_name(name, include_hidden=True)
        menu = Menu(self.taskbar, tearoff=False)
        if app_def is not None:
            menu.add_command(
                label=f"{app_def.name} openen",
                command=lambda d=app_def: self.registry.launch(d))
        menu.add_command(
            label=f"{name} losmaken",
            command=lambda: self.unpin_app(name))
        menu.add_separator()
        can_left = idx > 0
        can_right = 0 <= idx < len(pins) - 1
        menu.add_command(label="Verplaats naar links",
                         command=lambda: self.move_pin(name, -1),
                         state="normal" if can_left else "disabled")
        menu.add_command(label="Verplaats naar rechts",
                         command=lambda: self.move_pin(name, +1),
                         state="normal" if can_right else "disabled")
        menu.tk_popup(event.x_root, event.y_root)
        self._pin_ctx = menu
        try:
            menu.bind("<Deactivate>", lambda _e: self._destroy_pin_ctx(menu))
        except Exception:
            pass

    def _destroy_pin_ctx(self, menu) -> None:
        try:
            menu.destroy()
        except Exception:
            pass
        if getattr(self, "_pin_ctx", None) is menu:
            self._pin_ctx = None

    def _taskbar_menu(self, event) -> None:
        """Right-click on empty taskbar space — only real actions."""
        old = getattr(self, "_taskbar_ctx", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        menu = Menu(self.taskbar, tearoff=False)
        menu.add_command(label="Bureaublad aanpassen",
                         command=self._toggle_edit_mode)
        menu.add_command(label="Personalization",
                         command=self.master._open_settings)
        menu.add_command(label="Open vensters",
                         command=self.toggle_window_overview)
        # Classroom UX 3.3 — presentation/focus environments.
        _pm_state = self.presentation_mode_state()
        _pm_mark = "✓ " if _pm_state != "normal" else "   "
        menu.add_command(
            label=_pm_mark + "Presentatiemodus",
            command=self.toggle_presentation_mode)
        menu.add_command(
            label=("✓ " if _pm_state == "focus" else "   ")
                   + "Focusmodus",
            command=self.toggle_focus_mode)
        if _pm_state != "normal":
            menu.add_command(label="Kaart af — normale bureaublad",
                             command=self.exit_presentation_mode)
        menu.add_command(label="Meldingen",
                         command=self.toggle_notification_center)
        # Taskbar 8.2/8.3 — glass effect + transparency presets (same
        # settings as Instellingen → Weergave & personalisatie → Taakbalk).
        from core.i18n import tr as _tr
        tint_menu = Menu(menu, tearoff=False)
        effect_menu = Menu(tint_menu, tearoff=False)
        current_effect = _tb_effect()
        for _eff_key in ("acrylic", "frosted"):
            _mark = "✓ " if _eff_key == current_effect else "   "
            effect_menu.add_command(
                label=_mark + _tr("taskbar.effect_" + _eff_key),
                command=lambda k=_eff_key: self.set_taskbar_effect(k))
        current_tint = _tb_tint_name()
        for _tint_key in ("subtle", "standard", "bright"):
            _mark = "✓ " if _tint_key == current_tint else "   "
            tint_menu.add_command(
                label=_mark + _tr("taskbar.tint_" + _tint_key),
                command=lambda k=_tint_key: self.set_taskbar_tint(k))
        tint_menu.add_separator()
        tint_menu.add_cascade(label=_tr("taskbar.glass_effect"),
                              menu=effect_menu)
        menu.add_cascade(label=_tr("taskbar.transparency"),
                         menu=tint_menu)
        # Taskbar density — same presets as QS/Instellingen, applied live.
        from core.taskbar_style import DENSITY as _DENS, density as _dens
        density_menu = Menu(menu, tearoff=False)
        _cur_dens = _dens()
        for _dkey in ("compact", "balanced", "spacious"):
            _mark = "✓ " if _dkey == _cur_dens else "   "
            density_menu.add_command(
                label=_mark + _dkey.capitalize(),
                command=lambda k=_dkey: self.set_taskbar_option(
                    "density", k))
        menu.add_cascade(label="Taakbalk-dichtheid", menu=density_menu)
        menu.add_separator()
        menu.add_command(label="MarwanaOS herstarten",
                         command=self._restart_os)
        menu.add_command(label="MarwanaOS afsluiten",
                         command=self._shutdown_os)
        menu.tk_popup(event.x_root, event.y_root)
        self._taskbar_ctx = menu
        try:
            menu.bind("<Deactivate>", lambda _e: self._destroy_taskbar_ctx(menu))
        except Exception:
            pass

    def _destroy_taskbar_ctx(self, menu) -> None:
        try:
            menu.destroy()
        except Exception:
            pass
        if getattr(self, "_taskbar_ctx", None) is menu:
            self._taskbar_ctx = None

    def raise_taskbar(self) -> None:
        """Re-raise the acrylic taskbar above the desktop root.

        transient() does not reliably hold z-order here (the toplevel is
        overrideredirect and may be created while the root is withdrawn),
        so main.py calls this after every root.lift() — e.g. the
        show/hide hotkey — to keep desktop < taskbar < apps ordering.
        """
        win = getattr(self, "_taskbar_win", None)
        if win is not None:
            # Owner hidden (Alt+A withdraw / Win+D iconic): deiconify +
            # SWP_SHOWWINDOW hieronder zou de capsule op het kale Windows-
            # bureaublad laten herleven — owned windows horen met de
            # owner verborgen te blijven. De 800 ms-poll en elke raise()
            # na herstel dekt het weer correct.
            try:
                if self.master.state() in ("withdrawn", "iconic"):
                    return
            except Exception:
                pass
            if getattr(self, "_taskbar_suppressed", False):
                # A foreign fullscreen window owns the screen — do NOT
                # deiconify/SetWindowPos-remap the capsule; it would
                # punch through the fullscreen surface.
                return
            was_hidden = not self.taskbar_win_visible()
            try:
                # The acrylic twin is an OWNED window of the desktop
                # root, so Windows hides it together with the owner on
                # withdraw()/iconify (Alt+A hide). lift()/SetWindowPos
                # cannot remap a hidden window — deiconify() first.
                # Tk's winfo_ismapped can still report mapped while
                # Win32 has the owned window hidden — trust
                # IsWindowVisible instead.
                if was_hidden:
                    win.deiconify()
            except Exception:
                pass
            try:
                win.lift()
            except Exception:
                pass
            try:
                import ctypes
                user32 = ctypes.windll.user32
                hwnd = user32.GetAncestor(int(win.winfo_id()), 2) \
                    or int(win.winfo_id())
                # HWND_TOP (0, not HWND_BOTTOM=1!): above the desktop root
                # but still below normal app windows. The previous literal
                # 1 sent the capsule to the BOTTOM of the z-order — every
                # raise_taskbar() call buried it behind other apps.
                # SWP_SHOWWINDOW (0x40): Tk's deiconify() is a no-op when
                # Tk already believes the window is "normal" — this forces
                # the Win32 remap after owner withdraw cycles.
                user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                                    0x0001 | 0x0002 | 0x0010 | 0x0040)
            except Exception:
                pass
            # DWM can drop the accent policy during owner withdraw cycles
            # even when the twin never reports Win32-hidden — the
            # -transparentcolor surface then renders as a fully invisible
            # rectangle (buttons visible, acrylic backdrop gone). Re-apply
            # on every raise; SetWindowCompositionAttribute is cheap.
            try:
                glass.apply_acrylic(
                    win, glass.acrylic_tint(),
                    accent_state=_tb_effect_state())
            except Exception:
                pass

    def _foreign_fullscreen_active(self) -> bool:
        """True when the FOREGROUND window belongs to another process and
        covers (essentially) the whole primary screen — i.e. a real
        fullscreen surface like the whiteboard's F11 mode, a browser in
        fullscreen or a game. Own-process windows (the fullscreen
        desktop root, MarwanaOS app windows) never qualify, so the
        taskbar stays put for everything we draw ourselves."""
        try:
            import ctypes
            import ctypes.wintypes
            u32 = ctypes.windll.user32
            hwnd = u32.GetForegroundWindow()
            if not hwnd or u32.IsIconic(hwnd) or not u32.IsWindowVisible(hwnd):
                return False
            pid = ctypes.c_ulong(0)
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == __import__("os").getpid():
                return False
            rect = ctypes.wintypes.RECT()
            if not u32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return False
            # Meet tegen de monitor waar het venster écht op staat
            # (MonitorFromWindow), niet tegen de primairemetrics —
            # GetSystemMetrics(0/1) dekt alleen scherm 1 en breekt
            # fullscreen-detectie op secundaire monitoren. De
            # taakbalk-capsule leeft op de primaire monitor, dus pas
            # suppressen als díe monitor volledig bedekt is.
            try:
                class _MONITORINFO(ctypes.Structure):
                    _fields_ = [
                        ("cbSize", ctypes.wintypes.DWORD),
                        ("rcMonitor", ctypes.wintypes.RECT),
                        ("rcWork", ctypes.wintypes.RECT),
                        ("dwFlags", ctypes.wintypes.DWORD),
                    ]
                hmon = u32.MonitorFromWindow(hwnd, 2)  # DEFAULTTONEAREST
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if hmon and u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    if not (mi.dwFlags & 1):  # MONITORINFOF_PRIMARY
                        return False
                    m = mi.rcMonitor
                else:
                    m = None
            except Exception:
                m = None
            if m is not None:
                covers = (rect.left <= m.left + 2 and rect.top <= m.top + 2
                          and rect.right >= m.right - 2
                          and rect.bottom >= m.bottom - 2)
            else:
                sw = u32.GetSystemMetrics(0)
                sh = u32.GetSystemMetrics(1)
                covers = (rect.left <= 2 and rect.top <= 2
                          and rect.right >= sw - 2 and rect.bottom >= sh - 2)
            if not covers:
                return False
            # Rect-only is niet genoeg: een GEMAXIMALISEERD venster
            # bedekt het scherm ook (inclusief onzichtbare resize-rand
            # ~8px per zijde) — zonder deze check verdween de taskbar
            # elke keer dat een app gemaximaliseerd was. Echte
            # fullscreen-oppervlakken (F11, games, whiteboard ⛶) zijn
            # topmost of borderless; normale vensters hebben
            # WS_CAPTION/WS_THICKFRAME en zijn niet topmost.
            try:
                style = u32.GetWindowLongW(hwnd, -16)    # GWL_STYLE
                exstyle = u32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
                WS_CAPTION = 0x00C00000
                WS_THICKFRAME = 0x00040000
                WS_EX_TOPMOST = 0x00000008
                bordered = bool(style & (WS_CAPTION | WS_THICKFRAME))
                topmost = bool(exstyle & WS_EX_TOPMOST)
                if bordered and not topmost:
                    return False
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _poll_fullscreen_taskbar(self) -> None:
        """Every ~800 ms: hide the acrylic taskbar while a foreign
        fullscreen window owns the screen, restore it when focus moves
        back to a normal window. Real-OS behavior — the whiteboard's
        F11/⛶ fullscreen then truly covers everything, taskbar included."""
        try:
            # Shell hidden (Alt+A / Win+D): raak de twin helemaal niet
            # aan — raise_taskbar() in de unsuppress-tak zou 'm anders
            # op het Windows-bureaublad terugpompen.
            if self.master.state() in ("withdrawn", "iconic"):
                self._fs_tb_job = self.master.after(
                    800, self._poll_fullscreen_taskbar)
                return
        except Exception:
            pass
        try:
            win = getattr(self, "_taskbar_win", None)
            foreign = self._foreign_fullscreen_active()
            suppressed = (win is not None and foreign)
            # Gedeelde fullscreenstatus (WP-03): dezelfde detector die de
            # taakbalk verbergt informeert de geometriebron — er wordt
            # geen werkgebied-rect gepusht terwijl een foreign
            # fullscreen-venster het scherm bedekt. Ook zonder acrylic-
            # twin (solid fallback) blijft de flag correct.
            try:
                from core.window_manager import set_foreign_fullscreen
                set_foreign_fullscreen(bool(foreign))
            except Exception:
                pass
            was_suppressed = getattr(self, "_taskbar_suppressed", False)
            self._taskbar_suppressed = suppressed
            if suppressed:
                # Idempotent her-verberg: ShowWindow(SW_HIDE) is een
                # Win32-state die Tk's wm-state niet bijhoudt — élke
                # heal/deiconify/raise van een andere pad (shell-
                # watchdog, layout-polls) kan de capsule stilletjes
                # terugZETTEN zonder dat 'suppressed' verandert. Daarom
                # elke poll IsWindowVisible checken en bij Need opnieuw
                # verbergen i.p.v. alleen op de False→True-transitie.
                try:
                    if self.taskbar_win_visible():
                        import ctypes
                        u32 = ctypes.windll.user32
                        hwnd = u32.GetAncestor(int(win.winfo_id()), 2) \
                            or int(win.winfo_id())
                        u32.ShowWindow(hwnd, 0)  # SW_HIDE
                except Exception:
                    pass
            elif was_suppressed:
                # raise_taskbar() re-maps via deiconify +
                # SWP_SHOWWINDOW — the same path owner-withdraw
                # cycles already use. Alleen op de True→False-transitie:
                # elke raise is Win32-churn die niet nodig is zolang de
                # suppressie aanstaat.
                self.raise_taskbar()
        except Exception:
            pass
        try:
            self._fs_tb_job = self.master.after(
                800, self._poll_fullscreen_taskbar)
        except Exception:
            pass

    def hide_taskbar(self) -> None:
        """Explicit SW_HIDE van de acrylic twin (Alt+A shell-hide).

        De twin is een OWNED window van de desktop root en zou met de
        owner moeten meeverdwijne — deze expliciete hide is de garantie
        voor het geval Windows dat op een withdrawal-cyclus niet doet.
        """
        win = getattr(self, "_taskbar_win", None)
        if win is None:
            return
        try:
            import ctypes
            u32 = ctypes.windll.user32
            hwnd = u32.GetAncestor(int(win.winfo_id()), 2) \
                or int(win.winfo_id())
            u32.ShowWindow(hwnd, 0)  # SW_HIDE
        except Exception:
            pass

    def taskbar_win_visible(self) -> bool:
        """Ground-truth visibility of the acrylic twin via Win32.

        ``winfo_ismapped``/``state()`` can report a normal mapped window
        while Windows has the OWNED window hidden after an owner
        withdraw/deiconify cycle — IsWindowVisible is the truth.
        """
        win = getattr(self, "_taskbar_win", None)
        if win is None:
            return False
        try:
            import ctypes
            u32 = ctypes.windll.user32
            hwnd = u32.GetAncestor(int(win.winfo_id()), 2) \
                or int(win.winfo_id())
            return bool(u32.IsWindowVisible(hwnd)) \
                and not u32.IsIconic(hwnd)
        except Exception:
            try:
                return bool(win.winfo_ismapped()) \
                    and win.state() != "iconic"
            except Exception:
                return False

    def taskbar_phys_rect(self):
        """Physical-pixel rect ``(x, y, w, h)`` of the taskbar surface.

        Acrylic path: the dedicated toplevel's real HWND rect. Solid
        fallback: the taskbar frame's widget rect (``winfo_*`` is physical
        on this stack). Returns None when neither is measurable — panel
        positioning then falls back to the taskbar footprint.
        """
        try:
            if getattr(self, "_taskbar_acrylic", False) \
                    and getattr(self, "_taskbar_win", None) is not None:
                r = glass.window_phys_rect(self._taskbar_win)
                if r:
                    return r
            w = self.taskbar
            return (int(w.winfo_rootx()), int(w.winfo_rooty()),
                    int(w.winfo_width()), int(w.winfo_height()))
        except Exception:
            return None

    def panel_bounds(self):
        """Physical monitor rect ``(x, y, w, h)`` hosting the desktop —
        the bounds floating panels are clamped to (multi-monitor safe)."""
        try:
            from core.display_geometry import primary_monitor_geometry
            mon = primary_monitor_geometry(self.frame)
            return (mon.left, mon.top, mon.width, mon.height)
        except Exception:
            return None

    def _own_taskbar_to_desktop(self) -> bool:
        """Make the acrylic taskbar an OWNED window of the desktop root.

        Win32 keeps owned windows above their owner in z-order, so the
        capsule stays visible even when main.py re-lifts the root
        (hotkey show/hide, fullscreen transitions). App toplevels are not
        owned by the desktop and still stack above normally.
        """
        win = getattr(self, "_taskbar_win", None)
        if win is None:
            return False
        try:
            import ctypes
            u32 = ctypes.windll.user32
            # transient() can recreate the toplevel HWND — call it at most
            # once, BEFORE resolving the hwnd, or GA_ROOT keeps chasing a
            # moving target and the owner-set never lands.
            if not getattr(self, "_taskbar_transiented", False):
                try:
                    win.transient(self.master)
                except Exception:
                    try:
                        win.transient(self.frame.winfo_toplevel())
                    except Exception:
                        pass
                self._taskbar_transiented = True
                win.update_idletasks()
            wid = int(win.winfo_id())
            ga = u32.GetAncestor(wid, 2)
            tb_hwnd = ga or wid
            rid = int(self.frame.winfo_id())
            root_hwnd = u32.GetAncestor(rid, 2) or rid
            if not tb_hwnd or not root_hwnd or tb_hwnd == root_hwnd:
                _log_tb8(f"own: bad hwnds tb={tb_hwnd} root={root_hwnd}")
                return False
            # GWLP_HWNDPARENT (-8): on a top-level window this sets the
            # OWNER.
            ctypes.windll.kernel32.SetLastError(0)
            prev = u32.SetWindowLongPtrW(tb_hwnd, -8, root_hwnd)
            err = ctypes.windll.kernel32.GetLastError()
            u32.SetWindowPos(tb_hwnd, 0, 0, 0, 0, 0,
                             0x0001 | 0x0002 | 0x0010 | 0x0200)
            now = u32.GetWindow(tb_hwnd, 4)
            _log_tb8(f"own: tb={tb_hwnd} root={root_hwnd} prev={prev} "
                     f"err={err} owner_now={now}")
            return now == root_hwnd
        except Exception as exc:
            _log_tb8(f"own exc: {exc!r}")
            return False

    def _on_frame_configure(self, _event=None) -> None:
        try:
            self._layout_taskbar()
            # Re-render pins when the capsule width actually changes —
            # the first render runs before mapping (winfo_width≈1) and
            # resolution/DPI changes alter capacity later.
            tw = self.taskbar.winfo_width()
            if tw > 0 and tw != getattr(self, "_pins_width", -1):
                self._render_taskbar_pins()
        except Exception:
            pass

    def _layout_taskbar(self) -> None:
        """Floating Modern Glass capsule: MARGIN px in from each side and
        above the bottom edge. relwidth is computed from the live frame
        width because CTk ``place()`` cannot take pixel width/height.
        Falls back to a flush full-width bar on tiny/degenerate sizes.
        """
        try:
            w = self.frame.winfo_width()
        except Exception:
            w = 0
        # 7.2: centered floating taskbar with a 200 *physical* px margin
        # per side on wide displays, shrinking responsively on narrow
        # ones. place(x=) is multiplied by the widget scaling, so the
        # physical margin is divided back out; winfo_width is physical.
        try:
            scale = float(self.frame._get_widget_scaling() or 1.0)
        except Exception:
            scale = 1.0
        if scale <= 0:
            scale = 1.0

        # 8.1.1 acrylic path: the taskbar lives in its own toplevel.
        # Desired rect is computed in PHYSICAL pixels from the monitor
        # helper (single source of truth — identical whether the process
        # is DPI-aware or not); set_physical_geometry measures the real
        # HWND rect and absorbs Tk's unit mapping, so no scale factor is
        # hardcoded and no double-scaling can occur.
        # WP-04: tijdens foreign-fullscreen-suppressie is de twin Win32-
        # hidden — geen geometrie-churn op een onzichtbaar venster (en
        # geom()-calls op een hidden twin kunnen de hide terugdraaien).
        # De 1s-reschedule en push_work_rect hieronder lopen gewoon door.
        if (self._taskbar_acrylic and self._taskbar_win is not None
                and not getattr(self, "_taskbar_suppressed", False)):
            try:
                from core.display_geometry import primary_monitor_geometry
                mon = primary_monitor_geometry(self.frame)
                dpi_factor = max(0.5, mon.dpi / 96.0)
                # 200 physical px margins, responsive floor — same rule
                # as the solid path but in physical units.
                margin_px = 200
                if mon.width < 2 * margin_px + 400:
                    margin_px = max(24, (mon.width - 400) // 2)
                pw = max(200, mon.width - 2 * margin_px)
                taskbar_h_phys = int(round(
                    _tb_metrics()["taskbar_h"] * dpi_factor))
                bottom_phys = int(round(_TB_MARGIN * dpi_factor))
                px = mon.left + margin_px
                # Anchor to the WORK-AREA bottom, not the raw screen edge
                # and not the (possibly invisible) taskbar strip: rcWork
                # already excludes a *visible* Windows taskbar, while an
                # AUTO-HIDDEN one leaves the work area at full height —
                # so the capsule drops back to the classic
                # MARGIN-above-bottom spot instead of floating above an
                # empty strip. The press/release click-through bug only
                # exists while the taskbar is actually on screen, where
                # the work area already pushes us clear of it.
                work_top = mon.work_top if mon.work_top is not None else mon.top
                work_bottom = work_top + mon.work_height
                bottom_limit = work_bottom - bottom_phys
                py = bottom_limit - taskbar_h_phys
                _rect = (px, py, pw, taskbar_h_phys)
                # The 1s relayout poll exists for auto-hidden Windows
                # taskbars (no WM_DISPLAYCHANGE / topology event fires for
                # a work-area slide), but re-applying an unchanged rect is
                # wasted Win32 churn — skip straight to the cheap checks.
                if (_rect == getattr(self, "_taskbar_last_rect", None)
                        and getattr(self, "_taskbar_lifted", False)):
                    return
                _ok = glass.set_physical_geometry(
                    self._taskbar_win, px, py, pw, taskbar_h_phys)
                if not _ok:
                    _log_tb8(f"set_physical_geometry failed "
                             f"target=({px},{py},{pw},{taskbar_h_phys})")
                if _ok:
                    self._taskbar_last_rect = _rect
                    self._taskbar_win.update_idletasks()
                    glass.apply_round_region(self._taskbar_win, radius=18)
                    if not getattr(self, "_taskbar_lifted", False):
                        # Raise once above the desktop client; repeated
                        # lifts on every Configure could cover open panels.
                        self._taskbar_win.lift()
                        self._taskbar_lifted = True
                    if not getattr(self, "_taskbar_owned", False):
                        # Window is mapped now — force Win32 ownership to
                        # the desktop root. An owned window can never sit
                        # below its owner, so root.lift()/deiconify can no
                        # longer bury the capsule (the earlier attempt ran
                        # before the HWND existed and silently failed).
                        self._taskbar_owned = self._own_taskbar_to_desktop()
                        _log_tb8(f"taskbar ownership -> "
                                 f"{self._taskbar_owned}")
                    if not getattr(self, "_taskbar_acrylic_final", False):
                        # transient() recreates the toplevel HWND (verified:
                        # hwnd changed across the call), which silently
                        # drops the accent policy applied at creation.
                        # Re-apply on the final, stable HWND — once.
                        try:
                            if glass.apply_acrylic(
                                    self._taskbar_win,
                                    glass.acrylic_tint(),
                                    accent_state=_tb_effect_state()):
                                self._taskbar_acrylic_final = True
                                _log_tb8("acrylic re-applied post-transient")
                        except Exception:
                            pass
            except Exception:
                pass
            # Auto-hidden taskbars slide in/out with no Configure event —
            # re-evaluate the work-area anchor once a second so the
            # capsule follows instead of staying parked at the old height.
            # Replaces (never stacks) the pending job.
            try:
                _old = getattr(self, "_tb_relayout_job", None)
                if _old is not None:
                    try:
                        self.master.after_cancel(_old)
                    except Exception:
                        pass
                self._tb_relayout_job = self.master.after(
                    1000, self._layout_taskbar)
            except Exception:
                pass
            # Native app-vensters (Whiteboard/MarwanAI) vullen exact dit
            # werkgebied — push bij elke relayout; de helper dedupliceert
            # op rect-wijziging dus de 1s-poll is cheap.
            try:
                from core.window_manager import push_work_rect
                push_work_rect(self.master)
            except Exception:
                pass
            return

        margin_px = min(200, max(24, (w - 320) // 2)) if w > 0 else 200
        if w > 2 * margin_px + 120:
            rw = (w - 2 * margin_px) / w
            mx = margin_px / scale
            my = _TB_MARGIN / scale
            self.taskbar.place(relx=0, x=mx, rely=1,
                               y=-my, relwidth=rw, anchor="sw")
        else:
            self.taskbar.place(relx=0, rely=1, anchor="sw", relwidth=1)
        # Solid-pad: zelfde werkgebied-push als de acrylic-tak
        # (daar hierboven, voor de return). Configure-events dekken
        # hier resize/DPI; de acrylic-tak pollt daarnaast 1s.
        try:
            from core.window_manager import push_work_rect
            push_work_rect(self.master)
        except Exception:
            pass

    def _show_desktop(self) -> None:
        """Hide the whole shell — the same withdraw path as Alt+A."""
        try:
            toggle = getattr(self.master, "toggle_marwanaos", None)
            if callable(toggle):
                toggle()
                return
        except Exception:
            pass
        try:
            go_home()
        except Exception:
            pass

    def _power_menu(self) -> None:
        """⏻ power button — minimize / restart / shutdown menu."""
        old = getattr(self, "_power_ctx", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        menu = Menu(self.taskbar, tearoff=False)
        menu.add_command(label="Minimaliseren",
                         command=self._show_desktop)
        menu.add_command(label="Herstarten", command=self._restart_os)
        menu.add_command(label="Uitschakelen", command=self._shutdown_os)
        # Popup above the button, clamped inside the screen.
        x = self.power_button.winfo_rootx()
        y = max(0, self.power_button.winfo_rooty() - 120)
        menu.tk_popup(x, y)
        self._power_ctx = menu
        try:
            menu.bind("<Deactivate>", lambda _e: self._destroy_power_ctx(menu))
        except Exception:
            pass

    def _destroy_power_ctx(self, menu) -> None:
        try:
            menu.destroy()
        except Exception:
            pass
        if getattr(self, "_power_ctx", None) is menu:
            self._power_ctx = None

    def _restart_os(self) -> None:
        """Restart MarwanaOS via the app's graceful restart path."""
        try:
            self.master.restart()
        except Exception:
            try:
                self.master.shutdown()
            except Exception:
                pass

    def _shutdown_os(self) -> None:
        """Power button — hand off to the app's graceful shutdown."""
        try:
            self.master.shutdown()
        except Exception:
            try:
                self.master.destroy()
            except Exception:
                pass

    def _desktop_context_menu(self, event, force: bool = False) -> None:
        """Right-click on bare desktop: quick access to shell surfaces.

        ``force`` is used by the widget layer / widget frames whose own
        Button-3 bindings route here — Tk bindings do not propagate to
        parents, so each interactive surface binds explicitly.
        """
        # NOTE: no event.widget identity check — on CustomTkinter widgets
        # event.widget is the internal tk widget, never the CTk object,
        # so an identity guard always fails. Bindings are already
        # widget-scoped (frame/wallpaper/layer/widget frames each bind
        # explicitly), which is the correct isolation mechanism.
        old = getattr(self, "_ctx_menu", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        menu = Menu(self.frame, tearoff=False)
        menu.add_command(label="Start Menu", command=self.toggle_start_menu)
        menu.add_command(label="Command Palette  (Ctrl+Space)",
                         command=self.master.open_command_palette)
        menu.add_separator()
        if getattr(self, "surface", None) is not None:
            menu.add_command(
                label="Bureaublad aanpassen" if not self.surface.editing
                else "Bewerken stoppen",
                command=self._toggle_edit_mode)
        menu.add_command(label="Personalization", command=self.master._open_settings)
        menu.add_command(label="Notifications", command=self.toggle_notification_center)
        menu.add_command(label="Open vensters", command=self.toggle_window_overview)
        menu.add_separator()
        menu.add_command(label="MarwanaOS herstarten", command=self._restart_os)
        menu.add_command(label="MarwanaOS afsluiten", command=self._shutdown_os)
        menu.tk_popup(event.x_root, event.y_root)
        self._ctx_menu = menu
        try:
            menu.bind("<Deactivate>", lambda _e: self._destroy_ctx(menu))
        except Exception:
            pass

    def _destroy_ctx(self, menu) -> None:
        try:
            menu.destroy()
        except Exception:
            pass
        if getattr(self, "_ctx_menu", None) is menu:
            self._ctx_menu = None

    def _close_sibling_panels(self, keep: str) -> None:
        """Unified panel policy: one desktop panel open at a time.

        ``keep`` is one of "start" | "notif" | "qs" | "overview". Only
        invoked when the kept panel is *opening* — closing one panel never
        disturbs the others.
        """
        try:
            if keep != "start" and self.start_menu_controller.is_open():
                self.start_menu_controller.close()
        except Exception:
            pass
        nc = getattr(self, "notification_center", None)
        if keep != "notif" and nc is not None and nc.is_open():
            try:
                nc.close()
            except Exception:
                pass
        qs = getattr(self, "quick_settings", None)
        if keep != "qs" and qs is not None and qs.is_open():
            try:
                qs.close()
            except Exception:
                pass
        wo = getattr(self, "_window_overview", None)
        if keep != "overview" and wo is not None and wo.panel is not None \
                and wo.panel.winfo_exists():
            try:
                wo.close()
            except Exception:
                pass
        rp = getattr(self, "recommendation_panel", None)
        if keep != "lesson" and rp is not None and rp.is_open():
            try:
                rp._close_taskbar()
            except Exception:
                pass
        if keep == "shutdown":
            rp = getattr(self, "recommendation_panel", None)
            if rp is not None:
                try:
                    rp.close()
                except Exception:
                    pass
            # Release the shared recommendation view-sync adapter
            # (Fase 2.7) — safe even if a Teacher Workspace section
            # is still alive; its listener is already detached on
            # window destroy.
            try:
                from core.lesson_controller.recommendation_adapter \
                    import shutdown_shared_adapter
                shutdown_shared_adapter()
            except Exception:
                pass

    def toggle_notification_center(self) -> None:
        if self.notification_center:
            if not self.notification_center.is_open():
                self._close_sibling_panels("notif")
            self.notification_center.toggle()

    def toggle_window_overview(self) -> None:
        """Desktop 3.4 — lazily-created overview of managed windows."""
        if self._window_overview is None:
            try:
                from ui.window_overview import WindowOverview
                self._window_overview = WindowOverview(self)
            except Exception:
                return
        wo = self._window_overview
        opening = wo.panel is None or not wo.panel.winfo_exists()
        if opening:
            self._close_sibling_panels("overview")
        wo.toggle()

    # ========================================================
    # PRESENTATION & FOCUS MODE (Classroom UX 3.3)
    # ========================================================

    def _pm(self):
        """Presentation-mode controller (lazy import)."""
        try:
            from core.presentation_mode import get_controller
            return get_controller()
        except Exception:
            return None

    def _pm_wire_hooks(self, pm) -> None:
        """Wire widget/taskbar hide-show callbacks once."""
        if getattr(self, "_pm_hooks_wired", False):
            return
        self._pm_hooks_wired = True

        def _hide_widgets():
            if self.surface is None:
                return False
            return pm.hide_all_widgets(
                self.surface.instances,
                render=self.surface.render_all)

        def _show_widgets():
            if self.surface is None:
                return False
            return pm.show_all_widgets(
                self.surface.instances,
                render=self.surface.render_all)

        pm.set_widget_hooks(_hide_widgets, _show_widgets)
        # Taskbar hide is opt-in only (acrylic twin is fragile) —
        # hook registered but enter() defaults hide_taskbar=False.
        def _hide_taskbar():
            try:
                self.taskbar.pack_forget()
                return True
            except Exception:
                return False

        def _show_taskbar():
            try:
                self._layout_taskbar()
                return True
            except Exception:
                return False

        pm.set_taskbar_hooks(_hide_taskbar, _show_taskbar)

    def toggle_presentation_mode(self) -> None:
        """Enter/exit Presentation Mode.

        Target = currently active managed window (the app the
        teacher is looking at). Non-target windows keep running —
        z-order keeps the maximized target on top; minimizing
        others is opt-in via minimize_others=False default.
        """
        pm = self._pm()
        if pm is None:
            return
        self._pm_wire_hooks(pm)
        if pm.is_presentation:
            pm.exit()
            return
        # Switch from FOCUS → PRESENTATION exits focus first
        # (controller handles mode-switch internally).
        target = None
        try:
            from core.window_manager import _active_window
            target = _active_window()
        except Exception:
            pass
        pm.enter("presentation", target_window=target,
                 minimize_others=False, hide_widgets=True,
                 hide_taskbar=False)

    def toggle_focus_mode(self) -> None:
        """Enter/exit Focus Mode — chrome reduction, windows stay."""
        pm = self._pm()
        if pm is None:
            return
        self._pm_wire_hooks(pm)
        pm.toggle("focus", hide_widgets=True)

    def exit_presentation_mode(self) -> None:
        """Explicit exit — always returns to NORMAL."""
        pm = self._pm()
        if pm is not None and pm.is_active:
            pm.exit()

    def presentation_mode_state(self) -> str:
        """Current mode string for menu labels."""
        pm = self._pm()
        return pm.mode.value if pm is not None else "normal"


    # ========================================================
    # START MENU
    # ========================================================

    def toggle_start_menu(self):
        if not self.start_menu_controller.is_open():
            self._close_sibling_panels("start")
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

        # Quick Settings: same outside-click dismissal contract.
        qs = getattr(self, "quick_settings", None)
        if qs is not None and qs.is_open():
            x, y = event.x_root, event.y_root
            panel = qs.panel
            inside_qs = panel is not None and panel.winfo_exists() and (
                panel.winfo_rootx() <= x <= panel.winfo_rootx() + panel.winfo_width()
                and panel.winfo_rooty() <= y <= panel.winfo_rooty() + panel.winfo_height())
            inside_qs_btn = (hasattr(self, "qs_button") and self.qs_button.winfo_exists()
                             and self.qs_button.winfo_rootx() <= x <= self.qs_button.winfo_rootx() + self.qs_button.winfo_width()
                             and self.qs_button.winfo_rooty() <= y <= self.qs_button.winfo_rooty() + self.qs_button.winfo_height())
            if not inside_qs and not inside_qs_btn:
                qs.close()


# ============================================================
# PUBLIC DESKTOP ENTRY POINT
# ============================================================

def create_desktop(master, registry, animation):

    desktop = Desktop(
        master, registry, animation
    )

    return desktop
