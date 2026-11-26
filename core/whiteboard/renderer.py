"""MarwanaOS Whiteboard 1.0 — High-Performance Canvas Renderer.

Provides retained-mode rendering of all Whiteboard object types, geometric constructions,
text blocks, LaTeX math formulas, selection bounding frames, and transformation handles
onto Tkinter or MockCanvas backends.
"""
from __future__ import annotations

import math
from typing import Any, Protocol

from core.whiteboard.background_renderer import BackgroundRenderer
from core.whiteboard.document import WhiteboardPage
from core.whiteboard.function_plot import FunctionPlotObject
from core.whiteboard.models import (
    AlgebraBlockObject,
    EllipseObject,
    GeometryObject,
    LineObject,
    MathFormulaObject,
    PointObject,
    PolygonObject,
    RectangleObject,
    StrokeObject,
    TextObject,
    WhiteboardObject,
)
from core.whiteboard.render_cache import RenderCache
from core.whiteboard.selection import HandleType, SelectionHandle, SelectionManager
from core.whiteboard.viewport import ViewportController


# -----------------------------------------------------------------------------
# Mock Canvas for Headless Execution & Unittests
# -----------------------------------------------------------------------------

class MockCanvasItem:
    def __init__(self, item_id: int, item_type: str, coords: list[float], kwargs: dict[str, Any]) -> None:
        self.item_id = item_id
        self.item_type = item_type
        self.coords = list(coords)
        self.kwargs = dict(kwargs)
        self.tags = set()
        tag_val = kwargs.get("tags")
        if isinstance(tag_val, (list, tuple, set)):
            self.tags.update(str(t) for t in tag_val)
        elif tag_val:
            self.tags.add(str(tag_val))


class MockCanvas:
    """In-memory Tkinter-compatible Canvas mock for headless testing and benchmarking."""

    def __init__(self, width: int = 1200, height: int = 800) -> None:
        self.width = width
        self.height = height
        self._next_id = 1
        self._items: dict[int, MockCanvasItem] = {}
        self._draw_order: list[int] = []

    def create_line(self, *coords: float, **kwargs: Any) -> int:
        item_id = self._next_id
        self._next_id += 1
        flat_coords = [float(c) for c in coords]
        item = MockCanvasItem(item_id, "line", flat_coords, kwargs)
        self._items[item_id] = item
        self._draw_order.append(item_id)
        return item_id

    def create_rectangle(self, *coords: float, **kwargs: Any) -> int:
        item_id = self._next_id
        self._next_id += 1
        flat_coords = [float(c) for c in coords]
        item = MockCanvasItem(item_id, "rectangle", flat_coords, kwargs)
        self._items[item_id] = item
        self._draw_order.append(item_id)
        return item_id

    def create_oval(self, *coords: float, **kwargs: Any) -> int:
        item_id = self._next_id
        self._next_id += 1
        flat_coords = [float(c) for c in coords]
        item = MockCanvasItem(item_id, "oval", flat_coords, kwargs)
        self._items[item_id] = item
        self._draw_order.append(item_id)
        return item_id

    def create_polygon(self, *coords: float, **kwargs: Any) -> int:
        item_id = self._next_id
        self._next_id += 1
        flat_coords = [float(c) for c in coords]
        item = MockCanvasItem(item_id, "polygon", flat_coords, kwargs)
        self._items[item_id] = item
        self._draw_order.append(item_id)
        return item_id

    def create_text(self, *coords: float, **kwargs: Any) -> int:
        item_id = self._next_id
        self._next_id += 1
        flat_coords = [float(c) for c in coords]
        item = MockCanvasItem(item_id, "text", flat_coords, kwargs)
        self._items[item_id] = item
        self._draw_order.append(item_id)
        return item_id

    def delete(self, tag_or_id: str | int) -> None:
        if tag_or_id == "all":
            self._items.clear()
            self._draw_order.clear()
            return
        if isinstance(tag_or_id, int):
            self._items.pop(tag_or_id, None)
            if tag_or_id in self._draw_order:
                self._draw_order.remove(tag_or_id)
            return

        tag_str = str(tag_or_id)
        matching_ids = [i_id for i_id, item in self._items.items() if tag_str in item.tags]
        for i_id in matching_ids:
            self._items.pop(i_id, None)
            if i_id in self._draw_order:
                self._draw_order.remove(i_id)

    def coords(self, tag_or_id: str | int, *coords: float) -> list[float]:
        item_id = tag_or_id if isinstance(tag_or_id, int) else None
        if item_id is None:
            for i_id, itm in self._items.items():
                if str(tag_or_id) in itm.tags:
                    item_id = i_id
                    break
        if item_id is not None and item_id in self._items:
            if coords:
                self._items[item_id].coords = [float(c) for c in coords]
            return list(self._items[item_id].coords)
        return []

    def itemconfig(self, tag_or_id: str | int, **kwargs: Any) -> None:
        item_id = tag_or_id if isinstance(tag_or_id, int) else None
        items_to_update = [self._items[item_id]] if item_id and item_id in self._items else [
            itm for itm in self._items.values() if str(tag_or_id) in itm.tags
        ]
        for itm in items_to_update:
            itm.kwargs.update(kwargs)

    def tag_raise(self, tag_or_id: str | int, above_this: str | int | None = None) -> None:
        pass

    def tag_lower(self, tag_or_id: str | int, below_this: str | int | None = None) -> None:
        pass

    def find_withtag(self, tag_or_id: str | int) -> tuple[int, ...]:
        if isinstance(tag_or_id, int):
            return (tag_or_id,) if tag_or_id in self._items else ()
        tag_str = str(tag_or_id)
        return tuple(i_id for i_id, item in self._items.items() if tag_str in item.tags)

    @property
    def item_count(self) -> int:
        return len(self._items)


