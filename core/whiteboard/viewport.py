"""MarwanaOS Whiteboard 1.0 — High-Performance Viewport Controller.

Handles infinite canvas world-to-screen and screen-to-world transformations,
zoom centered on the mouse cursor, panning, zoom-to-fit, viewport bounds,
and viewport state snapshots. Completely independent of any GUI framework.
"""
from __future__ import annotations

import math
from typing import Any


class ViewportController:
    """Manages 2D infinite canvas coordinate transformations and view state."""

    MIN_ZOOM: float = 0.10   # 10%
    MAX_ZOOM: float = 10.0   # 1000%
    DEFAULT_ZOOM: float = 1.0  # 100%

    def __init__(
        self,
        zoom: float = 1.0,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
        min_zoom: float = 0.10,
        max_zoom: float = 10.0,
    ) -> None:
        self.min_zoom = min_zoom
        self.max_zoom = max_zoom
        self.zoom = self._clamp_zoom(zoom)
        self.offset_x = float(offset_x)
        self.offset_y = float(offset_y)

    def _clamp_zoom(self, z: float) -> float:
        """Clamp zoom level to valid boundaries."""
        if math.isnan(z) or math.isinf(z):
            return self.DEFAULT_ZOOM
        return max(self.min_zoom, min(self.max_zoom, float(z)))

    # -------------------------------------------------------------------------
    # Coordinate Transforms
    # -------------------------------------------------------------------------

    def world_to_screen(self, wx: float, wy: float) -> tuple[float, float]:
        """Convert world (document) coordinates to screen (canvas) coordinates."""
        sx = wx * self.zoom + self.offset_x
        sy = wy * self.zoom + self.offset_y
        return sx, sy

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        """Convert screen (canvas) coordinates to world (document) coordinates."""
        wx = (sx - self.offset_x) / self.zoom
        wy = (sy - self.offset_y) / self.zoom
        return wx, wy

    def world_to_screen_distance(self, dist: float) -> float:
        """Scale a scalar distance from world units to screen pixels."""
        return dist * self.zoom

    def screen_to_world_distance(self, dist: float) -> float:
        """Scale a scalar distance from screen pixels to world units."""
        return dist / self.zoom

    def world_to_screen_rect(
        self, rect: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        """Convert bounding box (wx1, wy1, wx2, wy2) to screen coordinates."""
        sx1, sy1 = self.world_to_screen(rect[0], rect[1])
        sx2, sy2 = self.world_to_screen(rect[2], rect[3])
        return min(sx1, sx2), min(sy1, sy2), max(sx1, sx2), max(sy1, sy2)

    def screen_to_world_rect(
        self, rect: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        """Convert screen rectangle (sx1, sy1, sx2, sy2) to world coordinates."""
        wx1, wy1 = self.screen_to_world(rect[0], rect[1])
        wx2, wy2 = self.screen_to_world(rect[2], rect[3])
        return min(wx1, wx2), min(wy1, wy2), max(wx1, wx2), max(wy1, wy2)

    def get_visible_world_rect(
        self, screen_width: float, screen_height: float
    ) -> tuple[float, float, float, float]:
        """Return the axis-aligned world bounding box currently visible on screen."""
        return self.screen_to_world_rect((0.0, 0.0, max(1.0, screen_width), max(1.0, screen_height)))

    # -------------------------------------------------------------------------
    # Navigation: Zoom, Pan, Reset & Fit
    # -------------------------------------------------------------------------

    def zoom_at(self, factor: float, cursor_sx: float, cursor_sy: float) -> float:
        """Zoom in or out by a relative factor around a screen cursor position.

        CRITICAL INVARIANT: The world point under the cursor before zoom must
        remain at the exact same screen position after the zoom completes.
        """
        if factor <= 0.0:
            return self.zoom

        # 1. Determine the world coordinate under the cursor before zoom
        cursor_wx, cursor_wy = self.screen_to_world(cursor_sx, cursor_sy)

        # 2. Compute clamped new zoom level
        new_zoom = self._clamp_zoom(self.zoom * factor)
        if math.isclose(new_zoom, self.zoom, rel_tol=1e-9):
            return self.zoom

        # 3. Calculate new offsets such that world point stays pinned to cursor_sx/sy
        #    cursor_sx = cursor_wx * new_zoom + new_offset_x
        #    new_offset_x = cursor_sx - cursor_wx * new_zoom
        self.offset_x = cursor_sx - cursor_wx * new_zoom
        self.offset_y = cursor_sy - cursor_wy * new_zoom
        self.zoom = new_zoom
        return self.zoom

    def set_zoom(self, new_zoom_level: float, center_sx: float, center_sy: float) -> float:
        """Set zoom to an absolute level centered at given screen coordinate."""
        target_zoom = self._clamp_zoom(new_zoom_level)
        if math.isclose(target_zoom, self.zoom, rel_tol=1e-9):
            return self.zoom
        factor = target_zoom / self.zoom
        return self.zoom_at(factor, center_sx, center_sy)

    def pan(self, dx: float, dy: float) -> None:
        """Pan the viewport by delta screen pixels."""
        self.offset_x += float(dx)
        self.offset_y += float(dy)

    def reset(
        self,
        target_zoom: float = 1.0,
        center_wx: float = 0.0,
        center_wy: float = 0.0,
        screen_w: float = 800.0,
        screen_h: float = 600.0,
    ) -> None:
        """Reset viewport to target zoom, centering world coordinate (center_wx, center_wy)."""
        self.zoom = self._clamp_zoom(target_zoom)
        self.offset_x = (screen_w / 2.0) - (center_wx * self.zoom)
        self.offset_y = (screen_h / 2.0) - (center_wy * self.zoom)

    def zoom_to_fit(
        self,
        bounds: tuple[float, float, float, float] | None,
        screen_w: float,
        screen_h: float,
        padding: float = 40.0,
    ) -> None:
        """Calculate zoom and offset so the entire bounding box fits in view with padding."""
        if bounds is None:
            self.reset(screen_w=screen_w, screen_h=screen_h)
            return

        bx1, by1, bx2, by2 = bounds
        bw = max(1.0, bx2 - bx1)
        bh = max(1.0, by2 - by1)

        avail_w = max(20.0, screen_w - (padding * 2.0))
        avail_h = max(20.0, screen_h - (padding * 2.0))

        fit_zoom = min(avail_w / bw, avail_h / bh)
        fit_zoom = self._clamp_zoom(fit_zoom)

        center_wx = (bx1 + bx2) / 2.0
        center_wy = (by1 + by2) / 2.0

        self.zoom = fit_zoom
        self.offset_x = (screen_w / 2.0) - (center_wx * self.zoom)
        self.offset_y = (screen_h / 2.0) - (center_wy * self.zoom)

    # -------------------------------------------------------------------------
    # State Persistence
    # -------------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize viewport state."""
        return {
            "zoom": self.zoom,
            "offset_x": self.offset_x,
            "offset_y": self.offset_y,
            "min_zoom": self.min_zoom,
            "max_zoom": self.max_zoom,
        }

    def from_dict(self, d: dict[str, Any]) -> None:
        """Restore viewport state from dictionary."""
        if not isinstance(d, dict):
            return
        if "min_zoom" in d:
            self.min_zoom = float(d["min_zoom"])
        if "max_zoom" in d:
            self.max_zoom = float(d["max_zoom"])
        if "zoom" in d:
            self.zoom = self._clamp_zoom(float(d["zoom"]))
        if "offset_x" in d:
            self.offset_x = float(d["offset_x"])
        if "offset_y" in d:
            self.offset_y = float(d["offset_y"])
