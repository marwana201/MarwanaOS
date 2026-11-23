"""Rich text box object model."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from core.whiteboard.models.base import (
    WhiteboardObject,
    rotate_point,
)


@dataclass
class TextObject(WhiteboardObject):
    """Text box with font styling and multiline alignment."""

    kind: str = "text"
    x: float = 0.0
    y: float = 0.0
    text: str = ""
    font_family: str = "Segoe UI"
    font_size: float = 16.0
    bold: bool = False
    italic: bool = False
    underline: bool = False
    align: str = "left"  # "left", "center", "right"
    width: float | None = None  # None for auto-width

    def _approximate_dimensions(self) -> tuple[float, float]:
        """Estimate text box width and height based on lines and character count."""
        lines = self.text.splitlines() if self.text else [""]
        line_height = self.font_size * 1.35
        total_height = max(line_height, len(lines) * line_height)

        # Character width approximation for proportional fonts
        char_w = self.font_size * 0.58
        max_line_len = max((len(line) for line in lines), default=1)
        est_width = max(24.0, max_line_len * char_w)
        box_width = self.width if (self.width is not None and self.width > 0) else est_width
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
        self.font_size = max(8.0, self.font_size * avg_scale)
        if self.width is not None:
            self.width *= abs(sx)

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
            "text": self.text,
            "font_family": self.font_family,
            "font_size": round(self.font_size, 1),
            "bold": self.bold,
            "italic": self.italic,
            "underline": self.underline,
            "align": self.align,
            "width": round(self.width, 2) if self.width is not None else None,
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TextObject:
        if "x" in d and "y" in d:
            x, y = float(d["x"]), float(d["y"])
        elif "coords" in d and len(d["coords"]) >= 2:
            x, y = float(d["coords"][0]), float(d["coords"][1])
        else:
            x, y = 0.0, 0.0

        font_size = float(d.get("font_size", 16.0))
        if "width" in d and isinstance(d["width"], (int, float)) and d["width"] <= 15:
            # Legacy conversion where width*5 was used for font size
            font_size = max(12.0, float(d["width"]) * 5.0)

        obj = cls(
            x=x,
            y=y,
            text=str(d.get("text", "")),
            font_family=str(d.get("font_family", "Segoe UI")),
            font_size=font_size,
            bold=bool(d.get("bold", False)),
            italic=bool(d.get("italic", False)),
            underline=bool(d.get("underline", False)),
            align=str(d.get("align", "left")),
            width=float(d["width"]) if ("width" in d and d["width"] is not None and float(d["width"]) > 15) else None,
        )
        cls.apply_base_dict(obj, d)
        return obj
