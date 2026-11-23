"""Geometric shapes: lines, rectangles, ellipses, and polygons."""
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
class LineObject(WhiteboardObject):
    """Straight line segment with optional start/end arrowheads."""

    kind: str = "line"
    start: tuple[float, float] = (0.0, 0.0)
    end: tuple[float, float] = (100.0, 100.0)
    arrow_start: bool = False
    arrow_end: bool = False

    def bounds(self) -> tuple[float, float, float, float]:
        hw = max(1.0, self.stroke_width / 2.0)
        min_x = min(self.start[0], self.end[0]) - hw
        max_x = max(self.start[0], self.end[0]) + hw
        min_y = min(self.start[1], self.end[1]) - hw
        max_y = max(self.start[1], self.end[1]) + hw
        return min_x, min_y, max_x, max_y

    def translate(self, dx: float, dy: float) -> None:
        if self.locked:
            return
        self.start = (self.start[0] + dx, self.start[1] + dy)
        self.end = (self.end[0] + dx, self.end[1] + dy)

    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        if self.locked:
            return
        self.start = (
            origin_x + (self.start[0] - origin_x) * sx,
            origin_y + (self.start[1] - origin_y) * sy,
        )
        self.end = (
            origin_x + (self.end[0] - origin_x) * sx,
            origin_y + (self.end[1] - origin_y) * sy,
        )

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or angle_deg == 0:
            return
        self.start = rotate_point(self.start[0], self.start[1], origin_x, origin_y, angle_deg)
        self.end = rotate_point(self.end[0], self.end[1], origin_x, origin_y, angle_deg)
        self.rotation = (self.rotation + angle_deg) % 360.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible:
            return False
        bx1, by1, bx2, by2 = self.bounds()
        tol = tolerance + self.stroke_width / 2.0
        if not (bx1 - tol <= x <= bx2 + tol and by1 - tol <= y <= by2 + tol):
            return False
        dist_sq = point_to_segment_distance_sq(
            x, y, self.start[0], self.start[1], self.end[0], self.end[1]
        )
        return dist_sq <= (tol * tol)

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "start": [round(self.start[0], 2), round(self.start[1], 2)],
            "end": [round(self.end[0], 2), round(self.end[1], 2)],
            "arrow_start": self.arrow_start,
            "arrow_end": self.arrow_end,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> LineObject:
        if "start" in d and "end" in d:
            start = (float(d["start"][0]), float(d["start"][1]))
            end = (float(d["end"][0]), float(d["end"][1]))
        elif "coords" in d and len(d["coords"]) >= 4:
            start = (float(d["coords"][0]), float(d["coords"][1]))
            end = (float(d["coords"][2]), float(d["coords"][3]))
        else:
            start = (0.0, 0.0)
            end = (100.0, 100.0)

        obj = cls(
            start=start,
            end=end,
            arrow_start=bool(d.get("arrow_start", False)),
            arrow_end=bool(d.get("arrow_end", False)),
        )
        cls.apply_base_dict(obj, d)
        return obj


