"""Start Menu 3: registry-driven search, categories, favourites and recents."""
import customtkinter as ctk
from tkinter import Menu
from core.config import load_config, save_config
from core.search_engine import SearchResult, search as universal_search
from ui.design import PANEL, PANEL_ACTIVE, CYAN, TEXT, MUTED, primary
from ui.focus import schedule_focus
from ui.search_actions import open_search_result


class StartMenu:
    WIDTH, HEIGHT = 820, 570
    CATEGORIES = ("All", "System", "Productivity", "Mathematics", "Classroom", "Tools", "Settings")

    def __init__(self, desktop, registry, animation):
        self.desktop, self.registry, self.animation = desktop, registry, animation
        self.menu = None
        self.category = "All"
        self.matches = ()
        self.selected = 0
        self.closing = False
        self._focus_job = None

    def is_open(self):
        return self.menu is not None and self.menu.winfo_exists()

    def toggle(self):
        self.close() if self.is_open() else self.open()

    def open(self):
        if self.is_open():
            return
        self.menu = ctk.CTkFrame(self.desktop, width=self.WIDTH, height=self.HEIGHT, fg_color="#101B2A", corner_radius=18, border_width=1, border_color="#29445B")
        self.menu.pack_propagate(False)
        self.menu.place(x=18, rely=1, y=-74, anchor="sw")
        header = ctk.CTkFrame(self.menu, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 10))
        ctk.CTkLabel(header, text="MarwanaOS", font=("Segoe UI", 24, "bold"), text_color=TEXT).pack(side="left")
        ctk.CTkLabel(header, text="APPLICATIONS", font=("Consolas", 11, "bold"), text_color=CYAN).pack(side="right", pady=8)
        self.search = ctk.CTkEntry(self.menu, placeholder_text="Search apps, notes, lessons, worksheets…", height=40, fg_color="#08111D", border_color="#315168")
        self.search.pack(fill="x", padx=22)
        self.search.bind("<KeyRelease>", self.changed)
        self.search.bind("<Down>", self.navigate)
        self.search.bind("<Up>", self.navigate)
        self.search.bind("<Return>", self.launch_selected)
        self.search.bind("<Escape>", lambda e: self.close())
        body = ctk.CTkFrame(self.menu, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=12)
        self.nav = ctk.CTkFrame(body, width=130, fg_color="#0B1522", corner_radius=10)
        self.nav.pack(side="left", fill="y", padx=(0, 10))
        self.content = ctk.CTkScrollableFrame(body, fg_color="transparent", scrollbar_button_color="#315168")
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
        ctk.CTkLabel(self.nav, text="CATEGORIES", font=("Consolas", 10, "bold"), text_color=MUTED).pack(anchor="w", padx=12, pady=(14, 7))
        for category in self.CATEGORIES:
            primary(self.nav, category, lambda value=category: self.set_category(value), height=31, fg_color=PANEL_ACTIVE if category == self.category else "transparent").pack(fill="x", padx=6, pady=1)

    def set_category(self, value):
        self.category = value
        self.selected = 0
        self.render_nav()
        self.render()

    def changed(self, event):
        if event.keysym not in ("Up", "Down", "Return", "Escape"):
            self.selected = 0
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
        ctk.CTkLabel(self.content, text=title.upper(), font=("Consolas", 11, "bold"), text_color=CYAN).pack(anchor="w", padx=6, pady=(3, 7))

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
            ctk.CTkLabel(self.content, text="No applications match this search.", text_color=MUTED).pack(pady=28)

    def grid(self, items, highlight=False):
        grid = ctk.CTkFrame(self.content, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 10))
        fav = set(load_config().get("favorites", []))
        for index, item in enumerate(items):
            r, col = divmod(index, 2)
            chosen = highlight and item == self.matches[self.selected]
            name = self._name(item)
            button = ctk.CTkButton(grid, text=f"{self._icon(item)}  {name}\n     {self._category(item)}", anchor="w", height=58, fg_color="#1A3146" if chosen else PANEL, hover_color=PANEL_ACTIVE, border_width=1 if chosen else 0, border_color=CYAN, command=lambda x=item: self.launch(x))
            button.grid(row=r, column=col, sticky="ew", padx=3, pady=3)
            button.bind("<Button-3>", lambda e, x=item: self.context(e, x))
            if not isinstance(item, SearchResult) or item.kind == "app":
                ctk.CTkButton(grid, text="★" if name in fav else "☆", width=26, height=26, fg_color="transparent", hover_color=PANEL_ACTIVE, text_color=CYAN, command=lambda x=item: self.toggle_favourite(x)).grid(row=r, column=col, sticky="ne", padx=7, pady=17)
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
