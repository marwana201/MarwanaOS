"""MarwanaOS Whiteboard 1.0 — Background Renderer.

Implements high-performance, LOD-aware background rendering for the 6 supported styles:
1. Blank
2. Grid (Standard square grid with major/minor lines)
3. Fine Grid (Dense square grid with progressive LOD)
4. Lined (Notebook horizontal lines)
5. Dotted (Intersectional dot raster)
6. Isometric (Triangular / 30° / 60° isometric lattice)

All lines and dots are strictly culled to the visible viewport rect and automatically
adapt their step size (Level of Detail) when zooming out to eliminate moiré artifacts.
Adheres strictly to MarwanaOS Scientific Minimalism visual design.
"""
from __future__ import annotations

import math
from typing import Any, Protocol

from core.whiteboard.document import PageBackground
from core.whiteboard.render_cache import RenderCache
from core.whiteboard.viewport import ViewportController


# Scientific Minimalism palette presets
PALETTE_DARK = {
    "bg_color": "#09111D",       # Deep Navy-Charcoal
    "minor_line": "#162334",     # Subtle grid line
    "major_line": "#23354C",     # Primary subdivision line
    "dot_color": "#2A3D58",      # Subtle dot
    "accent_axis": "#3B5272",    # Origin axes
}

PALETTE_LIGHT = {
    "bg_color": "#FAFCFF",       # Crisp off-white
    "minor_line": "#E6EFF5",     # Subtle grid line
    "major_line": "#CBD9E4",     # Primary subdivision line
    "dot_color": "#B5C8D7",      # Subtle dot
    "accent_axis": "#96ACC0",    # Origin axes
}


class CanvasInterface(Protocol):
    """Protocol defining the minimal canvas operations needed by BackgroundRenderer."""

    def create_line(self, *coords: float, **kwargs: Any) -> int: ...
    def create_oval(self, *coords: float, **kwargs: Any) -> int: ...
    def create_rectangle(self, *coords: float, **kwargs: Any) -> int: ...
    def delete(self, tag_or_id: str | int) -> None: ...
    def tag_lower(self, tag_or_id: str | int, below_this: str | int | None = None) -> None: ...


