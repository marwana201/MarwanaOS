"""Start Menu: registry-driven search, categories, favourites and recents."""
import customtkinter as ctk
from tkinter import Menu
from core.config import load_config, save_config
from core.search_engine import SearchResult, search as universal_search
from ui.design import (
    ACCENT, BG_ALT, BORDER, BORDER_STRONG, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER,
    TEXT, animated_hover, font, icon_badge, primary, section_label, style_entry,
    style_scroll,
)
from ui.focus import schedule_focus
from ui.search_actions import open_search_result


class StartMenu:
    WIDTH, HEIGHT = 840, 580
    CATEGORIES = ("All", "System", "Productivity", "Mathematics", "Classroom", "Tools", "Settings")

    def __init__(self, desktop, registry, animation):
        self.desktop, self.registry, self.animation = desktop, registry, animation
        self.menu = None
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
        self.menu = ctk.CTkFrame(self.desktop, width=self.WIDTH, height=self.HEIGHT,
                                 fg_color=BG_ALT, corner_radius=18,
                                 border_width=1, border_color=BORDER_STRONG)
        self.menu.pack_propagate(False)
        self.menu.place(x=18, rely=1, y=-74, anchor="sw")

        header = ctk.CTkFrame(self.menu, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 12))
        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.pack(side="left")
        ctk.CTkLabel(brand, text="✦", font=font("title", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(brand, text="MarwanaOS", font=font("title", "bold"), text_color=TEXT).pack(side="left")
        ctk.CTkLabel(header, text="APPLICATIONS", font=font("micro", "bold", mono=True),
                     text_color=ACCENT).pack(side="right", pady=8)

        self.search = ctk.CTkEntry(self.menu, placeholder_text="Apps, notities, lessen, werkbladen zoeken…",
                                   height=42)
        style_entry(self.search, font=font("body"))
        self.search.pack(fill="x", padx=22)
        self.search.bind("<KeyRelease>", self.changed)
        self.search.bind("<Down>", self.navigate)
        self.search.bind("<Up>", self.navigate)
        self.search.bind("<Return>", self.launch_selected)
        self.search.bind("<Escape>", lambda e: self.close())

        body = ctk.CTkFrame(self.menu, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=12)
        self.nav = ctk.CTkFrame(body, width=132, fg_color=BG_ALT, corner_radius=12)
        self.nav.pack(side="left", fill="y", padx=(0, 12))
        self.content = ctk.CTkScrollableFrame(body, fg_color="transparent")
        style_scroll(self.content)
        self.content.pack(side="left", fill="both", expand=True)
        self.render_nav()
        self.render()
        self.animation.slide("start-menu", self.menu, -54, -74)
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
                menu.destroy()
            except Exception:
                pass
            if self.menu is menu:
                self.menu = None
            self.closing = False

        self.animation.slide("start-menu", menu, -74, -54, done)

    def render_nav(self):
        for x in self.nav.winfo_children():
            x.destroy()
        section_label(self.nav, "Categories", text_color=MUTED).pack(anchor="w", padx=12, pady=(14, 8))
        for category in self.CATEGORIES:
            active = category == self.category
            primary(self.nav, category,
                    lambda value=category: self.set_category(value),
                    height=32,
                    fg_color=PANEL_ACTIVE if active else "transparent",
                    hover_color=PANEL_HOVER,
                    text_color=ACCENT if active else TEXT,
                    anchor="w",
                    font=font("small", "bold" if active else None)).pack(fill="x", padx=6, pady=1)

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
        config = load_config()
        if not query and self.category == "All":
            favourites = self.registry.by_names(config.get("favorites", []))
            recent = self.registry.by_names(config.get("recent_apps", []))
            if favourites:
                self.section("Favorites")
                self.grid(favourites)
            if recent:
                self.section("Recently used")
                self.grid(recent)
        self.section("Search results" if query else "Applications")
        if self.matches:
            self.grid(self.matches, query != "")
        else:
            ctk.CTkLabel(self.content, text="Geen applicaties gevonden.",
                         font=font("body"), text_color=MUTED).pack(pady=30)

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

    def _app_card(self, grid, item, chosen, fav):
        name = self._name(item)
        is_fav = name in fav
        cardw = ctk.CTkFrame(
            grid,
            fg_color=PANEL_ACTIVE if chosen else PANEL,
            corner_radius=12,
            border_width=1,
            border_color=ACCENT if chosen else BORDER,
        )
        inner = ctk.CTkFrame(cardw, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=10, pady=9)

        icon_badge(inner, self._icon(item), size=38).pack(side="left", padx=(0, 10))

        text_col = ctk.CTkFrame(inner, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(text_col, text=name, font=font("small", "bold"),
                     text_color=TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(text_col, text=self._subtitle(item), font=font("micro"),
                     text_color=MUTED, anchor="w").pack(anchor="w")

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

    def grid(self, items, highlight=False):
        grid = ctk.CTkFrame(self.content, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 10))
        fav = set(load_config().get("favorites", []))
        for index, item in enumerate(items):
            r, col = divmod(index, 2)
            chosen = highlight and item == self.matches[self.selected]
            cardw = self._app_card(grid, item, chosen, fav)
            cardw.grid(row=r, column=col, sticky="nsew", padx=4, pady=4)
        grid.grid_columnconfigure((0, 1), weight=1)

    def context(self, event, item):
        name = self._name(item)
        menu = Menu(self.menu, tearoff=False)
        if not isinstance(item, SearchResult) or item.kind == "app":
            menu.add_command(label="Remove from favorites" if name in load_config().get("favorites", []) else "Add to favorites", command=lambda: self.toggle_favourite(item))
        menu.add_command(label="Open", command=lambda: self.launch(item))
        menu.tk_popup(event.x_root, event.y_root)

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
