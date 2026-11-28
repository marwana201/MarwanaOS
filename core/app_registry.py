"""Single source of truth for applications shown by MarwanaOS."""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class AppDefinition:
    name: str
    icon: str
    description: str
    category: str
    command: Callable
    hidden: bool = False
    fullscreen_start: bool = False


class AppRegistry:
    def __init__(self, app):
        from apps.display_guard import open_display_guard
        from apps.task_manager import open_task_manager
        from apps.system_monitor import open_system_monitor
        from apps.file_manager import open_files
        from apps.terminal import open_terminal
        from apps.settings import open_settings
        from apps.ahk_center import open_ahk_center
        from apps.lesson_planner import open_lesson_planner
        from apps.math_toolbox import open_math_toolbox
        from apps.classroom_timer import open_classroom_timer
        from apps.whiteboard import open_whiteboard
        from apps.teaching_library import open_teaching_library
        from apps.classroom_mode import open_classroom_mode
        from apps.teacher_workspace import open_teacher_workspace
        from apps.notes import open_notes
        from apps.calendar import open_calendar
        from apps.calculator import open_calculator
        from apps.math_studio import open_math_studio
        from apps.marwana_ai import open_marwana_ai
        from apps.marwana_chat import open_marwana_chat
        from apps.marwanacraft.launcher import open_marwanacraft
        from ui.owner_console import open_owner_console

        self.app = app
        self.apps = (
            AppDefinition("Display Guard", "🛡", "Privacy and power protection", "System", open_display_guard, fullscreen_start=True),
            AppDefinition("Task Manager", "▣", "View and manage running processes", "System", open_task_manager, fullscreen_start=True),
            AppDefinition("System Monitor", "◫", "CPU, memory and system status", "System", open_system_monitor, fullscreen_start=True),
            AppDefinition("Owner Console", "⚡", "Central system administration (Owner only)", "System", open_owner_console),
            AppDefinition("File Manager", "▤", "Browse your files and folders", "Productivity", open_files, fullscreen_start=True),
            AppDefinition("Terminal", "›_", "Open the MarwanaOS terminal", "Tools", open_terminal),
            AppDefinition("Settings", "⚙", "Preferences, shortcuts and updates", "Settings", open_settings),
            AppDefinition("AHK Center", "⌁", "Manage AutoHotkey automation", "Tools", open_ahk_center, hidden=True),
            AppDefinition("Lesson Planner", "▧", "Create and save lesson plans", "Productivity", open_lesson_planner, fullscreen_start=True),
            AppDefinition("Math Toolbox", "∑", "Calculations and teaching tools", "Mathematics", open_math_toolbox),
            AppDefinition("Classroom Timer", "◷", "Timers and presentation display", "Classroom", open_classroom_timer),
            AppDefinition("Digital Whiteboard", "✎", "Draw and save board sketches", "Classroom", open_whiteboard, fullscreen_start=True),
            AppDefinition("Teaching Library", "▦", "Organize teaching materials", "Productivity", open_teaching_library, fullscreen_start=True),
            AppDefinition("Classroom Mode", "▻", "Focused teaching workspace", "Classroom", open_classroom_mode, fullscreen_start=True),
            AppDefinition("Teacher Workspace", "▦", "Unified hub for lesson, classroom and presentation tools", "Classroom", open_teacher_workspace, fullscreen_start=True),
            AppDefinition("Notes", "▤", "Create and search local notes", "Productivity", open_notes, fullscreen_start=True),
            AppDefinition("Calendar", "▦", "Local appointments and month view", "Productivity", open_calendar, fullscreen_start=True),
            AppDefinition("Calculator", "⌗", "Safe scientific calculator", "Mathematics", open_calculator),
            AppDefinition("Math Studio", "∫", "Create worksheets, assessments and answer models", "Mathematics", open_math_studio, fullscreen_start=True),
            AppDefinition("MARWANA AI", "◈", "Safely research and compare external AI candidates", "Tools", open_marwana_ai),
            AppDefinition("MARWANA CHAT", "◉", "Local AI conversations with streaming and mathematics", "Tools", open_marwana_chat, fullscreen_start=True),
            AppDefinition("MarwanaCraft", "◆", "A hidden local 2D crafting adventure", "Tools", open_marwanacraft, hidden=True),
        )

    def search(self, query="", include_hidden=False):
        query = query.casefold().strip()
        return tuple(item for item in self.apps if (include_hidden or not item.hidden)
                     and (not query or query in (item.name + " " + item.description).casefold()))

    def launch(self, definition):
        from core.config import load_config, save_config
        from core import window_manager as _wm
        config = load_config()
        recent = [name for name in config.get("recent_apps", []) if name != definition.name]
        config["recent_apps"] = [definition.name, *recent][:6]
        save_config(config)
        # Hand the fullscreen preference to the next register_window call;
        # cleared in finally so non-window launches never leak the flag.
        _wm.request_fullscreen(definition.fullscreen_start)
        try:
            return definition.command(self.app)
        finally:
            _wm.request_fullscreen(False)

    def by_names(self, names, include_hidden=False):
        index = {item.name: item for item in self.apps}
        return tuple(index[name] for name in names if name in index and (include_hidden or not index[name].hidden))

    def by_name(self, name, include_hidden=False):
        return next((item for item in self.apps if item.name == name and (include_hidden or not item.hidden)), None)
