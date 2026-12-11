"""Bridge tussen MarwanaOS-apps en de Whiteboard-3.0 webapp.

Produceert NEUTRALE items (dicts) in pagina-coördinaten (y omlaag,
Quickdraw-ruimte) die de webapp via ``App.insertExternal()`` omzet in
Quickdraw-shapes en wiskunde-objecten. Vervangt de oude
``core.math_whiteboard_bridge`` + ``core.whiteboard.models``-koppeling;
die objectmodellen bestaan niet meer.

Item-kinds (geconsumeerd door whiteboard/app/src/main.js):
    text      {x, y, text, size, bold, color}
    formula   {x, y, latex}                    → math 'formule' (MathLive)
    expressie {x, y, text}                     → math 'expressie'
    function  {x, y, expr, label, color}       → math 'function'
    segment   {pts: [[x1,y1],[x2,y2]], color}  → math 'segment'
    circle    {cx, cy, rx, color}              → math 'circle'
    triangle  {pts: [[x,y]×3]}                 → math 'triangle'
    polygon   {pts: [[x,y]×n≥3]}               → math 'polygon'
    animation {x, y, spec, width, height}      → math 'animation'
    ellipse   {cx, cy, rx, ry, color}          → QD geo 'ellipse'
"""
from __future__ import annotations

from typing import Any

CONTENT_WIDTH = 560.0
FIGURE_WIDTH = 220.0
GRAPH_HEIGHT = 240.0
ACCENT = "#2563EB"
TITLE_COLOR = "#EAF3F8"
MUTED_COLOR = "#9FB3C8"
ANSWER_COLOR = "#7EE2A8"

# benaderde renderhoogtes per kind (pagina-eenheden) voor de layout
_H = {
    "title": 34.0, "text": 24.0, "formula": 30.0, "function": GRAPH_HEIGHT,
    "figure": 140.0, "caption": 18.0, "animation": 300.0,
}


def _text(x: float, y: float, content: str, size: float = 16.0,
          color: str = TITLE_COLOR) -> dict[str, Any]:
    return {"kind": "text", "x": x, "y": y, "text": content,
            "size": size, "color": color}


def _latex_only(block: dict, field: str) -> str | None:
    """LaTeX-bron als het veld exact één latex-segment bevat.

    Gemengde content (tekst + formules) blijft platte tekst — de
    whiteboard-formule-items zijn voor heldere, volledige formules.
    """
    try:
        from core.math_studio import field_segments
        segs = field_segments(block, field)
    except Exception:
        return None
    if len(segs) == 1 and segs[0].get("t") == "latex":
        v = str(segs[0].get("v") or "").strip()
        return v or None
    return None


def _advance(y: float, height: float, gap: float = 14.0) -> float:
    return y + height + gap


def _graph_expression(block: dict[str, Any]) -> str:
    slope = float(block.get("slope", 1) or 0)
    intercept = float(block.get("intercept", 0) or 0)
    return f"{slope:g}*x+({intercept:g})"


def _graph_label(block: dict[str, Any]) -> str:
    slope = f"{float(block.get('slope', 1) or 0):g}"
    intercept = float(block.get("intercept", 0) or 0)
    sign = "+" if intercept >= 0 else "−"
    return f"y = {slope}x {sign} {abs(intercept):g}"


def _figure_items(kind: str, x: float, y: float) -> list[dict[str, Any]]:
    """Neutrale items voor een Math Studio-figuurblok (pagina-coördinaten)."""
    w, h = FIGURE_WIDTH, 140.0
    items: list[dict[str, Any]] = []
    if kind == "rectangle":
        items.append({"kind": "polygon",
                      "pts": [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]})
    elif kind == "triangle":
        items.append({"kind": "triangle",
                      "pts": [[x, y + h], [x + w / 2.0, y], [x + w, y + h]]})
    elif kind == "circle":
        r = h / 2.0
        items.append({"kind": "circle", "cx": x + r, "cy": y + r, "rx": r,
                      "ry": r})
    elif kind == "cuboid":
        # voorvlak + offset achtervlak + verbindende ribben
        dx, dy = 36.0, -34.0
        bw, bh = w * 0.72, h * 0.62
        fx, fy = x, y + h - bh
        items.append({"kind": "polygon",
                      "pts": [[fx, fy], [fx + bw, fy], [fx + bw, fy + bh], [fx, fy + bh]]})
        bx, by = fx + dx, fy + dy
        items.append({"kind": "polygon",
                      "pts": [[bx, by], [bx + bw, by], [bx + bw, by + bh], [bx, by + bh]]})
        for ex, ey in ((fx, fy), (fx + bw, fy), (fx + bw, fy + bh), (fx, fy + bh)):
            items.append({"kind": "segment", "pts": [[ex, ey], [ex + dx, ey + dy]]})
    return items


