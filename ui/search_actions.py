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


def _activate(app: Any, registry: Any, app_id: str, *, kind=None,
              target_id=None, destination=None) -> bool:
    """Route app activation through the unified contract (WP-U-1a/U-2).

    ``activate_app`` owns reuse/focus, auth pending-navigation and
    deep-link kwargs; a missing/unresolvable app degrades to False so
    callers can fall back.
    """
    try:
        from core.app_navigation import activate_app
        return activate_app(app, app_id, kind=kind, target_id=target_id,
                            destination=destination) is not None
    except Exception:
        return False


def _launch_app(registry: Any, name: str) -> bool:
    """Untargeted activation — kept for callers that only hold a registry.

    ``activate_app`` needs the shell ``app``; the registry carries it as
    ``registry.app``. When even that is absent (headless tests) fall back
    to the registry launch so behavior never regresses.
    """
    app = getattr(registry, "app", None)
    if app is not None and _activate(app, registry, name):
        return True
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
        note_id = payload.get("note_id")
        if _activate(app, registry, "Notes", kind="note",
                     target_id=str(note_id) if note_id is not None else None):
            return True
        from apps.notes import open_notes
        open_notes(app, note_id=payload.get("note_id"))
        return True

    if result.kind == "lesson":
        index = payload.get("lesson_index")
        if _activate(app, registry, "Lesson Planner", kind="lesson",
                     target_id=str(index) if index is not None else None):
            return True
        from apps.lesson_planner import open_lesson_planner
        open_lesson_planner(app, lesson_index=payload.get("lesson_index"))
        return True

    if result.kind == "math_document":
        doc_id = payload.get("document_id")
        if _activate(app, registry, "Math Studio", kind="math_document",
                     target_id=str(doc_id) if doc_id is not None else None):
            return True
        from apps.math_studio import open_math_studio
        open_math_studio(app, document_id=payload.get("document_id"))
        return True

    if result.kind == "material":
        path = str(payload.get("path", ""))
        if path and Path(path).exists() and _open_path(path):
            return True
        return _launch_app(registry, str(payload.get("fallback_app") or "Teaching Library"))

    if result.kind == "event":
        return _activate(app, registry, "Calendar") or _launch_app(registry, "Calendar")

    if result.kind == "whiteboard":
        path = payload.get("path")
        if _activate(app, registry, "Digital Whiteboard", kind="whiteboard",
                     destination={"path": str(path)} if path else None):
            return True
        from apps.whiteboard import open_whiteboard
        open_whiteboard(app, path=payload.get("path"))
        return True

    app_name = payload.get("app")
    if app_name:
        return _launch_app(registry, str(app_name))
    return False
