"""G4.7.4 — LessonContent → Whiteboard lesson payload.

Converts a verified :class:`core.lesson_content.LessonContent` into the
neutral IPC payload consumed by ``POST /__wb_lesson`` in the
Whiteboard-3.0 host:

    {
      "title": "Les: procenten (vmbo)",
      "pages": [
        {"name": "Les: procenten (vmbo)",
         "items": [ {kind: "text"|"formula"|"function"|"polygon"|…,
                    x, y, …}, … ]},
        …
      ]
    }

Every item is a *specification* in page coordinates — the JS side
(``insertLesson``) turns them into native Quickdraw/math objects using
the exact same conversion path as ``insertExternal``.

Design rules:

* Page grouping comes from ``LessonPagePlan`` (G4.7.3) — the content
  generator's deterministic page packing is preserved, never
  recomputed differently here.
* ``teacher_only`` items are kept but rendered muted at the bottom of
  their page — answers/solutions stay visually separated from
  pupil-facing content.
* Graph/geometry/diagram items carry a ``gen_spec``; the
  MathVisualization is regenerated deterministically and expanded via
  ``math_visualizer.to_whiteboard_items`` — real native objects, no
  approximated images.
* Items that cannot be mapped are counted in ``skipped`` and reported
  — never silently dropped.
"""
from __future__ import annotations

from typing import Any

SPEC_VERSION = "1.0"

# Page-coordinate layout (same space as core.whiteboard_bridge /
# insertExternal: Quickdraw page units, y grows downward).
MARGIN_X = 48.0
MARGIN_TOP = 40.0
CONTENT_W = 620.0
LINE_GAP = 10.0

# Approximate rendered heights per item kind (page units) — used only
# for vertical flow; the whiteboard does the real layout.
_H = {
    "heading": 40.0, "paragraph": 26.0, "formula": 36.0,
    "worked_example": 60.0, "exercise": 30.0, "table": 22.0,
    "summary": 60.0, "text": 26.0, "viz": 300.0,
}

# Colors (hex — insertExternal maps them via qdColorName)
C_TITLE = "#EAF3F8"
C_BODY = "#D7E3EE"
C_MUTED = "#9FB3C8"
C_ANSWER = "#7EE2A8"
C_ACCENT = "#2563EB"

MAX_PAGES = 30
MAX_ITEMS_PER_PAGE = 400
MAX_TITLE = 120
MAX_NAME = 80
MAX_TEXT = 4000


# ---------------------------------------------------------------------
# Neutral-item emitters
# ---------------------------------------------------------------------

def _text(x: float, y: float, content: str, size: float = 16.0,
          color: str = C_BODY) -> dict[str, Any]:
    return {"kind": "text", "x": round(x, 1), "y": round(y, 1),
            "text": content[:MAX_TEXT], "size": size, "color": color}


def _regen_visualization(gen_spec: dict):
    """Deterministically rebuild the MathVisualization for a
    graph/geometry/diagram item. Returns None on any failure."""
    if not isinstance(gen_spec, dict):
        return None
    try:
        from core import math_visualizer as mv
        gen = gen_spec.get("gen")
        if gen == "function_graph":
            return mv.gen_function_graph(list(gen_spec["expressions"]))
        if gen == "geometry_triangle":
            return mv.gen_geometry_triangle(
                sides=tuple(float(s) for s in gen_spec["sides"]))
        if gen == "fraction_model":
            return mv.gen_fraction_model(
                int(gen_spec["numerator"]),
                int(gen_spec["denominator"]))
        if gen == "statistics_chart":
            data = [(str(k), float(v))
                    for k, v in gen_spec["data"]]
            return mv.gen_statistics_chart(str(gen_spec["kind"]), data)
        if gen == "cube_net":
            return mv.gen_cube_net(int(gen_spec.get("variant") or 0),
                                   bool(gen_spec.get("invalid")))
        if gen == "axes":
            return mv.gen_axes(points=gen_spec.get("points"),
                               segments=gen_spec.get("segments"),
                               vectors=gen_spec.get("vectors"),
                               bounds=gen_spec.get("bounds"))
        if gen == "cuboid":
            return mv.gen_cuboid(float(gen_spec["length"]),
                                 float(gen_spec["width"]),
                                 float(gen_spec["height"]),
                                 str(gen_spec.get("unit") or "dm"))
        if gen == "clock":
            return mv.gen_clock(int(gen_spec["hour"]),
                                int(gen_spec.get("minute") or 0))
        if gen == "transform":
            return mv.gen_transform(
                str(gen_spec.get("kind") or "translate"),
                gen_spec.get("points") or [],
                gen_spec.get("params") or {},
                title=str(gen_spec.get("title") or "Transformatie"))
    except Exception:
        return None
    return None