def document_to_items(document: dict[str, Any],
                      include_answers: bool = False,
                      start_x: float = 0.0,
                      start_y: float = 0.0) -> list[dict[str, Any]]:
    """Math Studio-document → neutrale whiteboard-items (verticale layout)."""
    from core.math_content import model as _mc
    from core.math_content import display as _mdisp
    items: list[dict[str, Any]] = []
    x = start_x
    y = start_y
    gap = 14.0

    title = str(document.get("title") or "Werkblad").strip()
    if title:
        items.append(_text(x, y, title, size=24.0))
        y = _advance(y, _H["title"], gap)

    subtitle = str(document.get("subtitle") or "").strip()
    if subtitle:
        items.append(_text(x, y, subtitle, size=14.0, color=MUTED_COLOR))
        y = _advance(y, _H["text"], gap * 1.5)

    question_no = 0
    for block in document.get("blocks", []):
        kind = _mc.block_type(block)
        prompt = _mdisp.block_field_display(block, "prompt").strip()
        if not prompt and kind != "graph":
            continue

        if kind == "text":
            items.append(_text(x, y, prompt, size=16.0))
            y = _advance(y, _H["text"], gap)
            continue

        if kind == "animation":
            items.append(_text(x, y, f"Animation: {prompt}", size=17.0))
            y = _advance(y, _H["text"], gap)
            spec = block.get("animation")
            try:
                from core.math_animation import validate_or_raise
                clean_spec = validate_or_raise(spec)
            except (TypeError, ValueError):
                items.append(_text(x, y, "(animatie kon niet worden overgezet)",
                                   size=13.0, color=MUTED_COLOR))
                y = _advance(y, _H["animation"], gap)
            else:
                items.append({"kind": "animation", "x": x, "y": y,
                              "width": 480.0, "height": 300.0,
                              "spec": clean_spec})
                y = _advance(y, _H["animation"], gap)
            continue

        question_no += 1
        points = block.get("points", 1)
        prompt_latex = _latex_only(block, "prompt")
        if prompt_latex:
            items.append(_text(x, y, f"{question_no}.", size=17.0))
            y = _advance(y, _H["text"], 2.0)
            items.append({"kind": "formula", "x": x, "y": y,
                          "latex": prompt_latex})
            y = _advance(y, _H["formula"], gap)
        else:
            label = f"{question_no}. {prompt}"
            if points not in (None, "", 1):
                label += f"  ({points} pt)"
            items.append(_text(x, y, label, size=17.0))
            y = _advance(y, _H["text"], gap)

        if kind == "graph":
            g_label = _graph_label(block)
            items.append({"kind": "formula", "x": x, "y": y, "latex": g_label})
            y = _advance(y, _H["formula"], 6.0)
            items.append({"kind": "function", "x": x, "y": y + GRAPH_HEIGHT / 2.0,
                          "expr": _graph_expression(block), "label": g_label,
                          "color": ACCENT})
            y = _advance(y, _H["function"], gap)
        else:
            figure = block.get("figure")
            if figure in {"rectangle", "triangle", "circle", "cuboid"}:
                fig_items = _figure_items(figure, x + 20.0, y)
                items.extend(fig_items)
                caption = _text(x, y + _H["figure"] + 4.0,
                                f"Figuur: {figure}", size=12.0, color=MUTED_COLOR)
                items.append(caption)
                y = _advance(y, _H["figure"] + _H["caption"], gap)

        if include_answers:
            answer_latex = _latex_only(block, "answer")
            explanation = _mdisp.block_field_display(
                block, "explanation").strip()
            if answer_latex:
                items.append(_text(x, y, "Antwoord:", size=15.0,
                                   color=ANSWER_COLOR))
                y = _advance(y, _H["text"], 2.0)
                items.append({"kind": "formula", "x": x, "y": y,
                              "latex": answer_latex})
                y = _advance(y, _H["formula"], 4.0)
            else:
                answer = _mdisp.block_field_display(
                    block, "answer").strip()
                if answer:
                    items.append(_text(x, y, f"Antwoord: {answer}",
                                       size=15.0, color=ANSWER_COLOR))
                    y = _advance(y, _H["text"], 4.0)
            if explanation:
                items.append(_text(x, y, f"Uitleg: {explanation}", size=14.0,
                                   color=MUTED_COLOR))
                y = _advance(y, _H["text"], 4.0)
            y += gap

    return items


def algebra_result_to_items(res: Any, start_x: float = 0.0,
                            start_y: float = 0.0) -> list[dict[str, Any]]:
    """AlgebraEngine-resultaat → neutrale items (oplossing + stappen)."""
    items: list[dict[str, Any]] = []
    x, y = start_x, start_y
    kind = getattr(res, "kind", "vergelijking") or "vergelijking"
    items.append(_text(x, y, f"Algebra ({kind})", size=20.0))
    y = _advance(y, _H["title"], 10.0)

    original = str(getattr(res, "original", "") or "")
    if original:
        items.append(_text(x, y, f"Opgave: {original}", size=15.0, color=MUTED_COLOR))
        y = _advance(y, _H["text"], 6.0)

    solutions = getattr(res, "solutions", None) or []
    for sol in solutions:
        items.append({"kind": "formula", "x": x, "y": y,
                      "latex": str(sol).replace(" ", "\\,")})
        y = _advance(y, _H["formula"], 6.0)

    interval = getattr(res, "interval_notation", None)
    if interval:
        items.append(_text(x, y, f"Interval: {interval}", size=14.0,
                           color=MUTED_COLOR))
        y = _advance(y, _H["text"], 6.0)

    for step in getattr(res, "steps", None) or []:
        expr = str(getattr(step, "expression", "") or "")
        expl = str(getattr(step, "explanation", "") or "")
        line = expr + (f"   — {expl}" if expl else "")
        items.append(_text(x, y, line, size=14.0))
        y = _advance(y, _H["text"], 4.0)

    return items
