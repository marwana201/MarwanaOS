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
from core.i18n import tr
from core.window_manager import SnapPosition, register_window, snap_window
from ui import a11y
from ui.dialogs import open_dialog
from ui.design import (ACCENT,
    BG,
    BG_DEEPEST,
    BORDER,
    CYAN,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    TEXT,
    font,
    icon_badge,
    primary,
    section_label)


TOOLS = {
    "lesson_planner": {
        "name": "Lesson Planner",
        "icon": "▧",
        "description": tr("tw.desc_lesson_planner"),
        "category": tr("tw.cat_preparation"),
        "open": lambda app: open_lesson_planner(app),
        "window": lambda result: result,
    },
    "teaching_library": {
        "name": "Teaching Library",
        "icon": "▦",
        "description": tr("tw.desc_teaching_library"),
        "category": tr("tw.cat_preparation"),
        "open": lambda app: open_teaching_library(app),
        "window": lambda result: result,
    },
    "math_studio": {
        "name": "Math Studio",
        "icon": "∫",
        "description": tr("tw.desc_math_studio"),
        "category": tr("tw.cat_teach"),
        "open": lambda app: open_math_studio(app),
        "window": lambda result: getattr(result, "window", result),
    },
    "whiteboard": {
        "name": "Digital Whiteboard",
        "icon": "✎",
        "description": tr("tw.desc_whiteboard"),
        "category": tr("tw.cat_teach"),
        "open": lambda app: open_whiteboard(app),
        "window": lambda result: getattr(result, "root", result),
    },
    "classroom_timer": {
        "name": "Classroom Timer",
        "icon": "◷",
        "description": tr("tw.desc_classroom_timer"),
        "category": tr("tw.cat_presentation"),
        "open": lambda app: open_classroom_timer(app),
        "window": lambda result: result,
    },
    "classroom_mode": {
        "name": "Classroom Mode",
        "icon": "▻",
        "description": tr("tw.desc_classroom_mode"),
        "category": tr("tw.cat_presentation"),
        "open": lambda app: open_classroom_mode(app),
        "window": lambda result: result,
    },
    "display_guard": {
        "name": "Display Guard",
        "icon": "🛡",
        "description": tr("tw.desc_display_guard"),
        "category": tr("tw.cat_presentation"),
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
    dialog = open_dialog(parent, title=tr("teacher_workspace.shortcuts_dialog_title"),
                         geometry="430x380", modal=False,
                         escape_closes=True, resizable=True)
    dialog.configure(fg_color=BG)
    from ui.motion import animate_popup; animate_popup(dialog)
    ctk.CTkLabel(dialog, text=tr("teacher_workspace.shortcuts_header"), font=font("title", "bold"), text_color=TEXT).pack(anchor="w", padx=20, pady=(16, 10))
    rows = [
        ("Ctrl + Spatie", tr("tw.sc_palette")),
        ("Ctrl + N", tr("tw.sc_notifications")),
        ("Ctrl + ,", tr("tw.sc_settings")),
        ("Ctrl + S", tr("tw.sc_save")),
        (tr("tw.sc_snap_keys"), tr("tw.sc_snap")),
        ("Escape", tr("tw.sc_close")),
        (tr("tw.sc_dblclick"), tr("tw.sc_open_files")),
    ]
    for keys, action in rows:
        row = ctk.CTkFrame(dialog, fg_color=PANEL, corner_radius=8,
                           border_width=1, border_color=BORDER)
        row.pack(fill="x", padx=20, pady=3)
        ctk.CTkLabel(row, text=keys, font=font("small", "bold", mono=True),
                     text_color=ACCENT, width=170, anchor="w").pack(side="left", padx=(10, 0), pady=8)
        ctk.CTkLabel(row, text=action, font=font("small"), text_color=TEXT,
                     anchor="w").pack(side="left", fill="x", expand=True, pady=8)


# Dashboard grouping for the tool grid (spec categories; only real tools).
DASHBOARD_GROUPS = (
    ("Planning", ("lesson_planner",)),
    ("Mathematics", ("math_studio",)),
    ("Teaching", ("whiteboard", "teaching_library")),
    ("Classroom", ("classroom_timer", "classroom_mode", "display_guard")),
)


def _tool_stat(key):
    """Lightweight usage stat shown on a card, or None."""
    try:
        if key == "lesson_planner":
            from core.data_store import read_json
            n = len(read_json("lessons.json", []))
            return f"{n} les{"sen" if n != 1 else ""}" if n else "Nog geen lessen"
        if key == "teaching_library":
            from core.data_store import read_json
            n = len(read_json("library.json", []))
            return f"{n} item{"s" if n != 1 else ""}" if n else "Bibliotheek leeg"
        if key == "math_studio":
            from core.math_studio import load_documents
            n = len(load_documents())
            return f"{n} document{"en" if n != 1 else ""}" if n else "Nog geen documenten"
    except Exception:
        pass
    return None


def _tool_card(parent, app, key, tool):
    card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=14,
                        border_width=1, border_color=BORDER)
    card.pack(fill="x", pady=5)
    top = ctk.CTkFrame(card, fg_color="transparent")
    top.pack(fill="x", padx=14, pady=(12, 4))
    icon_badge(top, tool["icon"], size=38).pack(side="left", padx=(0, 12))
    text_col = ctk.CTkFrame(top, fg_color="transparent")
    text_col.pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(text_col, text=tool["name"], font=font("body", "bold"),
                 text_color=TEXT, anchor="w").pack(anchor="w")
    ctk.CTkLabel(text_col, text=tool["description"], font=font("small"),
                 text_color=MUTED, wraplength=430, justify="left",
                 anchor="w").pack(anchor="w")
    stat = _tool_stat(key)
    if stat:
        ctk.CTkLabel(card, text=stat, font=font("micro", mono=True),
                     text_color=CYAN).pack(anchor="w", padx=14)
    row = ctk.CTkFrame(card, fg_color="transparent")
    row.pack(fill="x", padx=14, pady=(6, 12))
    ctk.CTkLabel(row, text=tool["category"], text_color=MUTED,
                 font=font("micro", mono=True)).pack(side="left")
    primary(row, "Open", lambda value=key: _open_tool(app, value),
            kind="accent", width=90, height=32,
            font=font("small", "bold")).pack(side="right")
    return card


def open_teacher_workspace(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // " + tr("teacher_workspace.title"))
    window.geometry("1120x720")
    window.minsize(900, 600)
    window.configure(fg_color=BG)
    register_window(window, "TEACHER WORKSPACE")

    header = ctk.CTkFrame(window, fg_color=BG_DEEPEST, height=64, corner_radius=0)
    header.pack(fill="x")
    ctk.CTkFrame(header, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x", side="bottom")
    ctk.CTkLabel(header, text="▦", font=font("heading", "bold"),
                 text_color=ACCENT).pack(side="left", padx=(20, 10), pady=16)
    ctk.CTkLabel(header, text=tr("teacher_workspace.title"), font=font("title", "bold"),
                 text_color=TEXT).pack(side="left")
    ctk.CTkLabel(header, text=tr("teacher_workspace.subtitle"),
                 font=font("small"), text_color=MUTED).pack(side="left", padx=12, pady=(4, 0))
    _sc_btn = ctk.CTkButton(header, text="?", width=36, height=32, corner_radius=9,
                  fg_color=PANEL_ACTIVE, hover_color=PANEL_HOVER, border_width=1,
                  border_color=BORDER, text_color=TEXT, font=font("body", "bold"),
                  command=lambda: _show_shortcuts(window))
    a11y.label_icon_button(_sc_btn, tr("a11y.shortcuts"))
    _sc_btn.pack(side="right", padx=18, pady=16)

    body = ctk.CTkFrame(window, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=16, pady=16)

    left = ctk.CTkFrame(body, width=260, fg_color=PANEL, corner_radius=14,
                        border_width=1, border_color=BORDER)
    left.pack(side="left", fill="y", padx=(0, 12))
    left.pack_propagate(False)
    section_label(left, "Workspace presets").pack(anchor="w", padx=16, pady=(16, 6))
    status = ctk.CTkLabel(left, text=tr("teacher_workspace.status_initial"),
                         wraplength=220, justify="left", font=font("small"), text_color=MUTED)
    status.pack(anchor="w", padx=16, pady=(0, 12))
    for preset in PRESETS:
        primary(left, preset, lambda value=preset: _run_preset(app, value, status),
                height=38, font=font("small", "bold")).pack(fill="x", padx=12, pady=4)

    right = ctk.CTkScrollableFrame(body, fg_color="transparent")
    right.pack(side="left", fill="both", expand=True)

    # Lessenassistent — live lesson recommendations, same controller
    # truth as the desktop Recommendation Panel (Fase 2.7).
    try:
        from apps.lesson_assistant import build_lesson_assistant
        build_lesson_assistant(
            right,
            master_after=lambda fn: window.after(0, fn))
    except Exception:
        pass  # assistant is additive; never block the workspace

    for group_name, keys in DASHBOARD_GROUPS:
        section_label(right, group_name).pack(anchor="w", padx=6,
                                              pady=(10 if group_name == "Planning" else 18, 4))
        for key in keys:
            _tool_card(right, app, key, TOOLS[key])

    # Any tool not claimed by a dashboard group still appears (safety net).
    grouped = {key for _name, keys in DASHBOARD_GROUPS for key in keys}
    leftovers = [key for key in TOOLS if key not in grouped]
    if leftovers:
        section_label(right, "Overig").pack(anchor="w", padx=6, pady=(18, 4))
        for key in leftovers:
            _tool_card(right, app, key, TOOLS[key])

    return window