@dataclass
class RectangleObject(WhiteboardObject):
    """Rectangle or square with optional rounded corners."""

    kind: str = "rectangle"
    x: float = 0.0
    y: float = 0.0
    width: float = 100.0
    height: float = 80.0
    corner_radius: float = 0.0

    def bounds(self) -> tuple[float, float, float, float]:
        x1 = min(self.x, self.x + self.width)
        x2 = max(self.x, self.x + self.width)
        y1 = min(self.y, self.y + self.height)
        y2 = max(self.y, self.y + self.height)
        hw = max(1.0, self.stroke_width / 2.0)
        if self.rotation == 0:
            return x1 - hw, y1 - hw, x2 + hw, y2 + hw
        # Rotate all 4 corners
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        corners = [
            rotate_point(x1, y1, cx, cy, self.rotation),
            rotate_point(x2, y1, cx, cy, self.rotation),
            rotate_point(x2, y2, cx, cy, self.rotation),
            rotate_point(x1, y2, cx, cy, self.rotation),
        ]
        xs = [c[0] for c in corners]
        ys = [c[1] for c in corners]
        return min(xs) - hw, min(ys) - hw, max(xs) + hw, max(ys) + hw

    def translate(self, dx: float, dy: float) -> None:
        if self.locked:
            return
        self.x += dx
        self.y += dy

    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        if self.locked:
            return
        self.x = origin_x + (self.x - origin_x) * sx
        self.y = origin_y + (self.y - origin_y) * sy
        self.width *= sx
        self.height *= sy

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or angle_deg == 0:
            return
        cx = self.x + self.width / 2.0
        cy = self.y + self.height / 2.0
        ncx, ncy = rotate_point(cx, cy, origin_x, origin_y, angle_deg)
        self.x = ncx - self.width / 2.0
        self.y = ncy - self.height / 2.0
        self.rotation = (self.rotation + angle_deg) % 360.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible:
            return False
        bx1, by1, bx2, by2 = self.bounds()
        tol = tolerance + self.stroke_width / 2.0
        if not (bx1 - tol <= x <= bx2 + tol and by1 - tol <= y <= by2 + tol):
            return False

        # Transform point into local unrotated coordinate space
        cx = self.x + self.width / 2.0
        cy = self.y + self.height / 2.0
        lx, ly = rotate_point(x, y, cx, cy, -self.rotation)

        x1 = min(self.x, self.x + self.width)
        x2 = max(self.x, self.x + self.width)
        y1 = min(self.y, self.y + self.height)
        y2 = max(self.y, self.y + self.height)

        is_filled = self.fill not in ("", "transparent", "none")
        if is_filled:
            return (x1 - tol <= lx <= x2 + tol) and (y1 - tol <= ly <= y2 + tol)

        # Unfilled: check perimeter edges
        edges = [
            (x1, y1, x2, y1),
            (x2, y1, x2, y2),
            (x2, y2, x1, y2),
            (x1, y2, x1, y1),
        ]
        tol_sq = tol * tol
        return any(point_to_segment_distance_sq(lx, ly, ex1, ey1, ex2, ey2) <= tol_sq for ex1, ey1, ex2, ey2 in edges)

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "width": round(self.width, 2),
            "height": round(self.height, 2),
            "corner_radius": self.corner_radius,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RectangleObject:
        if "x" in d and "y" in d and "width" in d and "height" in d:
            x = float(d["x"])
            y = float(d["y"])
            width = float(d["width"])
            height = float(d["height"])
        elif "coords" in d and len(d["coords"]) >= 4:
            c = d["coords"]
            x = float(min(c[0], c[2]))
            y = float(min(c[1], c[3]))
            width = float(abs(c[2] - c[0]))
            height = float(abs(c[3] - c[1]))
        else:
            x, y, width, height = 0.0, 0.0, 100.0, 80.0

        obj = cls(
            x=x,
            y=y,
            width=width,
            height=height,
            corner_radius=float(d.get("corner_radius", 0.0)),
        )
        cls.apply_base_dict(obj, d)
        return obj


@dataclass
class EllipseObject(WhiteboardObject):
    """Ellipse or circle specified by center (cx, cy) and radii (rx, ry)."""

    kind: str = "ellipse"
    cx: float = 50.0
    cy: float = 50.0
    rx: float = 40.0
    ry: float = 30.0

    def bounds(self) -> tuple[float, float, float, float]:
        hw = max(1.0, self.stroke_width / 2.0)
        if self.rotation == 0:
            return (
                self.cx - abs(self.rx) - hw,
                self.cy - abs(self.ry) - hw,
                self.cx + abs(self.rx) + hw,
                self.cy + abs(self.ry) + hw,
            )
        # Rotated ellipse bounding box formula:
        rad = math.radians(self.rotation)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        r_x = abs(self.rx)
        r_y = abs(self.ry)
        extent_x = math.sqrt((r_x * cos_a) ** 2 + (r_y * sin_a) ** 2)
        extent_y = math.sqrt((r_x * sin_a) ** 2 + (r_y * cos_a) ** 2)
        return (
            self.cx - extent_x - hw,
            self.cy - extent_y - hw,
            self.cx + extent_x + hw,
            self.cy + extent_y + hw,
        )

    def translate(self, dx: float, dy: float) -> None:
        if self.locked:
            return
        self.cx += dx
        self.cy += dy

    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        if self.locked:
            return
        self.cx = origin_x + (self.cx - origin_x) * sx
        self.cy = origin_y + (self.cy - origin_y) * sy
        self.rx *= abs(sx)
        self.ry *= abs(sy)

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or angle_deg == 0:
            return
        self.cx, self.cy = rotate_point(self.cx, self.cy, origin_x, origin_y, angle_deg)
        self.rotation = (self.rotation + angle_deg) % 360.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible or self.rx <= 1e-6 or self.ry <= 1e-6:
            return False
        # Transform point into unrotated coordinates relative to center
        lx, ly = rotate_point(x, y, self.cx, self.cy, -self.rotation)
        dx = lx - self.cx
        dy = ly - self.cy

        normalized_dist = (dx / self.rx) ** 2 + (dy / self.ry) ** 2
        is_filled = self.fill not in ("", "transparent", "none")
        if is_filled:
            # Inside ellipse with margin
            tol_norm = tolerance / min(self.rx, self.ry)
            return normalized_dist <= ((1.0 + tol_norm) ** 2)

        # Unfilled: point must be near the perimeter
        # Approx distance to perimeter: |sqrt(norm_dist) - 1| * average radius
        avg_r = (self.rx + self.ry) / 2.0
        dist_to_perimeter = abs(math.sqrt(normalized_dist) - 1.0) * avg_r
        return dist_to_perimeter <= (tolerance + self.stroke_width / 2.0)

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "cx": round(self.cx, 2),
            "cy": round(self.cy, 2),
            "rx": round(self.rx, 2),
            "ry": round(self.ry, 2),
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> EllipseObject:
        if "cx" in d and "cy" in d and "rx" in d and "ry" in d:
            cx = float(d["cx"])
            cy = float(d["cy"])
            rx = float(d["rx"])
            ry = float(d["ry"])
        elif "coords" in d and len(d["coords"]) >= 4:
            c = d["coords"]
            x1, y1, x2, y2 = float(c[0]), float(c[1]), float(c[2]), float(c[3])
            cx = (x1 + x2) / 2.0
            cy = (y1 + y2) / 2.0
            rx = abs(x2 - x1) / 2.0
            ry = abs(y2 - y1) / 2.0
        else:
            cx, cy, rx, ry = 50.0, 50.0, 40.0, 30.0

        obj = cls(cx=cx, cy=cy, rx=rx, ry=ry)
        cls.apply_base_dict(obj, d)
        return obj


