"""Display Guard event publishers on the central EventBus.

Fase 1.2A: event names live in ``core.event_catalog.DisplayEvents``.
Payloads are structured hints — consumers should re-run
``detector.detect()`` for authoritative state. Every event describes an
*observed* fact; none imply a display setting was changed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from core.event_catalog import DisplayEvents

PUBLISHER = "display_guard"


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _publish(name: str, data: dict[str, Any]) -> None:
    try:
        from core.event_bus import event_bus
        # EventBus adds its own event_id/timestamp; we still include
        # domain fields consumers need without duplicating the envelope.
        event_bus.publish(name, data=data, publisher=PUBLISHER)
    except Exception:
        # EventBus is best-effort infrastructure; detection must never
        # fail because publishing did.
        pass


def _monitor_ref(monitor: Any) -> dict[str, Any]:
    """Compact monitor reference — never a huge payload."""
    if monitor is None:
        return {}
    return {
        "name": getattr(monitor, "name", None),
        "device_path": getattr(monitor, "device_path", None),
        "is_primary": bool(getattr(monitor, "is_primary", False)),
        "identity_confidence": getattr(
            getattr(monitor, "identity", None), "confidence", None
        ).value if getattr(monitor, "identity", None) else None,
        "hardware_key": getattr(
            getattr(monitor, "identity", None), "hardware_key", None),
    }


def publish_topology_changed(old_fingerprint: str, new_fingerprint: str,
                             added: int, removed: int,
                             primary_changed: bool,
                             topology: Any = None) -> None:
    """Publish the settled topology change + derived sub-events."""
    topo_dict = topology.to_dict() if hasattr(topology, "to_dict") else {}
    primary = getattr(topology, "primary", None) if topology else None

    _publish(DisplayEvents.TOPOLOGY_CHANGED, {
        "old_fingerprint": old_fingerprint,
        "new_fingerprint": new_fingerprint,
        "added": added,
        "removed": removed,
        "primary_changed": primary_changed,
        "monitor_count": getattr(topology, "count", None),
        "topology_kind": getattr(
            getattr(topology, "topology_kind", None), "value", None),
        "detection_source": getattr(topology, "detection_source", None),
        "primary": _monitor_ref(primary),
        "stats": dict(getattr(topology, "stats", {}) or {}),
        "at": _utcnow(),
    })
    if added:
        _publish(DisplayEvents.CONNECTED, {
            "count_delta": added,
            "monitor_count": getattr(topology, "count", None),
            "at": _utcnow(),
        })
    if removed:
        _publish(DisplayEvents.DISCONNECTED, {
            "count_delta": removed,
            "monitor_count": getattr(topology, "count", None),
            "at": _utcnow(),
        })
    if primary_changed:
        _publish(DisplayEvents.PRIMARY_CHANGED, {
            "primary": _monitor_ref(primary),
            "at": _utcnow(),
        })


def publish_detection_failed(error: str) -> None:
    _publish(DisplayEvents.DETECTION_FAILED, {
        "error": str(error)[:500],
        "at": _utcnow(),
    })


def publish_detection_recovered() -> None:
    """Detection succeeded again after a previous failure."""
    _publish(DisplayEvents.DETECTION_RECOVERED, {"at": _utcnow()})


def publish_snapshot_saved(snapshot_id: str, monitor_count: int) -> None:
    _publish(DisplayEvents.SNAPSHOT_SAVED, {
        "snapshot_id": snapshot_id,
        "monitor_count": monitor_count,
        "at": _utcnow(),
    })