def _sanitize_fill(color: str | None) -> str:
    """Convert transparent or invalid Tkinter fill color strings to empty string (no fill)."""
    if not color:
        return ""
    c = str(color).strip().lower()
    if c in ("transparent", "none", ""):
        return ""
    return color


def _sanitize_stroke(color: str | None, default: str = "#EAF3F8") -> str:
    """Convert transparent or invalid stroke colors to empty string or default."""
    if not color:
        return ""
    c = str(color).strip().lower()
    if c in ("transparent", "none", ""):
        return ""
    return color


# -----------------------------------------------------------------------------
# CanvasRenderer
# -----------------------------------------------------------------------------

class CanvasRenderer:
    """Retained-mode renderer for MarwanaOS Whiteboard documents and pages."""

    TAG_DOCUMENT_OBJ: str = "doc_obj"
    TAG_SELECTION: str = "selection"
    TAG_SELECTION_HANDLE: str = "selection_handle"

    def __init__(
        self,
        canvas: Any,
        cache: RenderCache | None = None,
        is_dark_mode: bool = True,
    ) -> None:
        self.canvas = canvas
        self.cache = cache or RenderCache()
        self.is_dark_mode = is_dark_mode
        self.bg_renderer = BackgroundRenderer(cache=self.cache, is_dark_mode=is_dark_mode)

        # Retained item tracking: object_id -> list[canvas_item_id]
        self._rendered_objects: dict[str, list[int]] = {}
        # Object property fingerprint: object_id -> int hash
        self._object_fingerprints: dict[str, int] = {}

    def set_dark_mode(self, is_dark: bool) -> None:
        """Toggle dark/light theme."""
        self.is_dark_mode = is_dark
        self.bg_renderer.is_dark_mode = is_dark

    # -------------------------------------------------------------------------
    # Full Page Render (Retained Mode)
    # -------------------------------------------------------------------------

    def render_page(
        self,
        page: WhiteboardPage,
        viewport: ViewportController,
        screen_w: float,
        screen_h: float,
        selection_mgr: SelectionManager | None = None,
        force_full_redraw: bool = False,
    ) -> None:
        """Render the complete page including background, objects, and selection frame."""
        # 1. Background
        self.bg_renderer.render(self.canvas, page.background, viewport, screen_w, screen_h)

        if force_full_redraw:
            self.canvas.delete(self.TAG_DOCUMENT_OBJ)
            self._rendered_objects.clear()
            self._object_fingerprints.clear()

        # 2. Reconcile objects
        current_page_ids = set()
        anchor_lookup = {o.id: o for o in page.objects if o.kind in ("point", "geo_midpoint")}

        for obj in page.objects:
            if not obj.visible:
                self._remove_object(obj.id)
                continue

            current_page_ids.add(obj.id)
            fp = self._compute_object_fingerprint(obj, viewport)
            if self._object_fingerprints.get(obj.id) != fp or obj.id not in self._rendered_objects:
                # Remove stale canvas items for this object and redraw it
                self._remove_object(obj.id)
                item_ids = self._render_single_object(obj, viewport, anchor_lookup)
                self._rendered_objects[obj.id] = item_ids
                self._object_fingerprints[obj.id] = fp

        # 3. Purge objects that no longer exist on the page
        stale_ids = set(self._rendered_objects.keys()) - current_page_ids
        for s_id in stale_ids:
            self._remove_object(s_id)

        # 4. Render selection overlay on top
        self.render_selection(selection_mgr, page, viewport)

    def _remove_object(self, object_id: str) -> None:
        """Delete an object's visual canvas items."""
        tag = f"obj_{object_id}"
        self.canvas.delete(tag)
        self._rendered_objects.pop(object_id, None)
        self._object_fingerprints.pop(object_id, None)

    def _compute_object_fingerprint(self, obj: WhiteboardObject, vp: ViewportController) -> int:
        """Compute integer hash of object state combined with viewport state for retained diffing."""
        # Include viewport zoom & offsets rounded to avoid micro-jitter
        vp_state = (round(vp.zoom, 4), round(vp.offset_x, 1), round(vp.offset_y, 1))
        # Hash core properties
        core_state = (
            obj.id,
            obj.kind,
            obj.stroke,
            obj.fill,
            obj.stroke_width,
            obj.stroke_style,
            obj.opacity,
            obj.rotation,
            obj.z_index,
        )
        extra: Any = None
        if isinstance(obj, StrokeObject):
            extra = (len(obj.points), obj.is_highlighter, tuple(obj.points[:4]) if obj.points else ())
        elif isinstance(obj, LineObject):
            extra = (obj.start, obj.end, obj.arrow_start, obj.arrow_end)
        elif isinstance(obj, RectangleObject):
            extra = (obj.x, obj.y, obj.width, obj.height, obj.corner_radius)
        elif isinstance(obj, EllipseObject):
            extra = (obj.cx, obj.cy, obj.rx, obj.ry)
        elif isinstance(obj, PolygonObject):
            extra = (len(obj.points), obj.closed, tuple(obj.points[:4]) if obj.points else ())
        elif isinstance(obj, PointObject):
            extra = (obj.x, obj.y, obj.label, obj.point_style)
        elif isinstance(obj, GeometryObject):
            extra = (obj.geo_type, tuple(obj.anchor_ids), tuple(obj.coords), obj.label)
        elif isinstance(obj, TextObject):
            extra = (obj.x, obj.y, obj.text, obj.font_size, obj.font_family, obj.bold, obj.italic, obj.align)
        elif isinstance(obj, MathFormulaObject):
            extra = (obj.x, obj.y, obj.latex, obj.is_display, obj.font_size)
        elif isinstance(obj, AlgebraBlockObject):
            extra = (obj.x, obj.y, obj.original_expression, tuple(obj.solutions), len(obj.steps), obj.interval_notation)

        return hash((core_state, extra, vp_state))

    # -------------------------------------------------------------------------
    # Single Object Rendering
    # -------------------------------------------------------------------------

    def _render_single_object(
        self,
        obj: WhiteboardObject,
        vp: ViewportController,
        anchor_lookup: dict[str, Any],
    ) -> list[int]:
        """Dispatch rendering to appropriate concrete object routine."""
        item_tag = f"obj_{obj.id}"
        common_tags = (self.TAG_DOCUMENT_OBJ, item_tag)

        if isinstance(obj, StrokeObject):
            return self._draw_stroke(obj, vp, common_tags)
        elif isinstance(obj, LineObject):
            return self._draw_line(obj, vp, common_tags)
        elif isinstance(obj, RectangleObject):
            return self._draw_rectangle(obj, vp, common_tags)
        elif isinstance(obj, EllipseObject):
            return self._draw_ellipse(obj, vp, common_tags)
        elif isinstance(obj, PolygonObject):
            return self._draw_polygon(obj, vp, common_tags)
        elif isinstance(obj, PointObject):
            return self._draw_point(obj, vp, common_tags)
        elif isinstance(obj, GeometryObject):
            return self._draw_geometry(obj, vp, common_tags, anchor_lookup)
        elif isinstance(obj, TextObject):
            return self._draw_text(obj, vp, common_tags)
        elif isinstance(obj, MathFormulaObject):
            return self._draw_math_formula(obj, vp, common_tags)
        elif isinstance(obj, FunctionPlotObject):
            return self._draw_function_plot(obj, vp, common_tags)
        elif isinstance(obj, AlgebraBlockObject):
            return self._draw_algebra_block(obj, vp, common_tags)
        return []

    def _draw_stroke(self, stroke: StrokeObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render freehand stroke with Catmull-Rom smoothing and optional highlighter mode."""
        if not stroke.points:
            return []

        # Convert points to screen coordinates
        flat_screen_coords: list[float] = []
        for pt in stroke.points:
            sx, sy = vp.world_to_screen(pt[0], pt[1])
            flat_screen_coords.extend((sx, sy))

        if len(flat_screen_coords) < 4:
            # Single dot stroke
            sx, sy = flat_screen_coords[0], flat_screen_coords[1]
            r = max(1.5, (stroke.stroke_width * vp.zoom) / 2.0)
            item_id = self.canvas.create_oval(
                sx - r, sy - r, sx + r, sy + r,
                fill=stroke.stroke,
                outline="",
                tags=tags,
            )
            return [item_id]

        width = max(1.0, stroke.stroke_width * vp.zoom)
        kwargs: dict[str, Any] = {
            "fill": stroke.stroke,
            "width": width,
            "capstyle": "round",
            "joinstyle": "round",
            "smooth": True,
            "tags": tags,
        }
        if stroke.is_highlighter:
            kwargs["width"] = max(12.0, width * 3.0)
            kwargs["capstyle"] = "projecting"
            kwargs["stipple"] = "gray50"

        item_id = self.canvas.create_line(
            *flat_screen_coords,
            **kwargs,
        )
        return [item_id]

    def _draw_line(self, line: LineObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render straight line or vector with optional arrowheads."""
        sx1, sy1 = vp.world_to_screen(line.start[0], line.start[1])
        sx2, sy2 = vp.world_to_screen(line.end[0], line.end[1])

        arrow_setting = None
        if line.arrow_start and line.arrow_end:
            arrow_setting = "both"
        elif line.arrow_start:
            arrow_setting = "first"
        elif line.arrow_end:
            arrow_setting = "last"

        dash_setting = (5, 3) if line.stroke_style == "dashed" else ()
        width = max(1.0, line.stroke_width * vp.zoom)

        kwargs: dict[str, Any] = {
            "fill": line.stroke,
            "width": width,
            "capstyle": "round",
            "tags": tags,
        }
        if arrow_setting:
            kwargs["arrow"] = arrow_setting
            kwargs["arrowshape"] = (12, 14, 5)
        if dash_setting:
            kwargs["dash"] = dash_setting

        item_id = self.canvas.create_line(sx1, sy1, sx2, sy2, **kwargs)
        return [item_id]

    def _draw_rectangle(self, rect: RectangleObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render axis-aligned or rotated rectangle with optional rounded corners."""
        width = max(1.0, rect.stroke_width * vp.zoom)
        fill_color = _sanitize_fill(rect.fill)
        stroke_color = _sanitize_stroke(rect.stroke) if rect.stroke_width > 0 else ""

        if math.isclose(rect.rotation, 0.0, abs_tol=1e-5):
            # Axis-aligned rectangle
            sx1, sy1 = vp.world_to_screen(rect.x, rect.y)
            sx2, sy2 = vp.world_to_screen(rect.x + rect.width, rect.y + rect.height)
            item_id = self.canvas.create_rectangle(
                sx1, sy1, sx2, sy2,
                outline=stroke_color,
                fill=fill_color,
                width=width,
                tags=tags,
            )
            return [item_id]

        # Rotated rectangle: compute 4 corner vertices in world space then convert
        cx = rect.x + rect.width / 2.0
        cy = rect.y + rect.height / 2.0
        hw, hh = rect.width / 2.0, rect.height / 2.0
        rad = math.radians(rect.rotation)

        corners = [
            (-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)
        ]
        poly_coords: list[float] = []
        cos_t, sin_t = math.cos(rad), math.sin(rad)
        for lx, ly in corners:
            wx = cx + (lx * cos_t - ly * sin_t)
            wy = cy + (lx * sin_t + ly * cos_t)
            sx, sy = vp.world_to_screen(wx, wy)
            poly_coords.extend((sx, sy))

        item_id = self.canvas.create_polygon(
            *poly_coords,
            outline=stroke_color,
            fill=fill_color,
            width=width,
            tags=tags,
        )
        return [item_id]

    def _draw_ellipse(self, el: EllipseObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render circle, ellipse or rotated oval."""
        width = max(1.0, el.stroke_width * vp.zoom)
        fill_color = _sanitize_fill(el.fill)
        stroke_color = _sanitize_stroke(el.stroke) if el.stroke_width > 0 else ""

        if math.isclose(el.rotation, 0.0, abs_tol=1e-5):
            # Standard axis-aligned oval
            sx1, sy1 = vp.world_to_screen(el.cx - el.rx, el.cy - el.ry)
            sx2, sy2 = vp.world_to_screen(el.cx + el.rx, el.cy + el.ry)
            item_id = self.canvas.create_oval(
                sx1, sy1, sx2, sy2,
                outline=stroke_color,
                fill=fill_color,
                width=width,
                tags=tags,
            )
            return [item_id]

        # Rotated ellipse: sample 36 points on perimeter
        rad = math.radians(el.rotation)
        cos_t, sin_t = math.cos(rad), math.sin(rad)
        poly_coords: list[float] = []
        num_samples = 36
        for step in range(num_samples):
            phi = (2.0 * math.pi * step) / num_samples
            lx = el.rx * math.cos(phi)
            ly = el.ry * math.sin(phi)
            wx = el.cx + (lx * cos_t - ly * sin_t)
            wy = el.cy + (lx * sin_t + ly * cos_t)
            sx, sy = vp.world_to_screen(wx, wy)
            poly_coords.extend((sx, sy))

        item_id = self.canvas.create_polygon(
            *poly_coords,
            outline=stroke_color,
            fill=fill_color,
            width=width,
            smooth=True,
            tags=tags,
        )
        return [item_id]

    def _draw_polygon(self, poly: PolygonObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render closed or open polygon."""
        if not poly.points:
            return []

        screen_coords: list[float] = []
        for pt in poly.points:
            sx, sy = vp.world_to_screen(pt[0], pt[1])
            screen_coords.extend((sx, sy))

        width = max(1.0, poly.stroke_width * vp.zoom)
        fill_color = _sanitize_fill(poly.fill)
        stroke_color = _sanitize_stroke(poly.stroke) if poly.stroke_width > 0 else ""

        if poly.closed:
            item_id = self.canvas.create_polygon(
                *screen_coords,
                outline=stroke_color,
                fill=fill_color,
                width=width,
                tags=tags,
            )
            return [item_id]
        else:
            item_id = self.canvas.create_line(
                *screen_coords,
                fill=stroke_color,
                width=width,
                tags=tags,
            )
            return [item_id]

    def _draw_point(self, pt: PointObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render interactive point marker and text label."""
        sx, sy = vp.world_to_screen(pt.x, pt.y)
        r = 4.5
        items: list[int] = []

        if pt.point_style == "ring":
            item_id = self.canvas.create_oval(
                sx - r, sy - r, sx + r, sy + r,
                outline=pt.stroke,
                fill="",
                width=2.0,
                tags=tags,
            )
            items.append(item_id)
        elif pt.point_style == "cross":
            i1 = self.canvas.create_line(sx - r, sy - r, sx + r, sy + r, fill=pt.stroke, width=2.0, tags=tags)
            i2 = self.canvas.create_line(sx - r, sy + r, sx + r, sy - r, fill=pt.stroke, width=2.0, tags=tags)
            items.extend((i1, i2))
        else:
            # Solid dot (default)
            item_id = self.canvas.create_oval(
                sx - r, sy - r, sx + r, sy + r,
                fill=pt.stroke,
                outline="",
                tags=tags,
            )
            items.append(item_id)

        if pt.label:
            lbl_id = self.canvas.create_text(
                sx + 10.0, sy - 10.0,
                text=pt.label,
                fill=pt.stroke,
                font=("Segoe UI", 10, "bold"),
                anchor="w",
                tags=tags,
            )
            items.append(lbl_id)

        return items

    def _draw_geometry(
        self,
        geo: GeometryObject,
        vp: ViewportController,
        tags: tuple[str, ...],
        anchor_lookup: dict[str, Any],
    ) -> list[int]:
        """Render dynamic geometry primitives referencing anchor points."""
        items: list[int] = []
        width = max(1.0, geo.stroke_width * vp.zoom)
        stroke_color = geo.stroke or "#58D6E8"

        anchors = [anchor_lookup.get(a_id) for a_id in geo.anchor_ids if a_id in anchor_lookup]

        if geo.geo_type in ("segment", "geo_segment") and len(anchors) >= 2:
            a, b = anchors[0], anchors[1]
            sx1, sy1 = vp.world_to_screen(a.x, a.y)
            sx2, sy2 = vp.world_to_screen(b.x, b.y)
            it = self.canvas.create_line(sx1, sy1, sx2, sy2, fill=stroke_color, width=width, tags=tags)
            items.append(it)

        elif geo.geo_type in ("midpoint", "geo_midpoint") and len(anchors) >= 2:
            a, b = anchors[0], anchors[1]
            mx = (a.x + b.x) / 2.0
            my = (a.y + b.y) / 2.0
            smx, smy = vp.world_to_screen(mx, my)
            r = 4.0
            it_pt = self.canvas.create_oval(smx - r, smy - r, smx + r, smy + r, fill=stroke_color, outline="", tags=tags)
            it_txt = self.canvas.create_text(smx + 8.0, smy - 8.0, text="M", fill=stroke_color, font=("Segoe UI", 9, "bold"), anchor="w", tags=tags)
            items.extend((it_pt, it_txt))

        elif geo.geo_type in ("circle", "geo_circle") and len(anchors) >= 1:
            center = anchors[0]
            radius = 50.0
            if len(anchors) >= 2:
                # Radius defined by distance from center to point 2
                p2 = anchors[1]
                radius = math.hypot(p2.x - center.x, p2.y - center.y)
            elif len(geo.coords) >= 3:
                radius = float(geo.coords[2])

            sx1, sy1 = vp.world_to_screen(center.x - radius, center.y - radius)
            sx2, sy2 = vp.world_to_screen(center.x + radius, center.y + radius)
            it = self.canvas.create_oval(sx1, sy1, sx2, sy2, outline=stroke_color, fill="", width=width, tags=tags)
            items.append(it)

        elif geo.geo_type in ("line", "perpendicular_line", "parallel_line", "perpendicular_bisector", "angle_bisector"):
            # Infinite lines or extended rays
            if len(geo.coords) >= 4:
                x1, y1, x2, y2 = geo.coords[0], geo.coords[1], geo.coords[2], geo.coords[3]
                sx1, sy1 = vp.world_to_screen(x1, y1)
                sx2, sy2 = vp.world_to_screen(x2, y2)
                dash = (6, 3) if "bisector" in geo.geo_type else ()
                it = self.canvas.create_line(sx1, sy1, sx2, sy2, fill=stroke_color, width=width, dash=dash, tags=tags)
                items.append(it)

        elif geo.geo_type == "ray" and len(geo.coords) >= 4:
            x1, y1, x2, y2 = geo.coords[0], geo.coords[1], geo.coords[2], geo.coords[3]
            sx1, sy1 = vp.world_to_screen(x1, y1)
            sx2, sy2 = vp.world_to_screen(x2, y2)
            it = self.canvas.create_line(sx1, sy1, sx2, sy2, fill=stroke_color, width=width, arrow="last", arrowshape=(10, 12, 4), tags=tags)
            items.append(it)

        elif geo.geo_type == "angle" and len(geo.coords) >= 6:
            # Angle arc ABC
            ax, ay, bx, by, cx, cy = geo.coords[:6]
            sbx, sby = vp.world_to_screen(bx, by)
            # Draw angle measurement text
            if geo.measurement_value is not None:
                lbl = self.canvas.create_text(
                    sbx + 12.0, sby - 12.0,
                    text=f"{geo.measurement_value}°",
                    fill=stroke_color,
                    font=("Segoe UI", 10, "bold"),
                    tags=tags,
                )
                items.append(lbl)

        return items

    def _draw_text(self, txt: TextObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render multiline text block with zoom-scaled typography."""
        sx, sy = vp.world_to_screen(txt.x, txt.y)
        scaled_size = max(8, int(round(txt.font_size * vp.zoom)))
        style_parts = []
        if txt.bold:
            style_parts.append("bold")
        if txt.italic:
            style_parts.append("italic")
        style_str = " ".join(style_parts) if style_parts else "normal"
        font_tuple = (txt.font_family, scaled_size, style_str)

        anchor = "nw"
        if txt.align == "center":
            anchor = "n"
        elif txt.align == "right":
            anchor = "ne"

        item_id = self.canvas.create_text(
            sx, sy,
            text=txt.text,
            fill=txt.stroke or ("#101B2A" if not self.is_dark_mode else "#EAF3F8"),
            font=font_tuple,
            anchor=anchor,
            justify=txt.align,
            tags=tags,
        )
        return [item_id]

    def _draw_math_formula(self, form: MathFormulaObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render formatted mathematical formula text."""
        sx, sy = vp.world_to_screen(form.x, form.y)
        scaled_size = max(9, int(round(form.font_size * vp.zoom)))
        if form.is_display:
            scaled_size = int(scaled_size * 1.25)

        rendered_str = form.rendered_text or form.latex
        font_tuple = ("Segoe UI", scaled_size, "italic" if not form.is_display else "normal")

        item_id = self.canvas.create_text(
            sx, sy,
            text=rendered_str,
            fill=form.stroke or "#EAF3F8",
            font=font_tuple,
            anchor="nw",
            tags=tags,
        )
        return [item_id]

    def _draw_function_plot(self, plot: FunctionPlotObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render mathematical function curve y = f(x) with discontinuity clipping across visible viewport."""
        # Query visible world rectangle
        # Screen dimensions approximated from canvas or default 1200x800
        sw = float(getattr(self.canvas, "winfo_width", lambda: 1200)() or 1200)
        sh = float(getattr(self.canvas, "winfo_height", lambda: 800)() or 800)
        wx1, wy1, wx2, wy2 = vp.get_visible_world_rect(sw, sh)

        # Domain bounds
        x_start = max(wx1, plot.domain_min) if plot.domain_min is not None else wx1
        x_end = min(wx2, plot.domain_max) if plot.domain_max is not None else wx2

        if x_start >= x_end:
            return []

        # Number of samples scaled with screen width for optimal crispness
        num_samples = max(200, int(sw / 3.0))
        dx = (x_end - x_start) / float(num_samples)

        items: list[int] = []
        polyline_segments: list[list[float]] = []
        current_segment: list[float] = []
        prev_y: float | None = None

        width = max(1.5, plot.stroke_width * vp.zoom)
        curve_color = plot.color or plot.stroke or "#7C3AED"

        for i in range(num_samples + 1):
            cur_x = x_start + i * dx
            # In Cartesian system, math y is positive upwards, world canvas y increases downwards: world_y = -f(x)
            fx = plot.evaluate(cur_x)

            if math.isnan(fx) or math.isinf(fx):
                if len(current_segment) >= 4:
                    polyline_segments.append(current_segment)
                current_segment = []
                prev_y = None
                continue

            # Vertical discontinuity threshold (e.g. 1/x asymptote)
            if prev_y is not None and abs(fx - prev_y) > (wy2 - wy1) * 0.8:
                if len(current_segment) >= 4:
                    polyline_segments.append(current_segment)
                current_segment = []
                prev_y = fx
                continue

            prev_y = fx
            world_y = -fx  # Convert math y to canvas world y
            sx, sy = vp.world_to_screen(cur_x, world_y)

            # Cull samples that are massively outside screen height to save canvas rendering time
            if -sh <= sy <= 2 * sh:
                current_segment.extend((sx, sy))
            else:
                if len(current_segment) >= 4:
                    polyline_segments.append(current_segment)
                current_segment = []

        if len(current_segment) >= 4:
            polyline_segments.append(current_segment)

        # Draw lines for each continuous segment
        for seg in polyline_segments:
            line_id = self.canvas.create_line(
                *seg,
                fill=curve_color,
                width=width,
                capstyle="round",
                joinstyle="round",
                smooth=True,
                tags=tags,
            )
            items.append(line_id)

        # Draw function name label near right side
        if polyline_segments and len(polyline_segments[-1]) >= 2:
            last_sx, last_sy = polyline_segments[-1][-2], polyline_segments[-1][-1]
            if hasattr(self.canvas, "create_text"):
                lbl_id = getattr(self.canvas, "create_text")(
                    last_sx + 10.0, last_sy,
                    text=f"{plot.name}(x) = {plot.expression}",
                    fill=curve_color,
                    font=("Segoe UI", 10, "bold"),
                    anchor="w",
                    tags=tags,
                )
                items.append(lbl_id)

        return items

    def _draw_algebra_block(self, blk: AlgebraBlockObject, vp: ViewportController, tags: tuple[str, ...]) -> list[int]:
        """Render card displaying equation solving steps, solutions, and interval lines."""
        sx1, sy1 = vp.world_to_screen(blk.x, blk.y)
        sx2, sy2 = vp.world_to_screen(blk.x + blk.card_width, blk.y + blk.card_height)
        items: list[int] = []

        # 1. Card container with rounded appearance and subtle border
        card_id = self.canvas.create_rectangle(
            sx1, sy1, sx2, sy2,
            fill=blk.card_bg,
            outline="#E5E7EB",
            width=1.5,
            tags=tags,
        )
        items.append(card_id)

        # 2. Header banner accent bar
        accent_bar = self.canvas.create_rectangle(
            sx1, sy1, sx2, sy1 + 28,
            fill="#F5F3FF",
            outline="#E5E7EB",
            width=1.0,
            tags=tags,
        )
        items.append(accent_bar)

        # 3. Header title
        title_id = self.canvas.create_text(
            sx1 + 10, sy1 + 14,
            text=f"🧮 {blk.title}: {blk.original_expression}",
            fill=blk.accent_color,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
            tags=tags,
        )
        items.append(title_id)

        # 4. Derivation steps
        cur_y = sy1 + 38
        for i, step_dict in enumerate(blk.steps):
            expr = step_dict.get("expression", "")
            exp = step_dict.get("explanation", "")

            # Expr text
            e_id = self.canvas.create_text(
                sx1 + 16, cur_y,
                text=expr,
                fill="#1F2937",
                font=("Consolas", 10, "bold"),
                anchor="w",
                tags=tags,
            )
            items.append(e_id)

            # Explanation pill/annotation
            if exp:
                exp_id = self.canvas.create_text(
                    sx2 - 12, cur_y,
                    text=f"// {exp}",
                    fill="#6B7280",
                    font=("Segoe UI", 9, "italic"),
                    anchor="e",
                    tags=tags,
                )
                items.append(exp_id)

            cur_y += 24

        # 5. Final Solutions
        if blk.solutions:
            sol_banner = self.canvas.create_rectangle(
                sx1 + 8, cur_y, sx2 - 8, cur_y + 26,
                fill="#EDE9FE",
                outline="#C4B5FD",
                width=1.0,
                tags=tags,
            )
            items.append(sol_banner)

            sol_text = ",  ".join(blk.solutions)
            s_id = self.canvas.create_text(
                sx1 + 14, cur_y + 13,
                text=f"✓  {sol_text}",
                fill="#5B21B6",
                font=("Segoe UI", 10, "bold"),
                anchor="w",
                tags=tags,
            )
            items.append(s_id)
            cur_y += 32

        # 6. Number line for interval inequalities
        if blk.interval_notation and "[" in blk.interval_notation or "(" in blk.interval_notation:
            nl_y = cur_y + 14
            line_start = sx1 + 30
            line_end = sx2 - 30

            # Axis line with arrows
            nl_id = self.canvas.create_line(
                line_start, nl_y, line_end, nl_y,
                fill="#9CA3AF",
                width=1.5,
                arrow="both",
                arrowshape=(6, 8, 3),
                tags=tags,
            )
            items.append(nl_id)

            # Center interval label
            inv_lbl = self.canvas.create_text(
                (line_start + line_end) / 2.0, nl_y - 12,
                text=f"Interval: {blk.interval_notation}",
                fill="#7C3AED",
                font=("Segoe UI", 9, "bold"),
                anchor="center",
                tags=tags,
            )
            items.append(inv_lbl)

            # Ticks at 1/4 and 3/4
            for frac in (0.35, 0.65):
                tx = line_start + (line_end - line_start) * frac
                tick_id = self.canvas.create_line(tx, nl_y - 4, tx, nl_y + 4, fill="#4B5563", width=1.5, tags=tags)
                items.append(tick_id)

        return items

    # -------------------------------------------------------------------------
    # Selection Bounding Frame & Transformation Handles
    # -------------------------------------------------------------------------

    def render_selection(
        self,
        selection_mgr: SelectionManager | None,
        page: WhiteboardPage,
        vp: ViewportController,
    ) -> None:
        """Render selection rectangle and 8 transformation handles + 1 rotation handle."""
        self.canvas.delete(self.TAG_SELECTION)
        self.canvas.delete(self.TAG_SELECTION_HANDLE)

        if selection_mgr is None or not selection_mgr.has_selection:
            return

        bounds = selection_mgr.selection_bounds(page)
        if bounds is None:
            return

        # Convert bounding box to screen coordinates
        sx1, sy1, sx2, sy2 = vp.world_to_screen_rect(bounds)
        pad = 6.0
        sx1 -= pad
        sy1 -= pad
        sx2 += pad
        sy2 += pad

        # Selection frame
        from core.config import accent_color as _accent
        accent_color = _accent()  # Marwana accent
        self.canvas.create_rectangle(
            sx1, sy1, sx2, sy2,
            outline=accent_color,
            dash=(4, 3),
            width=1.5,
            tags=self.TAG_SELECTION,
        )

        # Retrieve handles from selection manager
        handles = selection_mgr.get_handles(page, handle_size=8.0, rotation_offset=24.0)
        handle_fill = "#09111D" if self.is_dark_mode else "#FAFCFF"

        for h_type, handle in handles.items():
            hsx, hsy = vp.world_to_screen(handle.x, handle.y)
            sz = handle.size

            if h_type == HandleType.ROTATION:
                # Rotation handle: circular with leader line
                top_mid_sx, top_mid_sy = vp.world_to_screen(handle.x, bounds[1])
                self.canvas.create_line(
                    top_mid_sx, top_mid_sy - pad, hsx, hsy,
                    fill=accent_color,
                    width=1.2,
                    tags=self.TAG_SELECTION,
                )
                r = sz / 2.0
                self.canvas.create_oval(
                    hsx - r, hsy - r, hsx + r, hsy + r,
                    outline=accent_color,
                    fill=handle_fill,
                    width=1.5,
                    tags=(self.TAG_SELECTION_HANDLE, f"handle_{h_type.name.lower()}"),
                )
            else:
                # 8 Bounding resize handles: square
                half = sz / 2.0
                self.canvas.create_rectangle(
                    hsx - half, hsy - half, hsx + half, hsy + half,
                    outline=accent_color,
                    fill=handle_fill,
                    width=1.5,
                    tags=(self.TAG_SELECTION_HANDLE, f"handle_{h_type.name.lower()}"),
                )
