"""Safe persistence for display topology snapshots.

Storage layout under ``APP_DATA_DIR/display_guard/``::

    snapshots/latest.json      newest snapshot (atomic write)
    snapshots/history/<id>.json  bounded ring of recent snapshots
    recovery.json              recovery state (see recovery_manager)
    metadata.json              engine metadata (schema, last change)

A snapshot records what Windows *reported* — it is evidence, never a
command. Nothing here modifies display settings.
"""
from __future__ import annotations

import enum
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.display_guard.models import (
    SCHEMA_VERSION,
    DetectionConfidence,
    DisplaySnapshot,
    DisplayTopology,
    TopologyKind,
)
from core.storage import atomic_write, read_json, write_json

try:
    from core.logger import get_logger
    _log = get_logger("display_guard.snapshot")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("display_guard.snapshot")

HISTORY_LIMIT = 20


class SaveStatus(enum.IntEnum):
    """Outcome of ``save_snapshot`` — three explicit states (Fase 3).

    IntEnum so legacy ``if save_snapshot(...)`` / ``assertTrue(...)``
    callers keep working: FAILED is falsy, FULL and PARTIAL truthy.
    """

    FAILED = 0    # latest.json could not be written — nothing persisted
    PARTIAL = 1   # latest.json written, history append/prune failed
    FULL = 2      # latest.json + history written and pruned


def _base_dir() -> Path:
    from core.config import data_root
    return Path(data_root()) / "display_guard"


def snapshots_dir() -> Path:
    return _base_dir() / "snapshots"


def history_dir() -> Path:
    return snapshots_dir() / "history"


def latest_path() -> Path:
    return snapshots_dir() / "latest.json"


def recovery_path() -> Path:
    return _base_dir() / "recovery.json"


def metadata_path() -> Path:
    return _base_dir() / "metadata.json"


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _overall_confidence(topology: DisplayTopology) -> DetectionConfidence:
    """Lowest confidence among monitor identities, capped at MEDIUM
    when any monitor lacks stable (EDID) identity."""
    if not topology.monitors:
        return DetectionConfidence.UNKNOWN
    levels = [m.identity.confidence for m in topology.monitors]
    order = [DetectionConfidence.HIGH, DetectionConfidence.MEDIUM,
             DetectionConfidence.LOW, DetectionConfidence.UNKNOWN]
    worst = max(levels, key=lambda c: order.index(c))
    return worst


def create_snapshot(topology: DisplayTopology) -> DisplaySnapshot:
    """Build a DisplaySnapshot from a detected topology."""
    primary = topology.primary
    primary_key = primary.identity.hardware_key if primary else None
    return DisplaySnapshot(
        snapshot_id=uuid.uuid4().hex[:12],
        schema_version=SCHEMA_VERSION,
        created_at=_utcnow(),
        topology=topology,
        primary_key=primary_key,
        overall_confidence=_overall_confidence(topology),
    )


def snapshot_is_valid(data: Any) -> bool:
    """Structural validation of a decoded snapshot dict."""
    if not isinstance(data, dict):
        return False
    if data.get("schema_version") != SCHEMA_VERSION:
        return False
    if not data.get("snapshot_id") or not data.get("created_at"):
        return False
    topo = data.get("topology")
    if not isinstance(topo, dict) or "monitors" not in topo:
        return False
    return isinstance(topo.get("monitors"), list)


def save_snapshot(snapshot: DisplaySnapshot,
                  history_limit: int | None = None) -> SaveStatus:
    """Persist latest.json + append to bounded history. Atomic writes.

    Returns a ``SaveStatus``: ``latest.json`` is the authoritative
    record consumers read; the history ring is archival. A history
    failure therefore yields PARTIAL, not FAILED — the newest snapshot
    is still usable. FAILED means latest.json itself could not be
    written (permissions, disk full, ...).
    """
    payload = snapshot.to_dict()
    try:
        if not write_json(latest_path(), payload):
            return SaveStatus.FAILED
    except OSError as exc:
        _log.warning("latest snapshot write failed: %s", exc)
        return SaveStatus.FAILED

    full = True
    try:
        hist = history_dir()
        hist.mkdir(parents=True, exist_ok=True)
        target = hist / f"{snapshot.snapshot_id}.json"
        if not write_json(target, payload):
            _log.warning("history write failed for %s", target)
            full = False
    except OSError as exc:
        _log.warning("history write failed: %s", exc)
        full = False

    _prune_history(history_limit)
    return SaveStatus.FULL if full else SaveStatus.PARTIAL


