"""Bridge between Math Studio worksheets and Whiteboard objects.

Converts Math Studio document blocks (questions, instructions, linear graphs
and geometric figures) into positioned ``WhiteboardObject`` instances that can
be inserted onto a whiteboard page via ``ModernWhiteboardApp.add_objects``.
"""
from __future__ import annotations

from typing import Any

from core.whiteboard.models import (
    EllipseObject,
    FunctionPlotObject,
    LineObject,
    MathFormulaObject,
    PolygonObject,
    RectangleObject,
    TextObject,
)

CONTENT_WIDTH = 560.0
FIGURE_WIDTH = 220.0
GRAPH_HEIGHT = 240.0
ACCENT = "#2563EB"
TITLE_COLOR = "#EAF3F8"


def _text(x: float, y: float, content: str, size: float = 16.0,
          bold: bool = False, color: str = TITLE_COLOR) -> TextObject:
    return TextObject(x=x, y=y, text=content, font_size=size, bold=bold,
                      stroke=color, width=CONTENT_WIDTH)


def _height(obj) -> float:
    """Approximate rendered height of a positioned object via its bounds."""
    try:
        _, y1, _, y2 = obj.bounds()
        return max(0.0, y2 - y1)
    except Exception:
        return 40.0


def _fmt(value: float) -> str:
    return f"{value:g}"


def _graph_expression(block: dict[str, Any]) -> str:
    slope = float(block.get("slope", 1) or 0)
    intercept = float(block.get("intercept", 0) or 0)
    return f"{_fmt(slope)}*x+({_fmt(intercept)})"


def _graph_label(block: dict[str, Any]) -> str:
    slope = _fmt(float(block.get("slope", 1) or 0))
    intercept = float(block.get("intercept", 0) or 0)
    sign = "+" if intercept >= 0 else "−"
    return f"y = {slope}x {sign} {_fmt(abs(intercept))}"


def _figure_objects(kind: str, x: float, y: float) -> list:
    """Create whiteboard shape objects for a Math Studio figure block."""
    w, h = FIGURE_WIDTH, 140.0
    if kind == "rectangle":
        return [RectangleObject(x=x, y=y, width=w, height=h, stroke_width=3.0)]
    if kind == "triangle":
        return [PolygonObject(
            points=[(x, y + h), (x + w / 2.0, y), (x + w, y + h)],
            closed=True, stroke_width=3.0,
        )]
    if kind == "circle":
        r = h / 2.0
        return [EllipseObject(cx=x + r, cy=y + r, rx=r, ry=r, stroke_width=3.0)]
    if kind == "cuboid":
        # Front face plus offset back face and connecting edges.
        dx, dy = 36.0, -34.0
        bw, bh = w * 0.72, h * 0.62
        front = RectangleObject(x=x, y=y + h - bh, width=bw, height=bh, stroke_width=2.5)
        back = RectangleObject(x=x + dx, y=y + h - bh + dy, width=bw, height=bh,
                               stroke_width=2.5, stroke_style="dashed")
        lines = []
        for fx, fy in ((x, y + h - bh), (x + bw, y + h - bh),
                       (x + bw, y + h), (x, y + h)):
            lines.append(LineObject(start=(fx, fy), end=(fx + dx, fy + dy),
                                    stroke_width=2.0))
        return [front, back, *lines]
    return []


def document_to_whiteboard_objects(document: dict[str, Any],
                                   include_answers: bool = False,
                                   start_x: float = 0.0,
                                   start_y: float = 0.0) -> list:
    """Convert a Math Studio document into a list of whiteboard objects.

    Objects are laid out vertically starting at (start_x, start_y); callers
    (e.g. ``add_objects``) typically re-centre the batch on the viewport.
    Function plots are expression-based and have no position of their own.
    """
    objects: list = []
    x = start_x
    y = start_y
    gap = 14.0

    title = str(document.get("title") or "Werkblad").strip()
    if title:
        objects.append(_text(x, y, title, size=24.0, bold=True))
        y += _height(objects[-1]) + gap

    subtitle = str(document.get("subtitle") or "").strip()
    if subtitle:
        objects.append(_text(x, y, subtitle, size=14.0, color="#9FB3C8"))
        y += _height(objects[-1]) + gap * 1.5

    question_no = 0
    for block in document.get("blocks", []):
        kind = block.get("kind")
        prompt = str(block.get("prompt") or "").strip()
        if not prompt and kind != "graph":
            continue

        if kind == "text":
            objects.append(_text(x, y, prompt, size=16.0))
            y += _height(objects[-1]) + gap
            continue

        question_no += 1
        points = block.get("points", 1)
        label = f"{question_no}. {prompt}"
        if points not in (None, "", 1):
            label += f"  ({points} pt)"
        objects.append(_text(x, y, label, size=17.0, bold=True))
        y += _height(objects[-1]) + gap

        if kind == "graph":
            objects.append(MathFormulaObject(
                x=x, y=y, latex=_graph_label(block),
                rendered_text=_graph_label(block), font_size=22.0,
            ))
            y += _height(objects[-1]) + 6.0
            objects.append(FunctionPlotObject(
                expression=_graph_expression(block), name="f",
                color=ACCENT, stroke_width=2.5,
            ))
            y += GRAPH_HEIGHT + gap
        else:
            figure = block.get("figure")
            if figure in {"rectangle", "triangle", "circle", "cuboid"}:
                fig_objects = _figure_objects(figure, x + 20.0, y)
                objects.extend(fig_objects)
                fig_h = max((_height(o) for o in fig_objects), default=140.0)
                caption = _text(x, y + fig_h + 4.0,
                                f"Figuur: {figure}", size=12.0, color="#9FB3C8")
                objects.append(caption)
                y += fig_h + _height(caption) + gap

        if include_answers:
            answer = str(block.get("answer") or "").strip()
            explanation = str(block.get("explanation") or "").strip()
            if answer:
                objects.append(_text(x, y, f"Antwoord: {answer}", size=15.0,
                                     color="#7EE2A8"))
                y += _height(objects[-1]) + 4.0
            if explanation:
                objects.append(_text(x, y, f"Uitleg: {explanation}", size=14.0,
                                     color="#9FB3C8"))
                y += _height(objects[-1]) + 4.0
            y += gap

    return objects
