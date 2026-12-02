"""Recommendation UI Adapter — thin headless bridge between the
RecommendationEngine lifecycle and teacher-facing UI (Fase 2.6).

Responsibilities (and ONLY these):
- expose the controller's open recommendations to a view,
- forward accept/dismiss/show intents to the EXISTING controller API,
- track recommendation events so views can re-render,
- provide presentation-safe metadata (priority level, kind, detail
  summary) WITHOUT leaking fingerprints, internal ids or context
  objects.

Hard rules:
- NO recommendation rules, NO context analysis, NO monitor detection
  or Mathematics Intelligence calls, NO fingerprints, NO environment
  or lifecycle transitions, NO GUI toolkit imports.
- All controller access is defensive: a missing/failed controller
  yields empty results, never a crash.
"""
from __future__ import annotations

import threading
from typing import Any, Callable

try:
    from core.logger import get_logger
    _log = get_logger("lesson_controller.recommendation_adapter")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_controller.recommendation_adapter")


# ---------------------------------------------------------------------------
# Presentation helpers — deterministic, view-agnostic
# ---------------------------------------------------------------------------

def priority_level(priority: int) -> str:
    """Map the numeric priority onto 3 visual levels (no scoreboards)."""
    if priority >= 80:
        return "high"
    if priority >= 30:
        return "normal"
    return "low"


_KIND_LABELS = {
    "environment.presentation": "Presentatie",
    "environment.interactive_board": "Interactief bord",
    "lesson.geometry_workspace": "Les-tip",
    "display.degraded": "Status",
    "math.degraded": "Status",
}


def category_label(rec: Any) -> str:
    """Human-readable category chip for a recommendation."""
    cat = getattr(rec, "category", "") or ""
    rtype = getattr(rec, "type", "") or ""
    if cat == "environment":
        return _KIND_LABELS.get(rtype, "Omgeving")
    if cat == "lesson":
        return "Les-tip"
    return "Status"


def is_informational(rec: Any) -> bool:
    """True when the recommendation needs no teacher consent."""
    return not bool(getattr(rec, "requires_consent", True))


def action_label(rec: Any) -> str:
    """Short verb for the primary button (Dutch, teacher-facing)."""
    rtype = getattr(rec, "type", "") or ""
    if rtype == "environment.presentation":
        return "Naar Presentatie"
    if rtype == "environment.interactive_board":
        return "Naar Bord"
    return "Accepteren"


# Teacher-facing Dutch labels for raw context enum values — used by
# detail views so internals never leak into the UI (Fase 2.10).
_RELIABILITY_LABELS = {
    "reliable": "betrouwbaar", "partial": "gedeeltelijk",
    "degraded": "beperkt", "unknown": "onbekend",
}
_MODE_LABELS = {
    "idle": "inactief", "preparing": "voorbereiding",
    "active": "actief", "paused": "gepauzeerd",
    "ending": "afronden",
}
_ENV_LABELS = {
    "laptop": "laptop", "presentation": "presentatie",
    "interactive_board": "bord", "unknown": "onbekend",
}


def reliability_label(value: Any) -> str:
    return _RELIABILITY_LABELS.get(str(value or ""),
                                   str(value or "onbekend"))


def lesson_mode_label(value: Any) -> str:
    return _MODE_LABELS.get(str(value or ""), str(value or "?"))


def environment_label(value: Any) -> str:
    return _ENV_LABELS.get(str(value or ""), str(value or "?"))


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------