def _prune_history(history_limit: int | None = None) -> None:
    """Keep at most ``history_limit`` history files (oldest first)."""
    limit = history_limit if history_limit and history_limit > 0 else HISTORY_LIMIT
    try:
        files = sorted(history_dir().glob("*.json"),
                       key=lambda p: p.stat().st_mtime)
        for stale in files[:-limit]:
            try:
                stale.unlink(missing_ok=True)
            except OSError:
                pass
    except OSError as exc:
        _log.debug("history prune failed: %s", exc)


def latest_summary() -> dict[str, Any] | None:
    """Lightweight metadata of latest.json without full decode."""
    data = read_json(latest_path())
    if not isinstance(data, dict):
        return None
    return {
        "snapshot_id": data.get("snapshot_id"),
        "created_at": data.get("created_at"),
        "count": (data.get("topology") or {}).get("count"),
    }


def _load_snapshot_file(path: Path) -> DisplaySnapshot | None:
    """Read + validate one snapshot file; quarantine when unusable.

    A file that exists but fails validation is moved aside via
    ``quarantine_corrupt`` so corrupt data cannot linger forever and
    mask later writes. Missing files simply return None.
    """
    if not path.is_file():
        return None
    data = read_json(path)
    if not snapshot_is_valid(data):
        _log.warning("snapshot file %s invalid — quarantining", path)
        quarantine_corrupt(path)
        return None
    return _from_dict(data)


def load_latest() -> DisplaySnapshot | None:
    """Load latest.json; returns None on missing/corrupt/unsupported."""
    return _load_snapshot_file(latest_path())


def _created_key(snap_obj: DisplaySnapshot, mtime: float) -> tuple:
    """Sort key: ISO created_at desc, mtime as tiebreak."""
    return (snap_obj.created_at or "", mtime)


def list_history(limit: int | None = None) -> list[DisplaySnapshot]:
    """Return recent snapshots, newest first (created_at order)."""
    limit = limit if limit and limit > 0 else HISTORY_LIMIT
    entries: list[tuple[DisplaySnapshot, float]] = []
    try:
        files = list(history_dir().glob("*.json"))
    except OSError:
        return []
    for path in files:
        snap_obj = _load_snapshot_file(path)
        if snap_obj is None:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = 0.0
        entries.append((snap_obj, mtime))
    entries.sort(key=lambda e: _created_key(e[0], e[1]), reverse=True)
    return [s for s, _ in entries[:limit]]


def _from_dict(data: dict[str, Any]) -> DisplaySnapshot | None:
    """Rebuild a DisplaySnapshot; tolerant of missing optional fields."""
    try:
        topo_dict = data["topology"]
        monitors = []
        for m in topo_dict.get("monitors", []):
            monitors.append(_monitor_from_dict(m))
        topology = DisplayTopology(
            monitors=tuple(monitors),
            topology_kind=_enum_or(topo_dict.get("topology_kind"),
                                   TopologyKind, TopologyKind.UNKNOWN),
            detected_at=topo_dict.get("detected_at", ""),
            detection_source=topo_dict.get("detection_source", "unknown"),
            errors=tuple(topo_dict.get("errors", ())),
            stats=dict(topo_dict.get("stats") or {}),
        )
        return DisplaySnapshot(
            snapshot_id=data["snapshot_id"],
            schema_version=data["schema_version"],
            created_at=data["created_at"],
            topology=topology,
            primary_key=data.get("primary_key"),
            overall_confidence=_enum_or(
                data.get("overall_confidence"), DetectionConfidence,
                DetectionConfidence.UNKNOWN),
        )
    except Exception as exc:  # corrupt payload — never crash callers
        _log.warning("snapshot decode failed: %s", exc)
        return None


def _enum_or(value: Any, enum_cls: type, default: Any) -> Any:
    try:
        return enum_cls(value)
    except (ValueError, TypeError):
        return default


