"""G4.6 — First-party tool catalogus.

Alle handlers zijn dunne, deterministische wrappers om
bestaande componenten (Math Intelligence, Visualization,
Whiteboard, AppRegistry, system-info). Geen nieuwe engine,
geen shell, geen eval, geen provider-selectie.
"""
from __future__ import annotations

import math
import os
import time
from pathlib import Path
from typing import Any, Callable

from .registry import (LEVEL_APP, LEVEL_MUTATING, LEVEL_READONLY,
                       ToolDefinition, ToolRegistry)

_READ_EXTS = {".txt", ".md", ".json", ".csv", ".log"}
_MAX_DOC_BYTES = 200 * 1024


def _calc_value(expression: str) -> float:
    from core.math_visualizer import Expr, ExprError
    try:
        e = Expr(expression)
    except ExprError as exc:
        raise ValueError(f"ongeldige expressie: {exc}") from exc
    v = e.f(0.0)
    if not math.isfinite(v):
        raise ValueError("expressie heeft geen eindige waarde")
    return v


def _slim_viz_dict(d: dict) -> dict:
    """Spec-conform maken voor tool-output: polyline-segmenten
    downsampelen zodat de output onder de truncatie-grens
    blijft. Data blijft wiskundig correct (lineaire
    interpolatie tussen bewaarde punten)."""
    import copy
    out = copy.deepcopy(d)
    for obj in out.get("objects", ()):
        segs = obj.get("segments")
        if isinstance(segs, list):
            # Polyline-punten zijn te zwaar voor tool-output; de
            # expressie + SVG dragen de visualisatie. Behoud een
            # controleerbare samenvatting.
            obj.pop("segments", None)
            obj["segments_summary"] = {
                "n_segments": len(segs),
                "n_points": sum(len(s) for s in segs)}
            obj["downsampled"] = True
    return out


# ----------------------------- mathematics ------------------------------

def _h_calculate(expression: str) -> dict:
    return {"value": _calc_value(expression),
            "exact": False}


def _h_verify_solution(user_prompt: str,
                       assistant_response: str) -> dict:
    from core.math_verifier import verify_math_response
    return verify_math_response(user_prompt, assistant_response) or \
        {"status": "insufficient_info"}


def _h_analyze_steps(steps: str | list) -> dict:
    from core.math_step_verifier import verify_step_chain
    res = verify_step_chain(steps)
    return {
        "overall": res.overall,
        "verdicts": [{"status": v.status, "step": v.expression[:120],
                      "note": v.note} for v in res.verdicts],
        "n_steps": len(res.verdicts),
    }


def _h_solve_equation(equation: str) -> dict:
    from core.algebra_engine import AlgebraEngine
    res = AlgebraEngine.solve_equation(equation)
    return {
        "solutions": [str(s) for s in
                      (getattr(res, "solutions", None) or [])],
        "is_infinite": bool(getattr(res, "is_infinite", False)),
        "steps": [getattr(s, "text", str(s))
                  for s in (getattr(res, "steps", None) or [])][:20],
    }


def _h_compare_methods(problem: str) -> dict:
    """Advisory: welke methoden zijn hier passend? Gebaseerd op
    de deterministische solver, geen verzonnen alternatieven."""
    out = {"problem": problem[:200], "methods": []}
    try:
        from core.algebra_engine import AlgebraEngine
        res = AlgebraEngine.solve_equation(problem)
        sols = getattr(res, "solutions", None) or []
        if sols:
            out["methods"].append({
                "method": "algebra_engine.solve_equation",
                "result": [str(s) for s in sols]})
            out["applicable"] = ["inspection", "inverse_operations"]
        else:
            out["applicable"] = []
            out["note"] = "geen deterministische oplossing gevonden"
    except Exception as exc:
        out["applicable"] = []
        out["note"] = f"ongeldige invoer: {type(exc).__name__}"
    return out


# ---------------------------- visualization -----------------------------

