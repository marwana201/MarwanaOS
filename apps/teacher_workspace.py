"""Teacher Workspace Hub: one entry point for the classroom toolset."""
from __future__ import annotations

import customtkinter as ctk

from apps.classroom_mode import open_classroom_mode
from apps.classroom_timer import open_classroom_timer
from apps.display_guard import open_display_guard
from apps.lesson_planner import open_lesson_planner
from apps.math_studio import open_math_studio
from apps.teaching_library import open_teaching_library
from apps.whiteboard import open_whiteboard
from core.window_manager import SnapPosition, register_window, snap_window
from ui.design import CYAN, MUTED, NAVY, PANEL, PANEL_ACTIVE, TEXT, primary


TOOLS = {
    "lesson_planner": {
        "name": "Lesson Planner",
        "icon": "▧",
        "description": "Doelen, fases en notities per les.",
        "category": "Preparation",
        "open": lambda app: open_lesson_planner(app),
        "window": lambda result: result,
    },
    "teaching_library": {
        "name": "Teaching Library",
        "icon": "▦",
        "description": "Lesmateriaal ordenen en snel openen.",
        "category": "Preparation",
        "open": lambda app: open_teaching_library(app),
        "window": lambda result: result,
    },
    "math_studio": {
        "name": "Math Studio",
        "icon": "∫",
        "description": "Werkbladen, toetsen en antwoordmodellen.",
        "category": "Lesgeven",
        "open": lambda app: open_math_studio(app),
        "window": lambda result: getattr(result, "window", result),
    },
    "whiteboard": {
        "name": "Digital Whiteboard",
        "icon": "✎",
        "description": "Presentatiecanvas voor wiskunde.",
        "category": "Lesgeven",
        "open": lambda app: open_whiteboard(app),
        "window": lambda result: getattr(result, "root", result),
    },
    "classroom_timer": {
        "name": "Classroom Timer",
        "icon": "◷",
        "description": "Countdown, stopwatch en presentatiemodus.",
        "category": "Presentatie",
        "open": lambda app: open_classroom_timer(app),
        "window": lambda result: result,
    },
    "classroom_mode": {
        "name": "Classroom Mode",
        "icon": "▻",
        "description": "Gerichte classroom launcher.",
        "category": "Presentatie",
        "open": lambda app: open_classroom_mode(app),
        "window": lambda result: result,
    },
    "display_guard": {
        "name": "Display Guard",
        "icon": "🛡",
        "description": "Privacy en power protection bij projectorgebruik.",
        "category": "Presentatie",
        "open": lambda app: open_display_guard(app),
        "window": lambda result: result,
    },
}

PRESETS = {
    "Preparation": [
        ("lesson_planner", SnapPosition.LEFT),
        ("teaching_library", SnapPosition.RIGHT),
    ],
    "Lesgeven": [
        ("whiteboard", SnapPosition.LEFT),
        ("math_studio", SnapPosition.TOP_RIGHT),
        ("classroom_timer", SnapPosition.BOTTOM_RIGHT),
    ],
    "Presentatie": [
        ("classroom_timer", SnapPosition.TOP),
        ("display_guard", SnapPosition.BOTTOM),
    ],
    "Focus": [
        ("classroom_mode", SnapPosition.LEFT),
        ("lesson_planner", SnapPosition.RIGHT),
    ],
}


def _window_of(result, tool):
    try:
        window = tool["window"](result)
    except Exception:
        return None
    return window if window is not None and hasattr(window, "after") else None


def _todays_lesson_index():
    """Index of today's lesson in lessons.json, or None."""
    try:
        from datetime import date
        from core.data_store import read_json
        today = str(date.today())
        lessons = read_json("lessons.json", [])
        for index, lesson in enumerate(lessons):
            if str(lesson.get("date", "")) == today:
                return index
    except Exception:
        pass
    return None


def _latest_math_document_id():
    """Most recently saved Math Studio document id, or None."""
    try:
        from core.math_studio import load_documents
        documents = [d for d in load_documents() if isinstance(d, dict)]
        if documents:
            return documents[-1].get("id")
    except Exception:
        pass
    return None


def _open_tool(app, key):
    tool = TOOLS[key]
    try:
        if key == "lesson_planner":
            index = _todays_lesson_index()
            if index is not None:
                return open_lesson_planner(app, lesson_index=index)
        if key == "math_studio":
            document_id = _latest_math_document_id()
            if document_id:
                return open_math_studio(app, document_id=document_id)
        result = tool["open"](app)
    except Exception:
        return None
    return _window_of(result, tool)