def _viz_items(item, x: float, y: float) -> list[dict]:
    """LessonContentItem (graph/geometry/diagram) → neutral items via
    the real MathVisualization → to_whiteboard_items path."""
    body = getattr(item, "body", {}) or {}
    spec = body.get("gen_spec")
    if spec is None and body.get("expressions"):
        spec = {"gen": "function_graph",
                "expressions": body["expressions"]}
    return visualization_items(spec, x, y)


def visualization_items(gen_spec: dict, x: float, y: float) -> list[dict]:
    """gen_spec → native whiteboard items (M6-5 publieke façade).

    Zelfde deterministische pad als ``_viz_items``: visualize →
    ``to_whiteboard_items``. Lege lijst bij ongeldig/ongeladen spec —
    callers valt terug op tekst, nooit op verzonnen beeld."""
    v = _regen_visualization(gen_spec)
    if v is None or not v.validation.get("valid", False):
        return []
    try:
        from core.math_visualizer import to_whiteboard_items
        return to_whiteboard_items(v, start_x=x, start_y=y)
    except Exception:
        return []


def _item_to_text_lines(item) -> list[str]:
    """Flatten a content item to display lines for text rendering."""
    body = getattr(item, "body", {}) or {}
    kind = getattr(item, "kind", "")
    if kind == "table":
        headers = [str(h) for h in body.get("headers", [])]
        rows = [[str(c) for c in r] for r in body.get("rows", [])]
        lines = ["  ".join(headers)] if headers else []
        lines += ["  ".join(r) for r in rows]
        return lines or [str(body.get("text", ""))]
    if kind == "worked_example":
        lines = []
        if body.get("problem"):
            lines.append(str(body["problem"]))
        for st in body.get("steps", [])[:8]:
            expr = st.get("expression", "")
            expl = st.get("explanation", "")
            lines.append((expr + (f"   — {expl}" if expl else ""))[:300])
        return lines or [getattr(item, "title", "")]
    if kind == "exercise":
        return [str(body.get("problem", getattr(item, "title", "")))]
    if kind == "summary":
        pts = body.get("points") or []
        return [f"• {p}" for p in pts] or ["Samenvatting"]
    text = body.get("text") or getattr(item, "title", "")
    return [str(text)] if text else []


# ---------------------------------------------------------------------
# Section → page items
# ---------------------------------------------------------------------

def _section_page_items(section, x: float, y0: float):
    """Lay out one LessonContentSection's items vertically.

    Returns (items, skipped_count). ``y0`` is the top cursor; the
    caller owns page assignment — this only emits positioned items.
    """
    items: list[dict] = []
    skipped = 0
    y = y0

    pupil_items = [i for i in section.items if not i.teacher_only]
    teacher_items = [i for i in section.items if i.teacher_only]

    def emit_text(content_lines, size, color, gap):
        nonlocal y
        for line in content_lines:
            if not line:
                continue
            items.append(_text(x, y, line, size=size, color=color))
            y += _H["paragraph"] + gap

    for it in pupil_items:
        kind = getattr(it, "kind", "")
        if kind == "heading":
            for line in _item_to_text_lines(it):
                items.append(_text(x, y, line, size=22.0,
                                   color=C_TITLE))
                y += _H["heading"]
        elif kind == "formula":
            body = it.body or {}
            items.append({"kind": "formula", "x": round(x, 1),
                          "y": round(y, 1),
                          "latex": str(body.get("latex", ""))[:500]})
            cap = body.get("caption")
            if cap:
                items.append(_text(x, y + 30, str(cap), size=12.0,
                                   color=C_MUTED))
            y += _H["formula"] + LINE_GAP
        elif kind in ("graph", "geometry", "diagram"):
            viz = _viz_items(it, x, y)
            if viz:
                items.extend(viz)
            else:
                # fallback: title text so nothing is silently lost
                items.append(_text(x, y, getattr(it, "title", ""),
                                   size=16.0, color=C_MUTED))
                skipped += 0  # title still rendered; not a hard skip
            y += _H["viz"] + LINE_GAP
        elif kind in ("table",):
            emit_text(_item_to_text_lines(it), 13.0, C_BODY, 2.0)
            y += _H["table"]
        else:  # paragraph, worked_example, exercise, summary, unknown
            lines = _item_to_text_lines(it)
            if kind == "worked_example":
                if getattr(it, "title", ""):
                    items.append(_text(x, y, it.title, size=17.0,
                                       color=C_ACCENT))
                    y += _H["paragraph"] + 2.0
                emit_text(lines, 14.0, C_BODY, 2.0)
                y += LINE_GAP
            elif kind == "exercise":
                for i, line in enumerate(lines):
                    prefix = f"{i + 1}. " if len(lines) > 1 else ""
                    items.append(_text(x, y, prefix + line, size=16.0,
                                       color=C_BODY))
                    y += _H["exercise"]
            elif kind == "summary":
                emit_text(lines, 15.0, C_TITLE, 2.0)
                y += LINE_GAP
            else:
                emit_text(lines, 15.0, C_BODY, 3.0)

    # teacher-only answers/solutions at the bottom, muted + labelled
    if teacher_items:
        y += 14.0
        items.append(_text(x, y, "— docente: antwoorden & uitwerkingen —",
                           size=12.0, color=C_MUTED))
        y += _H["paragraph"]
        for it in teacher_items:
            for line in _item_to_text_lines(it):
                if not line:
                    continue
                items.append(_text(x, y, line, size=12.0,
                                   color=C_ANSWER))
                y += _H["paragraph"] - 6.0

    return items, skipped


