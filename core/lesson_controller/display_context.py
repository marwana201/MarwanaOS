"""Display Context — read-only environment intelligence (Fase 2.2).

Bridges Display Guard's *observations* into the Lesson Controller.
This module never detects on its own schedule: it consumes settled
``display.*`` EventBus events as *signals* and re-reads the
authoritative state via ``detector.detect()``. It owns no polling
thread, no second detector and no second EventBus.

Fail-safe contract: a detection failure NEVER clears the last known
good context — it degrades ``reliability`` instead. An unreliable
monitor classification is never upgraded into a "projector" or
"interactive board" claim.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

from core.display_guard.models import (
    DetectionConfidence,
    DeviceClass,
    DisplayTopology,
    MonitorInfo,
)

try:
    from core.logger import get_logger
    _log = get_logger("lesson_controller.display_context")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_controller.display_context")


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DisplayReliability(str, Enum):
    """How much the current DisplayContext can be trusted.

    - UNKNOWN:  no successful detection has ever completed.
    - DEGRADED: the latest detection attempt failed; last-known data
      is retained but flagged.
    - PARTIAL:  detection succeeded but enrichment is incomplete
      (GDI-only source, CCD mapping gaps, or recorded errors).
    - RELIABLE: full detection path succeeded without errors.
    """

    RELIABLE = "reliable"
    PARTIAL = "partial"
    DEGRADED = "degraded"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class DisplayContext:
    """What the lesson environment *probably* looks like right now.

    Distinctions that matter (never conflated):
    - ``monitor_count``: screens Windows/GDI reports.
    - ``external_available``: at least one monitor classified
      external/projector/interactive with usable confidence.
    - ``projector_likely`` / ``interactive_board_likely``: explicit
      classification hits only — a second monitor is NOT automatically
      a projector, an unknown monitor is NOT automatically a board.
    """

    monitor_count: int = 0
    gdi_count: int = 0
    ccd_stats: dict[str, int] = field(default_factory=dict)

    external_available: bool = False
    projector_likely: bool = False
    interactive_board_likely: bool = False

    primary_monitor: MonitorInfo | None = None
    work_areas: dict[str, tuple[int, int, int, int]] = field(
        default_factory=dict)
    monitor_classifications: dict[str, str] = field(default_factory=dict)

    topology_kind: str | None = None
    detection_source: str | None = None
    errors: tuple[str, ...] = ()

    reliability: DisplayReliability = DisplayReliability.UNKNOWN
    confidence: DetectionConfidence = DetectionConfidence.UNKNOWN

    last_change_at: str | None = None
    detected_at: str = ""
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "monitor_count": self.monitor_count,
            "gdi_count": self.gdi_count,
            "ccd_stats": dict(self.ccd_stats),
            "external_available": self.external_available,
            "projector_likely": self.projector_likely,
            "interactive_board_likely": self.interactive_board_likely,
            "primary_monitor": (
                self.primary_monitor.name
                if self.primary_monitor else None),
            "work_areas": {k: list(v) for k, v in
                           self.work_areas.items()},
            "monitor_classifications": dict(self.monitor_classifications),
            "topology_kind": self.topology_kind,
            "detection_source": self.detection_source,
            "errors": list(self.errors),
            "reliability": self.reliability.value,
            "confidence": self.confidence.value,
            "last_change_at": self.last_change_at,
            "detected_at": self.detected_at,
            "last_error": self.last_error,
        }


# ---------------------------------------------------------------------------
# Context construction — pure function, independently testable
# ---------------------------------------------------------------------------

def _worst_confidence(monitors: tuple[MonitorInfo, ...]
                      ) -> DetectionConfidence:
    if not monitors:
        return DetectionConfidence.UNKNOWN
    order = [DetectionConfidence.HIGH, DetectionConfidence.MEDIUM,
             DetectionConfidence.LOW, DetectionConfidence.UNKNOWN]
    return max((m.identity.confidence for m in monitors),
               key=lambda c: order.index(c))


def _reliability_for(topology: DisplayTopology) -> DisplayReliability:
    """Map a successful detection to a reliability level."""
    stats = topology.stats or {}
    gdi = stats.get("gdi_monitor_count", topology.count)
    ccd_mapped = stats.get("ccd_mapped_count", gdi)
    if topology.detection_source == "gdi" or (
            gdi and ccd_mapped < gdi) or topology.errors:
        return DisplayReliability.PARTIAL
    return DisplayReliability.RELIABLE


def context_from_topology(
        topology: DisplayTopology | None,
        *, reliability: DisplayReliability | None = None,
        last_change_at: str | None = None,
        last_error: str | None = None) -> DisplayContext:
    """Build a DisplayContext from a DisplayTopology (or empty)."""
    if topology is None:
        return DisplayContext(
            reliability=DisplayReliability.DEGRADED
            if last_error else DisplayReliability.UNKNOWN,
            last_change_at=last_change_at,
            last_error=last_error,
        )

    monitors = topology.monitors
    stats = dict(topology.stats or {})

    classifications: dict[str, str] = {}
    work_areas: dict[str, tuple[int, int, int, int]] = {}
    external = projector = interactive = False

    for m in monitors:
        key = m.device_path or m.name
        classifications[key] = m.classification.value
        if (m.work_width and m.work_height
                and m.work_left is not None and m.work_top is not None):
            work_areas[key] = (m.work_left, m.work_top,
                               m.work_width, m.work_height)
        cls = m.classification
        conf = m.classification_confidence
        # LOW-confidence classifications count for "external exists"
        # but the stricter projector/board claims require MEDIUM+.
        if cls in (DeviceClass.EXTERNAL, DeviceClass.PROJECTOR,
                   DeviceClass.INTERACTIVE_DISPLAY) and conf != (
                DetectionConfidence.UNKNOWN):
            external = True
        if cls == DeviceClass.PROJECTOR and conf in (
                DetectionConfidence.HIGH, DetectionConfidence.MEDIUM):
            projector = True
        if cls == DeviceClass.INTERACTIVE_DISPLAY and conf in (
                DetectionConfidence.HIGH, DetectionConfidence.MEDIUM):
            interactive = True

    return DisplayContext(
        monitor_count=topology.count,
        gdi_count=stats.get("gdi_monitor_count", topology.count),
        ccd_stats=stats,
        external_available=external,
        projector_likely=projector,
        interactive_board_likely=interactive,
        primary_monitor=topology.primary,
        work_areas=work_areas,
        monitor_classifications=classifications,
        topology_kind=(topology.topology_kind.value
                       if topology.topology_kind else None),
        detection_source=topology.detection_source,
        errors=tuple(topology.errors or ()),
        reliability=(reliability if reliability is not None
                     else _reliability_for(topology)),
        confidence=_worst_confidence(monitors),
        last_change_at=last_change_at or topology.detected_at or None,
        detected_at=topology.detected_at or "",
        last_error=last_error,
    )


# ---------------------------------------------------------------------------
# Adapter — consumes display.* events, re-reads detector on signals
# ---------------------------------------------------------------------------

_REFRESH_EVENTS = (
    "display.connected",
    "display.disconnected",
    "display.topology.changed",
    "display.primary.changed",
    "display.detection.recovered",
)
_FAILURE_EVENTS = ("display.detection.failed",)

MIN_REFRESH_INTERVAL = 0.4   # seconds — coalesces event bursts


class DisplayContextAdapter:
    """Keeps a current DisplayContext in sync with Display Guard.

    ``detect_fn`` is injectable for tests. ``subscribe=False`` skips
    EventBus wiring (fully manual ``refresh()`` mode).
    """

    def __init__(self, *,
                 detect_fn: Callable[[], DisplayTopology] | None = None,
                 subscribe: bool = True,
                 min_refresh_interval: float = MIN_REFRESH_INTERVAL):
        self._detect = detect_fn
        self._min_interval = min_refresh_interval
        self._lock = threading.RLock()
        self._subscriptions: list[Any] = []
        self._topology: DisplayTopology | None = None
        self._context = DisplayContext()
        self._last_change_at: str | None = None
        self._last_error: str | None = None
        self._last_refresh = 0.0
        self._refresh_pending = False
        self._pending_thread: threading.Thread | None = None
        self._closed = False
        self._refresh_lock = threading.Lock()

        if subscribe:
            self._subscribe_events()
            # Fase 2/beta.6: production adapters must not sit on
            # UNKNOWN forever — kick a one-shot baseline detection
            # off the caller's thread. subscribe=False stays fully
            # manual (tests drive refresh() themselves).
            self._start_initial_refresh()

    # ---------------------------------------------------------------
    # EventBus wiring
    # ---------------------------------------------------------------

    def _subscribe_events(self) -> None:
        try:
            from core.event_bus import event_bus
        except Exception:
            return
        for name in _REFRESH_EVENTS:
            self._subscriptions.append(event_bus.subscribe(
                name, self._on_refresh_signal))
        for name in _FAILURE_EVENTS:
            self._subscriptions.append(event_bus.subscribe(
                name, self._on_failure_signal))

    def _unsubscribe_events(self) -> None:
        try:
            from core.event_bus import event_bus
            for sub in self._subscriptions:
                event_bus.unsubscribe(sub)
        except Exception:
            pass
        self._subscriptions.clear()

    # ---------------------------------------------------------------
    # Event handlers (called on EventBus threads)
    # ---------------------------------------------------------------

    def _on_refresh_signal(self, event) -> None:
        """A settled display change was reported — re-detect, coalesced."""
        if self._closed:
            return
        ts = getattr(event, "timestamp", None)
        if ts:
            self._last_change_at = ts
        self.request_refresh()

    def _on_failure_signal(self, event) -> None:
        """Detection failed upstream — degrade, keep last good data."""
        if self._closed:
            return
        error = str((getattr(event, "data", None) or {}).get(
            "error", "detection failed"))[:300]
        with self._lock:
            self._last_error = error
            # Preserve topology; only reliability degrades.
            self._context = context_from_topology(
                self._topology,
                reliability=DisplayReliability.DEGRADED,
                last_change_at=self._last_change_at,
                last_error=error)
        self._publish_context_changed()

    # ---------------------------------------------------------------
    # Refresh (coalesced, off any caller's critical path)
    # ---------------------------------------------------------------

    def request_refresh(self) -> None:
        """Schedule a re-detection, coalescing bursts into one call."""
        now = time.monotonic()
        do_inline = False
        with self._lock:
            if self._closed:
                return
            elapsed = now - self._last_refresh
            if elapsed >= self._min_interval and not self._refresh_pending:
                self._last_refresh = now
                do_inline = True
            else:
                # Too soon — mark pending; a single worker performs
                # the deferred refresh once the interval has elapsed.
                self._refresh_pending = True
        # _do_refresh is NEVER called while holding self._lock: it
        # takes _refresh_lock then self._lock — calling it under
        # self._lock would invert the order vs worker threads.
        if do_inline:
            self._do_refresh()
        else:
            self._ensure_pending_worker()

    def schedule_refresh(self) -> None:
        """Force a DEFERRED re-detection — never blocks the caller.

        Used at lesson start so lifecycle transitions stay
        non-blocking while still picking up the freshest topology.
        """
        with self._lock:
            if self._closed:
                return
            self._refresh_pending = True
        self._ensure_pending_worker()

    def _start_initial_refresh(self) -> None:
        """One-shot baseline detect on a daemon thread (non-blocking)."""
        def _run() -> None:
            try:
                self._do_refresh()
            except Exception as exc:
                _log.debug("initial display detect failed: %s", exc)
        threading.Thread(
            target=_run, name="lesson-display-initial-detect",
            daemon=True).start()

    def _ensure_pending_worker(self) -> None:
        t = self._pending_thread
        if t is None or not t.is_alive():
            self._pending_thread = threading.Thread(
                target=self._deferred_refresh,
                name="lesson-display-context-refresh",
                daemon=True)
            self._pending_thread.start()

    def _deferred_refresh(self) -> None:
        try:
            wait = self._min_interval - (
                time.monotonic() - self._last_refresh)
            if wait > 0:
                time.sleep(wait)
            with self._lock:
                self._refresh_pending = False
            self._do_refresh()
        except Exception as exc:
            _log.debug("deferred refresh failed: %s", exc)

    def refresh(self) -> DisplayContext:
        """Synchronous authoritative refresh (manual/API path)."""
        return self._do_refresh()

    def _detect_topology(self) -> DisplayTopology:
        if self._detect is None:
            from core.display_guard import detector
            return detector.detect()
        return self._detect()

    def _do_refresh(self) -> DisplayContext:
        """Run detect() and rebuild context. Never raises.

        Serialized via ``_refresh_lock`` so concurrent triggers
        (initial detect, events, manual refresh, lesson start) can
        never run two detections at once; a closed adapter is a no-op.
        """
        if self._closed:
            return self.context()
        with self._refresh_lock:
            if self._closed:
                return self.context()
            self._last_refresh = time.monotonic()
            try:
                topology = self._detect_topology()
            except Exception as exc:
                _log.debug("display detect failed: %s", exc)
                with self._lock:
                    self._last_error = str(exc)[:300]
                    self._context = context_from_topology(
                        self._topology,
                        reliability=DisplayReliability.DEGRADED,
                        last_change_at=self._last_change_at,
                        last_error=self._last_error)
                self._publish_context_changed()
                return self.context()

            with self._lock:
                self._topology = topology
                self._last_error = None
                self._context = context_from_topology(
                    topology,
                    last_change_at=self._last_change_at,
                    last_error=None)
                # A successful detect clears the degraded flag implicitly:
                # reliability is recomputed from the fresh topology.
                ctx = self._context
            self._publish_context_changed()
            return ctx

    # ---------------------------------------------------------------
    # Reads + lifecycle
    # ---------------------------------------------------------------

    def context(self) -> DisplayContext:
        """Current cached context (may be UNKNOWN before first refresh)."""
        with self._lock:
            return self._context

    @property
    def has_detected(self) -> bool:
        with self._lock:
            return self._topology is not None

    def _publish_context_changed(self) -> None:
        try:
            from core.event_catalog import LessonEvents
            from core.event_bus import event_bus
            ctx = self.context()
            event_bus.publish(
                LessonEvents.DISPLAY_CONTEXT_CHANGED,
                data={
                    "monitor_count": ctx.monitor_count,
                    "external_available": ctx.external_available,
                    "interactive_board_likely":
                        ctx.interactive_board_likely,
                    "projector_likely": ctx.projector_likely,
                    "reliability": ctx.reliability.value,
                    "confidence": ctx.confidence.value,
                    "at": _utcnow(),
                },
                publisher="lesson_controller.display_context")
        except Exception:
            pass

    def shutdown(self) -> None:
        """Unsubscribe all display events; stop pending refreshes."""
        with self._lock:
            self._closed = True
        self._unsubscribe_events()
