"""Desktop 4.0 — Quick Settings panel.

Compact glass panel above the taskbar's right edge. Every control maps to
an existing, real action — no fake toggles:

- Desktop edit mode, Window Overview, Notification Center (desktop routes)
- Reduced-motion switch backed by the real ``motion.enabled`` config key
- Personalization shortcut into the existing settings app
"""
from __future__ import annotations

import customtkinter as ctk

from core.config import load_config, save_config
from core.taskbar_style import (
    DENSITY, clock_24h, density, show_battery, show_date,
)
from ui import a11y, glass
from core.i18n import tr
from ui.design import (
    ACCENT, BG, BORDER, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, TEXT,
    font, list_row, style_scroll,
)


def _motion_enabled() -> bool:
    try:
        return bool(load_config().get("motion", {}).get("enabled", True))
    except Exception:
        return True


def _set_motion_enabled(enabled: bool) -> None:
    try:
        config = load_config()
        config.setdefault("motion", {})["enabled"] = bool(enabled)
        # VLOEIENDHEID F-01: clear the legacy boot.reduced_motion flag so
        # an explicit toggle here is not overridden by the merge-time
        # legacy fold (enabled AND NOT reduced_motion).
        config.setdefault("boot", {})["reduced_motion"] = False
        save_config(config)
    except Exception:
        pass


