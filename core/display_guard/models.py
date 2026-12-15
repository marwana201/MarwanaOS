"""Data models for the read-only Display Guard engine.

Everything here is a plain dataclass so snapshots serialise cleanly and
tests can build fixtures without touching Windows APIs.

Identity rule (spec §3.2): ``DISPLAY1``-style device names, SourceId and
TargetId are *session-scoped* Windows identifiers — they are never used
as permanent hardware identity. Stable identity comes from EDID
(manufacturer + product + serial) when available.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any

SCHEMA_VERSION = 1


class DetectionConfidence(str, Enum):
    """How trustworthy a piece of detected information is."""

    HIGH = "high"        # reliable hardware identification (EDID serial)
    MEDIUM = "medium"    # partial hardware identification
    LOW = "low"          # only transient Windows identifiers
    UNKNOWN = "unknown"  # could not be determined reliably


class DeviceClass(str, Enum):
    """Best-effort classification of a display.

    PROJECTOR / INTERACTIVE_DISPLAY are *guesses* with a confidence
    score — Windows has no reliable "is projector" flag.
    """

    INTERNAL = "internal"
    EXTERNAL = "external"
    PROJECTOR = "projector"                # suspected, never certain
    INTERACTIVE_DISPLAY = "interactive"    # suspected digibord
    UNKNOWN = "unknown"


class Availability(str, Enum):
    """Why a field has (no) value — never invent data."""

    VALUE = "value"                # real measured value
    NOT_AVAILABLE = "not_available"  # API does not provide it
    NOT_SUPPORTED = "not_supported"  # driver/session does not support it
    DETECTION_ERROR = "detection_error"


@dataclass(frozen=True)
class DisplayModeInfo:
    """Active display mode for a monitor (physical pixels)."""

    width: int | None = None
    height: int | None = None
    refresh_hz: float | None = None


@dataclass(frozen=True)
class MonitorIdentity:
    """Identity of a physical monitor.

    ``hardware_key`` is the stable cross-session identifier built from
    EDID fields when present, otherwise a composite of transient ids
    marked with the matching confidence level.
    """

    hardware_key: str | None = None
    edid_manufacturer: str | None = None
    edid_product_code: str | None = None
    edid_serial: int | None = None
    monitor_name: str | None = None
    device_path: str | None = None        # \\.\DISPLAYn — session-scoped
    display_index: int | None = None
    source_id: int | None = None          # CCD source id — session-scoped
    target_id: int | None = None          # CCD target id — session-scoped
    output_technology: str | None = None  # e.g. "hdmi", "displayport_external"
    confidence: DetectionConfidence = DetectionConfidence.UNKNOWN

    @property
    def is_stable(self) -> bool:
        """True when the identity survives reconnects (EDID-backed)."""
        return self.confidence == DetectionConfidence.HIGH


@dataclass(frozen=True)
class MonitorInfo:
    """One active monitor as seen by Windows right now."""

    name: str
    device_path: str | None
    is_primary: bool
    left: int
    top: int
    width: int
    height: int
    work_left: int | None = None
    work_top: int | None = None
    work_width: int | None = None
    work_height: int | None = None
    dpi: int | None = None
    mode: DisplayModeInfo = field(default_factory=DisplayModeInfo)
    rotation: int | None = None           # DISPLAYCONFIG_ROTATION value
    scaling: int | None = None
    classification: DeviceClass = DeviceClass.UNKNOWN
    classification_confidence: DetectionConfidence = DetectionConfidence.UNKNOWN
    identity: MonitorIdentity = field(default_factory=MonitorIdentity)
    availability: dict[str, str] = field(default_factory=dict)

    @property
    def resolution(self) -> tuple[int | None, int | None]:
        return (self.mode.width, self.mode.height)

    @property
    def orientation(self) -> str:
        """Landscape/portrait derived from geometry; 'unknown' if unsure."""
        if self.mode.width and self.mode.height:
            return "portrait" if self.mode.height > self.mode.width else "landscape"
        if self.height > self.width:
            return "portrait"
        return "landscape" if self.width else "unknown"

    @property
    def refresh_rate_hz(self) -> float | None:
        return self.mode.refresh_hz

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TopologyKind(str, Enum):
    INTERNAL = "internal"      # DISPLAYCONFIG_TOPOLOGY_INTERNAL
    CLONE = "clone"
    EXTEND = "extend"
    EXTERNAL = "external"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class DisplayTopology:
    """Snapshot of the whole display configuration at detection time."""

    monitors: tuple[MonitorInfo, ...]
    topology_kind: TopologyKind = TopologyKind.UNKNOWN
    detected_at: str = ""
    detection_source: str = "unknown"   # "ccd+gdi" | "gdi" | "error"
    errors: tuple[str, ...] = ()
    # Distinct counts — they need not be equal (spec §3.B).
    # gdi_monitor_count: monitors Windows/GDI reports on screen.
    # ccd_path_count: active CCD paths returned by QueryDisplayConfig.
    # ccd_target_count: distinct available CCD targets.
    stats: dict[str, int] = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.monitors)

    @property
    def primary(self) -> MonitorInfo | None:
        for monitor in self.monitors:
            if monitor.is_primary:
                return monitor
        return self.monitors[0] if self.monitors else None

    @property
    def fingerprint(self) -> str:
        """Stable signature for change detection (order-independent)."""
        parts = []
        for m in sorted(self.monitors, key=lambda x: x.device_path or x.name):
            ident = m.identity
            key = ident.hardware_key or ident.device_path or m.name
            parts.append(
                f"{key}|{m.left},{m.top},{m.width}x{m.height}|"
                f"{m.work_left},{m.work_top},"
                f"{m.work_width}x{m.work_height}|"
                f"{m.mode.width}x{m.mode.height}@{m.mode.refresh_hz}|"
                f"{int(m.is_primary)}"
            )
        kind = self.topology_kind.value
        return f"{kind}#{'~'.join(parts)}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "monitors": [m.to_dict() for m in self.monitors],
            "topology_kind": self.topology_kind.value,
            "detected_at": self.detected_at,
            "detection_source": self.detection_source,
            "errors": list(self.errors),
            "stats": dict(self.stats),
            "count": self.count,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True)
class DisplaySnapshot:
    """Persisted record of an observed display situation.

    A snapshot is *evidence*, never an instruction — it records what
    Windows reported, it cannot and must not be replayed as a command.
    """

    snapshot_id: str
    schema_version: int
    created_at: str
    topology: DisplayTopology
    primary_key: str | None = None
    overall_confidence: DetectionConfidence = DetectionConfidence.UNKNOWN

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "schema_version": self.schema_version,
            "created_at": self.created_at,
            "topology": self.topology.to_dict(),
            "primary_key": self.primary_key,
            "overall_confidence": self.overall_confidence.value,
        }