def _monitor_from_dict(m: dict[str, Any]) -> Any:
    from core.display_guard.models import (
        DeviceClass, DisplayModeInfo, MonitorIdentity, MonitorInfo,
    )
    ident = m.get("identity") or {}
    mode = m.get("mode") or {}
    return MonitorInfo(
        name=m.get("name", "Display"),
        device_path=m.get("device_path"),
        is_primary=bool(m.get("is_primary")),
        left=m.get("left", 0), top=m.get("top", 0),
        width=m.get("width", 0), height=m.get("height", 0),
        work_left=m.get("work_left"), work_top=m.get("work_top"),
        work_width=m.get("work_width"), work_height=m.get("work_height"),
        dpi=m.get("dpi"),
        mode=DisplayModeInfo(
            width=mode.get("width"), height=mode.get("height"),
            refresh_hz=mode.get("refresh_hz")),
        rotation=m.get("rotation"), scaling=m.get("scaling"),
        classification=_enum_or(m.get("classification"), DeviceClass,
                                DeviceClass.UNKNOWN),
        classification_confidence=_enum_or(
            m.get("classification_confidence"), DetectionConfidence,
            DetectionConfidence.UNKNOWN),
        identity=MonitorIdentity(
            hardware_key=ident.get("hardware_key"),
            edid_manufacturer=ident.get("edid_manufacturer"),
            edid_product_code=ident.get("edid_product_code"),
            edid_serial=ident.get("edid_serial"),
            monitor_name=ident.get("monitor_name"),
            device_path=ident.get("device_path"),
            display_index=ident.get("display_index"),
            source_id=ident.get("source_id"),
            target_id=ident.get("target_id"),
            output_technology=ident.get("output_technology"),
            confidence=_enum_or(ident.get("confidence"),
                                DetectionConfidence,
                                DetectionConfidence.UNKNOWN),
        ),
        availability=dict(m.get("availability") or {}),
    )


def assess_snapshot(snapshot: DisplaySnapshot | None,
                    live_topology: DisplayTopology | None = None
                    ) -> dict[str, Any]:
    """Classify a snapshot's usability — assessment only, never apply.

    Distinguishes (Fase 3 / Deliverable D):
    - ``valid``     — structurally sound, schema-compatible record
    - ``usable``    — valid AND describes at least one monitor
    - ``restorable``— usable AND every monitor carries geometry plus an
                      addressable identity (hardware_key or device_path)
    - ``stale``     — vs ``live_topology``: "current" | "partial" |
                      "stale" | "unknown" (no live comparison made)

    A snapshot is evidence; nothing here applies or schedules a restore.
    """
    result: dict[str, Any] = {
        "valid": False, "usable": False, "restorable": False,
        "stale": "unknown", "reasons": [],
    }
    if snapshot is None:
        result["reasons"].append("missing_or_corrupt")
        return result
    if getattr(snapshot, "schema_version", None) != SCHEMA_VERSION:
        result["reasons"].append("unsupported_schema")
        return result
    result["valid"] = True

    monitors = list(getattr(snapshot.topology, "monitors", ()) or ())
    if not monitors:
        result["reasons"].append("empty_topology")
        return result
    result["usable"] = True

    restorable = True
    for m in monitors:
        if not (m.width and m.height):
            restorable = False
            result["reasons"].append(f"missing_geometry:{m.name}")
        ident = getattr(m, "identity", None)
        key = (getattr(ident, "hardware_key", None)
               or getattr(m, "device_path", None))
        if not key:
            restorable = False
            result["reasons"].append(f"no_addressable_identity:{m.name}")
    result["restorable"] = restorable

    if live_topology is not None:
        snap_keys = {((m.identity.hardware_key if m.identity else None)
                      or m.device_path or m.name) for m in monitors}
        live_keys = {((m.identity.hardware_key if m.identity else None)
                      or m.device_path or m.name)
                     for m in (live_topology.monitors or ())}
        if not live_keys:
            result["stale"] = "unknown"
        elif snap_keys == live_keys:
            result["stale"] = "current"
        elif snap_keys & live_keys:
            result["stale"] = "partial"
        else:
            result["stale"] = "stale"
    return result


def load_snapshot_by_id(snapshot_id: str) -> DisplaySnapshot | None:
    """Load a specific history snapshot by id."""
    safe = "".join(c for c in snapshot_id if c.isalnum() or c in "-_")
    if not safe:
        return None
    return _load_snapshot_file(history_dir() / f"{safe}.json")


def quarantine_corrupt(path: Path) -> Path | None:
    """Move an unreadable JSON file aside instead of deleting it."""
    try:
        target = Path(path)
        if not target.is_file():
            return None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest = target.with_name(f"{target.stem}.corrupt-{stamp}{target.suffix}")
        target.replace(dest)
        return dest
    except OSError as exc:
        _log.warning("quarantine failed for %s: %s", path, exc)
        return None


def write_metadata(data: dict[str, Any]) -> bool:
    return write_json(metadata_path(), data)


def read_metadata(default: dict[str, Any] | None = None) -> dict[str, Any]:
    data = read_json(metadata_path())
    return data if isinstance(data, dict) else (default or {})
