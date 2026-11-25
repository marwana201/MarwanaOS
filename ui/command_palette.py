import customtkinter as ctk

from core.config import load_config, save_config
from core.search_engine import search as universal_search
from ui.focus import schedule_focus
from ui.motion import slide_fade_in
from ui.search_actions import open_search_result


class CommandPalette(ctk.CTkToplevel):
    def __init__(self, master, registry):
        super().__init__(master)
        self.registry = registry
        self.matches = []
        self.title("MarwanaOS Command Palette")
        self.geometry("680x460")
        self.resizable(False, False)
        self.configure(fg_color="#0B0B0B")
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        ctk.CTkLabel(self, text="COMMAND PALETTE", font=("Consolas", 13, "bold"), text_color="#777777").pack(anchor="w", padx=24, pady=(22, 8))
        self.query = ctk.CTkEntry(self, placeholder_text="Search apps, notes, lessons, worksheets…", height=42, font=("Arial", 15))
        self.query.pack(fill="x", padx=24)
        self.query.bind("<KeyRelease>", self.refresh)
        self.query.bind("<Escape>", lambda _event: self.destroy())
        self.results = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.results.pack(fill="both", expand=True, padx=16, pady=14)
        self.refresh()
        self._focus_job = schedule_focus(self.query, 50)
        slide_fade_in(self, dy=-26, steps=9)

    def refresh(self, _event=None):
        for child in self.results.winfo_children():
            child.destroy()
        self.matches = universal_search(self.query.get(), registry=self.registry, limit=50)
        if not self.matches:
            ctk.CTkLabel(self.results, text="No matching results", text_color="#888888").pack(pady=20)
        for action in self._actions():
            if action[3] and action[3].casefold() not in self.query.get().casefold():
                continue
            ctk.CTkButton(
                self.results,
                text=f"{action[0]}  {action[1]}\n     {action[2]}  •  Action",
                anchor="w",
                height=58,
                fg_color="#151520",
                hover_color="#252535",
                command=lambda cmd=action[4]: self._run_action(cmd),
            ).pack(fill="x", pady=3)
        for result in self.matches:
            ctk.CTkButton(
                self.results,
                text=f"{result.icon}  {result.title}\n     {result.subtitle}  •  {result.category}",
                anchor="w",
                height=58,
                fg_color="#151515",
                hover_color="#252525",
                command=lambda item=result: self.launch(item),
            ).pack(fill="x", pady=3)

    def _actions(self):
        """(icon, title, subtitle, keywords, command) quick actions."""
        cfg = load_config()
        notif_on = cfg.get("notifications", {}).get("enabled", True)
        quiet_on = cfg.get("notifications", {}).get("quiet_hours", {}).get("enabled", False)
        return [
            ("⚙", "Open Settings", "Preferences, shortcuts and updates",
             "settings voorkeuren", lambda: self._launch_named("Settings")),
            ("🔕" if notif_on else "🔇", f"Notifications: {'ON' if notif_on else 'OFF'}",
             "Toggle all notifications",
             "notifications meldingen toggle", self._toggle_notifications),
            ("🌙" if not quiet_on else "☀️", f"Quiet hours: {'OFF' if not quiet_on else 'ON'}",
             "Toggle silent hours for lessons",
             "quiet silent focus stille", self._toggle_quiet_hours),
        ]

    def _launch_named(self, name):
        self.destroy()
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

    def launch(self, result):
        self.destroy()
        open_search_result(self.master, self.registry, result)