class QuickSettings:
    """Single-instance panel; lazy content, real actions only."""

    WIDTH = 380
    HEIGHT = 620

    def __init__(self, desktop):
        self.desktop = desktop
        self.panel = None
        self._win = None

    def is_open(self) -> bool:
        return self.panel is not None and self.panel.winfo_exists()

    def toggle(self) -> None:
        if self.is_open():
            self.close()
        else:
            self.open()

    def open(self) -> None:
        if self.is_open():
            try:
                if self._win is not None:
                    self._win.lift()
            except Exception:
                pass
            return
        frame = self.desktop.frame
        self._win, self.panel = glass.popup_window(
            frame, level="elevated", width=self.WIDTH,
            radius=18, highlight=True)
        panel = self.panel
        # Toplevel bind (not panel): CTkFrame.bind targets a focusless
        # canvas; the toplevel catches keys from any focused descendant.
        self._win.bind("<Escape>", lambda _e: self.close())

        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 6))
        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left")
        ctk.CTkLabel(titles, text=tr("quick_settings.header"),
                     font=font("micro", "bold", mono=True),
                     text_color=ACCENT).pack(anchor="w")
        try:
            import datetime as _dt
            _nl = {0: "maandag", 1: "dinsdag", 2: "woensdag", 3: "donderdag",
                   4: "vrijdag", 5: "zaterdag", 6: "zondag"}
            _months = ["januari", "februari", "maart", "april", "mei", "juni",
                       "juli", "augustus", "september", "oktober",
                       "november", "december"]
            _now = _dt.datetime.now()
            _date = (f"{_nl[_now.weekday()]} {_now.day} "
                     f"{_months[_now.month - 1]}")
            ctk.CTkLabel(titles, text=_date,
                         font=font("micro"), text_color=MUTED).pack(anchor="w")
        except Exception:
            pass
        _qs_close = ctk.CTkButton(header, text="✕", width=28, height=24, corner_radius=6,
                      fg_color="transparent", hover_color=PANEL_HOVER,
                      text_color=MUTED, font=font("small"),
                      command=self.close)
        a11y.label_icon_button(_qs_close, tr("a11y.close"), tr("a11y.close_tip"))
        _qs_close.pack(side="right")

        body = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        style_scroll(body)
        body.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # --- Quick toggles: 2x2 tile grid (Windows-11 style) ---
        tiles = ctk.CTkFrame(body, fg_color="transparent")
        tiles.pack(fill="x", pady=(2, 4))
        tiles.grid_columnconfigure((0, 1), weight=1)
        self._tile_frames = []
        self._tile_states = []
        specs = [
            ("✦", "Animaties", self._toggle_motion_tile),
            ("📅", "Datum", lambda: self._toggle_taskbar_tile("show_date", show_date)),
            ("🔋", "Batterij", lambda: self._toggle_taskbar_tile("show_battery", show_battery)),
            ("🕐", tr("qs.clock_24h"), self._toggle_clock_tile),
        ]
        for i, (icon, title, cmd) in enumerate(specs):
            _tile, state_lbl = self._tile(tiles, i // 2, i % 2, icon, title)
            self._bind_tile_click(_tile, cmd)
            self._tile_frames.append(_tile)
            self._tile_states.append(state_lbl)
        self._refresh_tile_states()
        self._volume_section(body)

        self._taskbar_section(body)

        self._section(body, "Acties")
        self._row(body, tr("qs.customize_desktop"),
                  tr("qs.customize_desc"),
                  self.desktop._toggle_edit_mode)
        self._row(body, tr("qs.open_windows"),
                  tr("qs.open_windows_desc"),
                  self.desktop.toggle_window_overview)
        self._row(body, tr("qs.notifications"),
                  tr("qs.notifications_toggle"),
                  self.desktop.toggle_notification_center)
        self._row(body, tr("qs.personalization"),
                  tr("qs.personalization_desc"),
                  self.desktop.master._open_settings)

        # Bottom-right: right edge aligned inside the taskbar's right
        # edge, bottom edge a consistent gap above it — physical px via
        # the shared floating-panel helper (DPI-safe).
        try:
            bounds = self.desktop.panel_bounds()
            avoid = self.desktop.taskbar_phys_rect()
        except Exception:
            bounds = avoid = None
        glass.position_floating_panel(
            self._win, panel, anchor="bottom_right",
            gap=10, margin=16, bounds=bounds, avoid=avoid,
            width=glass.ctk_px(panel, self.WIDTH),
            height=glass.ctk_px(panel, self.HEIGHT), radius=18)
        # Mouse wheel scrolls the body from anywhere on the panel —
        # widget-level binds beat CTk's bind_all chain here.
        try:
            glass.bind_panel_scroll(panel, body._parent_canvas)
        except Exception:
            pass
        # Live state line (battery % etc.) — refresh every 30s while open.
        self._state_job = panel.after(30000, self._tick_states)
        # Toplevel panels sit above the acrylic taskbar capsule — re-raise
        # it so the bottom edge never covers tray buttons.
        try:
            self.desktop.raise_taskbar()
        except Exception:
            pass

    # ------------------------------------------------------------- volume

    def _volume_section(self, body) -> None:
        """Windows-style volume row: icon/mute + slider + percent."""
        try:
            from core import volume as _vol
            if not _vol.available():
                return
        except Exception:
            return
        self._section(body, "Volume")
        row = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=12,
                           border_width=1, border_color=BORDER)
        row.pack(fill="x", pady=3, padx=2)

        self._vol_icon = ctk.CTkButton(
            row, text="🔊", width=44, height=40, corner_radius=10,
            fg_color="transparent", hover_color=PANEL_HOVER,
            text_color=TEXT, font=font("body"),
            command=self._toggle_mute)
        self._vol_icon.pack(side="left", padx=(10, 4), pady=8)

        self._vol_slider = ctk.CTkSlider(
            row, from_=0, to=100, height=22, corner_radius=11,
            fg_color=PANEL_ACTIVE, progress_color=ACCENT,
            button_color=TEXT, button_hover_color=ACCENT,
            command=self._on_volume_drag)
        self._vol_slider.pack(side="left", fill="x", expand=True,
                              padx=4, pady=12)
        self._vol_dragging = False
        self._vol_slider.bind("<ButtonPress-1>",
                              lambda _e: setattr(self, "_vol_dragging", True))
        self._vol_slider.bind("<ButtonRelease-1>",
                              lambda _e: (setattr(self, "_vol_dragging", False),
                                          self._refresh_volume()))

        self._vol_pct = ctk.CTkLabel(row, text="", width=44,
                                     font=font("micro", "bold", mono=True),
                                     text_color=MUTED)
        self._vol_pct.pack(side="right", padx=(0, 12))
        self._refresh_volume()

    def _refresh_volume(self) -> None:
        try:
            from core import volume as _vol
            level = _vol.get_level()
            muted = _vol.is_muted()
            if level is None:
                return
            pct = int(round(level * 100))
            if muted is None:
                muted = pct == 0
            # Never fight an in-progress drag.
            if not getattr(self, "_vol_dragging", False):
                self._vol_slider.set(pct)
            self._vol_pct.configure(text=f"{pct}%")
            icon = ("🔇" if muted
                    else "🔉" if pct < 33
                    else "🔊" if pct < 66
                    else "📢")
            self._vol_icon.configure(text=icon,
                                     text_color=MUTED if muted else TEXT)
        except Exception:
            pass

    def _on_volume_drag(self, value) -> None:
        try:
            from core import volume as _vol
            _vol.set_level(float(value) / 100.0)
            self._refresh_volume()
        except Exception:
            pass

    def _toggle_mute(self) -> None:
        try:
            from core import volume as _vol
            muted = _vol.is_muted()
            _vol.set_muted(not bool(muted))
        except Exception:
            pass
        self._refresh_volume()

    # ------------------------------------------------------- taskbar prefs

    def _section(self, body, title: str) -> None:
        ctk.CTkLabel(body, text=title.upper(),
                     font=font("micro", "bold", mono=True),
                     text_color=ACCENT).pack(anchor="w", padx=8, pady=(12, 4))

    def _tile(self, grid, row: int, col: int, icon: str, title: str):
        """One quick-toggle tile; returns (tile, state_label)."""
        tile = ctk.CTkFrame(grid, fg_color=PANEL, corner_radius=12,
                            border_width=1, border_color=BORDER,
                            cursor="hand2")
        tile.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        ctk.CTkLabel(tile, text=icon, font=font("heading"),
                     text_color=TEXT).pack(anchor="w", padx=12, pady=(10, 0))
        ctk.CTkLabel(tile, text=title, font=font("small", "bold"),
                     text_color=TEXT, anchor="w").pack(anchor="w", padx=12)
        state = ctk.CTkLabel(tile, text="", font=font("micro", "bold"),
                             text_color=MUTED, anchor="w")
        state.pack(anchor="w", padx=12, pady=(0, 10))
        return tile, state

    def _bind_tile_click(self, tile, command) -> None:
        def fire(_e=None):
            command()

        def walk(widget):
            widget.bind("<Button-1>", fire)
            for child in widget.winfo_children():
                walk(child)

        walk(tile)

    def _refresh_tile_states(self) -> None:
        """Paint each tile's state line + accent frame: booleans show
        AAN/UIT (accent frame when on), the clock tile shows its format."""
        try:
            vals = [
                (_motion_enabled(), True),
                (show_date(), True),
                (show_battery(), True),
                (clock_24h(), False),
            ]
            for tile, (val, boolean), lbl in zip(
                    self._tile_frames, vals, self._tile_states):
                if boolean:
                    on = bool(val)
                    lbl.configure(text=tr("quick_settings.on") if on else tr("quick_settings.off"),
                                  text_color=ACCENT if on else MUTED)
                    tile.configure(
                        border_color=ACCENT if on else BORDER,
                        fg_color=PANEL_ACTIVE if on else PANEL)
                else:
                    on = bool(val)
                    lbl.configure(text=tr("qs.fmt_24") if val else tr("qs.fmt_12"),
                                  text_color=TEXT)
                    tile.configure(
                        border_color=ACCENT if on else BORDER,
                        fg_color=PANEL_ACTIVE if on else PANEL)
            # Battery tile (index 2): enrich the state line with the live
            # charge level — "AAN · ⚡83%" while the taskbar indicator is on.
            try:
                import psutil
                bat = psutil.sensors_battery()
                if bat is not None and show_battery():
                    icon = "⚡" if bat.power_plugged else "🔋"
                    self._tile_states[2].configure(
                        text=f"AAN · {icon}{int(bat.percent)}%",
                        text_color=ACCENT)
            except Exception:
                pass
        except Exception:
            pass

    def _tick_states(self) -> None:
        if not self.is_open():
            return
        self._refresh_tile_states()
        if getattr(self, "_vol_slider", None) is not None:
            self._refresh_volume()
        try:
            self._state_job = self.panel.after(30000, self._tick_states)
        except Exception:
            pass

    def _toggle_motion_tile(self) -> None:
        # Backed by the real motion.enabled config key.
        _set_motion_enabled(not _motion_enabled())
        self._refresh_tile_states()

    def _toggle_taskbar_tile(self, key: str, getter) -> None:
        self._set_taskbar(key, not getter())
        self._refresh_tile_states()

    def _toggle_clock_tile(self) -> None:
        self._set_taskbar("clock_24h", not clock_24h())
        self._refresh_tile_states()

    def _taskbar_section(self, body) -> None:
        self._section(body, "Taakbalk")

        # Density presets — real metrics via core.taskbar_style.
        dens_row = ctk.CTkFrame(body, fg_color="transparent")
        dens_row.pack(fill="x", pady=3, padx=2)
        self._density_buttons = {}
        for mode in DENSITY:
            btn = ctk.CTkButton(
                dens_row, text=mode.capitalize(), height=30, corner_radius=14,
                fg_color="transparent", hover_color=PANEL_HOVER,
                border_width=1, border_color=BORDER, text_color=MUTED,
                font=font("small"),
                command=lambda m=mode: self._set_density(m))
            btn.pack(side="left", expand=True, fill="x", padx=2)
            self._density_buttons[mode] = btn
        self._refresh_density_buttons()

    def _set_density(self, mode: str) -> None:
        self._set_taskbar("density", mode)
        self._refresh_density_buttons()

    def _refresh_density_buttons(self) -> None:
        active = density()
        for mode, btn in getattr(self, "_density_buttons", {}).items():
            on = mode == active
            btn.configure(
                fg_color=PANEL_ACTIVE if on else "transparent",
                border_color=ACCENT if on else BORDER,
                text_color=TEXT if on else MUTED)

    def _set_taskbar(self, key: str, value) -> None:
        # Single write path: Desktop.set_taskbar_option persists AND
        # applies live, so Quick Settings never bypasses the authority.
        desktop = getattr(self, "desktop", None)
        if desktop is not None and hasattr(desktop, "set_taskbar_option"):
            try:
                desktop.set_taskbar_option(key, value)
                return
            except Exception:
                pass
        try:
            config = load_config()
            config.setdefault("taskbar", {})[key] = value
            save_config(config)
        except Exception:
            pass

    def _row(self, parent, title: str, subtitle: str, command) -> None:
        # list_row owns click + hover; a CTkButton cannot host children
        # (it grids its internal label — pack would conflict).
        row = list_row(parent, title, subtitle=subtitle, badge="›",
                       on_click=command, corner_radius=10)
        row.pack(fill="x", pady=3, padx=2)

    def close(self) -> None:
        win = self._win
        self._win = None
        self.panel = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