def _run_preset(app, preset, status):
    opened = 0
    for key, position in PRESETS[preset]:
        window = _open_tool(app, key)
        if window is None:
            continue
        opened += 1
        window.after(250, lambda w=window, pos=position: snap_window(w, pos))
    status.configure(text=f"{preset}: {opened} tool(s) geopend en ingedeeld.", text_color=CYAN)


def _show_shortcuts(parent):
    """Quick reference dialog for the most useful MarwanaOS shortcuts."""
    dialog = ctk.CTkToplevel(parent)
    dialog.title("MarwanaOS // SNELTOETSEN")
    dialog.geometry("430x380")
    dialog.configure(fg_color=NAVY)
    dialog.transient(parent)
    from ui.motion import animate_popup; animate_popup(dialog)
    ctk.CTkLabel(dialog, text="SNELTOETSEN", font=("Segoe UI", 18, "bold"), text_color=TEXT).pack(anchor="w", padx=20, pady=(16, 10))
    rows = [
        ("Ctrl + Spatie", "Command Palette (zoeken en openen)"),
        ("Ctrl + N", "Meldingen openen/sluiten"),
        ("Ctrl + ,", "Instellingen openen"),
        ("Ctrl + S", "Opslaan (Notes en andere editors)"),
        ("Alt + pijltjestoetsen", "Venster snappen (link/rechts/boven/onder)"),
        ("Escape", "Dialogen en presentatiemodus sluiten"),
        ("Dubbelklik", "Bestanden en lessen openen"),
    ]
    for keys, action in rows:
        row = ctk.CTkFrame(dialog, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=3)
        ctk.CTkLabel(row, text=keys, font=("Consolas", 12, "bold"), text_color=CYAN, width=170, anchor="w").pack(side="left")
        ctk.CTkLabel(row, text=action, text_color=TEXT, anchor="w").pack(side="left", fill="x", expand=True)


def open_teacher_workspace(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // TEACHER WORKSPACE")
    window.geometry("1120x720")
    window.minsize(900, 600)
    window.configure(fg_color=NAVY)
    register_window(window, "TEACHER WORKSPACE")

    header = ctk.CTkFrame(window, fg_color="#080E16", height=58, corner_radius=0)
    header.pack(fill="x")
    ctk.CTkLabel(header, text="TEACHER WORKSPACE", font=("Segoe UI", 22, "bold"), text_color=TEXT).pack(side="left", padx=20, pady=14)
    ctk.CTkLabel(header, text="Les geven, voorbereiden en presenteren vanuit één hub", text_color=MUTED).pack(side="left", padx=8)
    ctk.CTkButton(header, text="?", width=34, height=30, fg_color=PANEL_ACTIVE,
                  command=lambda: _show_shortcuts(window)).pack(side="right", padx=18, pady=14)

    body = ctk.CTkFrame(window, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=14, pady=14)

    left = ctk.CTkFrame(body, width=250, fg_color=PANEL, corner_radius=12)
    left.pack(side="left", fill="y", padx=(0, 10))
    left.pack_propagate(False)
    ctk.CTkLabel(left, text="WORKSPACE PRESETS", font=("Consolas", 10, "bold"), text_color=CYAN).pack(anchor="w", padx=14, pady=(16, 6))
    status = ctk.CTkLabel(left, text="Kies een preset of open een losse tool.", wraplength=220, justify="left", text_color=MUTED)
    status.pack(anchor="w", padx=14, pady=(0, 10))
    for preset in PRESETS:
        primary(left, preset, lambda value=preset: _run_preset(app, value, status), height=36).pack(fill="x", padx=12, pady=4)

    right = ctk.CTkScrollableFrame(body, fg_color="transparent")
    right.pack(side="left", fill="both", expand=True)
    ctk.CTkLabel(right, text="TOOLS", font=("Consolas", 10, "bold"), text_color=CYAN).pack(anchor="w", padx=6, pady=(0, 8))

    for key, tool in TOOLS.items():
        card = ctk.CTkFrame(right, fg_color=PANEL, corner_radius=12)
        card.pack(fill="x", pady=5)
        ctk.CTkLabel(card, text=f"{tool['icon']}  {tool['name']}", font=("Segoe UI", 14, "bold"), text_color=TEXT).pack(anchor="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(card, text=tool["description"], text_color=MUTED, wraplength=560, justify="left").pack(anchor="w", padx=14, pady=(0, 8))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(row, text=tool["category"], text_color=MUTED, font=("Consolas", 10)).pack(side="left")
        primary(row, "OPEN", lambda value=key: _open_tool(app, value), width=90).pack(side="right")

    return window