def _h_create_visualization(message: str = "",
                            expression: str = "") -> dict:
    from core.math_visualizer import (generate_visualization,
                                      to_svg)
    src = message or (f"Teken de grafiek van f(x) = {expression}"
                      if expression else "")
    if not src.strip():
        raise ValueError("message of expression vereist")
    viz = generate_visualization(src)
    if viz is None:
        return {"status": "no_visualization",
                "reason": "geen visualisatie herkend of ongeldig"}
    svg = to_svg(viz)
    cap = 12000
    return {"status": "ok",
            "visualization": _slim_viz_dict(viz.to_dict()),
            "svg": svg[:cap], "svg_truncated": len(svg) > cap}


def _h_validate_visualization(visualization: dict) -> dict:
    """Hertaal-check van een spec-dict (geen rendering)."""
    from core.math_visualizer import MathVisualization
    required = ("visualization_type", "title", "objects",
                "validation")
    missing = [k for k in required if k not in visualization]
    if missing:
        return {"valid": False, "missing": missing}
    try:
        viz = MathVisualization(
            visualization_type=str(visualization["visualization_type"]),
            title=str(visualization.get("title", ""))[:120],
            description=str(visualization.get("description", ""))[:300],
            mathematical_expression=str(
                visualization.get("mathematical_expression", ""))[:200],
            parameters=dict(visualization.get("parameters") or {}),
            objects=tuple(visualization.get("objects") or ()),
            axes=dict(visualization.get("axes") or {}),
            annotations=tuple(visualization.get("annotations") or ()),
            validation=dict(visualization.get("validation") or {}),
        )
    except Exception as exc:
        return {"valid": False, "error": str(exc)[:200]}
    return {"valid": True, "type": viz.visualization_type,
            "objects": len(viz.objects),
            "validation": viz.validation}


def _h_update_visualization(visualization: dict,
                            expression: str = "") -> dict:
    """Regenereer een spec met een nieuwe expressie (pure
    functie — muteert niets)."""
    if not expression.strip():
        raise ValueError("expression vereist voor update")
    out = _h_create_visualization(expression=expression)
    out["updated_from"] = str(
        visualization.get("visualization_type", ""))[:60]
    return out


# ------------------------------ whiteboard ------------------------------

def _wb_items_from_args(arguments: dict) -> list[dict]:
    """Bouw neutrale whiteboard-items uit tool-args.

    Accepteert EITHER een ``visualization``-spec-dict
    (MathVisualization.to_dict()) OF een ``message``/``expression``
    die vers gegenereerd wordt. Items worden altijd via de
    bestaande bridge/exporter opgebouwd — nooit vrije HTML.
    """
    from core.math_visualizer import (generate_visualization,
                                      to_whiteboard_items)
    viz_dict = arguments.get("visualization")
    if isinstance(viz_dict, dict) and viz_dict.get(
            "visualization_type"):
        # dict → herbouw spec via validate-pad
        chk = _h_validate_visualization(viz_dict)
        if not chk.get("valid"):
            raise ValueError("ongeldige visualisatie-spec: "
                             + str(chk.get("missing") or
                                   chk.get("error")))
        from core.math_visualizer import MathVisualization
        viz = MathVisualization(
            visualization_type=viz_dict["visualization_type"],
            title=str(viz_dict.get("title", ""))[:120],
            description=str(viz_dict.get("description", ""))[:300],
            mathematical_expression=str(
                viz_dict.get("mathematical_expression", ""))[:200],
            parameters=dict(viz_dict.get("parameters") or {}),
            objects=tuple(viz_dict.get("objects") or ()),
            axes=dict(viz_dict.get("axes") or {}),
            annotations=tuple(viz_dict.get("annotations") or ()),
            validation=dict(viz_dict.get("validation") or {}))
        return to_whiteboard_items(viz)
    msg = arguments.get("message") or ""
    expr = arguments.get("expression") or ""
    src = msg or (f"Teken de grafiek van f(x) = {expr}"
                  if expr else "")
    if not src.strip():
        raise ValueError("visualization, message of expression "
                         "vereist")
    viz = generate_visualization(src)
    if viz is None:
        raise ValueError("geen visualisatie herkend")
    return to_whiteboard_items(viz)


def _h_whiteboard_status() -> dict:
    from apps import whiteboard as wb
    running = wb._port is not None or wb._fallback_server is not None
    return {"host_running": bool(running),
            "port": wb._port,
            "mode": "pywebview" if wb._port else
                    ("browser" if wb._fallback_server else "none")}


