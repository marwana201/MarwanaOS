"""Open universal search results in the right MarwanaOS app or file handler."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from core.search_engine import SearchResult


def _open_path(path: str) -> bool:
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - intended native shell integration
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except OSError:
        return False


def _launch_app(registry: Any, name: str) -> bool:
    definition = registry.by_name(name) if registry is not None else None
    if definition is None:
        return False
    registry.launch(definition)
    return True


def open_search_result(app: Any, registry: Any, result: SearchResult) -> bool:
    """Activate a search result. Returns True when an action was dispatched."""
    payload = result.payload or {}

    if result.kind == "app" or (result.kind not in {"note", "lesson", "math_document", "material", "event", "whiteboard"} and payload.get("app")):
        return _launch_app(registry, str(payload.get("app") or result.title))

    if result.kind == "note":
        from apps.notes import open_notes
        open_notes(app, note_id=payload.get("note_id"))
        return True

    if result.kind == "lesson":
        from apps.lesson_planner import open_lesson_planner
        open_lesson_planner(app, lesson_index=payload.get("lesson_index"))
        return True

    if result.kind == "math_document":
        from apps.math_studio import open_math_studio
        open_math_studio(app, document_id=payload.get("document_id"))
        return True

    if result.kind == "material":
        path = str(payload.get("path", ""))
        if path and Path(path).exists() and _open_path(path):
            return True
        return _launch_app(registry, str(payload.get("fallback_app") or "Teaching Library"))

    if result.kind == "event":
        from apps.calendar import open_calendar
        open_calendar(app)
        return True

    if result.kind == "whiteboard":
        from apps.whiteboard import open_whiteboard
        open_whiteboard(app, path=payload.get("path"))
        return True

    app_name = payload.get("app")
    if app_name:
        return _launch_app(registry, str(app_name))
    return False
