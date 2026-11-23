"""Base class and common geometric utilities for all whiteboard objects.

Independent of GUI toolkits (Tkinter/CustomTkinter) to allow headless testing,
data validation, and serialization.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import math
from typing import Any
import uuid


def generate_id() -> str:
    """Generate a clean unique hexadecimal identifier."""
    return uuid.uuid4().hex


def rotate_point(x: float, y: float, origin_x: float, origin_y: float, angle_deg: float) -> tuple[float, float]:
    """Rotate point (x, y) around (origin_x, origin_y) by angle_deg degrees."""
    if angle_deg == 0:
        return x, y
    rad = math.radians(angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    dx = x - origin_x
    dy = y - origin_y
    return (
        origin_x + dx * cos_a - dy * sin_a,
        origin_y + dx * sin_a + dy * cos_a,
    )


def point_to_segment_distance_sq(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    """Squared shortest distance from point (px, py) to line segment (x1, y1)-(x2, y2)."""
    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq < 1e-9:
        return (px - x1) ** 2 + (py - y1) ** 2
    # Projection parameter t clamped to [0, 1]
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / seg_len_sq))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return (px - proj_x) ** 2 + (py - proj_y) ** 2


@dataclass
class WhiteboardObject(ABC):
    """Abstract base class for all whiteboard vector and content objects."""

    id: str = field(default_factory=generate_id)
    kind: str = "object"
    stroke: str = "#EAF3F8"
    fill: str = "transparent"
    stroke_width: float = 2.0
    stroke_style: str = "solid"  # "solid", "dashed", "dotted"
    opacity: float = 1.0
    rotation: float = 0.0  # degrees clockwise around center/origin
    z_index: int = 0
    locked: bool = False
    visible: bool = True

    @abstractmethod
    def bounds(self) -> tuple[float, float, float, float]:
        """Return axis-aligned bounding box: (min_x, min_y, max_x, max_y)."""
        pass

    @abstractmethod
    def translate(self, dx: float, dy: float) -> None:
        """Move the object by dx horizontally and dy vertically."""
        pass

    @abstractmethod
    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        """Scale the object relative to (origin_x, origin_y) by factors sx and sy."""
        pass

    @abstractmethod
    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        """Rotate the object around (origin_x, origin_y) by angle_deg degrees."""
        pass

    @abstractmethod
    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        """Return True if point (x, y) is within tolerance of the object."""
        pass

    def center(self) -> tuple[float, float]:
        """Return geometric center of the object's bounds: (cx, cy)."""
        x1, y1, x2, y2 = self.bounds()
        return (x1 + x2) / 2.0, (y1 + y2) / 2.0

    def base_dict(self) -> dict[str, Any]:
        """Serialize common base properties."""
        return {
            "id": self.id,
            "kind": self.kind,
            "stroke": self.stroke,
            "fill": self.fill,
            "stroke_width": self.stroke_width,
            "stroke_style": self.stroke_style,
            "opacity": self.opacity,
            "rotation": self.rotation,
            "z_index": self.z_index,
            "locked": self.locked,
            "visible": self.visible,
        }

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Serialize object to clean dictionary."""
        pass

    @classmethod
    def apply_base_dict(cls, obj: WhiteboardObject, d: dict[str, Any]) -> None:
        """Populate common base properties from dictionary."""
        obj.id = str(d.get("id") or generate_id())
        obj.stroke = str(d.get("stroke") or d.get("color") or "#EAF3F8")
        obj.fill = str(d.get("fill") or "transparent")
        obj.stroke_width = float(d.get("stroke_width") or d.get("width") or 2.0)
        obj.stroke_style = str(d.get("stroke_style") or "solid")
        obj.opacity = float(d.get("opacity", 1.0))
        obj.rotation = float(d.get("rotation", 0.0))
        obj.z_index = int(d.get("z_index", 0))
        obj.locked = bool(d.get("locked", False))
        obj.visible = bool(d.get("visible", True))
