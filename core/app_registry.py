"""Single source of truth for applications shown by MarwanaOS."""
from dataclasses import dataclass
from datetime import datetime
import importlib
import time
from typing import Callable

# Apps whose UI build takes longer than this get the loading card on
# subsequent launches (first launch always shows it once — the timing
# is learned per app name in AppRegistry._load_ms).
_LOADER_THRESHOLD_MS = 400.0


def _lazy(module: str, attr: str, name: str) -> Callable:
    """Defer an app module's import until the app is actually launched.

    AppRegistry used to import all ~25 app/ui modules eagerly at boot —
    pulling psutil, PIL and the whole Connected UI stack onto the UI
    thread before the desktop was usable. The command now resolves the
    real ``open_*`` callable on first use; the import error surfaces at
    launch time (with the app name) instead of killing startup.
    """
    def _call(app, **nav_kwargs):
        try:
            module_obj = importlib.import_module(module)
            return getattr(module_obj, attr)(app, **nav_kwargs)
        except Exception as exc:
            from tkinter import messagebox
            try:
                messagebox.showerror(
                    "MarwanaOS",
                    f"App '{name}' kon niet worden geladen:\n{exc}",
                    parent=getattr(app, "winfo_toplevel", lambda: None)())
            except Exception:
                pass
            raise
    return _call


@dataclass(frozen=True)
class AppDefinition:
    name: str
    icon: str
    description: str
    category: str
    command: Callable
    hidden: bool = False
    fullscreen_start: bool = False
    # Connected apps that need a MarwanaOS account sign-in. The shared
    # auth gate (ui.auth_gate) reads this flag; the canonical login
    # surface is always the "My Account" app.
    requires_authentication: bool = False