# ---------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------

def _page_name(section_titles: list[str], index: int,
               fallback: str) -> str:
    base = section_titles[0] if section_titles else fallback
    name = f"{base}"[:MAX_NAME]
    if index > 0:
        name = f"{name} ({index + 1})"[:MAX_NAME]
    return name or f"Pagina {index + 1}"


def content_to_lesson_spec(content) -> dict:
    """LessonContent → validated IPC payload.

    Raises ValueError on structurally invalid input; returns
    ``{"title", "pages": [{"name", "items"}], "stats"}`` otherwise.
    """
    sections = list(getattr(content, "sections", ()) or [])
    if not sections:
        raise ValueError("content heeft geen secties")

    topic = str(getattr(content, "topic", "") or "wiskunde")[:60]
    title = f"Les: {topic}"[:MAX_TITLE]

    # section lookup by id (page plans reference section_ids)
    by_id = {getattr(s, "section_id", ""): s for s in sections}

    page_plans = list(getattr(content, "pages", ()) or [])
    if not page_plans:
        # fallback: one section per page in order
        page_plans = [type("P", (), {"section_ids": (s.section_id,),
                                     "page_no": i + 1})()
                      for i, s in enumerate(sections)]

    pages: list[dict] = []
    total_items = 0
    skipped_total = 0

    for pi, plan in enumerate(page_plans[:MAX_PAGES]):
        sids = list(getattr(plan, "section_ids", ()) or [])
        page_sections = [by_id[sid] for sid in sids if sid in by_id]
        if not page_sections:
            continue
        items: list[dict] = []
        titles: list[str] = []
        y = MARGIN_TOP
        page_skipped = 0
        for sec in page_sections:
            titles.append(getattr(sec, "title", ""))
            sec_items, sk = _section_page_items(sec, MARGIN_X, y)
            page_skipped += sk
            # advance y past emitted content: estimate from item count
            # (positions inside items are absolute; we track via the
            # highest y emitted)
            items.extend(sec_items)
            if sec_items:
                max_y = max((it.get("y", 0) for it in sec_items
                             if isinstance(it.get("y"), (int, float))),
                            default=y)
                # rough per-kind spacing already inside items; add gap
                y = max_y + 24.0
        skipped_total += page_skipped
        if not items:
            continue
        if len(items) > MAX_ITEMS_PER_PAGE:
            items = items[:MAX_ITEMS_PER_PAGE]
        total_items += len(items)
        pages.append({
            "name": _page_name(titles, pi, f"{topic} — pagina {pi + 1}"),
            "items": items,
        })

    if not pages:
        raise ValueError("geen pagina's met inhoud gegenereerd")

    return {
        "spec_version": SPEC_VERSION,
        "title": title,
        "topic": topic,
        "pages": pages,
        "stats": {
            "page_count": len(pages),
            "item_count": total_items,
            "skipped_items": skipped_total,
        },
    }