@dataclass
class PolygonObject(WhiteboardObject):
    """Closed or open multi-vertex polygon (triangles, n-gons, stars)."""

    kind: str = "polygon"
    points: list[tuple[float, float]] = field(default_factory=list)
    closed: bool = True

    def bounds(self) -> tuple[float, float, float, float]:
        if not self.points:
            return 0.0, 0.0, 0.0, 0.0
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        hw = max(1.0, self.stroke_width / 2.0)
        return min(xs) - hw, min(ys) - hw, max(xs) + hw, max(ys) + hw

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

    def _point_in_polygon(self, x: float, y: float) -> bool:
        """Ray-casting algorithm for point-in-polygon test."""
        n = len(self.points)
        inside = False
        p1x, p1y = self.points[0]
        for i in range(n + 1):
            p2x, p2y = self.points[i % n]
            if y > min(p1y, p2y):
                if y <= max(p1y, p2y):
                    if x <= max(p1x, p2x):
                        if p1y != p2y:
                            xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                        if p1x == p2x or x <= xinters:
                            inside = not inside
            p1x, p1y = p2x, p2y
        return inside

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible or len(self.points) < 2:
            return False
        bx1, by1, bx2, by2 = self.bounds()
        tol = tolerance + self.stroke_width / 2.0
        if not (bx1 - tol <= x <= bx2 + tol and by1 - tol <= y <= by2 + tol):
            return False

        is_filled = self.closed and self.fill not in ("", "transparent", "none")
        if is_filled and self._point_in_polygon(x, y):
            return True

        # Check edge proximity
        tol_sq = tol * tol
        n = len(self.points)
        num_edges = n if self.closed else n - 1
        for i in range(num_edges):
            x1, y1 = self.points[i]
            x2, y2 = self.points[(i + 1) % n]
            if point_to_segment_distance_sq(x, y, x1, y1, x2, y2) <= tol_sq:
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "points": [[round(p[0], 2), round(p[1], 2)] for p in self.points],
            "closed": self.closed,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PolygonObject:
        raw_pts = d.get("points")
        if raw_pts and isinstance(raw_pts, list):
            pts = [(float(p[0]), float(p[1])) for p in raw_pts if isinstance(p, (list, tuple)) and len(p) >= 2]
        elif "coords" in d and isinstance(d["coords"], list):
            c = d["coords"]
            pts = [(float(c[i]), float(c[i + 1])) for i in range(0, len(c) - 1, 2)]
        else:
            pts = []

        obj = cls(
            points=pts,
            closed=bool(d.get("closed", True)),
        )
        cls.apply_base_dict(obj, d)
        return obj
