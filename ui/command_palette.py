import customtkinter as ctk
from core.i18n import tr

from core.config import load_config, save_config
from core.search_engine import search as universal_search
from ui.design import (
    ACCENT, BG, BORDER, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, TEXT, font,
    style_entry, style_scroll,
)
from ui.focus import safe_focus, schedule_focus
from ui.motion import slide_fade_in
from ui.search_actions import open_search_result


class CommandPalette(ctk.CTkToplevel):
    def __init__(self, master, registry):
        super().__init__(master)
        self.registry = registry
        self.matches = []
        self.actions = []
        self.selected = 0
        self._row_widgets = []
        self._refresh_job = None
        self.title(tr("command_palette.title"))
        from core.window_manager import clamp_geometry_to_work_area
        self.geometry(clamp_geometry_to_work_area(self, "700x500"))
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(20, 8))
        ctk.CTkLabel(header, text="⌘", font=font("heading", "bold"),
                     text_color=ACCENT).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(header, text=tr("command_palette.header"), font=font("heading", "bold"),
                     text_color=TEXT).pack(side="left")
        ctk.CTkLabel(header, text="Ctrl+Space", font=font("micro", mono=True),
                     text_color=MUTED).pack(side="right", pady=6)

        self.query = ctk.CTkEntry(self, placeholder_text=tr("command_palette.placeholder"),
                                  height=44)
        style_entry(self.query, font=font("body"))
        self.query.pack(fill="x", padx=24)
        # Tutorial targets (Phase 8): the palette is transient — each
        # open re-registers; <Destroy> auto-unregisters on close.
        try:
            from ui.tutorials.widget_targets import tag as _ttag
            _ttag(self, "desktop.command_palette", app_id="Desktop",
                  role="command-palette")
            _ttag(self.query, "desktop.command_palette.query",
                  app_id="Desktop", role="palette-query")
        except Exception:
            pass
        from core import text_limits
        text_limits.guard_paste(self.query, "search")
        self.query.bind("<KeyRelease>", self.refresh)
        self.query.bind("<Down>", self._navigate)
        self.query.bind("<Up>", self._navigate)
        self.query.bind("<Return>", self._activate)
        self.query.bind("<Escape>", lambda _event: self.destroy())

        self.results = ctk.CTkScrollableFrame(self, fg_color="transparent")
        style_scroll(self.results)
        self.results.pack(fill="both", expand=True, padx=16, pady=14)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=24, pady=(0, 14))
        for hint in (tr("cp.hint_nav"), tr("cp.hint_enter"), tr("cp.hint_esc")):
            ctk.CTkLabel(footer, text=hint, font=font("micro", mono=True),
                         text_color=MUTED).pack(side="left", padx=(0, 14))

        self.refresh()
        self._focus_job = schedule_focus(self.query, 50)
        slide_fade_in(self, dy=-26, steps=9)

    def destroy(self, *args, **kwargs):
        # The palette grabs focus for its query entry. Destroying the
        # toplevel while that entry owns Tk focus leaves the focus path
        # dangling — every later keystroke errors inside the event
        # callback and app windows opened from the palette (calculator,
        # notes, ...) silently lose all keyboard input. Move focus to
        # the live desktop first so teardown never strands it.
        try:
            safe_focus(self.master, force=True)
        except Exception:
            pass
        return super().destroy(*args, **kwargs)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    def _actions(self):
        """(icon, title, subtitle, keywords, command) quick actions."""
        cfg = load_config()
        notif_on = cfg.get("notifications", {}).get("enabled", True)
        quiet_on = cfg.get("notifications", {}).get("quiet_hours", {}).get("enabled", False)
        return [
            ("⚙", "Open Settings", "Voorkeuren, snelkoppelingen en updates",
             tr("cp.kw_settings"), lambda: self._launch_named("Settings")),
            ("🔕" if notif_on else "🔇", f"Notifications: {'ON' if notif_on else 'OFF'}",
             tr("cp.kw_notif_all"),
             tr("cp.kw_notif_toggle"), self._toggle_notifications),
            ("🌙" if not quiet_on else "☀️", f"Quiet hours: {'OFF' if not quiet_on else 'ON'}",
             tr("cp.kw_quiet_desc"),
             tr("cp.kw_quiet"), self._toggle_quiet_hours),
        ] + self._window_actions() + self._desktop_actions() + self._overview_actions()

    def _desktop(self):
        """Desktop widget surface, when the engine is available."""
        try:
            return getattr(getattr(self.master, "desktop", None), "surface", None)
        except Exception:
            return None

    def _desktop_actions(self):
        """Customization shortcuts — same editor, same engine."""
        surface = self._desktop()
        if surface is None:
            return []
        editor = getattr(surface.desktop, "editor", None)

        def _edit():
            self.destroy()
            if not surface.editing:
                surface.enter_edit()

        def _add_widget():
            self.destroy()
            if not surface.editing:
                surface.enter_edit()
            if editor is not None:
                try:
                    editor.toggle_library()
                except Exception:
                    pass

        def _reset():
            self.destroy()
            surface.restore_default()

        def _personalize():
            self.destroy()
            try:
                self.master._open_settings()
            except Exception:
                pass

        return [
            ("⠿", tr("cp.cmd_edit_desktop"), tr("cp.cmd_edit_desktop_desc"),
             tr("cp.kw_edit_desktop"), _edit),
            ("＋", tr("cp.cmd_add_widget"), tr("cp.cmd_add_widget_desc"),
             tr("cp.kw_add_widget"), _add_widget),
            ("↺", tr("cp.cmd_reset_desktop"), tr("cp.cmd_reset_desktop_desc"),
             tr("cp.kw_reset_desktop"), _reset),
            ("◐", tr("cp.cmd_personalize"), tr("cp.cmd_personalize_desc"),
             tr("cp.kw_personalize"), _personalize),
        ]

    def _overview_actions(self):
        return [
            ("▦", tr("cp.cmd_window_overview"), tr("cp.cmd_window_overview_desc"),
             tr("cp.kw_window_overview"), self._window_overview),
        ]

    def _window_overview(self):
        self.destroy()
        try:
            self.master.desktop.toggle_window_overview()
        except Exception:
            pass

    def _window_actions(self):
        """One quick action per open window — focus/restore from the palette."""
        try:
            from core.window_manager import OPEN_WINDOWS
        except Exception:
            return []
        actions = []
        for window, data in list(OPEN_WINDOWS.items())[:10]:
            title = (data or {}).get("title") or "Venster"
            minimized = bool((data or {}).get("minimized"))
            state = "geminimaliseerd" if minimized else "open"
            actions.append((
                "◱", title, f"Open venster · {state}",
                f"{title} venster window", lambda w=window: self._focus_window(w),
            ))
        return actions

    def _focus_window(self, window):
        self.destroy()
        try:
            from core.window_manager import _activate_window
            _activate_window(window)
        except Exception:
            pass

    def _launch_named(self, name):
        self.destroy()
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

    def _toggle_notifications(self):
        self._flip("notifications", "enabled")

    def _toggle_quiet_hours(self):
        self._flip("notifications.quiet_hours", "enabled")

    def _flip(self, section, key):
        self.destroy()
        config = load_config()
        node = config
        parts = section.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = not bool(node.get(parts[-1], False))
        save_config(config)

    # ------------------------------------------------------------------
    # Rendering & keyboard navigation
    # ------------------------------------------------------------------

    def refresh(self, _event=None):
        # Navigation keys are handled separately; rebuilding here would reset
        # the selection on every arrow press.
        if _event is not None and getattr(_event, "keysym", "") in (
                "Up", "Down", "Return", "Escape", "Prior", "Next"):
            return
        if _event is None:
            self._refresh_now()
            return
        # Debounce keystrokes: row widgets are expensive to rebuild, so wait
        # for a short typing pause before re-rendering results.
        if self._refresh_job:
            try:
                self.query.after_cancel(self._refresh_job)
            except Exception:
                pass
        self._refresh_job = self.query.after(110, self._refresh_now)

    def _refresh_now(self):
        self._refresh_job = None
        if not self.winfo_exists():
            return
        query = self.query.get()
        for child in self.results.winfo_children():
            child.destroy()
        self._row_widgets = []

        self.matches = universal_search(query, registry=self.registry, limit=50)
        self.actions = [a for a in self._actions()
                        if not a[3] or a[3].casefold() in query.casefold()]

        # Unified selectable list: quick actions first, then search results.
        self._entries = [("action", a) for a in self.actions] + \
                        [("result", r) for r in self.matches]
        self.selected = 0

        if not self._entries:
            ctk.CTkLabel(self.results, text=tr("command_palette.no_results"), font=font("body"),
                         text_color=MUTED).pack(pady=24)
            return

        last_section = None
        for kind, payload in self._entries:
            section = "Acties" if kind == "action" else "Resultaten"
            if section != last_section:
                ctk.CTkLabel(self.results, text=section.upper(), font=font("micro", "bold", mono=True),
                             text_color=MUTED, anchor="w").pack(fill="x", pady=(8, 4), padx=4)
                last_section = section
            index = len(self._row_widgets)
            if kind == "action":
                icon, title, subtitle, _kw, command = payload
                text = f"{icon}  {title}\n     {subtitle}"
            else:
                text = f"{payload.icon}  {payload.title}\n     {payload.subtitle}  ·  {payload.category}"
            row = ctk.CTkButton(
                self.results,
                text=text,
                anchor="w",
                height=54,
                corner_radius=10,
                fg_color=PANEL,
                hover_color=PANEL_HOVER,
                border_width=1,
                border_color=BORDER,
                text_color=TEXT,
                font=font("small"),
                command=lambda k=kind, p=payload: self._run(k, p),
            )
            row.pack(fill="x", pady=3)
            self._row_widgets.append(row)
        self._paint_selection()

    def _paint_selection(self):
        for i, row in enumerate(self._row_widgets):
            chosen = i == self.selected
            try:
                row.configure(
                    fg_color=PANEL_ACTIVE if chosen else PANEL,
                    border_color=ACCENT if chosen else BORDER,
                )
            except Exception:
                pass

    def _navigate(self, event):
        if not self._row_widgets:
            return "break"
        delta = 1 if event.keysym == "Down" else -1
        self.selected = (self.selected + delta) % len(self._row_widgets)
        self._paint_selection()
        self._scroll_selected_into_view()
        return "break"

    def _scroll_selected_into_view(self):
        """Keep the keyboard-selected row visible inside the results scroller."""
        try:
            canvas = self.results._parent_canvas
            row = self._row_widgets[self.selected]
            bbox = canvas.bbox("all")
            if not bbox:
                return
            content_h = max(1, bbox[3] - bbox[1])
            view_h = max(1, canvas.winfo_height())
            row_frac = max(0.0, min(1.0, row.winfo_y() / content_h))
            top, bottom = canvas.yview()
            span = max(0.01, bottom - top)
            margin = span * 0.15
            if row_frac < top + margin:
                canvas.yview_moveto(max(0.0, row_frac - margin))
            elif row_frac > bottom - margin:
                canvas.yview_moveto(min(1.0 - span, row_frac - span + margin))
        except Exception:
            pass

    def _activate(self, _event=None):
        if 0 <= self.selected < len(self._entries):
            kind, payload = self._entries[self.selected]
            self._run(kind, payload)
        return "break"

    def _run(self, kind, payload):
        if kind == "action":
            payload[4]()
        else:
            self.launch(payload)

    def launch(self, result):
        self.destroy()
        open_search_result(self.master, self.registry, result)
