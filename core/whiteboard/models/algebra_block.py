"""Algebra Solution and Step-by-Step Canvas Object for MarwanaOS Whiteboard.

Renders equation solving steps, solutions, and interval number lines directly on the canvas.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from core.whiteboard.models.base import WhiteboardObject, rotate_point


@dataclass
class AlgebraBlockObject(WhiteboardObject):
    """Visual card on the whiteboard displaying algebraic steps, solutions, and interval lines."""

    kind: str = "algebra_block"
    x: float = 100.0
    y: float = 100.0
    title: str = "Vergelijking Oplossen"
    original_expression: str = ""
    solutions: list[str] = field(default_factory=list)
    steps: list[dict[str, str]] = field(default_factory=list)
    interval_notation: str = ""
    card_width: float = 380.0
    card_height: float = 240.0
    card_bg: str = "#FFFFFF"
    accent_color: str = "#7C3AED"

    def __post_init__(self) -> None:
        self.stroke = self.accent_color
        self._recompute_dimensions()

    def _recompute_dimensions(self) -> None:
        """Estimate card height based on steps and solutions."""
        base_h = 75.0
        # Each step takes ~32px
        steps_h = len(self.steps) * 36.0
        # Interval line takes ~45px if present
        extra_h = 45.0 if self.interval_notation else 0.0
        self.card_height = max(140.0, base_h + steps_h + extra_h)

    def bounds(self) -> tuple[float, float, float, float]:
        self._recompute_dimensions()
        x1, y1 = self.x, self.y
        x2, y2 = self.x + self.card_width, self.y + self.card_height

        if self.rotation == 0:
            return x1, y1, x2, y2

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
        return min(xs), min(ys), max(xs), max(ys)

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
        self.card_width = max(240.0, self.card_width * sx)

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or angle_deg == 0:
            return
        cx = self.x + self.card_width / 2.0
        cy = self.y + self.card_height / 2.0
        ncx, ncy = rotate_point(cx, cy, origin_x, origin_y, angle_deg)
        self.x = ncx - self.card_width / 2.0
        self.y = ncy - self.card_height / 2.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible:
            return False
        b = self.bounds()
        return (b[0] - tolerance <= x <= b[2] + tolerance and
                b[1] - tolerance <= y <= b[3] + tolerance)

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "x": self.x,
            "y": self.y,
            "title": self.title,
            "original_expression": self.original_expression,
            "solutions": list(self.solutions),
            "steps": list(self.steps),
            "interval_notation": self.interval_notation,
            "card_width": self.card_width,
            "card_height": self.card_height,
            "card_bg": self.card_bg,
            "accent_color": self.accent_color,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> AlgebraBlockObject:
        obj = cls(
            x=float(d.get("x", 100.0)),
            y=float(d.get("y", 100.0)),
            title=str(d.get("title", "Algebra")),
            original_expression=str(d.get("original_expression", "")),
            solutions=list(d.get("solutions", [])),
            steps=list(d.get("steps", [])),
            interval_notation=str(d.get("interval_notation", "")),
            card_width=float(d.get("card_width", 380.0)),
            card_height=float(d.get("card_height", 240.0)),
            card_bg=str(d.get("card_bg", "#FFFFFF")),
            accent_color=str(d.get("accent_color", "#7C3AED")),
        )
        cls.apply_base_dict(obj, d)
        return obj
