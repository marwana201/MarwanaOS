"""Start Menu: registry-driven search, nav groups, favourites and recents.

WP-U-2: this popup IS the unified Launcher/Overview — it groups apps
via ``core.nav_groups`` (the WP-U-1 structure), launches everything
through ``core.app_navigation.activate_app`` and resolves its colors
through the WP-DS-01 theme layer so dark and light mode both work.
"""
import customtkinter as ctk
from core.i18n import tr
from tkinter import Menu
from core.config import load_config, save_config
from core.search_engine import SearchResult, search as universal_search
from core import nav_groups
from ui import glass
from ui.design import (
    ACCENT, font, icon_badge, primary, resolve,
    section_label, style_entry, style_scroll, theme_name, theme_palette,
)
from ui.focus import schedule_focus
from ui.search_actions import open_search_result


def _relative_time(iso: str | None) -> str:
    """Localized relative timestamp for the 'Recently used' cards."""
    if not iso:
        return ""
    try:
        from datetime import datetime
        then = datetime.fromisoformat(iso)
        delta = datetime.now() - then
        secs = max(0, int(delta.total_seconds()))
        if secs < 60:
            return tr("launcher.time.just_now")
        mins = secs // 60
        if mins < 60:
            return tr("launcher.time.minutes_ago", n=mins)
        hours = mins // 60
        if hours < 24:
            return tr("launcher.time.hours_ago", n=hours)
        days = delta.days
        if days == 1:
            return tr("launcher.time.yesterday")
        if days < 7:
            return tr("launcher.time.days_ago", n=days)
        return then.strftime("%d %b")
    except Exception:
        return ""