class AppRegistry:
    def __init__(self, app):
        self.app = app
        self._load_ms: dict[str, float] = {}
        A = lambda mod, attr, name: _lazy(mod, attr, name)
        self.apps = (
            AppDefinition("Display Guard", "🛡", "Privacy and power protection", "System", A("apps.display_guard", "open_display_guard", "Display Guard"), fullscreen_start=True),
            AppDefinition("Task Manager", "▣", "View and manage running processes", "System", A("apps.task_manager", "open_task_manager", "Task Manager"), fullscreen_start=True),
            AppDefinition("System Monitor", "◫", "CPU, memory and system status", "System", A("apps.system_monitor", "open_system_monitor", "System Monitor"), fullscreen_start=True),
            AppDefinition("Owner Console", "⚡", "Central system administration (Owner only)", "System", A("ui.owner_console", "open_owner_console", "Owner Console")),
            AppDefinition("My Account", "◉", "Sign in and manage your MarwanaOS account", "System", A("ui.account_window", "open_account_window", "My Account")),
            AppDefinition("Notifications", "◈", "Your online notification inbox", "System", A("ui.notifications_window", "open_notifications_window", "Notifications"), requires_authentication=True),
            AppDefinition("MarwanaOS Share", "⇄", "Share documents via accounts or secure links", "System", A("ui.share_window", "open_share_window", "MarwanaOS Share"), requires_authentication=True),
            AppDefinition("Invitations", "✉", "Invitation center — send and answer MarwanaOS invitations", "System", A("ui.invitations_window", "open_invitations_window", "Invitations"), requires_authentication=True),
            AppDefinition("Connected", "⬡", "Unified teacher collaboration — conversations, teams and shared materials", "System", A("ui.connected_window", "open_connected_window", "Connected"), requires_authentication=True),
            AppDefinition("Chat", "◍", "MarwanaOS online messaging — direct and group conversations", "System", A("ui.chat_window", "open_chat_window", "Chat"), requires_authentication=True),
            AppDefinition("Workspaces", "⬡", "Shared workspaces — members, projects and resources", "System", A("ui.workspaces_window", "open_workspaces_window", "Workspaces"), requires_authentication=True),
            # Release Manager is intentionally NOT registered: it is an
            # owner-only section inside the Owner Console (see
            # ui/owner_console.py -> releases tab). No start-menu or
            # registry access point may exist for regular users.
            AppDefinition("File Manager", "▤", "Browse your files and folders", "Productivity", A("apps.file_manager", "open_files", "File Manager"), fullscreen_start=True),
            AppDefinition("Terminal", "›_", "Open the MarwanaOS terminal", "Tools", A("apps.terminal", "open_terminal", "Terminal")),
            AppDefinition("Settings", "⚙", "Preferences, shortcuts and updates", "Settings", A("apps.settings", "open_settings", "Settings")),
            AppDefinition("AHK Center", "⌁", "Manage AutoHotkey automation", "Tools", A("apps.ahk_center", "open_ahk_center", "AHK Center"), hidden=True),
            AppDefinition("Lesson Planner", "▧", "Create and save lesson plans", "Productivity", A("apps.lesson_planner", "open_lesson_planner", "Lesson Planner"), fullscreen_start=True),
            AppDefinition("Math Toolbox", "∑", "Calculations and teaching tools", "Mathematics", A("apps.math_toolbox", "open_math_toolbox", "Math Toolbox")),
            AppDefinition("Classroom Timer", "◷", "Timers and presentation display", "Classroom", A("apps.classroom_timer", "open_classroom_timer", "Classroom Timer")),
            AppDefinition("Digital Whiteboard", "✎", "Draw and save board sketches", "Classroom", A("apps.whiteboard", "open_whiteboard", "Digital Whiteboard"), fullscreen_start=True),
            AppDefinition("Teaching Library", "▦", "Organize teaching materials", "Productivity", A("apps.teaching_library", "open_teaching_library", "Teaching Library"), fullscreen_start=True),
            AppDefinition("Classroom Mode", "▻", "Focused teaching workspace", "Classroom", A("apps.classroom_mode", "open_classroom_mode", "Classroom Mode"), fullscreen_start=True),
            AppDefinition("Teacher Workspace", "▦", "Unified hub for lesson, classroom and presentation tools", "Classroom", A("apps.teacher_workspace", "open_teacher_workspace", "Teacher Workspace"), fullscreen_start=True),
            AppDefinition("Notes", "▤", "Create and search local notes", "Productivity", A("apps.notes", "open_notes", "Notes"), fullscreen_start=True),
            AppDefinition("Calendar", "▦", "Local appointments and month view", "Productivity", A("apps.calendar", "open_calendar", "Calendar"), fullscreen_start=True),
            AppDefinition("Calculator", "⌗", "Safe scientific calculator", "Mathematics", A("apps.calculator", "open_calculator", "Calculator")),
            AppDefinition("Math Studio", "∫", "Create worksheets, assessments and answer models", "Mathematics", A("apps.math_studio", "open_math_studio", "Math Studio"), fullscreen_start=True),
            AppDefinition("GeoGebra Studio", "∠", "Official GeoGebra Calculator Suite — geometry, graphing, CAS, 3D and more", "Mathematics", A("apps.geogebra_studio", "open_geogebra_studio", "GeoGebra Studio"), fullscreen_start=True),
            # "MarwanAI" (het oude Lab-onderzoekscherm) is verwijderd —
            # de lesworkflow leeft in MarwanAI (lesson_flow).
            AppDefinition("MarwanAI", "◉", "Local AI conversations with streaming and mathematics", "Tools", A("apps.marwana_chat", "open_marwana_chat", "MarwanAI"), fullscreen_start=True),
            AppDefinition("MarwanaCraft", "◆", "A hidden local 2D crafting adventure", "Tools", A("apps.marwanacraft.launcher", "open_marwanacraft", "MarwanaCraft"), hidden=True),
        )

    def search(self, query="", include_hidden=False):
        query = query.casefold().strip()
        return tuple(item for item in self.apps if (include_hidden or not item.hidden)
                     and (not query or query in (item.name + " " + item.description).casefold()))

    def record_recent(self, name: str) -> None:
        """Record ``name`` as a recently used app (WP-U-5B).

        Shared by ``launch()`` (window surfaces) and the Focus Pane
        activation path so pane and window opens carry the same app
        identity. Dedupes by name — pane ↔ window transitions never
        double-register, and re-activations just re-order the entry.
        """
        from core.config import load_config, save_config
        config = load_config()
        recent = [n for n in config.get("recent_apps", []) if n != name]
        config["recent_apps"] = [name, *recent][:6]
        # Real last-used timestamps let UIs sort/show recency honestly
        # instead of trusting list order alone.
        ts = config.setdefault("recent_apps_ts", {})
        ts[name] = datetime.now().isoformat(timespec="seconds")
        keep = set(config["recent_apps"])
        config["recent_apps_ts"] = {k: v for k, v in ts.items() if k in keep}
        save_config(config)

    def launch(self, definition, **nav_kwargs):
        """Launch ``definition``; ``nav_kwargs`` are forwarded to the
        app's ``open_*`` callable (used by ``core.app_navigation`` for
        deep-link targets). Apps whose entry point takes no kwargs are
        only ever launched without them.
        """
        from core import window_manager as _wm
        # WP-02: release-status gate — bèta-/ontwikkelingsapps vragen
        # eerst bevestiging (per app te onderdrukken). Fail-open bij
        # fouten; stabiele apps passeren zonder dialoog.
        try:
            from ui.beta_gate import ensure_release_status_ack
            if not ensure_release_status_ack(definition.name, parent=self.app):
                return None
        except Exception:
            pass
        self.record_recent(definition.name)
        # Hand the fullscreen preference to the next register_window call;
        # cleared in finally so non-window launches never leak the flag.
        _wm.request_fullscreen(definition.fullscreen_start)
        # Loading card: shown only for apps whose build actually takes
        # long enough to notice (first launch always measures once).
        # Everything inside command() is synchronous, so the card is
        # already destroyed before any dialog the app raises can paint —
        # it can never cover a modal.
        loader = None
        try:
            predicted = self._load_ms.get(definition.name)
            if predicted is None or predicted > _LOADER_THRESHOLD_MS:
                from ui.app_loader import maybe_show_loader
                loader = maybe_show_loader(self.app, definition.name,
                                           definition.icon)
        except Exception:
            loader = None
        # Snapshot open windows so a command that returns None (some
        # open_* helpers return nothing) can still be tagged via the
        # window it registered — otherwise activate_app reuse would
        # never find it and every activation would open a duplicate.
        try:
            pre_existing = set(_wm.OPEN_WINDOWS)
        except Exception:
            pre_existing = set()
        t0 = time.perf_counter()
        result = None
        try:
            result = definition.command(self.app, **nav_kwargs)
        finally:
            try:
                self._load_ms[definition.name] = (
                    time.perf_counter() - t0) * 1000.0
            except Exception:
                pass
            if loader is not None:
                try:
                    loader.close()
                except Exception:
                    pass
            _wm.request_fullscreen(False)
        # Tag the launched window so core.app_navigation can reuse it
        # later (window_manager keys OPEN_WINDOWS by object, not app).
        # When the command returned no window object, tag the window it
        # newly registered instead — most open_* helpers return the
        # toplevel, a few return None.
        try:
            target = result
            if target is None:
                try:
                    new_wins = [w for w in _wm.OPEN_WINDOWS
                                if w not in pre_existing]
                    target = next(
                        (w for w in reversed(new_wins)
                         if _wm._window_alive(w)), None)
                except Exception:
                    target = None
            if target is not None:
                target._app_id = definition.name
        except Exception:
            pass
        return result

    def by_names(self, names, include_hidden=False):
        index = {item.name: item for item in self.apps}
        return tuple(index[name] for name in names if name in index and (include_hidden or not index[name].hidden))

    def by_name(self, name, include_hidden=False):
        return next((item for item in self.apps if item.name == name and (include_hidden or not item.hidden)), None)
