"""Freehand pen and highlighter stroke object model."""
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
class StrokeObject(WhiteboardObject):
    """Freehand pen or marker stroke consisting of continuous coordinate points."""

    kind: str = "stroke"
    points: list[tuple[float, float]] = field(default_factory=list)
    is_highlighter: bool = False

    def bounds(self) -> tuple[float, float, float, float]:
        if not self.points:
            return 0.0, 0.0, 0.0, 0.0
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        half_w = max(1.0, self.stroke_width / 2.0)
        return min(xs) - half_w, min(ys) - half_w, max(xs) + half_w, max(ys) + half_w

    def translate(self, dx: float, dy: float) -> None:
        if self.locked:
            return
        self.points = [(x + dx, y + dy) for x, y in self.points]

    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        if self.locked:
            return
        self.points = [
            (origin_x + (x - origin_x) * sx, origin_y + (y - origin_y) * sy)
            for x, y in self.points
        ]

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or angle_deg == 0:
            return
        self.points = [
            rotate_point(x, y, origin_x, origin_y, angle_deg)
            for x, y in self.points
        ]
        self.rotation = (self.rotation + angle_deg) % 360.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible or not self.points:
            return False
        # Quick reject with outer bounds
        bx1, by1, bx2, by2 = self.bounds()
        tol = tolerance + self.stroke_width / 2.0
        if not (bx1 - tol <= x <= bx2 + tol and by1 - tol <= y <= by2 + tol):
            return False

        tol_sq = tol * tol
        # Single point stroke
        if len(self.points) == 1:
            px, py = self.points[0]
            return ((x - px) ** 2 + (y - py) ** 2) <= tol_sq

        # Segment-by-segment check
        for i in range(len(self.points) - 1):
            x1, y1 = self.points[i]
            x2, y2 = self.points[i + 1]
            if point_to_segment_distance_sq(x, y, x1, y1, x2, y2) <= tol_sq:
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "points": [[round(p[0], 2), round(p[1], 2)] for p in self.points],
            "is_highlighter": self.is_highlighter,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> StrokeObject:
        raw_pts = d.get("points")
        if raw_pts and isinstance(raw_pts, list):
            pts = [(float(p[0]), float(p[1])) for p in raw_pts if isinstance(p, (list, tuple)) and len(p) >= 2]
        elif "coords" in d and isinstance(d["coords"], list):
            # Backwards compatibility for legacy "coords": [x1, y1, x2, y2, ...]
            c = d["coords"]
            pts = [(float(c[i]), float(c[i + 1])) for i in range(0, len(c) - 1, 2)]
        else:
            pts = []

        is_highlighter = bool(d.get("is_highlighter", False))
        stroke_obj = cls(
            points=pts,
            is_highlighter=is_highlighter,
        )
        cls.apply_base_dict(stroke_obj, d)
        return stroke_obj
