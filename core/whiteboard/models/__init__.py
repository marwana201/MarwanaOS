"""Whiteboard object model package and polymorphic factory."""
from __future__ import annotations

from typing import Any

from core.whiteboard.models.base import WhiteboardObject, generate_id
from core.whiteboard.models.stroke import StrokeObject
from core.whiteboard.models.shapes import LineObject, RectangleObject, EllipseObject, PolygonObject
from core.whiteboard.models.geometry import PointObject, GeometryObject
from core.whiteboard.models.text import TextObject
from core.whiteboard.models.math_formula import MathFormulaObject
from core.whiteboard.function_plot import FunctionPlotObject
from core.whiteboard.models.algebra_block import AlgebraBlockObject

_MODEL_REGISTRY: dict[str, type[WhiteboardObject]] = {
    "stroke": StrokeObject,
    "pen": StrokeObject,
    "line": LineObject,
    "segment": LineObject,
    "rectangle": RectangleObject,
    "rect": RectangleObject,
    "ellipse": EllipseObject,
    "circle": EllipseObject,
    "polygon": PolygonObject,
    "triangle": PolygonObject,
    "point": PointObject,
    "geometry": GeometryObject,
    "geo_segment": GeometryObject,
    "geo_midpoint": GeometryObject,
    "geo_circle": GeometryObject,
    "text": TextObject,
    "math_formula": MathFormulaObject,
    "formula": MathFormulaObject,
    "latex": MathFormulaObject,
    "function_plot": FunctionPlotObject,
    "function": FunctionPlotObject,
    "plot": FunctionPlotObject,
    "algebra_block": AlgebraBlockObject,
    "algebra": AlgebraBlockObject,
}


def create_object_from_dict(d: dict[str, Any]) -> WhiteboardObject:
    """Instantiate the appropriate concrete WhiteboardObject from dictionary."""
    kind = str(d.get("kind", "stroke")).lower()
    cls = _MODEL_REGISTRY.get(kind, StrokeObject)
    return cls.from_dict(d)


__all__ = [
    "WhiteboardObject",
    "generate_id",
    "StrokeObject",
    "LineObject",
    "RectangleObject",
    "EllipseObject",
    "PolygonObject",
    "PointObject",
    "GeometryObject",
    "TextObject",
    "MathFormulaObject",
    "FunctionPlotObject",
    "AlgebraBlockObject",
    "create_object_from_dict",
]