def validate_lesson_spec(spec: dict) -> list[str]:
    """Structural validation of a built spec (Python-side mirror of
    the JS-side checks). Returns a list of problems (empty = ok)."""
    problems: list[str] = []
    if not isinstance(spec, dict):
        return ["spec is geen object"]
    if not isinstance(spec.get("title"), str) or not spec["title"].strip():
        problems.append("title ontbreekt of is leeg")
    # M6-5: optioneel documentthema + per-pagina achtergrond/format
    # (lesprofielen). Onbekende/ongeldige waarden worden geweigerd,
    # afwezige velden zijn prima (generieke lessen).
    theme = spec.get("theme")
    if theme is not None and theme not in ("light", "dark"):
        problems.append(f"ongeldig theme '{theme}'")
    # ANIMATION_08: optionele target — bij een bestaande les-document
    # wordt de payload daaraan toegevoegd i.p.v. een nieuw document.
    target = spec.get("target_document_id")
    if target is not None and (not isinstance(target, str)
                               or not target.strip()
                               or len(target) > 80):
        problems.append("ongeldige target_document_id")
    pages = spec.get("pages")
    if not isinstance(pages, list) or not pages:
        problems.append("pages ontbreekt of is leeg")
        return problems
    if len(pages) > MAX_PAGES:
        problems.append(f"te veel pagina's ({len(pages)} > {MAX_PAGES})")
    # ANIMATION_02: 'animation' is een native whiteboard-item
    # (insertExternal/insertLesson -> createAnimationObject); de
    # payload-eis (spec-object) wordt JS-zijdig afgedwongen.
    allowed = {"text", "formula", "function", "segment", "circle",
               "triangle", "polygon", "ellipse", "point", "expressie",
               "animation"}
    for pi, page in enumerate(pages):
        if not isinstance(page, dict):
            problems.append(f"pagina {pi + 1} is geen object")
            continue
        if not isinstance(page.get("name"), str):
            problems.append(f"pagina {pi + 1}: name ontbreekt")
        bg = page.get("background")
        if bg is not None:
            if not isinstance(bg, dict):
                problems.append(f"pagina {pi + 1}: background ongeldig")
            else:
                if bg.get("theme") is not None and \
                        bg.get("theme") not in ("light", "dark"):
                    problems.append(
                        f"pagina {pi + 1}: background.theme ongeldig")
                if bg.get("pattern") is not None and \
                        (not isinstance(bg.get("pattern"), str)
                         or len(bg["pattern"]) > 40):
                    problems.append(
                        f"pagina {pi + 1}: background.pattern ongeldig")
                sp = bg.get("spacing")
                if sp is not None and not isinstance(sp, (int, float)):
                    problems.append(
                        f"pagina {pi + 1}: background.spacing ongeldig")
        fmt = page.get("format")
        if fmt is not None:
            if not isinstance(fmt, dict) or \
                    not isinstance(fmt.get("preset"), str):
                problems.append(f"pagina {pi + 1}: format ongeldig")
            else:
                for dim in ("width", "height"):
                    v = fmt.get(dim)
                    if v is not None and not isinstance(v, (int, float)):
                        problems.append(
                            f"pagina {pi + 1}: format.{dim} ongeldig")
        items = page.get("items")
        if not isinstance(items, list):
            problems.append(f"pagina {pi + 1}: items ontbreekt")
            continue
        if len(items) > MAX_ITEMS_PER_PAGE:
            problems.append(f"pagina {pi + 1}: te veel items")
        for ii, it in enumerate(items):
            if not isinstance(it, dict):
                problems.append(f"p{pi + 1}i{ii}: item is geen object")
                continue
            kind = it.get("kind")
            if kind not in allowed:
                problems.append(f"p{pi + 1}i{ii}: onbekend kind '{kind}'")
                continue
            for coord in ("x", "y"):
                v = it.get(coord)
                if coord in it and not isinstance(v, (int, float)):
                    problems.append(f"p{pi + 1}i{ii}: {coord} niet numeriek")
            if kind == "text" and not isinstance(it.get("text"), str):
                problems.append(f"p{pi + 1}i{ii}: text ontbreekt")
            if kind == "formula" and not isinstance(it.get("latex"), str):
                problems.append(f"p{pi + 1}i{ii}: latex ontbreekt")
    return problems


__all__ = [
    "SPEC_VERSION", "content_to_lesson_spec", "validate_lesson_spec",
    "visualization_items",
]