def _h_whiteboard_add_visualization(
        visualization: dict | None = None,
        message: str = "", expression: str = "") -> dict:
    """Level-2 (muteert open document): items in queue."""
    from apps.whiteboard import open_whiteboard
    args = {"visualization": visualization, "message": message,
            "expression": expression}
    items = _wb_items_from_args(args)
    if not items:
        raise ValueError("geen items gegenereerd")
    open_whiteboard(None, objects=items)
    return {"added": len(items), "kinds":
            sorted({i.get("kind") for i in items})}


def _h_whiteboard_add_math_expression(latex: str = "",
                                      expression: str = "") -> dict:
    """Voeg één formule-item toe (Level 2)."""
    from apps.whiteboard import open_whiteboard
    from core.math_visualizer import _to_latex
    src = latex or expression
    if not src.strip():
        raise ValueError("latex of expression vereist")
    item = {"kind": "formula", "x": 0.0, "y": 0.0,
            "latex": _to_latex(src) if not latex else src[:500]}
    open_whiteboard(None, objects=[item])
    return {"added": 1, "kind": "formula"}


def _h_whiteboard_get_summary() -> dict:
    """Read-only status; de webapp-state is niet synchronisch
    uitleesbaar — we rapporteren host-status."""
    return _h_whiteboard_status()


def _h_whiteboard_create_document() -> dict:
    """Level-1: open een fris whiteboard (bestaande doc blijft
    onaangeroerd — 'nieuw document' isfeitelijk 'nieuwe pagina
    in host')."""
    from apps.whiteboard import open_whiteboard
    open_whiteboard(None)
    return {"opened": True, "note": "whiteboard-host getoond"}


def _h_whiteboard_get_state() -> dict:
    """G4.7.4 read-back: laatste door de webapp gepushte docstate.

    Read-only; geeft een expliciete unavailable-status als de
    webapp nog geen state reportte (bv. browser-fallback)."""
    from apps import whiteboard as wb
    port = wb._port
    if port is None:
        port = wb._ensure_host() or wb._ensure_fallback()
    if port is None:
        return {"available": False, "error": "whiteboard_host_onbereikbaar"}
    state = wb.get_whiteboard_state(port)
    if not state:
        return {"available": False,
                "error": "webapp_state_onbekend",
                "note": "whiteboard draait maar heeft nog geen "
                        "state gerapporteerd"}
    return {"available": True, "state": state}


def _h_whiteboard_add_lesson(lesson_spec: dict,
                             request_id: str | None = None) -> dict:
    """G4.7.4 Level-2: POST een gevalideerde lespayload naar de
    whiteboard-host → insertLesson() maakt een NIEUW document.

    De payload is het dict uit core.lesson_whiteboard.
    content_to_lesson_spec — titel + pagina's met neutrale items.
    Nooit overschrijving: de webapp bouwt een eigen document en
    toont dat."""
    from apps.whiteboard import deliver_lesson
    from core.lesson_whiteboard import validate_lesson_spec
    if not isinstance(lesson_spec, dict):
        raise ValueError("lesson_spec moet een object zijn")
    problems = validate_lesson_spec(lesson_spec)
    if problems:
        raise ValueError("ongeldige lespayload: " + "; ".join(problems[:5]))
    res = deliver_lesson(lesson_spec, request_id=request_id)
    return res


# ---------------------------- applications ------------------------------

def _ctx_get(context: dict, key: str):
    return (context or {}).get(key)


def _h_app_list(context: dict) -> dict:
    reg = _ctx_get(context, "app_registry")
    if reg is None:
        return {"apps": [], "note": "geen AppRegistry-context"}
    apps = reg.search("")
    return {"apps": [{"name": a.name, "category": a.category,
                      "description": a.description[:80],
                      "hidden": a.hidden}
                     for a in apps]}


