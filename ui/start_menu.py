"""Start Menu: registry-driven search, categories, favourites and recents."""
import customtkinter as ctk
from tkinter import Menu
from core.config import load_config, save_config
from core.search_engine import SearchResult, search as universal_search
from ui import glass
from ui.design import (
    ACCENT, BORDER, BORDER_STRONG, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER,
    TEXT, animated_hover, font, icon_badge, primary, section_label, style_entry,
    style_scroll,
)
from ui.focus import schedule_focus
from ui.search_actions import open_search_result


def _relative_time(iso: str | None) -> str:
    """Dutch relative timestamp for the 'Recently used' cards."""
    if not iso:
        return ""
    try:
        from datetime import datetime
        then = datetime.fromisoformat(iso)
        delta = datetime.now() - then
        secs = max(0, int(delta.total_seconds()))
        if secs < 60:
            return "zojuist gebruikt"
        mins = secs // 60
        if mins < 60:
            return f"{mins}m geleden"
        hours = mins // 60
        if hours < 24:
            return f"{hours}u geleden"
        days = delta.days
        if days == 1:
            return "gisteren"
        if days < 7:
            return f"{days}d geleden"
        return then.strftime("%d %b")
    except Exception:
        return ""


class StartMenu:
    WIDTH, HEIGHT = 620, 640
    CATEGORIES = ("All", "System", "Productivity", "Mathematics", "Classroom", "Tools", "Settings")

    def __init__(self, desktop, registry, animation):
        self.desktop, self.registry, self.animation = desktop, registry, animation
        self._ui = None  # Desktop instance — taskbar geometry helpers
        self.menu = None
        self._win = None
        self.category = "All"
        self.matches = ()
        self.selected = 0
        self.closing = False
        self._focus_job = None
        self._render_job = None

    def is_open(self):
        return self.menu is not None and self.menu.winfo_exists()

    def toggle(self):
        self.close() if self.is_open() else self.open()

    def open(self):
        if self.is_open():
            return
        self._win, self.menu = glass.popup_window(
            self.desktop, level="elevated",
            width=self.WIDTH, height=self.HEIGHT,
            radius=18, highlight=True)

        header = ctk.CTkFrame(self.menu, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 12))
        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.pack(side="left")
        ctk.CTkLabel(brand, text="✦", font=font("title", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(brand, text="MarwanaOS", font=font("title", "bold"), text_color=TEXT).pack(side="left")
        from datetime import datetime
        ctk.CTkLabel(header, text=datetime.now().strftime("%A %d %B").capitalize(),
                     font=font("micro", mono=True), text_color=MUTED).pack(side="right", pady=8)

        self.search = ctk.CTkEntry(self.menu, placeholder_text="Apps, notities, lessen, werkbladen zoeken…",
                                   height=44, corner_radius=22)
        style_entry(self.search, font=font("body"))
        self.search.pack(fill="x", padx=22)
        from core import text_limits
        text_limits.guard_paste(self.search, "search")
        self.search.bind("<KeyRelease>", self.changed)
        self.search.bind("<Down>", self.navigate)
        self.search.bind("<Up>", self.navigate)
        self.search.bind("<Return>", self.launch_selected)
        self.search.bind("<Escape>", lambda e: self.close())
        # Escape works even when focus leaves the search entry.
        self.menu.bind("<Escape>", lambda e: self.close())

        # ====================================================
        # FOOTER — quick actions + keyboard hints
        # ====================================================
        footer = ctk.CTkFrame(self.menu, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=22, pady=(0, 14))
        self._quick_action(footer, "⌘  Palette", self._open_palette)
        self._quick_action(footer, "⚙  Settings", self._open_named("Settings"))
        self._quick_action(footer, "◉  Account", self._open_account())
        self._quick_action(footer, "⌂  Desktop", self._show_desktop)
        ctk.CTkLabel(footer, text="↑↓ navigeren · Enter openen · Esc sluiten",
                     font=font("micro", mono=True), text_color=MUTED).pack(side="right", pady=4)

        # Category filter as a horizontal chip row (Windows-11 style)
        # instead of a sidebar — the grid gets the full width back.
        self.chips = ctk.CTkFrame(self.menu, fg_color="transparent")
        self.chips.pack(fill="x", padx=22, pady=(0, 4))
        self.content = ctk.CTkScrollableFrame(self.menu, fg_color="transparent")
        style_scroll(self.content)
        self.content.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        self.render_nav()
        self.render()
        # Position in physical px once layout is known: centered over the
        # Start button, bottom edge a small gap above the taskbar — the
        # menu can never cover the bar.
        try:
            ui = self._ui
            glass.position_floating_panel(
                self._win, self.menu, anchor="bottom_center",
                gap=10, margin=16,
                bounds=ui.panel_bounds() if ui is not None else None,
                avoid=ui.taskbar_phys_rect() if ui is not None else None,
                center_on=getattr(ui, "start_button", None),
                width=glass.ctk_px(self.menu, self.WIDTH),
                height=glass.ctk_px(self.menu, self.HEIGHT),
                radius=18)
        except Exception:
            pass
        try:
            glass.bind_panel_scroll(
                self.menu, self.content._parent_canvas)
        except Exception:
            pass
        from ui.motion import slide_rise
        slide_rise(self._win, dy=10, steps=3, step_ms=16)
        self._focus_job = schedule_focus(self.search, 30)

    def close(self):
        if not self.is_open() or self.closing:
            return
        self.closing = True
        menu = self.menu
        if self._focus_job:
            try:
                menu.after_cancel(self._focus_job)
            except Exception:
                pass
            self._focus_job = None

        def done():
            try:
                if self._win is not None:
                    self._win.destroy()
            except Exception:
                pass
            if self.menu is menu:
                self.menu = None
            self._win = None
            self.closing = False

        from ui.motion import slide_drop
        slide_drop(self._win if self._win is not None else menu,
                   dy=8, steps=3, step_ms=16, on_done=done)

    def _quick_action(self, parent, label, command):
        btn = ctk.CTkButton(
            parent, text=label, height=30, corner_radius=8,
            fg_color="transparent", hover_color=PANEL_HOVER,
            border_width=1, border_color=BORDER,
            text_color=MUTED, font=font("micro", "bold"),
            command=command,
        )
        btn.pack(side="left", padx=(0, 6))
        return btn

    def _app(self):
        """The MarwanaOS shell instance owning this menu."""
        try:
            return self.desktop.master
        except Exception:
            return None

    def _open_palette(self):
        self.close()
        app = self._app()
        if app is not None and hasattr(app, "open_command_palette"):
            app.open_command_palette()

    def _open_named(self, name):
        def run():
            self.close()
            app_def = self.registry.by_name(name, include_hidden=True)
            if app_def:
                self.registry.launch(app_def)
        return run

    def _open_account(self):
        def run():
            self.close()
            app = self._app()
            if app is not None:
                try:
                    from ui.account_window import open_account_window
                    open_account_window(app)
                except Exception:
                    pass
        return run

    def _show_desktop(self):
        self.close()
        try:
            from core.window_manager import go_home
            go_home()
        except Exception:
            pass

    def render_nav(self):
        for x in self.chips.winfo_children():
            x.destroy()
        for category in self.CATEGORIES:
            active = category == self.category
            primary(self.chips, category,
                    lambda value=category: self.set_category(value),
                    height=28,
                    corner_radius=14,
                    fg_color=PANEL_ACTIVE if active else "transparent",
                    hover_color=PANEL_HOVER,
                    text_color=ACCENT if active else MUTED,
                    font=font("micro", "bold" if active else None)).pack(
                        side="left", padx=(0, 6), pady=2)

    def set_category(self, value):
        self.category = value
        self.selected = 0
        self.render_nav()
        self.render()

    def changed(self, event):
        if event.keysym in ("Up", "Down", "Return", "Escape"):
            return
        self.selected = 0
        # Debounce: rebuilding hundreds of card widgets per keystroke makes
        # typing feel laggy; wait for a short pause instead.
        if self._render_job:
            try:
                self.menu.after_cancel(self._render_job)
            except Exception:
                pass
        self._render_job = self.menu.after(120, self._render_now)

    def _render_now(self):
        self._render_job = None
        if self.is_open():
            self.render()

    def navigate(self, event):
        if self.matches:
            self.selected = (self.selected + (1 if event.keysym == "Down" else -1)) % len(self.matches)
            self.render()
        return "break"

    def launch_selected(self, event=None):
        if self.matches:
            self.launch(self.matches[self.selected])
        return "break"

    def filtered(self):
        results = universal_search(self.search.get(), registry=self.registry, limit=60)
        return tuple(results) if self.category == "All" else tuple(x for x in results if x.category == self.category)

    def section(self, title):
        section_label(self.content, title).pack(anchor="w", padx=6, pady=(4, 8))

    def _name(self, item):
        return getattr(item, "name", None) or item.title

    def _icon(self, item):
        return getattr(item, "icon", None) or item.icon

    def _subtitle(self, item):
        return getattr(item, "description", None) or item.subtitle

    def _category(self, item):
        return getattr(item, "category", None) or item.category

    def render(self):
        for x in self.content.winfo_children():
            x.destroy()
        self.matches = self.filtered()
        self.selected = min(self.selected, max(0, len(self.matches) - 1))
        query = self.search.get().strip()
        # One config read per render pass; grid()/context() reuse it so a
        # debounced keystroke no longer hits disk three times.
        self._cfg = load_config()
        if not query and self.category == "All":
            favourites = self.registry.by_names(self._cfg.get("favorites", []))
            recent_names = self._cfg.get("recent_apps", [])
            ts_map = self._cfg.get("recent_apps_ts", {})
            # Sort on real last-used timestamps (ISO strings order
            # chronologically); names without a stamp keep list order
            # at the end.
            recent = sorted(
                self.registry.by_names(recent_names),
                key=lambda d: ts_map.get(d.name, ""), reverse=True)
            if favourites:
                self.section(f"Favorites · {len(favourites)}")
                self.grid(favourites)
            if recent:
                self.section(f"Recently used · {len(recent)}")
                meta = {d.name: _relative_time(ts_map.get(d.name))
                        for d in recent}
                self.grid(recent, meta=meta)
        base = "Search results" if query else "Applications"
        self.section(f"{base} · {len(self.matches)}" if self.matches else base)
        if self.matches:
            # Always highlight: without a query the arrow keys were dead —
            # selection changed but nothing marked it visually.
            self.grid(self.matches, True)
        else:
            empty = ctk.CTkFrame(self.content, fg_color="transparent")
            empty.pack(fill="both", expand=True, pady=40)
            ctk.CTkLabel(empty, text="⌕", font=font("display"),
                         text_color=BORDER_STRONG).pack()
            ctk.CTkLabel(empty, text="Geen applicaties gevonden.",
                         font=font("body"), text_color=MUTED).pack(pady=(8, 0))
            ctk.CTkLabel(empty, text="Probeer een andere zoekterm of categorie.",
                         font=font("micro"), text_color=MUTED).pack()

    def _bind_card_click(self, card_widget, item):
        def launch(_e=None):
            self.launch(item)
        def context(_e):
            self.context(_e, item)

        def walk(widget):
            if isinstance(widget, ctk.CTkButton):
                return  # buttons carry their own command binding
            widget.bind("<Button-1>", launch)
            widget.bind("<Button-3>", context)
            for child in widget.winfo_children():
                walk(child)

        walk(card_widget)

    def _app_card(self, grid, item, chosen, fav, meta=None):
        name = self._name(item)
        is_fav = name in fav
        cardw = ctk.CTkFrame(
            grid,
            fg_color=PANEL_ACTIVE if chosen else PANEL,
            corner_radius=12,
            border_width=1,
            border_color=ACCENT if chosen else BORDER,
            cursor="hand2",
        )
        inner = ctk.CTkFrame(cardw, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=10, pady=9)

        icon_badge(inner, self._icon(item), size=42).pack(side="left", padx=(0, 10))

        text_col = ctk.CTkFrame(inner, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(text_col, text=name, font=font("small", "bold"),
                     text_color=TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(text_col, text=self._subtitle(item), font=font("micro"),
                     text_color=MUTED, anchor="w").pack(anchor="w")
        if meta:
            ctk.CTkLabel(text_col, text=meta, font=font("micro"),
                         text_color=ACCENT, anchor="w").pack(anchor="w")

        if not isinstance(item, SearchResult) or item.kind == "app":
            star = ctk.CTkButton(
                cardw, text="★" if is_fav else "☆", width=24, height=24,
                corner_radius=6, fg_color="transparent", hover_color=PANEL_HOVER,
                text_color=ACCENT, font=font("small"),
                command=lambda x=item: self.toggle_favourite(x),
            )
            star.place(relx=1.0, x=-6, y=6, anchor="ne")

        self._bind_card_click(cardw, item)
        animated_hover(
            cardw,
            cardw.cget("fg_color"),
            "#28536F" if chosen else PANEL_HOVER,
            recursive=True,
        )
        return cardw

    def grid(self, items, highlight=False, meta=None):
        grid = ctk.CTkFrame(self.content, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 10))
        cfg = getattr(self, "_cfg", None) or load_config()
        fav = set(cfg.get("favorites", []))
        for index, item in enumerate(items):
            r, col = divmod(index, 2)
            chosen = highlight and item == self.matches[self.selected]
            name = self._name(item)
            cardw = self._app_card(grid, item, chosen, fav,
                                   meta=(meta or {}).get(name))
            cardw.grid(row=r, column=col, sticky="nsew", padx=4, pady=4)
        grid.grid_columnconfigure((0, 1), weight=1)

    def context(self, event, item):
        name = self._name(item)
        old = getattr(self, "_ctx_menu", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        menu = Menu(self.menu, tearoff=False)
        if not isinstance(item, SearchResult) or item.kind == "app":
            favs = (getattr(self, "_cfg", None) or load_config()).get("favorites", [])
            menu.add_command(label="Remove from favorites" if name in favs else "Add to favorites", command=lambda: self.toggle_favourite(item))
            # Taskbar pin/unpin — routed to the desktop's pin store.
            try:
                desk = getattr(getattr(self.desktop, "master", None), "desktop", None)
                pins = desk._taskbar_pins() if desk is not None else []
                if desk is not None:
                    if name in pins:
                        menu.add_command(label="Unpin from taskbar",
                                         command=lambda: desk.unpin_app(name))
                    else:
                        menu.add_command(label="Pin to taskbar",
                                         command=lambda: desk.pin_app(name))
            except Exception:
                pass
        menu.add_command(label="Open", command=lambda: self.launch(item))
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

    def toggle_favourite(self, item):
        name = self._name(item)
        config = load_config()
        items = config.get("favorites", [])
        config["favorites"] = [x for x in items if x != name] if name in items else [*items, name]
        save_config(config)
        self.render()

    def launch(self, item):
        self.close()
        if isinstance(item, SearchResult):
            open_search_result(self.registry.app, self.registry, item)
        else:
            self.registry.launch(item)
