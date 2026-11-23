"""Mathematical geometry primitives: geometric points and dynamic constructions."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

from core.whiteboard.models.base import (
    WhiteboardObject,
    point_to_segment_distance_sq,
    rotate_point,
)


@dataclass
class PointObject(WhiteboardObject):
    """Interactive geometric point with an optional mathematical label."""

    kind: str = "point"
    x: float = 0.0
    y: float = 0.0
    label: str = ""
    point_style: str = "dot"  # "dot", "cross", "circle", "plus"
    radius: float = 4.0
    fixed: bool = False

    def bounds(self) -> tuple[float, float, float, float]:
        r = max(self.radius, 4.0)
        # Extra clearance on right for optional label
        label_ext = len(self.label) * 9.0 if self.label else 0.0
        return self.x - r, self.y - r, self.x + r + label_ext, self.y + r

    def translate(self, dx: float, dy: float) -> None:
        if self.locked or self.fixed:
            return
        self.x += dx
        self.y += dy

    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        if self.locked or self.fixed:
            return
        self.x = origin_x + (self.x - origin_x) * sx
        self.y = origin_y + (self.y - origin_y) * sy

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or self.fixed or angle_deg == 0:
            return
        self.x, self.y = rotate_point(self.x, self.y, origin_x, origin_y, angle_deg)
        self.rotation = (self.rotation + angle_deg) % 360.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible:
            return False
        effective_r = max(self.radius, 4.0) + tolerance
        dist_sq = (x - self.x) ** 2 + (y - self.y) ** 2
        return dist_sq <= (effective_r * effective_r)

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "label": self.label,
            "point_style": self.point_style,
            "radius": self.radius,
            "fixed": self.fixed,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PointObject:
        if "x" in d and "y" in d:
            x, y = float(d["x"]), float(d["y"])
        elif "coords" in d and len(d["coords"]) >= 2:
            x, y = float(d["coords"][0]), float(d["coords"][1])
        else:
            x, y = 0.0, 0.0

        obj = cls(
            x=x,
            y=y,
            label=str(d.get("label", "")),
            point_style=str(d.get("point_style", "dot")),
            radius=float(d.get("radius", 4.0)),
            fixed=bool(d.get("fixed", False)),
        )
        cls.apply_base_dict(obj, d)
        return obj


@dataclass
class GeometryObject(WhiteboardObject):
    """Dynamic geometric construction referencing parent point IDs."""

    kind: str = "geometry"
    geo_type: str = "segment"  # "segment", "midpoint", "circle", "line", "ray", "angle"
    anchor_ids: list[str] = field(default_factory=list)
    coords: list[float] = field(default_factory=list)  # cached coordinates [x1, y1, x2, y2, ...]
    label: str = ""
    show_measurement: bool = False
    measurement_value: float | None = None

    def bounds(self) -> tuple[float, float, float, float]:
        if not self.coords:
            return 0.0, 0.0, 0.0, 0.0
        hw = max(1.0, self.stroke_width / 2.0)
        if self.geo_type == "circle" and len(self.coords) >= 4:
            # coords could be [cx, cy, r, r] or [x1, y1, x2, y2]
            cx, cy = self.coords[0], self.coords[1]
            r = self.coords[2] if len(self.coords) == 3 else math.hypot(self.coords[2] - cx, self.coords[3] - cy)
            return cx - r - hw, cy - r - hw, cx + r + hw, cy + r + hw
        xs = self.coords[::2]
        ys = self.coords[1::2]
        if not xs or not ys:
            return 0.0, 0.0, 0.0, 0.0
        return min(xs) - hw, min(ys) - hw, max(xs) + hw, max(ys) + hw

    def translate(self, dx: float, dy: float) -> None:
        if self.locked:
            return
        self.coords = [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(self.coords)]

    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        if self.locked:
            return
        scaled = []
        for i in range(0, len(self.coords) - 1, 2):
            x = origin_x + (self.coords[i] - origin_x) * sx
            y = origin_y + (self.coords[i + 1] - origin_y) * sy
            scaled.extend([x, y])
        self.coords = scaled

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or angle_deg == 0:
            return
        rotated = []
        for i in range(0, len(self.coords) - 1, 2):
            rx, ry = rotate_point(self.coords[i], self.coords[i + 1], origin_x, origin_y, angle_deg)
            rotated.extend([rx, ry])
        self.coords = rotated
        self.rotation = (self.rotation + angle_deg) % 360.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible or not self.coords:
            return False
        bx1, by1, bx2, by2 = self.bounds()
        tol = tolerance + self.stroke_width / 2.0
        if not (bx1 - tol <= x <= bx2 + tol and by1 - tol <= y <= by2 + tol):
            return False

        tol_sq = tol * tol
        if self.geo_type == "circle" and len(self.coords) >= 3:
            cx, cy = self.coords[0], self.coords[1]
            r = self.coords[2] if len(self.coords) == 3 else math.hypot(self.coords[2] - cx, self.coords[3] - cy)
            dist_to_center = math.hypot(x - cx, y - cy)
            return abs(dist_to_center - r) <= tol
        elif len(self.coords) >= 4:
            # Segment or ray
            return point_to_segment_distance_sq(x, y, self.coords[0], self.coords[1], self.coords[2], self.coords[3]) <= tol_sq
        elif len(self.coords) == 2:
            # Single point midpoint
            return ((x - self.coords[0]) ** 2 + (y - self.coords[1]) ** 2) <= tol_sq
        return False

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "geo_type": self.geo_type,
            "anchor_ids": list(self.anchor_ids),
            "coords": [round(c, 2) for c in self.coords],
            "label": self.label,
            "show_measurement": self.show_measurement,
            "measurement_value": self.measurement_value,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> GeometryObject:
        # Handles legacy kinds like "geo_segment", "geo_midpoint", "geo_circle"
        kind = str(d.get("kind", ""))
        geo_type = str(d.get("geo_type", ""))
        if not geo_type:
            if kind.startswith("geo_"):
                geo_type = kind[4:]
            else:
                geo_type = "segment"

        anchor_ids = list(d.get("anchor_ids", []))
        if not anchor_ids:
            if "a_id" in d:
                anchor_ids.append(str(d["a_id"]))
            if "b_id" in d:
                anchor_ids.append(str(d["b_id"]))
            if "center_id" in d:
                anchor_ids.append(str(d["center_id"]))

        coords = [float(c) for c in d.get("coords", [])]

        obj = cls(
            geo_type=geo_type,
            anchor_ids=anchor_ids,
            coords=coords,
            label=str(d.get("label", "")),
            show_measurement=bool(d.get("show_measurement", False)),
            measurement_value=float(d["measurement_value"]) if d.get("measurement_value") is not None else None,
        )
        cls.apply_base_dict(obj, d)
        return obj