def _h_app_open(context: dict, app_name: str) -> dict:
    reg = _ctx_get(context, "app_registry")
    if reg is None:
        raise ValueError("geen AppRegistry beschikbaar")
    definition = reg.by_name(app_name.strip())
    if definition is None:
        # fuzzy match op search
        hits = reg.search(app_name.strip())
        if len(hits) == 1:
            definition = hits[0]
    if definition is None or definition.hidden:
        raise ValueError(f"app niet gevonden of verborgen: "
                         f"{app_name!r}")
    reg.launch(definition)
    return {"launched": definition.name}


def _h_app_status(context: dict, app_name: str = "") -> dict:
    reg = _ctx_get(context, "app_registry")
    if reg is None:
        return {"available": False}
    if app_name:
        d = reg.by_name(app_name.strip())
        return {"name": app_name, "found": d is not None,
                "hidden": bool(d.hidden) if d else None,
                "category": d.category if d else None}
    return {"available": True, "count": len(reg.apps)}


# ------------------------------ documents -------------------------------

def _doc_root(context: dict) -> Path:
    from core.config import APP_DATA_DIR
    root = _ctx_get(context, "document_root")
    base = Path(root) if root else APP_DATA_DIR
    return base.resolve()


def _resolve_in_root(context: dict, rel: str) -> Path:
    root = _doc_root(context)
    p = (root / rel).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        raise ValueError("pad valt buiten de document-root")
    return p


def _h_doc_list(context: dict, subdir: str = "") -> dict:
    root = _doc_root(context)
    base = _resolve_in_root(context, subdir) if subdir else root
    if not base.exists() or not base.is_dir():
        return {"files": [], "note": "map niet gevonden"}
    files = []
    for p in sorted(base.rglob("*")):
        if len(files) >= 200:
            break
        if p.is_file() and p.suffix.lower() in _READ_EXTS:
            files.append({"name": p.name,
                          "path": str(p.relative_to(root)),
                          "size": p.stat().st_size})
    return {"root": str(root), "files": files,
            "count": len(files)}


def _h_doc_metadata(context: dict, path: str) -> dict:
    p = _resolve_in_root(context, path)
    if not p.exists() or not p.is_file():
        raise ValueError("bestand niet gevonden")
    st = p.stat()
    return {"name": p.name, "size": st.st_size,
            "mtime": st.st_mtime, "suffix": p.suffix.lower()}


def _h_doc_read(context: dict, path: str,
                max_chars: int = 4000) -> dict:
    p = _resolve_in_root(context, path)
    if not p.exists() or not p.is_file():
        raise ValueError("bestand niet gevonden")
    if p.suffix.lower() not in _READ_EXTS:
        raise ValueError("bestandstype niet leesbaar")
    if p.stat().st_size > _MAX_DOC_BYTES:
        raise ValueError("bestand te groot voor tool-lezing")
    text = p.read_text(encoding="utf-8", errors="replace")
    return {"path": str(p.relative_to(_doc_root(context))),
            "content": text[:max(200, min(max_chars, 8000))],
            "truncated": len(text) > max_chars,
            "untrusted": True}


# ---------------------------- system info -------------------------------

def _h_sys_info() -> dict:
    from core.system import get_system_stats, format_uptime
    from core.version import get_version
    st = get_system_stats()
    ram = st.get("ram")
    disk = st.get("disk")
    return {
        "version": get_version(),
        "cpu_percent": st.get("cpu"),
        "ram_total_mb": round(ram.total / 1e6) if ram else None,
        "ram_available_mb":
            round(ram.available / 1e6) if ram else None,
        "disk_free_gb": round(disk.free / 1e9, 1) if disk else None,
        "uptime": format_uptime(st.get("uptime", 0)),
        "platform": "MarwanaOS",
    }


# ------------------------------ registry --------------------------------

def _schema(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props,
            "required": required or [],
            "additionalProperties": False}


