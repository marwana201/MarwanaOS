"""Bundled pilot tutorial definitions (Phase 4).

Exactly ONE real tutorial: ``notes.basics`` — a short walkthrough of the
Notes workspace using only widgets that actually exist in
``apps/notes.py``.  Loaded lazily by ``catalog.load_builtin()``.
"""
from __future__ import annotations

from core.tutorials import models
from core.tutorials.catalog import get_catalog


def register_builtin() -> None:
    cat = get_catalog()
    if cat.tutorial("notes.basics") is not None:
        return
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="notes.basics",
        app_id="Notes",
        category="basics",
        title_key="tutorial.notes.basics.title",
        body_key="tutorial.notes.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.notes.basics.s1.title",
                body_key="tutorial.notes.basics.s1.body",
                action="read"),
            models.TutorialStep(
                step_id="search",
                title_key="tutorial.notes.basics.s2.title",
                body_key="tutorial.notes.basics.s2.body",
                target_id="notes.sidebar.search",
                action="navigate"),
            models.TutorialStep(
                step_id="title",
                title_key="tutorial.notes.basics.s3.title",
                body_key="tutorial.notes.basics.s3.body",
                target_id="notes.editor.title",
                action="click"),
            models.TutorialStep(
                step_id="body",
                title_key="tutorial.notes.basics.s4.title",
                body_key="tutorial.notes.basics.s4.body",
                target_id="notes.editor.body",
                action="click"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.notes.basics.s5.title",
                body_key="tutorial.notes.basics.s5.body",
                action="read"),
        ),
    ))
    # Settings basics — real widgets: nav frame, search box, window.
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="settings.basics",
        app_id="Settings",
        category="basics",
        title_key="tutorial.settings.basics.title",
        body_key="tutorial.settings.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome", title_key="tutorial.settings.basics.s1.title",
                body_key="tutorial.settings.basics.s1.body", action="read"),
            models.TutorialStep(
                step_id="nav", title_key="tutorial.settings.basics.s2.title",
                body_key="tutorial.settings.basics.s2.body",
                target_id="settings.navigation", action="click"),
            models.TutorialStep(
                step_id="search", title_key="tutorial.settings.basics.s3.title",
                body_key="tutorial.settings.basics.s3.body",
                target_id="settings.search", action="click"),
            models.TutorialStep(
                step_id="tutorials", title_key="tutorial.settings.basics.s4.title",
                body_key="tutorial.settings.basics.s4.body",
                target_id="settings.navigation", action="read"),
            models.TutorialStep(
                step_id="done", title_key="tutorial.settings.basics.s5.title",
                body_key="tutorial.settings.basics.s5.body", action="read"),
        ),
    ))
    # Calculator basics — real widgets: display, result, keypad grid.
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="calculator.basics",
        app_id="Calculator",
        category="basics",
        title_key="tutorial.calculator.basics.title",
        body_key="tutorial.calculator.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome", title_key="tutorial.calculator.basics.s1.title",
                body_key="tutorial.calculator.basics.s1.body", action="read"),
            models.TutorialStep(
                step_id="display", title_key="tutorial.calculator.basics.s2.title",
                body_key="tutorial.calculator.basics.s2.body",
                target_id="calculator.display", action="click"),
            models.TutorialStep(
                step_id="keypad", title_key="tutorial.calculator.basics.s3.title",
                body_key="tutorial.calculator.basics.s3.body",
                target_id="calculator.keypad", action="click"),
            models.TutorialStep(
                step_id="result", title_key="tutorial.calculator.basics.s4.title",
                body_key="tutorial.calculator.basics.s4.body",
                target_id="calculator.result", action="read"),
            models.TutorialStep(
                step_id="done", title_key="tutorial.calculator.basics.s5.title",
                body_key="tutorial.calculator.basics.s5.body", action="read"),
        ),
    ))
    # ---- Phase 8: desktop-scope tutorials -------------------------------
    # app_id "Desktop" is a shell surface (see capabilities.SHELL_APP_IDS),
    # not a registry app.  Transient targets (start menu, palette) are
    # tagged while open and auto-unregister on close, so steps that point
    # at them use action="read" — they highlight when present but never
    # block the tutorial.
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="desktop.basics",
        app_id="Desktop",
        category="basics",
        title_key="tutorial.desktop.basics.title",
        body_key="tutorial.desktop.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.desktop.basics.s1.title",
                body_key="tutorial.desktop.basics.s1.body",
                target_id="desktop.surface", action="read"),
            models.TutorialStep(
                step_id="taskbar",
                title_key="tutorial.desktop.basics.s2.title",
                body_key="tutorial.desktop.basics.s2.body",
                target_id="desktop.taskbar", action="click"),
            models.TutorialStep(
                step_id="start",
                title_key="tutorial.desktop.basics.s3.title",
                body_key="tutorial.desktop.basics.s3.body",
                target_id="desktop.start_button", action="click"),
            models.TutorialStep(
                step_id="search",
                title_key="tutorial.desktop.basics.s4.title",
                body_key="tutorial.desktop.basics.s4.body",
                target_id="desktop.search_button", action="click"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.desktop.basics.s5.title",
                body_key="tutorial.desktop.basics.s5.body",
                action="read"),
        ),
    ))
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="taskbar.basics",
        app_id="Desktop",
        category="basics",
        title_key="tutorial.taskbar.basics.title",
        body_key="tutorial.taskbar.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.taskbar.basics.s1.title",
                body_key="tutorial.taskbar.basics.s1.body",
                target_id="desktop.taskbar", action="read"),
            models.TutorialStep(
                step_id="apps",
                title_key="tutorial.taskbar.basics.s2.title",
                body_key="tutorial.taskbar.basics.s2.body",
                target_id="desktop.taskbar", action="read"),
            models.TutorialStep(
                step_id="tray",
                title_key="tutorial.taskbar.basics.s3.title",
                body_key="tutorial.taskbar.basics.s3.body",
                target_id="desktop.taskbar", action="read"),
            models.TutorialStep(
                step_id="home",
                title_key="tutorial.taskbar.basics.s4.title",
                body_key="tutorial.taskbar.basics.s4.body",
                target_id="desktop.home_button", action="click"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.taskbar.basics.s5.title",
                body_key="tutorial.taskbar.basics.s5.body",
                action="read"),
        ),
    ))
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="start_menu.basics",
        app_id="Desktop",
        category="basics",
        title_key="tutorial.start_menu.basics.title",
        body_key="tutorial.start_menu.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.start_menu.basics.s1.title",
                body_key="tutorial.start_menu.basics.s1.body",
                action="read"),
            models.TutorialStep(
                step_id="open",
                title_key="tutorial.start_menu.basics.s2.title",
                body_key="tutorial.start_menu.basics.s2.body",
                target_id="desktop.start_button", action="click"),
            models.TutorialStep(
                step_id="browse",
                title_key="tutorial.start_menu.basics.s3.title",
                body_key="tutorial.start_menu.basics.s3.body",
                target_id="desktop.start_menu", action="read"),
            models.TutorialStep(
                step_id="search",
                title_key="tutorial.start_menu.basics.s4.title",
                body_key="tutorial.start_menu.basics.s4.body",
                target_id="desktop.start_menu.search", action="read"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.start_menu.basics.s5.title",
                body_key="tutorial.start_menu.basics.s5.body",
                action="read"),
        ),
    ))
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="command_palette.basics",
        app_id="Desktop",
        category="basics",
        title_key="tutorial.command_palette.basics.title",
        body_key="tutorial.command_palette.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.command_palette.basics.s1.title",
                body_key="tutorial.command_palette.basics.s1.body",
                action="read"),
            models.TutorialStep(
                step_id="open",
                title_key="tutorial.command_palette.basics.s2.title",
                body_key="tutorial.command_palette.basics.s2.body",
                target_id="desktop.search_button", action="click"),
            models.TutorialStep(
                step_id="type",
                title_key="tutorial.command_palette.basics.s3.title",
                body_key="tutorial.command_palette.basics.s3.body",
                target_id="desktop.command_palette.query",
                action="input"),
            models.TutorialStep(
                step_id="choose",
                title_key="tutorial.command_palette.basics.s4.title",
                body_key="tutorial.command_palette.basics.s4.body",
                target_id="desktop.command_palette", action="read"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.command_palette.basics.s5.title",
                body_key="tutorial.command_palette.basics.s5.body",
                action="read"),
        ),
    ))
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="windows.basics",
        app_id="Desktop",
        category="basics",
        title_key="tutorial.windows.basics.title",
        body_key="tutorial.windows.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.windows.basics.s1.title",
                body_key="tutorial.windows.basics.s1.body",
                action="read"),
            models.TutorialStep(
                step_id="move",
                title_key="tutorial.windows.basics.s2.title",
                body_key="tutorial.windows.basics.s2.body",
                action="read"),
            models.TutorialStep(
                step_id="resize",
                title_key="tutorial.windows.basics.s3.title",
                body_key="tutorial.windows.basics.s3.body",
                action="read"),
            models.TutorialStep(
                step_id="home",
                title_key="tutorial.windows.basics.s4.title",
                body_key="tutorial.windows.basics.s4.body",
                target_id="desktop.home_button", action="click"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.windows.basics.s5.title",
                body_key="tutorial.windows.basics.s5.body",
                action="read"),
        ),
    ))
    # ---- Phase 8C: File Manager ------------------------------------------
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="file_manager.basics",
        app_id="File Manager",
        category="basics",
        title_key="tutorial.file_manager.basics.title",
        body_key="tutorial.file_manager.basics.body",
        estimated_minutes=3,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.file_manager.basics.s1.title",
                body_key="tutorial.file_manager.basics.s1.body",
                target_id="file_manager.toolbar", action="read"),
            models.TutorialStep(
                step_id="sidebar",
                title_key="tutorial.file_manager.basics.s2.title",
                body_key="tutorial.file_manager.basics.s2.body",
                target_id="file_manager.sidebar", action="click"),
            models.TutorialStep(
                step_id="list",
                title_key="tutorial.file_manager.basics.s3.title",
                body_key="tutorial.file_manager.basics.s3.body",
                target_id="file_manager.file_list", action="click"),
            models.TutorialStep(
                step_id="path",
                title_key="tutorial.file_manager.basics.s4.title",
                body_key="tutorial.file_manager.basics.s4.body",
                target_id="file_manager.path", action="input"),
            models.TutorialStep(
                step_id="preview",
                title_key="tutorial.file_manager.basics.s5.title",
                body_key="tutorial.file_manager.basics.s5.body",
                target_id="file_manager.preview", action="read"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.file_manager.basics.s6.title",
                body_key="tutorial.file_manager.basics.s6.body",
                action="read"),
        ),
    ))
    # ---- Phase 8D: Digital Whiteboard ------------------------------------
    # The board is a separate-process webapp (pywebview/browser) — there
    # are no Tk widgets to tag, so this tutorial is intentionally
    # targetless: the Guide Panel carries the instructions.  Availability
    # is gated on the host actually running.
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="whiteboard.basics",
        app_id="Digital Whiteboard",
        category="basics",
        title_key="tutorial.whiteboard.basics.title",
        body_key="tutorial.whiteboard.basics.body",
        estimated_minutes=3,
        availability=("whiteboard",),
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.whiteboard.basics.s1.title",
                body_key="tutorial.whiteboard.basics.s1.body",
                action="read"),
            models.TutorialStep(
                step_id="canvas",
                title_key="tutorial.whiteboard.basics.s2.title",
                body_key="tutorial.whiteboard.basics.s2.body",
                action="read"),
            models.TutorialStep(
                step_id="toolbar",
                title_key="tutorial.whiteboard.basics.s3.title",
                body_key="tutorial.whiteboard.basics.s3.body",
                action="read"),
            models.TutorialStep(
                step_id="pages",
                title_key="tutorial.whiteboard.basics.s4.title",
                body_key="tutorial.whiteboard.basics.s4.body",
                action="read"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.whiteboard.basics.s5.title",
                body_key="tutorial.whiteboard.basics.s5.body",
                action="read"),
        ),
    ))
    # ---- Phase 9: remaining-app audit additions --------------------------
    # Calendar — real widgets: header, month-nav frame, day grid.
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="calendar.basics",
        app_id="Calendar",
        category="basics",
        title_key="tutorial.calendar.basics.title",
        body_key="tutorial.calendar.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.calendar.basics.s1.title",
                body_key="tutorial.calendar.basics.s1.body",
                target_id="calendar.header", action="read"),
            models.TutorialStep(
                step_id="nav",
                title_key="tutorial.calendar.basics.s2.title",
                body_key="tutorial.calendar.basics.s2.body",
                target_id="calendar.nav", action="click"),
            models.TutorialStep(
                step_id="grid",
                title_key="tutorial.calendar.basics.s3.title",
                body_key="tutorial.calendar.basics.s3.body",
                target_id="calendar.grid", action="click"),
            models.TutorialStep(
                step_id="events",
                title_key="tutorial.calendar.basics.s4.title",
                body_key="tutorial.calendar.basics.s4.body",
                target_id="calendar.grid", action="read"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.calendar.basics.s5.title",
                body_key="tutorial.calendar.basics.s5.body",
                action="read"),
        ),
    ))
    # Math Toolbox — real widgets: expression entry, result label,
    # quick-tools entry and tools card.
    cat.register_tutorial(models.TutorialDefinition(
        tutorial_id="math_toolbox.basics",
        app_id="Math Toolbox",
        category="basics",
        title_key="tutorial.math_toolbox.basics.title",
        body_key="tutorial.math_toolbox.basics.body",
        estimated_minutes=2,
        steps=(
            models.TutorialStep(
                step_id="welcome",
                title_key="tutorial.math_toolbox.basics.s1.title",
                body_key="tutorial.math_toolbox.basics.s1.body",
                target_id="math_toolbox.entry", action="read"),
            models.TutorialStep(
                step_id="expression",
                title_key="tutorial.math_toolbox.basics.s2.title",
                body_key="tutorial.math_toolbox.basics.s2.body",
                target_id="math_toolbox.entry", action="input"),
            models.TutorialStep(
                step_id="result",
                title_key="tutorial.math_toolbox.basics.s3.title",
                body_key="tutorial.math_toolbox.basics.s3.body",
                target_id="math_toolbox.result", action="read"),
            models.TutorialStep(
                step_id="quick",
                title_key="tutorial.math_toolbox.basics.s4.title",
                body_key="tutorial.math_toolbox.basics.s4.body",
                target_id="math_toolbox.quick", action="input"),
            models.TutorialStep(
                step_id="done",
                title_key="tutorial.math_toolbox.basics.s5.title",
                body_key="tutorial.math_toolbox.basics.s5.body",
                action="read"),
        ),
    ))
    # Approved tours contain ONLY tutorials that actually exist.
    # Order follows the product priority: desktop/system first, then
    # everyday apps.
    tour_map = {
        "short": ("short", ("desktop.basics", "start_menu.basics",
                            "settings.basics", "file_manager.basics",
                            "notes.basics")),
        "full": ("full", ("desktop.basics", "taskbar.basics",
                          "start_menu.basics", "command_palette.basics",
                          "windows.basics", "settings.basics",
                          "file_manager.basics", "calendar.basics",
                          "notes.basics", "calculator.basics",
                          "math_toolbox.basics", "whiteboard.basics")),
    }
    for tour_id, (kind, ids) in tour_map.items():
        if cat.tour(tour_id) is None:
            cat.register_tour(models.TourDefinition(
                tour_id=tour_id, kind=kind,
                title_key=f"tutorial.tour.{kind}.title",
                description_key=f"tutorial.tour.{kind}.body",
                tutorial_ids=ids))
