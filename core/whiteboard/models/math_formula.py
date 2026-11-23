"""Mathematical LaTeX formula object model."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from core.whiteboard.models.base import (
    WhiteboardObject,
    rotate_point,
)


@dataclass
class MathFormulaObject(WhiteboardObject):
    """Mathematical formula rendered from LaTeX markup."""

    kind: str = "math_formula"
    x: float = 0.0
    y: float = 0.0
    latex: str = ""
    rendered_text: str = ""
    font_size: float = 18.0
    is_display: bool = True

    def _approximate_dimensions(self) -> tuple[float, float]:
        """Estimate formula width and height."""
        # Use rendered_text if present, else estimate from latex
        display_str = self.rendered_text or self.latex or "f(x)"
        lines = display_str.splitlines()
        line_height = self.font_size * 1.45
        total_height = max(line_height, len(lines) * line_height)
        char_w = self.font_size * 0.65
        max_line_len = max((len(line) for line in lines), default=4)
        box_width = max(32.0, max_line_len * char_w)
        return box_width, total_height

    def bounds(self) -> tuple[float, float, float, float]:
        w, h = self._approximate_dimensions()
        x1, y1 = self.x, self.y
        x2, y2 = self.x + w, self.y + h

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
        avg_scale = (abs(sx) + abs(sy)) / 2.0
        self.font_size = max(10.0, self.font_size * avg_scale)

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        if self.locked or angle_deg == 0:
            return
        w, h = self._approximate_dimensions()
        cx = self.x + w / 2.0
        cy = self.y + h / 2.0
        ncx, ncy = rotate_point(cx, cy, origin_x, origin_y, angle_deg)
        self.x = ncx - w / 2.0
        self.y = ncy - h / 2.0
        self.rotation = (self.rotation + angle_deg) % 360.0

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible:
            return False
        w, h = self._approximate_dimensions()
        cx = self.x + w / 2.0
        cy = self.y + h / 2.0
        lx, ly = rotate_point(x, y, cx, cy, -self.rotation)
        return (self.x - tolerance <= lx <= self.x + w + tolerance) and (
            self.y - tolerance <= ly <= self.y + h + tolerance
        )

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "latex": self.latex,
            "rendered_text": self.rendered_text,
            "font_size": round(self.font_size, 1),
            "is_display": self.is_display,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MathFormulaObject:
        x = float(d.get("x", 0.0))
        y = float(d.get("y", 0.0))
        if "coords" in d and len(d["coords"]) >= 2:
            x, y = float(d["coords"][0]), float(d["coords"][1])

        obj = cls(
            x=x,
            y=y,
            latex=str(d.get("latex") or d.get("text") or ""),
            rendered_text=str(d.get("rendered_text", "")),
            font_size=float(d.get("font_size", 18.0)),
            is_display=bool(d.get("is_display", True)),
        )
        cls.apply_base_dict(obj, d)
        return obj