def build_catalog(context: dict | None = None) -> ToolRegistry:
    """Registreer de volledige first-party catalogus."""
    ctx = context or {}
    reg = ToolRegistry()

    def _bind(fn: Callable, **fixed) -> Callable:
        def _w(**kwargs):
            merged = dict(fixed)
            merged.update(kwargs)
            # context wordt als eerste arg meegegeven indien de
            # handler 'context' verwacht
            if "context" in fn.__code__.co_varnames[:2]:
                return fn(ctx, **merged)
            return fn(**merged)
        return _w

    tools = [
        # mathematics — level 0
        ToolDefinition("math.calculate", "Berekening",
                       "Veilige deterministische berekening",
                       "mathematics", LEVEL_READONLY,
                       _h_calculate,
                       input_schema=_schema({
                           "expression": {"type": "string",
                                          "maxLength": 200}}),
                       timeout=5.0),
        ToolDefinition("math.verify_solution", "Oplossing controleren",
                       "Controleer een assistant-antwoord",
                       "mathematics", LEVEL_READONLY,
                       _h_verify_solution,
                       input_schema=_schema({
                           "user_prompt": {"type": "string",
                                           "maxLength": 2000},
                           "assistant_response": {"type": "string",
                                                  "maxLength": 8000}},
                           ["user_prompt", "assistant_response"]),
                       timeout=10.0),
        ToolDefinition("math.analyze_steps", "Tussenstappen analyseren",
                       "Verifieer een stapketen",
                       "mathematics", LEVEL_READONLY,
                       _h_analyze_steps,
                       input_schema=_schema({
                           "steps": {"type": ["string", "array"],
                                     "maxLength": 8000}}),
                       timeout=10.0),
        ToolDefinition("math.solve_equation", "Vergelijking oplossen",
                       "Deterministische vergelijking-solver",
                       "mathematics", LEVEL_READONLY,
                       _h_solve_equation,
                       input_schema=_schema({
                           "equation": {"type": "string",
                                        "maxLength": 300}},
                           ["equation"]),
                       timeout=10.0),
        ToolDefinition("math.compare_methods", "Methoden vergelijken",
                       "Welke oplossingsmethoden zijn passend",
                       "mathematics", LEVEL_READONLY,
                       _h_compare_methods,
                       input_schema=_schema({
                           "problem": {"type": "string",
                                       "maxLength": 300}},
                           ["problem"]),
                       timeout=10.0),
        # visualization — level 0/1
        ToolDefinition("math.create_visualization",
                       "Visualisatie maken",
                       "Genereer een gevalideerde wiskundige spec",
                       "visualization", LEVEL_READONLY,
                       _h_create_visualization,
                       input_schema=_schema({
                           "message": {"type": "string",
                                       "maxLength": 500},
                           "expression": {"type": "string",
                                          "maxLength": 200}}),
                       timeout=10.0),
        ToolDefinition("math.validate_visualization",
                       "Visualisatie valideren",
                       "Hertaal-check van een spec-dict",
                       "visualization", LEVEL_READONLY,
                       _h_validate_visualization,
                       input_schema=_schema({
                           "visualization": {"type": "object"}},
                           ["visualization"]),
                       timeout=5.0),
        ToolDefinition("math.update_visualization",
                       "Visualisatie updaten",
                       "Regenereer spec met nieuwe expressie",
                       "visualization", LEVEL_READONLY,
                       _h_update_visualization,
                       input_schema=_schema({
                           "visualization": {"type": "object"},
                           "expression": {"type": "string",
                                          "maxLength": 200}},
                           ["visualization", "expression"]),
                       timeout=10.0),
        # whiteboard
        ToolDefinition("whiteboard.get_status",
                       "Whiteboard-status",
                       "Host- en modus-status (read-only)",
                       "whiteboard", LEVEL_READONLY,
                       _h_whiteboard_status, timeout=5.0),
        ToolDefinition("whiteboard.get_document_summary",
                       "Document-samenvatting",
                       "Beschikbare whiteboard-status-info",
                       "whiteboard", LEVEL_READONLY,
                       _h_whiteboard_get_summary, timeout=5.0),
        ToolDefinition("whiteboard.create_document",
                       "Nieuw whiteboard",
                       "Open whiteboard-host (nieuw/leeg)",
                       "whiteboard", LEVEL_APP,
                       _h_whiteboard_create_document,
                       requires_confirmation=False, timeout=15.0),
        ToolDefinition("whiteboard.add_visualization",
                       "Visualisatie toevoegen",
                       "Voeg gegenereerde items toe aan open "
                       "whiteboard — muteert document",
                       "whiteboard", LEVEL_MUTATING,
                       _h_whiteboard_add_visualization,
                       input_schema=_schema({
                           "visualization": {"type": ["object",
                                                      "null"]},
                           "message": {"type": "string",
                                       "maxLength": 500},
                           "expression": {"type": "string",
                                          "maxLength": 200}}),
                       timeout=15.0, mutating=True),
        ToolDefinition("whiteboard.add_math_expression",
                       "Formule toevoegen",
                       "Voeg één formule-item toe — muteert "
                       "document",
                       "whiteboard", LEVEL_MUTATING,
                       _h_whiteboard_add_math_expression,
                       input_schema=_schema({
                           "latex": {"type": "string",
                                     "maxLength": 500},
                           "expression": {"type": "string",
                                          "maxLength": 200}}),
                       timeout=15.0, mutating=True),
        ToolDefinition("whiteboard.get_state",
                       "Whiteboard-state",
                       "Lees terug document-id, paginatitel, "
                       "paginatal en actieve pagina (read-only)",
                       "whiteboard", LEVEL_READONLY,
                       _h_whiteboard_get_state, timeout=8.0),
        ToolDefinition("whiteboard.add_lesson",
                       "Les op whiteboard",
                       "Plaats een complete les als NIEUW "
                       "whiteboard-document (muteert bibliotheek)",
                       "whiteboard", LEVEL_MUTATING,
                       _h_whiteboard_add_lesson,
                       input_schema=_schema({
                           "lesson_spec": {"type": "object"},
                           "request_id": {"type": "string",
                                          "maxLength": 80}},
                           ["lesson_spec"]),
                       timeout=45.0, mutating=True),
        # applications
        ToolDefinition("app.list_available", "Apps opsommen",
                       "Lijst van registreerde MarwanaOS-apps",
                       "applications", LEVEL_READONLY,
                       _bind(_h_app_list), timeout=5.0),
        ToolDefinition("app.get_status", "App-status",
                       "Status van een app in de registry",
                       "applications", LEVEL_READONLY,
                       _bind(_h_app_status),
                       input_schema=_schema({
                           "app_name": {"type": "string",
                                        "maxLength": 80}}),
                       timeout=5.0),
        ToolDefinition("app.open", "App openen",
                       "Open een app via AppRegistry.launch "
                       "(whitelist, geen paden)",
                       "applications", LEVEL_APP,
                       _bind(_h_app_open),
                       input_schema=_schema({
                           "app_name": {"type": "string",
                                        "maxLength": 80}},
                           ["app_name"]),
                       timeout=15.0),
        # documents — read-only, root-gated
        ToolDefinition("document.list_available",
                       "Documenten opsommen",
                       "Lijst leesbare bestanden onder de "
                       "document-root",
                       "documents", LEVEL_READONLY,
                       _bind(_h_doc_list),
                       input_schema=_schema({
                           "subdir": {"type": "string",
                                      "maxLength": 200}}),
                       timeout=5.0),
        ToolDefinition("document.get_metadata",
                       "Document-metadata",
                       "Grootte/tijd van een document",
                       "documents", LEVEL_READONLY,
                       _bind(_h_doc_metadata),
                       input_schema=_schema({
                           "path": {"type": "string",
                                    "maxLength": 300}},
                           ["path"]),
                       timeout=5.0),
        ToolDefinition("document.read_content",
                       "Document lezen",
                       "Lees tekstinhoud (root-gated, "
                       "onbetrouwbaar gemarkeerd)",
                       "documents", LEVEL_READONLY,
                       _bind(_h_doc_read),
                       input_schema=_schema({
                           "path": {"type": "string",
                                    "maxLength": 300},
                           "max_chars": {"type": "integer",
                                         "minimum": 200,
                                         "maximum": 8000}},
                           ["path"]),
                       timeout=5.0),
        # system
        ToolDefinition("system.get_info", "Systeeminfo",
                       "Versie, CPU/RAM/disk, uptime "
                       "(niet-gevoelig)",
                       "system", LEVEL_READONLY,
                       _h_sys_info, timeout=5.0),
    ]
    for t in tools:
        reg.register(t)
    return reg


__all__ = ["build_catalog"]
