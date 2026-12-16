"""Tutorial target registry — Tk-free core (Phase 3).

Stable, namespaced identifiers for GUI elements that tutorials may
reference.  The registry never imports Tkinter: widgets arrive through
the GUI adapter (``ui/tutorials/widget_targets.py``) as opaque objects
plus an ``alive_fn`` probe and an optional weak reference.

Namespacing rule
----------------
``target_id`` is unique *per scope*.  Scopes are window-instance tokens
(``"<app_id>:<window-instance>"``) supplied by the adapter; global/system
targets use the ``"system"`` scope.  ``resolve_target`` without a scope
returns a widget only when exactly one registration matches — ambiguous
IDs resolve to ``None``, never a guess.
"""
from __future__ import annotations

import threading
import time
import weakref
from dataclasses import dataclass, field
from typing import Any, Callable

from core.logger import get_logger

logger = get_logger("TutorialTargets")

SYSTEM_SCOPE = "system"


class TargetError(ValueError):
    pass


@dataclass
class TargetRecord:
    target_id: str
    app_id: str
    scope: str
    widget_ref: Any = None          # weakref.ref or None
    widget: Any = None              # strong fallback when weakref impossible
    alive_fn: Callable[[], bool] | None = None
    role: str = ""
    parent_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    registered_at: float = field(default_factory=time.time)

    def widget_obj(self):
        if self.widget_ref is not None:
            try:
                return self.widget_ref()
            except Exception:
                return None
        return self.widget

    def is_alive(self) -> bool:
        obj = self.widget_obj()
        if obj is None:
            return False
        if self.alive_fn is not None:
            try:
                return bool(self.alive_fn())
            except Exception:
                return False
        return True


class TargetRegistry:
    """Thread-safe registry of named GUI targets."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # key: (scope, target_id)
        self._targets: dict[tuple[str, str], TargetRecord] = {}

    # -- validation ---------------------------------------------------------
    @staticmethod
    def _validate(target_id: str, app_id: str, scope: str) -> None:
        if not isinstance(target_id, str) or not target_id.strip():
            raise TargetError("target_id must be a non-empty string")
        if not isinstance(app_id, str) or not app_id.strip():
            raise TargetError("app_id must be a non-empty string")
        if not isinstance(scope, str) or not scope.strip():
            raise TargetError("scope must be a non-empty string")
        # Stable dotted id: segments of [A-Za-z0-9_-], dot-separated.
        parts = target_id.split(".")
        if any(not p or not all(c.isalnum() or c in "_-" for c in p)
               for p in parts):
            raise TargetError(f"invalid target_id '{target_id}'")

    # -- registration ---------------------------------------------------------
    def register_target(self, target_id: str, app_id: str, scope: str,
                        widget: Any = None,
                        alive_fn: Callable[[], bool] | None = None,
                        role: str = "",
                        parent_id: str | None = None,
                        metadata: dict[str, Any] | None = None,
                        use_weakref: bool = True) -> TargetRecord:
        self._validate(target_id, app_id, scope)
        if parent_id is not None and not isinstance(parent_id, str):
            raise TargetError("parent_id must be a string or None")
        widget_ref = None
        strong = None
        if widget is not None:
            if use_weakref:
                try:
                    widget_ref = weakref.ref(widget)
                except TypeError:
                    strong = widget  # non-weakref-able object
            else:
                strong = widget
        record = TargetRecord(
            target_id=target_id, app_id=app_id, scope=scope,
            widget_ref=widget_ref, widget=strong, alive_fn=alive_fn,
            role=role, parent_id=parent_id,
            metadata=dict(metadata or {}))
        key = (scope, target_id)
        with self._lock:
            if key in self._targets and self._targets[key].is_alive():
                raise TargetError(
                    f"duplicate live target '{target_id}' in scope "
                    f"'{scope}'")
            # Dead record for same key is replaced silently (self-heal).
            self._targets[key] = record
        return record

    def unregister_target(self, target_id: str,
                          scope: str | None = None) -> int:
        """Remove registrations; returns count removed."""
        with self._lock:
            if scope is not None:
                return int(self._targets.pop((scope, target_id), None)
                           is not None)
            keys = [k for k in self._targets if k[1] == target_id]
            for k in keys:
                self._targets.pop(k, None)
            return len(keys)

    # -- queries ----------------------------------------------------------------
    def _iter_matches(self, target_id: str) -> list[TargetRecord]:
        return [r for (s, t), r in self._targets.items()
                if t == target_id]

    def get_target(self, target_id: str,
                   scope: str | None = None) -> TargetRecord | None:
        """Record lookup; ambiguous (multi-scope, no scope) -> None."""
        matches = self._iter_matches(target_id)
        if scope is not None:
            matches = [r for r in matches if r.scope == scope]
        live = [r for r in matches if r.is_alive()]
        if len(live) == 1:
            return live[0]
        if len(live) > 1 and scope is None:
            return None  # ambiguous — never guess
        return live[0] if live else None

    def resolve_target(self, target_id: str,
                       scope: str | None = None) -> Any | None:
        """Return the live widget object, or None when unavailable."""
        record = self.get_target(target_id, scope)
        return record.widget_obj() if record else None

    def find_targets(self, target_id: str) -> list[TargetRecord]:
        return [r for r in self._iter_matches(target_id) if r.is_alive()]

    def get_targets_for_app(self, app_id: str) -> list[TargetRecord]:
        with self._lock:
            return [r for r in self._targets.values()
                    if r.app_id == app_id and r.is_alive()]

    def get_targets_for_scope(self, scope: str) -> list[TargetRecord]:
        with self._lock:
            return [r for (s, _), r in self._targets.items()
                    if s == scope and r.is_alive()]

    def is_target_available(self, target_id: str,
                            scope: str | None = None) -> bool:
        return self.get_target(target_id, scope) is not None

    def clear_scope(self, scope: str) -> int:
        with self._lock:
            keys = [k for k in self._targets if k[0] == scope]
            for k in keys:
                self._targets.pop(k, None)
            return len(keys)

    def all_targets(self) -> list[TargetRecord]:
        with self._lock:
            return [r for r in self._targets.values() if r.is_alive()]


_REGISTRY: TargetRegistry | None = None
_REGISTRY_LOCK = threading.Lock()


def get_registry() -> TargetRegistry:
    global _REGISTRY
    with _REGISTRY_LOCK:
        if _REGISTRY is None:
            _REGISTRY = TargetRegistry()
        return _REGISTRY


def reset_registry_for_tests() -> None:
    global _REGISTRY
    with _REGISTRY_LOCK:
        _REGISTRY = TargetRegistry()
