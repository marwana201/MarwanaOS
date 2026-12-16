"""GUI adapter between Tk widgets and the tutorial target registry.

Tk-dependent layer — kept OUT of core/tutorials so the registry stays
GUI-free.  The adapter only *describes* widgets: it never opens windows,
launches apps, simulates input or changes layouts.

Usage (apps opt in during later phases):

    from ui.tutorials.widget_targets import tag, geometry, scope_for

    tag(button, "notes.toolbar.add_note", app_id="Notes",
        role="add-note")          # scope auto-derived from toplevel
"""
from __future__ import annotations

from typing import Any

from core.tutorials.targets import SYSTEM_SCOPE, TargetRegistry, get_registry


def scope_for(toplevel: Any, app_id: str) -> str:
    """Stable per-window-instance scope token.

    Uses the toplevel's Tk path name plus its native window id so two
    instances of the same app never share a scope.
    """
    try:
        win_id = int(toplevel.winfo_id())
    except Exception:
        win_id = 0
    try:
        path = str(toplevel.winfo_name() or "?")
    except Exception:
        path = "?"
    return f"{app_id}:{path}:{win_id}"


def _alive(widget: Any) -> bool:
    try:
        return bool(widget.winfo_exists())
    except Exception:
        return False


def tag(widget: Any, target_id: str, *, app_id: str,
        scope: str | None = None, role: str = "",
        parent_id: str | None = None,
        metadata: dict | None = None,
        registry: TargetRegistry | None = None) -> Any:
    """Register ``widget`` under ``target_id`` and auto-unregister on
    <Destroy>.  Returns the TargetRecord."""
    reg = registry or get_registry()
    if scope is None:
        try:
            scope = scope_for(widget.winfo_toplevel(), app_id)
        except Exception:
            scope = f"{app_id}:{SYSTEM_SCOPE}"
    record = reg.register_target(
        target_id, app_id, scope, widget=widget,
        alive_fn=lambda w=widget: _alive(w),
        role=role, parent_id=parent_id, metadata=metadata)
    try:
        widget.bind("<Destroy>",
                    lambda _e, rid=record.target_id, s=scope:
                    reg.unregister_target(rid, s), add="+")
    except Exception:
        pass  # non-Tk stand-ins in tests may not support bind
    return record


def untag(target_id: str, scope: str | None = None,
          registry: TargetRegistry | None = None) -> int:
    return (registry or get_registry()).unregister_target(target_id, scope)


def resolve(target_id: str, scope: str | None = None,
            registry: TargetRegistry | None = None) -> Any | None:
    return (registry or get_registry()).resolve_target(target_id, scope)


def _dpi_scale(widget: Any) -> float | None:
    """Measured Tk scaling -> logical DPI factor.  Returns None when it
    cannot be measured; callers must treat None as 'unknown', never as
    1.0/1.25 by assumption."""
    try:
        points = float(widget.tk.call("tk", "scaling"))  # px per point
        if points <= 0:
            return None
        # 72 pt/inch; 96 px/inch at 100%.
        return round(points * 72.0 / 96.0, 4)
    except Exception:
        return None


def geometry(target_id: str, scope: str | None = None,
             registry: TargetRegistry | None = None) -> dict[str, Any]:
    """Best-effort geometry in Tk pixel coordinates.

    Returns a dict that ALWAYS states its reliability:
      {"available": bool, "reason": str|None,
       "x","y","width","height" (Tk px, None when unavailable),
       "dpi_scale": float|None, "coordinate_space": "tk_pixels"}

    Never invents numbers: hidden/iconic/dead widgets report
    available=False with a reason.  Physical-pixel conversion for
    spotlight is the engine's job (PoC proved GetWindowRect-based
    measurement on toplevels); this API stays honest about what it knows.
    """
    reg = registry or get_registry()
    record = reg.get_target(target_id, scope)
    base = {"available": False, "reason": None, "x": None, "y": None,
            "width": None, "height": None, "dpi_scale": None,
            "coordinate_space": "tk_pixels", "scope": None,
            "app_id": None}
    if record is None:
        base["reason"] = "target_not_found"
        return base
    base["scope"] = record.scope
    base["app_id"] = record.app_id
    widget = record.widget_obj()
    if widget is None or not _alive(widget):
        base["reason"] = "widget_destroyed"
        return base
    try:
        top = widget.winfo_toplevel()
        if top is not widget:
            try:
                if top.state() == "iconic":
                    base["reason"] = "window_minimized"
                    return base
            except Exception:
                pass
        if not widget.winfo_viewable():
            base["reason"] = "widget_hidden"
            return base
        base.update({
            "available": True,
            "x": int(widget.winfo_rootx()),
            "y": int(widget.winfo_rooty()),
            "width": int(widget.winfo_width()),
            "height": int(widget.winfo_height()),
            "dpi_scale": _dpi_scale(widget),
        })
        return base
    except Exception as exc:
        base["reason"] = f"geometry_error:{exc}"
        return base