class RecommendationUiAdapter:
    """Headless adapter owned by a UI surface (panel, future widgets).

    ``controller`` is injectable for tests; defaults to the process
    singleton. ``schedule`` marshals callbacks onto the UI thread —
    default is immediate invocation (safe for headless tests); a Tk
    surface should pass ``lambda fn: root.after(0, fn)``.
    """

    def __init__(self, controller: Any = None, *,
                 subscribe: bool = True,
                 schedule: Callable[[Callable[[], None]], None]
                 | None = None) -> None:
        self._controller = controller
        self._schedule = schedule or (lambda fn: fn())
        self._lock = threading.RLock()
        self._subs: list[Any] = []
        self._items: list[Any] = []
        self._listeners: list[Callable[[], None]] = []
        self._refresh_pending = False
        self._closed = False
        if subscribe:
            self._subscribe()

    # ---------------------------------------------------------------
    # Controller access (defensive)
    # ---------------------------------------------------------------

    def _ctl(self) -> Any:
        if self._controller is None:
            try:
                from core.lesson_controller.state import get_controller
                self._controller = get_controller()
            except Exception:
                return None
        return self._controller

    # ---------------------------------------------------------------
    # Reads
    # ---------------------------------------------------------------

    def items(self) -> list[Any]:
        """Current open recommendations, priority order (engine-sorted)."""
        with self._lock:
            return list(self._items)

    def details(self, recommendation_id: str) -> dict[str, Any] | None:
        """Safe detail summary for the detail view.

        Deliberately excludes recommendation_id, fingerprints and raw
        context objects — only teacher-meaningful fields.
        """
        rec = self._find(recommendation_id)
        if rec is None:
            return None
        info = {
            "title": getattr(rec, "title", ""),
            "description": getattr(rec, "description", ""),
            "category": category_label(rec),
            "kind": ("informational" if is_informational(rec)
                     else "actionable"),
            "priority_level": priority_level(
                int(getattr(rec, "priority", 50) or 50)),
            "confidence": getattr(rec, "confidence", "low"),
        }
        # Context reliability hints — read-only, compact.
        try:
            ctl = self._ctl()
            combined = ctl.combined_context() if ctl else None
            if combined is not None:
                info["lesson_mode"] = getattr(
                    combined, "lesson_mode", None)
                info["environment_mode"] = getattr(
                    combined, "environment_mode", None)
                info["display_reliability"] = getattr(
                    combined, "display_reliability", None)
                info["math_reliability"] = getattr(
                    combined, "math_reliability", None)
                info["topic"] = getattr(combined, "topic", None)
        except Exception:
            pass
        return info

    def priority_level_for(self, rec: Any) -> str:
        return priority_level(int(getattr(rec, "priority", 50) or 50))

    # ---------------------------------------------------------------
    # Writes — forward to the EXISTING controller API only
    # ---------------------------------------------------------------

    def refresh(self) -> list[Any]:
        """Re-evaluate via the controller and sync the item cache."""
        if self._closed:
            return self.items()
        ctl = self._ctl()
        if ctl is None:
            return []
        try:
            recs = ctl.recommendations()
        except Exception as exc:
            _log.debug("recommendations() failed: %s", exc)
            return self.items()
        if not isinstance(recs, (list, tuple)):
            return self.items()
        with self._lock:
            self._items = list(recs)
        self._notify()
        return self.items()

    def accept(self, recommendation_id: str) -> Any | None:
        """Record teacher consent — NEVER executes the suggestion."""
        ctl = self._ctl()
        if ctl is None:
            return None
        try:
            rec = ctl.respond_to_recommendation(
                recommendation_id, accepted=True)
        except Exception as exc:
            _log.debug("accept failed: %s", exc)
            return None
        self.refresh()
        return rec

    def dismiss(self, recommendation_id: str) -> Any | None:
        """Record teacher dismissal (fingerprint suppression intact)."""
        ctl = self._ctl()
        if ctl is None:
            return None
        try:
            rec = ctl.respond_to_recommendation(
                recommendation_id, accepted=False)
        except Exception as exc:
            _log.debug("dismiss failed: %s", exc)
            return None
        self.refresh()
        return rec

    def mark_shown(self, recommendation_id: str) -> bool:
        ctl = self._ctl()
        if ctl is None:
            return False
        try:
            return bool(ctl.mark_recommendation_shown(
                recommendation_id))
        except Exception:
            return False

    # ---------------------------------------------------------------
    # Events — re-render triggers, no rule evaluation here
    # ---------------------------------------------------------------

    _WATCH_EVENTS = (
        "lesson.recommendation.created",
        "lesson.recommendation.expired",
        "lesson.recommendation.dismissed",
        "lesson.recommendation.accepted",
        # Context/lifecycle changes → re-evaluate recommendations.
        "lesson.display_context.changed",
        "lesson.math_context.changed",
        "lesson.combined_context.changed",
        "lesson.mode.changed",
        "lesson.environment.changed",
    )

    def _subscribe(self) -> None:
        try:
            from core.event_bus import event_bus
            from core.event_catalog import LessonEvents
        except Exception:
            return
        names = {
            "lesson.recommendation.created":
                LessonEvents.RECOMMENDATION_CREATED,
            "lesson.recommendation.expired":
                LessonEvents.RECOMMENDATION_EXPIRED,
            "lesson.recommendation.dismissed":
                LessonEvents.RECOMMENDATION_DISMISSED,
            "lesson.recommendation.accepted":
                LessonEvents.RECOMMENDATION_ACCEPTED,
            "lesson.display_context.changed":
                LessonEvents.DISPLAY_CONTEXT_CHANGED,
            "lesson.math_context.changed":
                LessonEvents.MATH_CONTEXT_CHANGED,
            "lesson.combined_context.changed":
                LessonEvents.COMBINED_CONTEXT_CHANGED,
            "lesson.mode.changed": LessonEvents.MODE_CHANGED,
            "lesson.environment.changed":
                LessonEvents.ENVIRONMENT_CHANGED,
        }
        for key in self._WATCH_EVENTS:
            try:
                self._subs.append(event_bus.subscribe(
                    names[key], self._on_event))
            except Exception:
                pass

    def _on_event(self, event) -> None:
        if self._closed:
            return
        # Coalesce bursts: one scheduled refresh per batch.
        with self._lock:
            if self._refresh_pending:
                return
            self._refresh_pending = True
        try:
            self._schedule(self._do_refresh)
        except Exception:
            with self._lock:
                self._refresh_pending = False

    def _do_refresh(self) -> None:
        with self._lock:
            self._refresh_pending = False
        if self._closed:
            return
        self.refresh()

    # ---------------------------------------------------------------
    # Listener + lifecycle
    # ---------------------------------------------------------------

    def context_summary(self) -> dict[str, Any] | None:
        """Compact lesson/environment status for workspace headers.

        Read-only projection of the combined context — no fingerprints,
        ids or raw context objects. ``None`` when unavailable.
        """
        try:
            ctl = self._ctl()
            combined = ctl.combined_context() if ctl else None
            if combined is None:
                return None
            return {
                "lesson_mode": getattr(combined, "lesson_mode", None),
                "environment_mode": getattr(
                    combined, "environment_mode", None),
                "display_reliability": getattr(
                    combined, "display_reliability", None),
                "math_reliability": getattr(
                    combined, "math_reliability", None),
                "topic": getattr(combined, "topic", None),
            }
        except Exception:
            return None

    def set_change_listener(
            self, listener: Callable[[], None] | None) -> None:
        """Replace ALL listeners (single-surface convenience)."""
        self._listeners = ([listener] if listener is not None
                           else [])

    def add_change_listener(
            self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register an additional UI callback; returns an unsubscribe
        callable. Multiple surfaces (panel, workspace) share one
        adapter — each keeps its own listener."""
        if listener is None or listener in self._listeners:
            return lambda: None
        self._listeners.append(listener)

        def _remove() -> None:
            try:
                self._listeners.remove(listener)
            except ValueError:
                pass
        return _remove

    def _notify(self) -> None:
        for listener in list(self._listeners):
            try:
                self._schedule(listener)
            except Exception:
                pass

    def _find(self, recommendation_id: str) -> Any | None:
        with self._lock:
            for rec in self._items:
                if getattr(rec, "recommendation_id", None) == \
                        recommendation_id:
                    return rec
        return None

    def shutdown(self) -> None:
        """Unsubscribe all events; further events are ignored."""
        self._closed = True
        try:
            from core.event_bus import event_bus
            for sub in self._subs:
                event_bus.unsubscribe(sub)
        except Exception:
            pass
        self._subs.clear()
        with self._lock:
            self._items = []

    @property
    def closed(self) -> bool:
        return self._closed


# ---------------------------------------------------------------------------
# Shared adapter — ONE view-sync cache for ALL recommendation surfaces.
# The LessonController/engine remains the single source of truth; this
# adapter only mirrors open items + forwards intents. Multiple UIs
# (desktop pill, Teacher Workspace) attach listeners to the same
# instance so accept/dismiss/expire stay consistent everywhere.
# ---------------------------------------------------------------------------

_SHARED: "RecommendationUiAdapter | None" = None
_SHARED_LOCK = threading.Lock()


def get_shared_adapter(
        schedule: Callable[[Callable[[], None]], None] | None = None,
        controller: Any = None,
        ) -> "RecommendationUiAdapter":
    """Process-wide adapter bound to the controller singleton.

    ``schedule``/``controller`` are only used when the shared instance
    is first created; later callers keep the original bindings.
    ``controller`` exists for tests — production callers omit it.
    """
    global _SHARED
    with _SHARED_LOCK:
        if _SHARED is None or _SHARED.closed:
            _SHARED = RecommendationUiAdapter(
                controller=controller, schedule=schedule)
        return _SHARED


def shutdown_shared_adapter() -> None:
    """Shut the shared adapter down (app shutdown path)."""
    global _SHARED
    with _SHARED_LOCK:
        if _SHARED is not None:
            try:
                _SHARED.shutdown()
            except Exception:
                pass
            _SHARED = None


__all__ = [
    "RecommendationUiAdapter", "get_shared_adapter",
    "shutdown_shared_adapter",
    "priority_level", "category_label", "is_informational",
    "action_label", "reliability_label", "lesson_mode_label",
    "environment_label",
]