class BackgroundRenderer:
    """Renders background patterns and grids onto a 2D canvas with adaptive LOD."""

    TAG_BG: str = "bg_base"
    TAG_GRID: str = "bg_grid"

    def __init__(self, cache: RenderCache | None = None, is_dark_mode: bool = True) -> None:
        self.cache = cache or RenderCache()
        self.is_dark_mode = is_dark_mode

    @property
    def palette(self) -> dict[str, str]:
        return PALETTE_DARK if self.is_dark_mode else PALETTE_LIGHT

    def calculate_lod_step(self, base_step: float, zoom: float, min_screen_px: float = 14.0) -> tuple[float, int]:
        """Compute the effective world step and multiplication factor for current zoom.

        If base_step * zoom < min_screen_px, step is multiplied by powers of 2 (or 5)
        to prevent visual crowding or dense moire blocks.
        """
        step = max(2.0, base_step)
        factor = 1
        screen_px = step * zoom

        while screen_px < min_screen_px:
            factor *= 2
            screen_px = (step * factor) * zoom

        return step * factor, factor

    # -------------------------------------------------------------------------
    # Render Logic
    # -------------------------------------------------------------------------

    def render(
        self,
        canvas: CanvasInterface,
        background: PageBackground,
        viewport: ViewportController,
        screen_w: float,
        screen_h: float,
    ) -> None:
        """Render the page background onto the given canvas using viewport transforms."""
        # 1. Clean previous grid items (leaves document objects untouched)
        canvas.delete(self.TAG_GRID)

        bg_type = str(background.bg_type).lower().strip()
        visible_rect = viewport.get_visible_world_rect(screen_w, screen_h)
        wx1, wy1, wx2, wy2 = visible_rect

        if bg_type not in ("blank", "none", "white"):
            if bg_type in ("grid", "fine_grid", "axes"):
                self._render_square_grid(canvas, background, viewport, wx1, wy1, wx2, wy2, bg_type == "fine_grid")
            elif bg_type == "lined":
                self._render_lined(canvas, background, viewport, wx1, wy1, wx2, wy2)
            elif bg_type == "dotted":
                self._render_dotted(canvas, background, viewport, wx1, wy1, wx2, wy2)
            elif bg_type == "isometric":
                self._render_isometric(canvas, background, viewport, wx1, wy1, wx2, wy2)
            else:
                self._render_square_grid(canvas, background, viewport, wx1, wy1, wx2, wy2, False)

        # Coordinate axes (X and Y with arrows and numeric ticks)
        # Note: In blank mode, axes are suppressed unless explicitly set to 'axes'
        if (background.show_axes and bg_type not in ("blank", "none", "white")) or bg_type == "axes":
            self._render_coordinate_axes(canvas, background, viewport, wx1, wy1, wx2, wy2, screen_w, screen_h)

        # Ensure background grid stays at the very bottom z-order
        canvas.tag_lower(self.TAG_GRID)

    def _render_coordinate_axes(
        self,
        canvas: CanvasInterface,
        bg: PageBackground,
        vp: ViewportController,
        wx1: float,
        wy1: float,
        wx2: float,
        wy2: float,
        screen_w: float,
        screen_h: float,
    ) -> None:
        """Render mathematical Cartesian coordinate axes (X and Y) with arrows, origin and ticks."""
        axis_color = self.palette["accent_axis"]
        label_color = "#374151" if not self.is_dark_mode else "#94A3B8"
        ox_sx, oy_sy = vp.world_to_screen(0.0, 0.0)

        # 1. X-Axis (horizontal line at world y = 0)
        if wy1 <= 0.0 <= wy2:
            canvas.create_line(
                0.0, oy_sy, screen_w, oy_sy,
                fill=axis_color,
                width=2.0,
                arrow="last",
                arrowshape=(10, 12, 4),
                tags=self.TAG_GRID,
            )
            # Label X
            if hasattr(canvas, "create_text"):
                getattr(canvas, "create_text")(
                    screen_w - 20.0, oy_sy - 14.0,
                    text="x",
                    fill=label_color,
                    font=("Segoe UI", 11, "bold italic"),
                    tags=self.TAG_GRID,
                )

        # 2. Y-Axis (vertical line at world x = 0; note world y increases downward in screen canvas)
        if wx1 <= 0.0 <= wx2:
            canvas.create_line(
                ox_sx, screen_h, ox_sx, 0.0,
                fill=axis_color,
                width=2.0,
                arrow="last",
                arrowshape=(10, 12, 4),
                tags=self.TAG_GRID,
            )
            # Label Y
            if hasattr(canvas, "create_text"):
                getattr(canvas, "create_text")(
                    ox_sx + 14.0, 15.0,
                    text="y",
                    fill=label_color,
                    font=("Segoe UI", 11, "bold italic"),
                    tags=self.TAG_GRID,
                )

        # 3. Numeric Tick Labels
        if bg.show_axis_labels and hasattr(canvas, "create_text"):
            create_txt = getattr(canvas, "create_text")
            step, _ = self.calculate_lod_step(bg.size * 2.0, vp.zoom, min_screen_px=40.0)

            i_start = int(math.floor(wx1 / step))
            i_end = int(math.ceil(wx2 / step))
            j_start = int(math.floor(wy1 / step))
            j_end = int(math.ceil(wy2 / step))

            # X-axis ticks
            if wy1 <= 0.0 <= wy2:
                for i in range(i_start, i_end + 1):
                    if i == 0:
                        continue
                    wx = i * step
                    sx, _ = vp.world_to_screen(wx, 0.0)
                    canvas.create_line(sx, oy_sy - 4.0, sx, oy_sy + 4.0, fill=axis_color, width=1.2, tags=self.TAG_GRID)
                    lbl_val = f"{wx:g}"
                    create_txt(sx, oy_sy + 12.0, text=lbl_val, fill=label_color, font=("Segoe UI", 8), tags=self.TAG_GRID)

            # Y-axis ticks
            if wx1 <= 0.0 <= wx2:
                for j in range(j_start, j_end + 1):
                    if j == 0:
                        continue
                    wy = j * step
                    _, sy = vp.world_to_screen(0.0, wy)
                    canvas.create_line(ox_sx - 4.0, sy, ox_sx + 4.0, sy, fill=axis_color, width=1.2, tags=self.TAG_GRID)
                    # In Cartesian math, up is positive y, canvas is inverted: show -wy
                    lbl_val = f"{-wy:g}"
                    create_txt(ox_sx - 14.0, sy, text=lbl_val, fill=label_color, font=("Segoe UI", 8), anchor="e", tags=self.TAG_GRID)

            # Origin label (0, 0)
            if wx1 <= 0.0 <= wx2 and wy1 <= 0.0 <= wy2:
                create_txt(ox_sx - 8.0, oy_sy + 10.0, text="0", fill=label_color, font=("Segoe UI", 9, "bold"), tags=self.TAG_GRID)

    def _render_square_grid(
        self,
        canvas: CanvasInterface,
        bg: PageBackground,
        vp: ViewportController,
        wx1: float,
        wy1: float,
        wx2: float,
        wy2: float,
        fine_mode: bool,
    ) -> None:
        """Render rectangular grid with major and minor division lines."""
        base_size = bg.size * 0.5 if fine_mode else bg.size
        step, factor = self.calculate_lod_step(base_size, vp.zoom, min_screen_px=14.0)

        # Indices range in world coordinates
        i_start = int(math.floor(wx1 / step))
        i_end = int(math.ceil(wx2 / step))
        j_start = int(math.floor(wy1 / step))
        j_end = int(math.ceil(wy2 / step))

        minor_color = self.palette["minor_line"]
        major_color = self.palette["major_line"]
        subdiv = max(2, bg.subdivisions)

        # Vertical lines
        for i in range(i_start, i_end + 1):
            world_x = i * step
            sx, _ = vp.world_to_screen(world_x, 0.0)
            is_major = (i % subdiv == 0)
            color = major_color if is_major else minor_color
            canvas.create_line(
                sx, 0.0, sx, vp.world_to_screen(0.0, wy2)[1] + 100.0,
                fill=color,
                width=1.0,
                tags=self.TAG_GRID,
            )

        # Horizontal lines
        for j in range(j_start, j_end + 1):
            world_y = j * step
            _, sy = vp.world_to_screen(0.0, world_y)
            is_major = (j % subdiv == 0)
            color = major_color if is_major else minor_color
            canvas.create_line(
                0.0, sy, vp.world_to_screen(wx2, 0.0)[0] + 100.0, sy,
                fill=color,
                width=1.0,
                tags=self.TAG_GRID,
            )

    def _render_lined(
        self,
        canvas: CanvasInterface,
        bg: PageBackground,
        vp: ViewportController,
        wx1: float,
        wy1: float,
        wx2: float,
        wy2: float,
    ) -> None:
        """Render horizontal lined paper layout with optional margin rule."""
        step, _ = self.calculate_lod_step(bg.size, vp.zoom, min_screen_px=16.0)
        j_start = int(math.floor(wy1 / step))
        j_end = int(math.ceil(wy2 / step))

        line_color = self.palette["minor_line"]
        for j in range(j_start, j_end + 1):
            world_y = j * step
            _, sy = vp.world_to_screen(0.0, world_y)
            canvas.create_line(
                0.0, sy, vp.world_to_screen(wx2, 0.0)[0] + 200.0, sy,
                fill=line_color,
                width=1.0,
                tags=self.TAG_GRID,
            )

        # Subtle vertical margin line at world x = 0 (or standard margin)
        if wx1 <= 0.0 <= wx2:
            margin_sx, _ = vp.world_to_screen(0.0, 0.0)
            canvas.create_line(
                margin_sx, 0.0, margin_sx, vp.world_to_screen(0.0, wy2)[1] + 200.0,
                fill=self.palette["major_line"],
                width=1.2,
                tags=self.TAG_GRID,
            )

    def _render_dotted(
        self,
        canvas: CanvasInterface,
        bg: PageBackground,
        vp: ViewportController,
        wx1: float,
        wy1: float,
        wx2: float,
        wy2: float,
    ) -> None:
        """Render intersection dot raster."""
        step, _ = self.calculate_lod_step(bg.size, vp.zoom, min_screen_px=20.0)
        i_start = int(math.floor(wx1 / step))
        i_end = int(math.ceil(wx2 / step))
        j_start = int(math.floor(wy1 / step))
        j_end = int(math.ceil(wy2 / step))

        dot_color = self.palette["dot_color"]
        radius = 1.0 if vp.zoom < 1.5 else 1.5

        # Render dots at grid nodes
        for i in range(i_start, i_end + 1):
            world_x = i * step
            sx, _ = vp.world_to_screen(world_x, 0.0)
            for j in range(j_start, j_end + 1):
                world_y = j * step
                _, sy = vp.world_to_screen(0.0, world_y)
                canvas.create_rectangle(
                    sx - radius, sy - radius, sx + radius, sy + radius,
                    fill=dot_color,
                    outline="",
                    tags=self.TAG_GRID,
                )

    def _render_isometric(
        self,
        canvas: CanvasInterface,
        bg: PageBackground,
        vp: ViewportController,
        wx1: float,
        wy1: float,
        wx2: float,
        wy2: float,
    ) -> None:
        """Render equilateral isometric lattice (horizontal + 30° diagonals + 150° diagonals)."""
        base_size = max(10.0, bg.size)
        step, _ = self.calculate_lod_step(base_size, vp.zoom, min_screen_px=18.0)
        row_height = step * (math.sqrt(3.0) / 2.0)

        j_start = int(math.floor(wy1 / row_height))
        j_end = int(math.ceil(wy2 / row_height))

        line_color = self.palette["minor_line"]
        right_sx = vp.world_to_screen(wx2, 0.0)[0] + 100.0

        # 1. Horizontal lines
        for j in range(j_start, j_end + 1):
            world_y = j * row_height
            _, sy = vp.world_to_screen(0.0, world_y)
            canvas.create_line(0.0, sy, right_sx, sy, fill=line_color, width=1.0, tags=self.TAG_GRID)

        # 2. Isometric diagonals at +60 deg and -60 deg to horizontal
        # Slope is tan(60 deg) = sqrt(3)
        # Line equation: y = sqrt(3) * x + c  =>  y - sqrt(3)*x = const
        # Line equation: y = -sqrt(3) * x + d =>  y + sqrt(3)*x = const
        sqrt3 = math.sqrt(3.0)
        diag_step = step * sqrt3

        # Range of constants spanning the visible rectangle
        # u = y - sqrt(3)*x
        u_vals = [
            wy1 - sqrt3 * wx1,
            wy1 - sqrt3 * wx2,
            wy2 - sqrt3 * wx1,
            wy2 - sqrt3 * wx2,
        ]
        u_min, u_max = min(u_vals), max(u_vals)
        k1_start = int(math.floor(u_min / diag_step))
        k1_end = int(math.ceil(u_max / diag_step))

        for k in range(k1_start, k1_end + 1):
            c = k * diag_step
            # Line: y = sqrt(3)*x + c -> x = (y - c)/sqrt(3)
            # Evaluate at y = wy1 and y = wy2
            x_top = (wy1 - c) / sqrt3
            x_bot = (wy2 - c) / sqrt3
            sx1, sy1 = vp.world_to_screen(x_top, wy1)
            sx2, sy2 = vp.world_to_screen(x_bot, wy2)
            canvas.create_line(sx1, sy1, sx2, sy2, fill=line_color, width=1.0, tags=self.TAG_GRID)

        # v = y + sqrt(3)*x
        v_vals = [
            wy1 + sqrt3 * wx1,
            wy1 + sqrt3 * wx2,
            wy2 + sqrt3 * wx1,
            wy2 + sqrt3 * wx2,
        ]
        v_min, v_max = min(v_vals), max(v_vals)
        k2_start = int(math.floor(v_min / diag_step))
        k2_end = int(math.ceil(v_max / diag_step))

        for k in range(k2_start, k2_end + 1):
            d = k * diag_step
            # Line: y = -sqrt(3)*x + d -> x = (d - y)/sqrt(3)
            x_top = (d - wy1) / sqrt3
            x_bot = (d - wy2) / sqrt3
            sx1, sy1 = vp.world_to_screen(x_top, wy1)
            sx2, sy2 = vp.world_to_screen(x_bot, wy2)
            canvas.create_line(sx1, sy1, sx2, sy2, fill=line_color, width=1.0, tags=self.TAG_GRID)