class StartMenu:
    WIDTH, HEIGHT = 620, 640
    # WP-U-1 nav groups (core.nav_groups): "All" + the five app groups.
    CATEGORIES = ("All",) + nav_groups.GROUP_ORDER[1:]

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
        self._pal = theme_palette()
        self._shown_ids = set()  # dedupe keyboard-highlight across sections
        # Keep-alive: the popup is withdrawn (hidden), never destroyed, so
        # re-opening is instant. _sig fingerprints the rendered content —
        # an unchanged signature lets open() skip the card rebuild.
        self._sig = None
        self._stale = False  # a streamed card pump was cut short by close()
        self._warming = False  # warmup() pre-builds the menu hidden

    def is_open(self):
        # "Open" means *visible*: the keep-alive window stays alive but
        # withdrawn between uses, and winfo_ismapped() reports that.
        win = self._win
        try:
            return (self.menu is not None and self.menu.winfo_exists()
                    and win is not None and win.winfo_exists()
                    and bool(win.winfo_ismapped()))
        except Exception:
            return self.menu is not None and self.menu.winfo_exists()

    def toggle(self):
        self.close() if self.is_open() else self.open()

    def _signature(self, cfg=None):
        """Fingerprint of everything render() would display. If it matches
        the last render, the kept-alive cards are already correct and
        open() can skip the rebuild entirely."""
        cfg = cfg if cfg is not None else load_config()
        # recent_apps_ts bewust weggelaten: élke app-launch schrijft een
        # nieuwe timestamp → zou de signature altijd laten breken en het
        # menu bij élke open volledig herbouwen. De "x ago"-labels zijn
        # cosmetisch; de volgorde zit al in recent_apps.
        return (self.category, self.search.get().strip(),
                theme_name(),
                tuple(cfg.get("favorites", [])),
                tuple(cfg.get("recent_apps", [])),
                tuple(a.name for a in self.registry.apps))

    def _position(self):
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

    def open(self):
        if self.is_open():
            return
        if self._win is not None and self.menu is not None \
                and self.menu.winfo_exists():
            # Warm path: the menu was kept alive (withdrawn) — re-show it
            # instantly instead of rebuilding ~500 widgets.
            try:
                self.search.delete(0, "end")
            except Exception:
                pass
            self.selected = 0
            try:
                self._win.deiconify()
            except Exception:
                pass
            self._position()
            # Only rebuild cards when the underlying data changed
            # (favourites/recents/category/query) or a previous streamed
            # render was interrupted mid-flight.
            if self._sig is None or self._signature() != self._sig \
                    or self._stale:
                self._stale = False
                self.render()
            # Geen open-animatie: direct tonen = instant.
            self._focus_job = schedule_focus(self.search, 30)
            return
        self._build()
        self._position()
        self._focus_job = schedule_focus(self.search, 30)

    def _build(self):
        """Create the popup + full widget tree. Used by open() (cold)
        and warmup() (hidden pre-build after boot)."""
        self._pal = theme_palette()
        self._win, self.menu = glass.popup_window(
            self.desktop, level="elevated",
            width=self.WIDTH, height=self.HEIGHT,
            radius=18, highlight=True)

        header = ctk.CTkFrame(self.menu, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(18, 12))
        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.pack(side="left")
        ctk.CTkLabel(brand, text="✦", font=font("title", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(brand, text="MarwanaOS", font=font("title", "bold"), text_color=self._tok("text_primary")).pack(side="left")
        from datetime import datetime
        ctk.CTkLabel(header, text=datetime.now().strftime("%A %d %B").capitalize(),
                     font=font("micro", mono=True), text_color=self._tok("text_secondary")).pack(side="right", pady=8)

        self.search = ctk.CTkEntry(self.menu, placeholder_text=tr("start_menu.placeholder"),
                                   height=44, corner_radius=22)
        style_entry(self.search, font=font("body"))
        self.search.pack(fill="x", padx=22)
        # Tutorial targets (Phase 8): the menu is transient — each open()
        # re-registers; <Destroy> auto-unregisters on close.
        try:
            from ui.tutorials.widget_targets import tag as _ttag
            _ttag(self.menu, "desktop.start_menu", app_id="Desktop",
                  role="start-menu")
            _ttag(self.search, "desktop.start_menu.search",
                  app_id="Desktop", role="start-menu-search")
        except Exception:
            pass
        from core import text_limits
        text_limits.guard_paste(self.search, "search")
        self.search.bind("<KeyRelease>", self.changed)
        self.search.bind("<Down>", self.navigate)
        self.search.bind("<Up>", self.navigate)
        self.search.bind("<Return>", self.launch_selected)
        self.search.bind("<Escape>", lambda e: self.close())
        # Escape works even when focus leaves the search entry. Bind on the
        # toplevel: self.menu is a CTkFrame (canvas-bound, never focused).
        self._win.bind("<Escape>", lambda e: self.close())

        # ====================================================
        # FOOTER — quick actions + keyboard hints
        # ====================================================
        footer = ctk.CTkFrame(self.menu, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=22, pady=(0, 14))
        self._quick_action(footer, f"⌘  {tr('launcher.action.palette')}", self._open_palette)
        self._quick_action(footer, f"⬡  {tr('launcher.action.connected')}", self._open_named("Connected"))
        self._quick_action(footer, f"⚙  {tr('launcher.action.settings')}", self._open_named("Settings"))
        self._quick_action(footer, f"◉  {tr('launcher.action.account')}", self._open_named("My Account"))
        self._quick_action(footer, f"⌂  {tr('launcher.action.desktop')}", self._show_desktop)
        ctk.CTkLabel(footer, text=tr("start_menu.footer_hint"),
                     font=font("micro", mono=True), text_color=self._tok("text_secondary")).pack(side="right", pady=4)

        # Category filter as a horizontal chip row (Windows-11 style)
        # instead of a sidebar — the grid gets the full width back.
        self.chips = ctk.CTkFrame(self.menu, fg_color="transparent")
        self.chips.pack(fill="x", padx=22, pady=(0, 4))
        self.content = ctk.CTkScrollableFrame(self.menu, fg_color="transparent")
        style_scroll(self.content)
        self.content.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        self.render_nav()
        self.render()
        try:
            # direct=True: pure directe wheel-scroll — geen eased glide,
            # nul input-lag. Het menu moet aanvoelen als native scroll.
            glass.bind_panel_scroll(
                self.menu, self.content._parent_canvas, direct=True)
        except Exception:
            pass

    def warmup(self):
        """Pre-build the menu while hidden (called ~seconds after boot).

        The popup toplevel is created mapped, but withdraw() runs in the
        same synchronous block — before the event loop can paint a
        single frame — so nothing ever flashes. Card pumps are allowed
        to run hidden via _warming and stream in at a bigger batch
        size; by the time the user opens the menu, everything exists.
        """
        if self._win is not None or self.closing:
            return
        try:
            self._warming = True
            self._build()
            self._win.withdraw()
        except Exception:
            self._warming = False
            # Half-built popup would confuse the warm path — drop it.
            try:
                if self._win is not None:
                    self._win.destroy()
            except Exception:
                pass
            self._win = self.menu = None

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
                # Keep-alive: hide instead of destroy so the next open()
                # is instant. The widget tree (~500 CTk widgets) persists.
                if self._win is not None:
                    self._win.withdraw()
            except Exception:
                pass
            self.closing = False

        # Geen sluit-animatie: direct verbergen — instant en responsief.
        done()

    def _quick_action(self, parent, label, command):
        btn = ctk.CTkButton(
            parent, text=label, height=30, corner_radius=8,
            fg_color="transparent", hover_color=self._tok("surface_hover"),
            border_width=1, border_color=self._tok("border"),
            text_color=self._tok("text_secondary"), font=font("micro", "bold"),
            command=command,
        )
        btn.pack(side="left", padx=(0, 6))
        return btn

    def _tok(self, key):
        """Theme-aware color token (WP-DS-01 palette snapshot)."""
        pal = getattr(self, "_pal", None) or theme_palette()
        return pal.get(key) or resolve(key)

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
            app = getattr(self.registry, "app", None)
            try:
                from core.app_navigation import activate_app
                if app is not None and activate_app(app, name) is not None:
                    return
            except Exception:
                pass
            app_def = self.registry.by_name(name, include_hidden=True)
            if app_def:
                self.registry.launch(app_def)
        return run

    def _show_desktop(self):
        self.close()
        try:
            from core.window_manager import go_home
            go_home()
        except Exception:
            pass

    def _group_label(self, group):
        key = nav_groups.GROUP_LABEL_KEYS.get(group)
        return tr(key) if key else nav_groups.group_name(group)

    def render_nav(self):
        for x in self.chips.winfo_children():
            x.destroy()
        for category in self.CATEGORIES:
            active = category == self.category
            label = (tr("launcher.group.all") if category == "All"
                     else self._group_label(category))
            primary(self.chips, label,
                    lambda value=category: self.set_category(value),
                    height=28,
                    corner_radius=14,
                    fg_color=self._tok("surface_active") if active else "transparent",
                    hover_color=self._tok("surface_hover"),
                    text_color=ACCENT if active else self._tok("text_secondary"),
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
        # typing feel laggy; wait for a short pause instead. 80 ms is de
        # sweet spot — merkbaar direct, nog steeds geen rebuild-storm.
        if self._render_job:
            try:
                self.menu.after_cancel(self._render_job)
            except Exception:
                pass
        self._render_job = self.menu.after(80, self._render_now)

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
        if self.category == "All":
            return tuple(results)
        group = self.category
        return tuple(x for x in results
                     if nav_groups.group_for_result(x) == group)

    def section(self, title, count=None, icon=None):
        """Section header: optional glyph + uppercase label + count chip."""
        head = ctk.CTkFrame(self.content, fg_color="transparent")
        head.pack(anchor="w", padx=6, pady=(12, 6))
        if icon:
            ctk.CTkLabel(head, text=icon, font=font("small"),
                         text_color=ACCENT).pack(side="left", padx=(0, 6))
        section_label(head, title).pack(side="left")
        if count is not None:
            ctk.CTkLabel(head, text=f" {count} ",
                         font=font("micro", "bold", mono=True),
                         text_color=self._tok("text_secondary"), fg_color=self._tok("surface"),
                         corner_radius=8).pack(side="left", padx=(8, 0))

    def _name(self, item):
        return getattr(item, "name", None) or item.title

    def _icon(self, item):
        return getattr(item, "icon", None) or item.icon

    def _subtitle(self, item):
        return getattr(item, "description", None) or item.subtitle

    def _category(self, item):
        return getattr(item, "category", None) or item.category

    def render(self):
        # Bump the render generation: in-flight chunked card pumps from
        # a previous render must abort before touching destroyed widgets.
        self._render_gen = getattr(self, "_render_gen", 0) + 1
        self._pal = theme_palette()
        self._shown_ids = set()
        for x in self.content.winfo_children():
            x.destroy()
        self._cfg = load_config()
        self._sig = self._signature(self._cfg)
        self._stale = False
        query = self.search.get().strip()
        overview_items = []
        if not query and self.category == "All":
            # ---- Overview: favourites, recents, then nav groups ----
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
                self.section(tr("launcher.favorites"), len(favourites), "★")
                self.grid(favourites, True)
                overview_items.extend(favourites)
            if recent:
                self.section(tr("launcher.recent"), len(recent), "◷")
                meta = {d.name: _relative_time(ts_map.get(d.name))
                        for d in recent}
                self.grid(recent, True, meta=meta)
                overview_items.extend(recent)
            for group, apps in nav_groups.apps_by_group(self.registry).items():
                if not apps:
                    continue
                self.section(self._group_label(group), len(apps))
                self.grid(apps, True)
                overview_items.extend(apps)
            # De-duplicate for keyboard navigation: the same app can
            # legitimately appear in Favorites/Recent AND its group
            # section — arrow keys should visit it once.
            self.matches = tuple(dict.fromkeys(overview_items))
            self.selected = min(self.selected, max(0, len(self.matches) - 1))
            return
        # ---- Filtered view: search results or a single nav group ----
        self.matches = self.filtered()
        self.selected = min(self.selected, max(0, len(self.matches) - 1))
        base = (tr("launcher.results") if query
                else self._group_label(self.category))
        self.section(base, len(self.matches) if self.matches else None)
        if self.matches:
            # Always highlight: without a query the arrow keys were dead —
            # selection changed but nothing marked it visually.
            self.grid(self.matches, True)
        else:
            empty = ctk.CTkFrame(self.content, fg_color="transparent")
            empty.pack(fill="both", expand=True, pady=40)
            ctk.CTkLabel(empty, text="⌕", font=font("display"),
                         text_color=self._tok("border_strong")).pack()
            ctk.CTkLabel(empty, text=tr("start_menu.empty_title"),
                         font=font("body"), text_color=self._tok("text_secondary")).pack(pady=(8, 0))
            ctk.CTkLabel(empty, text=tr("start_menu.empty_sub"),
                         font=font("micro"), text_color=self._tok("text_secondary")).pack()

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
            fg_color=self._tok("surface_active") if chosen else self._tok("surface"),
            corner_radius=12,
            border_width=1,
            border_color=ACCENT if chosen else self._tok("border"),
            cursor="hand2",
        )
        inner = ctk.CTkFrame(cardw, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=10, pady=9)

        icon_badge(inner, self._icon(item), size=42).pack(side="left", padx=(0, 10))

        text_col = ctk.CTkFrame(inner, fg_color="transparent")
        text_col.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(text_col, text=name, font=font("small", "bold"),
                     text_color=self._tok("text_primary"), anchor="w").pack(anchor="w")
        ctk.CTkLabel(text_col, text=self._subtitle(item), font=font("micro"),
                     text_color=self._tok("text_secondary"), anchor="w",
                     wraplength=190, justify="left").pack(anchor="w")
        if meta:
            ctk.CTkLabel(text_col, text=meta, font=font("micro"),
                         text_color=ACCENT, anchor="w").pack(anchor="w")

        if not isinstance(item, SearchResult) or item.kind == "app":
            star = ctk.CTkButton(
                cardw, text="★" if is_fav else "☆", width=24, height=24,
                corner_radius=6, fg_color="transparent", hover_color=self._tok("surface_hover"),
                text_color=ACCENT, font=font("small"),
                command=lambda x=item: self.toggle_favourite(x),
            )
            star.place(relx=1.0, x=-6, y=6, anchor="ne")

        self._bind_card_click(cardw, item)
        return cardw

    def grid(self, items, highlight=False, meta=None):
        grid = ctk.CTkFrame(self.content, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 10))
        cfg = getattr(self, "_cfg", None) or load_config()
        fav = set(cfg.get("favorites", []))
        meta = meta or {}
        # Chunked build: a CTk widget costs ~5 ms to create, so rendering
        # ~36 app cards synchronously froze the menu for seconds. Cards
        # now stream in small batches — the window is usable instantly
        # and fills progressively. A re-render bumps _render_gen and
        # aborts any stale pump.
        gen = getattr(self, "_render_gen", 0)
        queue = list(items)

        def pump():
            if gen != getattr(self, "_render_gen", 0):
                return
            if not self.is_open() and not getattr(self, "_warming", False):
                # Closed mid-stream: the visible cards are incomplete —
                # force a rebuild on the next warm open.
                self._stale = True
                return
            try:
                # bigger batches fill the grid faster; 24 keeps the UI
                # responsive while cutting visible fill time ~40%.
                # Warmup (verborgen) mag larger: alles is klaar vóór de
                # gebruiker het menu ooit opent — "altijd geladen".
                batch = 28 if getattr(self, "_warming", False) else 12
                for _ in range(batch):
                    if not queue:
                        return
                    index = len(items) - len(queue)
                    item = queue.pop(0)
                    iid = id(item)
                    # Identity + first-occurrence wins: an app shown in
                    # Favorites and again in its group highlights only on
                    # its first card.
                    chosen = (highlight and self.selected < len(
                        self.matches)
                        and item is self.matches[self.selected]
                        and iid not in self._shown_ids)
                    self._shown_ids.add(iid)
                    name = self._name(item)
                    cardw = self._app_card(grid, item, chosen, fav,
                                           meta=meta.get(name))
                    cardw.grid(row=index // 2, column=index % 2,
                               sticky="nsew", padx=4, pady=4)
            except Exception:
                return
            try:
                self.menu.after(6, pump)
            except Exception:
                pass

        try:
            self.menu.after(0, pump)
        except Exception:
            pump()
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
            fav_key = ("launcher.menu.remove_favorite" if name in favs
                       else "launcher.menu.add_favorite")
            menu.add_command(label=tr(fav_key),
                             command=lambda: self.toggle_favourite(item))
            # Taskbar pin/unpin — routed to the desktop's pin store.
            try:
                desk = getattr(getattr(self.desktop, "master", None), "desktop", None)
                pins = desk._taskbar_pins() if desk is not None else []
                if desk is not None:
                    if name in pins:
                        menu.add_command(label=tr("launcher.menu.unpin_taskbar"),
                                         command=lambda: desk.unpin_app(name))
                    else:
                        menu.add_command(label=tr("launcher.menu.pin_taskbar"),
                                         command=lambda: desk.pin_app(name))
            except Exception:
                pass
        menu.add_command(label=tr("launcher.menu.open"),
                         command=lambda: self.launch(item))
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
            # Universal results carry their own deep-link payload;
            # open_search_result routes app-bound kinds through
            # activate_app itself (WP-U-2).
            open_search_result(self.registry.app, self.registry, item)
            return
        # AppDefinition (overview groups, favourites, recents): every
        # activation goes through the unified contract so window reuse,
        # focus and _app_id tagging behave identically everywhere.
        name = self._name(item)
        app = getattr(self.registry, "app", None)
        try:
            from core.app_navigation import activate_app
            if app is not None and activate_app(app, name) is not None:
                return
        except Exception:
            pass
        try:
            self.registry.launch(item)
        except Exception:
            try:
                from ui import notify
                notify.transient(
                    tr("launcher.open_failed_title", app=name),
                    tr("launcher.open_failed_body"),
                    source_app="Launcher", priority="high")
            except Exception:
                pass
