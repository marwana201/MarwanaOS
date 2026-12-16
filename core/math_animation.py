"""Safe, versioned MarwanaMathAnimation specification foundation.

This module deliberately contains data validation, migration and JSON
round-tripping only.  It does not render, execute expressions, contact an AI
provider, or mutate Math Studio / Whiteboard documents.
"""
from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass
from typing import Any

FORMAT = "MarwanaMathAnimation"
SCHEMA_VERSION = 1
MAX_JSON_BYTES = 256 * 1024
MAX_DURATION_MS = 10 * 60 * 1000
MAX_ENTITIES = 200
MAX_TIMELINE_EVENTS = 1000
MAX_COORDINATE = 1_000_000.0

ENTITY_TYPES = frozenset({"point", "segment", "line", "circle", "polygon", "curve", "slider", "locus",
                          "label", "formula", "vector", "area", "axes", "surface",
                          "solid", "matrix", "histogram", "distribution", "arrow", "plane"})
ACTION_TYPES = frozenset({"show", "hide", "create", "remove", "move", "morph",
                          "set", "highlight", "unhighlight", "camera"})
INTERPOLATIONS = frozenset({"linear", "ease_in", "ease_out", "ease_in_out", "step"})
PROVENANCE_SOURCES = frozenset({"manual", "local_ai", "cloud_ai", "import"})
ENTITY_FIELDS = frozenset({"id", "type", "position", "points", "expression", "text_key",
                           "radius", "style", "data", "visible", "interactive"})
EVENT_FIELDS = frozenset({"at_ms", "action", "target", "duration_ms", "interpolation", "to"})
SCENE_FIELDS = frozenset({"coordinate_system", "entities", "parameters"})
COORDINATE_SYSTEM_FIELDS = frozenset({"xmin", "xmax", "ymin", "ymax"})
# WP-22/WP-23: declaratieve interacties (drag/predict/choice/construct)
# — preview-laag; de whiteboard-runtime negeert het veld
# (documenteerde beperking).
INTERACTION_TYPES = frozenset({"drag", "predict", "choice", "construct",
                               "class_question"})
INTERACTION_MODES = frozenset({"absolute", "delta"})
INTERACTION_AXES = frozenset({"x", "y"})
_INTERACTION_DIDACTIC_FIELDS = (
    "purpose", "student_action", "expected_discovery",
    "feedback_strategy", "success_criteria", "common_misconceptions")
CONSTRUCT_ACTIONS = frozenset({"place_point", "connect", "place_on"})
CONSTRUCT_CHECK_KINDS = frozenset({
    "midpoint", "equidistant", "on_segment", "not_on_segment",
    "perpendicular", "parallel"})
CONSTRUCT_STEP_FIELDS = frozenset({
    "id", "action", "instruction", "label", "check", "feedback",
    "repeats", "must_include", "target", "snap_tol",
    # WP-23B: visuele constructie-hulpmiddelen
    "extend", "show_parts", "measure", "draggable",
    "right_angle_at", "right_angle_with",
    # WP-23D: exacte snap naar de canonieke check-oplossing
    "snap_exact"}
    | set(_INTERACTION_DIDACTIC_FIELDS))
CONSTRUCT_CHECK_FIELDS = frozenset({
    "kind", "points", "segment", "segment2", "tol", "tol_deg"})
_SEGMENT_ENTITY_TYPES = frozenset(
    {"segment", "line", "vector", "arrow"})

# WP-23D — Intelligent Visual Communication: per animatie (en
# optioneel per moment) de kleinste communicatielaag die het
# leerdoel ondersteunt. Declaratief, geen renderer-logica:
#   visual        — uitsluitend beeld/beweging; tekst is overbodig
#   visual_text   — beeld + korte functionele tekst (labels,
#                   een conclusion-regel)
#   visual_qa     — beeld + denk-/keuzevraag (predict/choice/
#                   construct-interactie vereist)
#   visual_explain— beeld + korte bondsredenering (waarom)
PRESENTATION_MODES = frozenset({
    "visual", "visual_text", "visual_qa", "visual_explain"})


@dataclass(frozen=True)
class AnimationIssue:
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message}


class AnimationValidationError(ValueError):
    """Raised by ``validate_or_raise`` with all predictable input issues."""

    def __init__(self, issues: list[AnimationIssue]):
        self.issues = tuple(issues)
        super().__init__("; ".join(f"{i.path}: {i.message}" for i in issues))


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


# ---------------------------------------------------------------------
# Parameter-binding syntax
# ---------------------------------------------------------------------
# Numerieke velden (x/y/radius) mogen óf een eindig getal óf een
# binding-string zijn: "{a}", "{-a}", "{a+b}", "{sqrt(a*a+b*b)}".
# De runtime substitueert parameterwaarden en evalueert de expressie
# met de veilige expr-parser; strings als "a = {a}" zijn pure
# tekst-interpolatie (zie animationDynamics.js / engine).
BINDING_RE = re.compile(r"^\{([^{}]{1,200})\}$")
BINDING_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Functies/constanten die beide expr-parsers (JS expr.js en
# math_visualizer.parse_expr) delen — de doorsnede, zodat een
# gevalideerde binding in beide runtimes identiek evalueert.
_BINDING_BUILTINS = frozenset({
    "sin", "cos", "tan", "asin", "acos", "atan", "sqrt", "abs",
    "ln", "log", "exp", "floor", "ceil",
    "pi", "e", "tau", "x"})


def _binding_param_names(inner: str) -> set[str]:
    """Parameter-namen waarnaar een binding/expr verwijst.

    Identifiers die geen builtin zijn worden als parameternaam
    beschouwd; de aanroeper toetst ze tegen de declaraties.
    """
    return {tok for tok in BINDING_NAME_RE.findall(inner)
            if tok not in _BINDING_BUILTINS}


def _is_binding(value: Any) -> bool:
    return isinstance(value, str) and BINDING_RE.fullmatch(value) is not None


def _bounded_number(value: Any) -> bool:
    return _is_number(value) and abs(float(value)) <= MAX_COORDINATE


def _json_size(value: Any) -> int | None:
    try:
        return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    except (TypeError, ValueError, OverflowError):
        return None


def _issue(issues: list[AnimationIssue], path: str, message: str) -> None:
    issues.append(AnimationIssue(path, message))


def _validate_binding(value: Any, path: str, issues: list[AnimationIssue],
                      parameter_names: set[str] | None) -> bool:
    """True als ``value`` een syntactisch geldige parameter-binding is
    die alleen gedeclareerde parameters USED. Numerieke velden
    accuseren getal óf binding — nooit allebei."""
    if not _is_binding(value):
        return False
    inner = BINDING_RE.fullmatch(value).group(1)
    unknown = _binding_param_names(inner) - (parameter_names or set())
    if unknown:
        _issue(issues, path, f"binding verwijst naar ondeclaraerde "
                            f"parameter(s): {sorted(unknown)}")
    return True


def _validate_coordinates(value: Any, path: str, issues: list[AnimationIssue],
                          parameter_names: set[str] | None = None) -> None:
    if not isinstance(value, dict):
        _issue(issues, path, "moet een object met x en y zijn")
        return
    for axis in ("x", "y"):
        item = value.get(axis)
        if _bounded_number(item):
            continue
        if isinstance(item, str) and _validate_binding(
                item, f"{path}.{axis}", issues, parameter_names):
            continue
        _issue(issues, f"{path}.{axis}",
               f"moet een eindig getal binnen ±{MAX_COORDINATE:g} "
               f"of een parameter-binding zijn")


def _validate_data(value: Any, path: str, issues: list[AnimationIssue], depth: int = 0) -> None:
    """Allow declarative values only; no callbacks, code objects or NaN."""
    if depth > 8:
        _issue(issues, path, "is te diep genest")
    elif value is None or isinstance(value, (str, bool)):
        return
    elif _bounded_number(value):
        return
    elif isinstance(value, list):
        if len(value) > 1000:
            _issue(issues, path, "bevat te veel waarden")
        for index, item in enumerate(value):
            _validate_data(item, f"{path}[{index}]", issues, depth + 1)
    elif isinstance(value, dict):
        if len(value) > 100:
            _issue(issues, path, "bevat te veel parameters")
        for key, item in value.items():
            if not isinstance(key, str) or not key or len(key) > 80:
                _issue(issues, path, "parameternaam is ongeldig")
            else:
                _validate_data(item, f"{path}.{key}", issues, depth + 1)
    else:
        _issue(issues, path, "moet declaratieve JSON-data zijn")


def _validate_entity(entity: Any, path: str, issues: list[AnimationIssue], parameter_names: set[str] | None = None) -> None:
    if not isinstance(entity, dict):
        _issue(issues, path, "entity moet een object zijn")
        return
    for key in entity:
        if key not in ENTITY_FIELDS:
            _issue(issues, f"{path}.{key}", "parameter is niet toegestaan")
    if not isinstance(entity.get("id"), str) or not entity["id"].strip():
        _issue(issues, f"{path}.id", "is verplicht en moet een niet-lege string zijn")
    typ = entity.get("type")
    if typ not in ENTITY_TYPES:
        _issue(issues, f"{path}.type", f"onbekend entitytype {typ!r}")
    if "position" in entity:
        _validate_coordinates(entity["position"], f"{path}.position",
                              issues, parameter_names)
    if "points" in entity:
        points = entity["points"]
        if not isinstance(points, list) or not points:
            _issue(issues, f"{path}.points", "moet een niet-lege lijst zijn")
        elif len(points) > 1000:
            _issue(issues, f"{path}.points", "bevat te veel punten")
        else:
            for index, point in enumerate(points):
                _validate_coordinates(point, f"{path}.points[{index}]",
                                      issues, parameter_names)
    if "radius" in entity:
        radius = entity["radius"]
        if _is_binding(radius):
            _validate_binding(radius, f"{path}.radius", issues,
                              parameter_names)
        elif not _bounded_number(radius) or radius <= 0:
            _issue(issues, f"{path}.radius",
                   "moet een positief eindig getal binnen de limiet "
                   "of een parameter-binding zijn")
    if "data" in entity:
        _validate_data(entity["data"], f"{path}.data", issues)
    # Curves are declarative x→y or parametric specs. Parse them with the
    # existing safe AST whitelist; rendering never promotes a bad expression.
    if typ == "curve" and "expression" in entity:
        try:
            from core.math_visualizer import parse_expr
            source = entity["expression"]
            names = set(re.findall(r"\{([A-Za-z][A-Za-z0-9_]*)\}", source)) if isinstance(source, str) else set()
            if not names.issubset(parameter_names or set()):
                raise ValueError("onbekende parameterreferentie")
            parse_expr(re.sub(r"\{[A-Za-z][A-Za-z0-9_]*\}", "1", source))
        except Exception:
            _issue(issues, f"{path}.expression", "curve-expressie is niet veilig parseerbaar")


def _validate_parameters(value: Any, path: str, issues: list[AnimationIssue]) -> None:
    if value is None:
        return
    if not isinstance(value, dict) or len(value) > 64:
        _issue(issues, path, "moet een object met maximaal 64 parameters zijn")
        return
    names = set(value)
    for name, definition in value.items():
        p = f"{path}.{name}"
        if not isinstance(name, str) or not name or len(name) > 64 or not isinstance(definition, dict):
            _issue(issues, p, "ongeldige parameterdefinitie")
            continue
        minimum, maximum, initial = definition.get("min"), definition.get("max"), definition.get("value")
        if not all(_bounded_number(x) for x in (minimum, maximum, initial)) or minimum > maximum or not minimum <= initial <= maximum:
            _issue(issues, p, "vereist eindige min, max en value binnen het bereik")
        step = definition.get("step", 0)
        if not _bounded_number(step) or step < 0:
            _issue(issues, f"{p}.step", "moet een niet-negatief eindig getal zijn")
        expr = definition.get("expr")
        if expr is not None:
            # Afgeleide parameter: de runtime evalueert ``expr`` met de
            # parameterwaarden als variabelen. Geen zelfreferentie,
            # alleen gedeclareerde parameters en gedeelde builtins.
            if not isinstance(expr, str) or not expr.strip() \
                    or len(expr) > 200:
                _issue(issues, f"{p}.expr",
                       "moet een niet-lege string van maximaal 200 "
                       "tekens zijn")
                continue
            refs = _binding_param_names(expr)
            if name in refs:
                _issue(issues, f"{p}.expr",
                       "mag de parameter zelf niet refereren")
            unknown = refs - names
            if unknown:
                _issue(issues, f"{p}.expr",
                       f"verwijst naar ondeclaraerde parameter(s): "
                       f"{sorted(unknown)}")
            # Syntax-probe met de Python-parity-parser; onveilige of
            # onleesbare expressies worden hier al geweigerd.
            try:
                from core.math_visualizer import parse_expr
                probe = re.sub(
                    r"[A-Za-z_][A-Za-z0-9_]*",
                    lambda m: "1" if m.group(0) not in _BINDING_BUILTINS
                    else m.group(0), expr)
                parse_expr(probe)
            except Exception:
                _issue(issues, f"{p}.expr",
                       "is niet veilig parseerbaar")


def _validate_event(event: Any, path: str, duration: int, known_ids: set[str],
                    previous_at: int, issues: list[AnimationIssue]) -> int:
    if not isinstance(event, dict):
        _issue(issues, path, "timeline-event moet een object zijn")
        return previous_at
    for key in event:
        if key not in EVENT_FIELDS:
            _issue(issues, f"{path}.{key}", "parameter is niet toegestaan")
    at = event.get("at_ms")
    if not isinstance(at, int) or isinstance(at, bool) or at < 0 or at > duration:
        _issue(issues, f"{path}.at_ms", "moet een geheel getal tussen 0 en duration_ms zijn")
    elif at < previous_at:
        _issue(issues, f"{path}.at_ms", "events moeten op niet-afnemende tijd staan")
    else:
        previous_at = at
    action = event.get("action")
    if action not in ACTION_TYPES:
        _issue(issues, f"{path}.action", f"onbekende actie {action!r}")
    target = event.get("target")
    if action != "camera" and not (isinstance(target, str) and target.startswith("@param:")) and (not isinstance(target, str) or target not in known_ids):
        _issue(issues, f"{path}.target", "moet verwijzen naar een bekende entity")
    interpolation = event.get("interpolation", "linear")
    if interpolation not in INTERPOLATIONS:
        _issue(issues, f"{path}.interpolation", f"onbekende interpolatie {interpolation!r}")
    if "duration_ms" in event:
        step_duration = event["duration_ms"]
        if not isinstance(step_duration, int) or isinstance(step_duration, bool) or step_duration < 0:
            _issue(issues, f"{path}.duration_ms", "moet een niet-negatief geheel getal zijn")
        elif isinstance(at, int) and at + step_duration > duration:
            _issue(issues, f"{path}.duration_ms", "event eindigt na duration_ms")
    if "to" in event:
        _validate_data(event["to"], f"{path}.to", issues)
    return previous_at


def _validate_interactions(spec: dict[str, Any],
                           issues: list[AnimationIssue]) -> None:
    """WP-22 declaratieve interacties: drag / predict / choice.

    Alles is declaratieve JSON-data — geen callbacks, geen code.
    ``drag`` koppelt een entity aan een bewerkbare parameter;
    ``predict``/``choice`` tonenChoices in de preview-laag met
    optionele parameter-/seek-effecten. De whiteboard-runtime
    negeert dit veld (documenteerde beperking).
    """
    value = spec.get("interactions")
    if value is None:
        return
    path = "interactions"
    if not isinstance(value, list) or not 1 <= len(value) <= 16:
        _issue(issues, path, "moet een lijst van 1 tot 16 objecten zijn")
        return
    scene = spec.get("scene") if isinstance(spec.get("scene"), dict) else {}
    parameters = scene.get("parameters") \
        if isinstance(scene.get("parameters"), dict) else {}
    editable = {name for name, d in parameters.items()
                if isinstance(d, dict) and not d.get("expr")}
    entity_types = {e.get("id"): e.get("type")
                    for e in scene.get("entities") or []
                    if isinstance(e, dict) and isinstance(e.get("id"), str)}
    entity_ids = set(entity_types)
    duration = spec.get("duration_ms") \
        if isinstance(spec.get("duration_ms"), int) else 0
    seen_ids: set[str] = set()

    def didactic(item: dict[str, Any], base: str) -> None:
        for field in _INTERACTION_DIDACTIC_FIELDS:
            if field in item and not (isinstance(item[field], str)
                                      and item[field].strip()):
                _issue(issues, f"{base}.{field}",
                       "moet een niet-lege string zijn")

    for index, item in enumerate(value):
        base = f"{path}[{index}]"
        if not isinstance(item, dict):
            _issue(issues, base, "moet een object zijn")
            continue
        for key in item:
            if key not in (_INTERACTION_DIDACTIC_FIELDS + (
                    "id", "type", "at_ms", "target", "mode", "axis",
                    "param", "scale", "prompt", "choices", "effect",
                    "multiple", "bounds", "steps", "reveal", "note",
                    "success_feedback")):
                _issue(issues, f"{base}.{key}",
                       "parameter is niet toegestaan")
        iid = item.get("id")
        if not isinstance(iid, str) or not iid.strip() or len(iid) > 64:
            _issue(issues, f"{base}.id",
                   "is verplicht en moet een niet-lege string zijn")
        elif iid in seen_ids:
            _issue(issues, f"{base}.id", f"duplicaat {iid!r}")
        else:
            seen_ids.add(iid)
        typ = item.get("type")
        if typ not in INTERACTION_TYPES:
            _issue(issues, f"{base}.type",
                   f"onbekend interactietype {typ!r}")
            continue
        at_ms = item.get("at_ms")
        if typ in ("predict", "choice", "construct",
                   "class_question") and (
                not isinstance(at_ms, int) or isinstance(at_ms, bool)
                or not 0 <= at_ms <= duration):
            _issue(issues, f"{base}.at_ms",
                   f"{typ} vereist een geldig at_ms")
        didactic(item, base)
        if typ == "drag":
            target = item.get("target")
            if not (isinstance(target, str) and target in entity_ids):
                _issue(issues, f"{base}.target",
                       "moet verwijzen naar een bestaande entity")
            param = item.get("param")
            if not (isinstance(param, str) and param in editable):
                _issue(issues, f"{base}.param",
                       "moet verwijzen naar een bewerkbare parameter "
                       "(zonder expr)")
            axis = item.get("axis", "y")
            if axis not in INTERACTION_AXES:
                _issue(issues, f"{base}.axis",
                       f"moet een van {sorted(INTERACTION_AXES)} zijn")
            mode = item.get("mode", "absolute")
            if mode not in INTERACTION_MODES:
                _issue(issues, f"{base}.mode",
                       f"moet een van {sorted(INTERACTION_MODES)} zijn")
            scale = item.get("scale")
            if scale is not None:
                if isinstance(scale, (int, float)) and not isinstance(
                        scale, bool) and math.isfinite(scale):
                    pass
                elif isinstance(scale, str) and scale.strip() \
                        and len(scale) <= 200:
                    try:
                        from core.math_visualizer import parse_expr
                        probe = re.sub(
                            r"[A-Za-z_][A-Za-z0-9_]*",
                            lambda m: "1" if m.group(0)
                            not in _BINDING_BUILTINS else m.group(0),
                            scale)
                        parse_expr(probe)
                    except Exception:
                        _issue(issues, f"{base}.scale",
                               "is niet veilig parseerbaar")
                else:
                    _issue(issues, f"{base}.scale",
                           "moet een eindig getal of expr-string zijn")
        elif typ == "construct":
            _validate_construct(item, base, issues, entity_types)
        elif typ == "class_question":
            # WP-23E: klassikale vraag — de docent stelt hem
            # mondeling; de animatie pauzeert tot de docent
            # verdergaat. GEEN keuzes: het unterscheidt deze
            # vorm bewust van individuele predict/choice.
            for key in ("choices", "effect"):
                if key in item:
                    _issue(issues, f"{base}.{key}",
                           "class_question is mondeling — "
                           "geen antwoordkeuzes of effects")
            prompt = item.get("prompt")
            if prompt is not None and not (
                    isinstance(prompt, str) and prompt.strip()
                    and len(prompt) <= 300):
                _issue(issues, f"{base}.prompt",
                       "moet een niet-lege string zijn "
                       "(max 300) of weggelaten voor een "
                       "zuivere pauze")
            note = item.get("note")
            if note is not None and not (
                    isinstance(note, str) and note.strip()
                    and len(note) <= 300):
                _issue(issues, f"{base}.note",
                       "moet een niet-lege string zijn "
                       "(max 300)")
        else:
            prompt = item.get("prompt")
            if not (isinstance(prompt, str) and prompt.strip()
                    and len(prompt) <= 300):
                _issue(issues, f"{base}.prompt",
                       "is verplicht (max 300 tekens)")
            choices = item.get("choices")
            if not isinstance(choices, list) \
                    or not 2 <= len(choices) <= 6:
                _issue(issues, f"{base}.choices",
                       "moet een lijst van 2 tot 6 keuzes zijn")
                choices = []
            correct_count = 0
            choice_ids: set[str] = set()
            for ci, choice in enumerate(choices):
                cpath = f"{base}.choices[{ci}]"
                if not isinstance(choice, dict):
                    _issue(issues, cpath, "moet een object zijn")
                    continue
                for key in choice:
                    if key not in ("id", "label", "correct", "feedback",
                                   "effect"):
                        _issue(issues, f"{cpath}.{key}",
                               "parameter is niet toegestaan")
                cid = choice.get("id")
                if not (isinstance(cid, str) and cid.strip()
                        and len(cid) <= 64):
                    _issue(issues, f"{cpath}.id",
                           "is verplicht en moet een niet-lege "
                           "string zijn")
                elif cid in choice_ids:
                    _issue(issues, f"{cpath}.id", f"duplicaat {cid!r}")
                else:
                    choice_ids.add(cid)
                if not (isinstance(choice.get("label"), str)
                        and choice["label"].strip()
                        and len(choice["label"]) <= 160):
                    _issue(issues, f"{cpath}.label",
                           "is verplicht (max 160 tekens)")
                if "correct" in choice and not isinstance(
                        choice["correct"], bool):
                    _issue(issues, f"{cpath}.correct", "moet boolean zijn")
                if choice.get("correct") is True:
                    correct_count += 1
                if "feedback" in choice and not (
                        isinstance(choice["feedback"], str)
                        and choice["feedback"].strip()
                        and len(choice["feedback"]) <= 300):
                    _issue(issues, f"{cpath}.feedback",
                           "moet een niet-lege string zijn")
                if "effect" in choice:
                    _validate_interaction_effect(
                        choice["effect"], cpath, editable, parameters,
                        duration, issues)
            if typ == "predict" and correct_count != 1:
                _issue(issues, f"{base}.choices",
                       "predict vereist precies één correcte keuze")
            if typ == "choice" and correct_count > 1:
                _issue(issues, f"{base}.choices",
                       "choice mag maximaal één correct-antwoord hebben")


def _validate_construct(item: dict[str, Any], base: str,
                        issues: list[AnimationIssue],
                        entity_types: dict[str, Any]) -> None:
    """WP-23 declaratieve constructie-interactie.

    ``steps`` is een geordende lijst building-instructies;
    ``check``-constraints refereren alleen aan al bestaande
    ankerpunten/-segmenten, '@new' of produkten van EERDERE
    stappen — nooit aan latere of zichzelf (behalve '@new').
    Alles blijft declaratieve JSON: geen code, geen callbacks.
    """
    point_refs = {eid for eid, t in entity_types.items()
                  if t == "point"}
    seg_refs = {eid for eid, t in entity_types.items()
                if t in _SEGMENT_ENTITY_TYPES}
    # '@new' is alleen zinvol als de stap zélf een element
    # produceert — punt-ref voor place_*, segment-ref voor connect.
    def check_ref_ok(ref: Any, kind: str) -> bool:
        if not isinstance(ref, str) or not ref.strip() \
                or len(ref) > 64:
            return False
        if kind == "point":
            return ref in point_refs
        return ref in seg_refs

    bounds = item.get("bounds")
    if bounds is not None:
        if not isinstance(bounds, dict) \
                or set(bounds) - {"xmin", "xmax", "ymin", "ymax"}:
            _issue(issues, f"{base}.bounds",
                   "moet {xmin,xmax,ymin,ymax} zijn")
        else:
            nums = [bounds.get(k) for k in
                    ("xmin", "xmax", "ymin", "ymax")]
            if not all(_is_number(n) for n in nums) \
                    or not nums[0] < nums[1] or not nums[2] < nums[3]:
                _issue(issues, f"{base}.bounds",
                       "vereist xmin<xmax en ymin<ymax")
    prompt = item.get("prompt")
    if prompt is not None and not (
            isinstance(prompt, str) and len(prompt) <= 300):
        _issue(issues, f"{base}.prompt",
               "moet een string van max 300 tekens zijn")
    sf = item.get("success_feedback")
    if sf is not None and not (
            isinstance(sf, str) and sf.strip() and len(sf) <= 300):
        _issue(issues, f"{base}.success_feedback",
               "moet een niet-lege string zijn (max 300)")
    steps = item.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        _issue(issues, f"{base}.steps",
               "moet een lijst van 1 tot 8 stappen zijn")
        steps = []
    step_ids: set[str] = set()
    all_seg_refs = set(seg_refs)
    for si, step in enumerate(steps):
        sp = f"{base}.steps[{si}]"
        if not isinstance(step, dict):
            _issue(issues, sp, "moet een object zijn")
            continue
        for key in step:
            if key not in CONSTRUCT_STEP_FIELDS:
                _issue(issues, f"{sp}.{key}",
                       "parameter is niet toegestaan")
        sid = step.get("id")
        if not isinstance(sid, str) or not sid.strip() \
                or len(sid) > 32:
            _issue(issues, f"{sp}.id",
                   "is verplicht en moet een niet-lege string zijn")
        elif sid in step_ids:
            _issue(issues, f"{sp}.id", f"duplicaat {sid!r}")
        else:
            step_ids.add(sid)
        action = step.get("action")
        if action not in CONSTRUCT_ACTIONS:
            _issue(issues, f"{sp}.action",
                   f"moet een van {sorted(CONSTRUCT_ACTIONS)} zijn")
            continue
        instr = step.get("instruction")
        if not (isinstance(instr, str) and instr.strip()
                and len(instr) <= 300):
            _issue(issues, f"{sp}.instruction",
                   "is verplicht (max 300 tekens)")
        if "label" in step and not (
                isinstance(step["label"], str)
                and len(step["label"]) <= 8):
            _issue(issues, f"{sp}.label",
                   "moet een string van max 8 tekens zijn")
        if "repeats" in step:
            if action != "place_on" or not isinstance(
                    step["repeats"], int) \
                    or isinstance(step["repeats"], bool) \
                    or not 1 <= step["repeats"] <= 5:
                _issue(issues, f"{sp}.repeats",
                       "alleen place_on, geheel getal 1-5")
        if "snap_tol" in step and (not _is_number(step["snap_tol"])
                                   or not 4 <= step["snap_tol"] <= 160):
            _issue(issues, f"{sp}.snap_tol",
                   "moet een getal tussen 4 en 160 zijn (scherm-px)")
        # WP-23B: declaratieve visuele helpers — extenducs de
        # getekende lijn, show_parts splitst een segment,
        # measure toont live afstanden, draggable maakt het punt
        # verplaatsbaar, right_angle_* markeert de 90°-hoek.
        if "extend" in step and (action != "connect"
                                 or step["extend"] is not True):
            _issue(issues, f"{sp}.extend",
                   "alleen connect; waarde moet true zijn")
        sparts = step.get("show_parts")
        if sparts is not None:
            if action != "place_point" \
                    or not isinstance(sparts, str) \
                    or sparts not in seg_refs:
                _issue(issues, f"{sp}.show_parts",
                       "alleen place_point; moet verwijzen naar "
                       "een bestaand segment")
        meas = step.get("measure")
        if meas is not None:
            if action not in ("place_point", "place_on") \
                    or not isinstance(meas, list) \
                    or not 1 <= len(meas) <= 3 \
                    or not all(isinstance(r, str) for r in meas):
                _issue(issues, f"{sp}.measure",
                       "alleen place_point/place_on; lijst van "
                       "1-3 punt-ref(s)")
            else:
                for ri, ref in enumerate(meas):
                    if ref == "@new" or ref not in point_refs:
                        _issue(issues, f"{sp}.measure[{ri}]",
                               "onbekende of nog niet gedefinieerde "
                               "punt-ref")
        if "draggable" in step and (action not in
                ("place_point", "place_on")
                or not isinstance(step["draggable"], bool)):
            _issue(issues, f"{sp}.draggable",
                   "alleen place_point/place_on; boolean")
        ra, rw = step.get("right_angle_at"), step.get("right_angle_with")
        if (ra is None) != (rw is None):
            _issue(issues, f"{sp}.right_angle_at",
                   "right_angle_at en right_angle_with horen "
                   "samen")
        elif ra is not None:
            if action != "connect":
                _issue(issues, f"{sp}.right_angle_at",
                       "alleen connect")
            else:
                if not isinstance(ra, str) or ra not in point_refs:
                    _issue(issues, f"{sp}.right_angle_at",
                           "onbekende punt-ref")
                if not isinstance(rw, str) or rw not in seg_refs:
                    _issue(issues, f"{sp}.right_angle_with",
                           "onbekende segment-ref")
        # WP-23D snap_exact: op een geslaagde check snapt het
        # element exact op de canonieke oplossing — alleen zinvol
        # bij midpoint (punt) en perpendicular (segment).
        se = step.get("snap_exact")
        if se is not None:
            kind = (step.get("check") or {}).get("kind") \
                if isinstance(step.get("check"), dict) else None
            ok = se is True and (
                (action == "place_point" and kind == "midpoint")
                or (action == "connect"
                    and kind == "perpendicular"))
            if not ok:
                _issue(issues, f"{sp}.snap_exact",
                       "alleen true bij place_point+midpoint of "
                       "connect+perpendicular")
        fb = step.get("feedback")
        if fb is not None:
            if not isinstance(fb, dict) \
                    or set(fb) - {"success", "fail"}:
                _issue(issues, f"{sp}.feedback",
                       "moet een object met success/fail zijn")
            else:
                for fk, fv in fb.items():
                    if not (isinstance(fv, str) and fv.strip()
                            and len(fv) <= 300):
                        _issue(issues, f"{sp}.feedback.{fk}",
                               "moet een niet-lege string zijn")
        # '@new' mag alleen usadoor de stap zelf; andere refs moeten
        # al gedefinieerd zijn (ankers of eerdere stap-producten).
        produces_point = action in ("place_point", "place_on")
        produces_seg = action == "connect"

        def ref_ok(ref: Any, kind: str) -> bool:
            if ref == "@new":
                return (kind == "point" and produces_point) \
                    or (kind == "segment" and produces_seg)
            return check_ref_ok(ref, kind)

        check = step.get("check")
        if check is not None:
            if not isinstance(check, dict) \
                    or set(check) - CONSTRUCT_CHECK_FIELDS:
                _issue(issues, f"{sp}.check",
                       f"moet een object met keys uit "
                       f"{sorted(CONSTRUCT_CHECK_FIELDS)} zijn")
            else:
                kind = check.get("kind")
                if kind not in CONSTRUCT_CHECK_KINDS:
                    _issue(issues, f"{sp}.check.kind",
                           f"onbekende constraint {kind!r}")
                else:
                    pts = check.get("points")
                    need_pts = {"midpoint": 3, "equidistant": 3,
                                "on_segment": 1, "not_on_segment": 1}
                    if kind in need_pts:
                        if not isinstance(pts, list) \
                                or len(pts) != need_pts[kind]:
                            _issue(issues, f"{sp}.check.points",
                                   f"{kind} vereist exact "
                                   f"{need_pts[kind]} punt-ref(s)")
                        else:
                            for ri, ref in enumerate(pts):
                                if not ref_ok(ref, "point"):
                                    _issue(issues,
                                           f"{sp}.check.points[{ri}]",
                                           "onbekende of nog niet "
                                           "gedefinieerde punt-ref")
                    for seg_key in ("segment", "segment2"):
                        ref = check.get(seg_key)
                        if kind in ("perpendicular", "parallel") \
                                or seg_key == "segment":
                            if ref is None:
                                if kind in ("perpendicular",
                                            "parallel") \
                                        or kind in ("on_segment",
                                                    "not_on_segment"):
                                    _issue(issues,
                                           f"{sp}.check.{seg_key}",
                                           "is verplicht")
                                continue
                            if not ref_ok(ref, "segment"):
                                _issue(issues,
                                       f"{sp}.check.{seg_key}",
                                       "onbekende of nog niet "
                                       "gedefinieerde segment-ref")
                    if kind not in ("perpendicular", "parallel") \
                            and "segment2" in check:
                        _issue(issues, f"{sp}.check.segment2",
                               "alleen relevant bij perpendicular/"
                               "parallel")
                    if kind in ("perpendicular", "parallel"):
                        if check.get("segment2") is None:
                            _issue(issues, f"{sp}.check.segment2",
                                   "is verplicht")
                        tol_d = check.get("tol_deg")
                        if not _is_number(tol_d) \
                                or not 0 < tol_d <= 45:
                            _issue(issues, f"{sp}.check.tol_deg",
                                   "vereist getal in (0,45]")
                    else:
                        tol = check.get("tol")
                        if tol is not None and (not _is_number(tol)
                                                or not 0 <= tol <= 50):
                            _issue(issues, f"{sp}.check.tol",
                                   "moet een getal in [0,50] zijn")
        # must_include: alleen connect, alleen punt-refs van EERDER.
        mi = step.get("must_include")
        if mi is not None:
            if action != "connect" or not isinstance(mi, list) \
                    or not 1 <= len(mi) <= 4 \
                    or not all(isinstance(r, str) for r in mi):
                _issue(issues, f"{sp}.must_include",
                       "alleen connect; lijst van 1-4 punt-refs")
            else:
                for ri, ref in enumerate(mi):
                    if ref == "@new" or ref not in point_refs:
                        _issue(issues, f"{sp}.must_include[{ri}]",
                               "onbekende punt-ref")
        # place_on vereist een concreet doel-segment uit eerder.
        if action == "place_on":
            tgt = step.get("target")
            if not (isinstance(tgt, str) and tgt in seg_refs):
                _issue(issues, f"{sp}.target",
                       "moet verwijzen naar een bestaand segment")
        # Registreer producten van deze stap voor latere refs.
        if action == "place_point" and isinstance(sid, str):
            point_refs.add(sid)
        if produces_seg and isinstance(sid, str):
            all_seg_refs.add(f"seg_{sid}")
            seg_refs.add(f"seg_{sid}")
            # 'extend' produceert de doortrokken lijn als
            # 'full_seg_<id>' — geldig doel voor place_on.
            if step.get("extend") is True:
                seg_refs.add(f"full_seg_{sid}")
                all_seg_refs.add(f"full_seg_{sid}")
    # reveal: optionele ghost-ter vergelijking, bv.
    # {"type":"perp_bisector","segment":"segAB"}.
    rev = item.get("reveal")
    if rev is not None:
        if not isinstance(rev, dict) or set(rev) - {"type", "segment"} \
                or rev.get("type") != "perp_bisector" \
                or not (isinstance(rev.get("segment"), str)
                        and rev["segment"] in all_seg_refs):
            _issue(issues, f"{base}.reveal",
                   "moet {type:'perp_bisector',segment:<seg-ref>} zijn")


def _validate_interaction_effect(effect: Any, path: str,
                                 editable: set[str], parameters: dict,
                                 duration: int,
                                 issues: list[AnimationIssue]) -> None:
    if not isinstance(effect, dict) or not effect:
        _issue(issues, f"{path}.effect", "moet een niet-lege object zijn")
        return
    for key in effect:
        if key not in ("set_param", "seek"):
            _issue(issues, f"{path}.effect.{key}",
                   "parameter is niet toegestaan")
    set_param = effect.get("set_param")
    if set_param is not None:
        if not isinstance(set_param, dict) or not set_param \
                or len(set_param) > 8:
            _issue(issues, f"{path}.effect.set_param",
                   "moet een object met 1-8 parameters zijn")
        else:
            for name, value in set_param.items():
                if name not in editable:
                    _issue(issues, f"{path}.effect.set_param.{name}",
                           "parameter bestaat niet of is afgeleid")
                elif not (_is_number(value)):
                    _issue(issues,
                           f"{path}.effect.set_param.{name}",
                           "moet een eindig getal zijn")
    seek = effect.get("seek")
    if seek is not None and (not isinstance(seek, int)
                             or isinstance(seek, bool)
                             or not 0 <= seek <= duration):
        _issue(issues, f"{path}.effect.seek",
               f"moet een geheel getal tussen 0 en {duration} zijn")


def validate_animation_spec(spec: Any) -> list[AnimationIssue]:
    """Return all structural problems; never evaluates user supplied content."""
    issues: list[AnimationIssue] = []
    size = _json_size(spec)
    if size is None:
        return [AnimationIssue("spec", "is niet JSON-serialiseerbaar")]
    if size > MAX_JSON_BYTES:
        return [AnimationIssue("spec", f"is groter dan {MAX_JSON_BYTES} bytes")]
    if not isinstance(spec, dict):
        return [AnimationIssue("spec", "moet een object zijn")]
    if spec.get("format") != FORMAT:
        _issue(issues, "format", f"moet {FORMAT!r} zijn")
    version = spec.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool):
        _issue(issues, "schema_version", "moet een geheel getal zijn")
    elif version != SCHEMA_VERSION:
        _issue(issues, "schema_version", f"niet-ondersteunde schema-versie {version}; verwacht {SCHEMA_VERSION}")
    for key in ("id", "title_key"):
        if not isinstance(spec.get(key), str) or not spec[key].strip():
            _issue(issues, key, "is verplicht en moet een niet-lege string zijn")
    duration = spec.get("duration_ms")
    if not isinstance(duration, int) or isinstance(duration, bool) or not 0 < duration <= MAX_DURATION_MS:
        _issue(issues, "duration_ms", f"moet een geheel getal tussen 1 en {MAX_DURATION_MS} zijn")
        duration = 0
    if not isinstance(spec.get("loop"), bool):
        _issue(issues, "loop", "moet een boolean zijn")
    scene = spec.get("scene")
    if not isinstance(scene, dict):
        _issue(issues, "scene", "moet een object zijn")
        entities: list[Any] = []
    else:
        for key in scene:
            if key not in SCENE_FIELDS:
                _issue(issues, f"scene.{key}", "parameter is niet toegestaan")
        coordinates = scene.get("coordinate_system")
        _validate_parameters(scene.get("parameters"), "scene.parameters", issues)
        parameter_names = set((scene.get("parameters") or {}).keys())
        if coordinates is not None:
            if not isinstance(coordinates, dict):
                _issue(issues, "scene.coordinate_system", "moet een object zijn")
            else:
                for key in coordinates:
                    if key not in COORDINATE_SYSTEM_FIELDS:
                        _issue(issues, f"scene.coordinate_system.{key}", "parameter is niet toegestaan")
                for key in COORDINATE_SYSTEM_FIELDS:
                    if not _bounded_number(coordinates.get(key)):
                        _issue(issues, f"scene.coordinate_system.{key}", "moet een eindig getal binnen de limiet zijn")
                if _bounded_number(coordinates.get("xmin")) and _bounded_number(coordinates.get("xmax")) and coordinates["xmin"] >= coordinates["xmax"]:
                    _issue(issues, "scene.coordinate_system", "xmin moet kleiner zijn dan xmax")
                if _bounded_number(coordinates.get("ymin")) and _bounded_number(coordinates.get("ymax")) and coordinates["ymin"] >= coordinates["ymax"]:
                    _issue(issues, "scene.coordinate_system", "ymin moet kleiner zijn dan ymax")
        entities = scene.get("entities")
        if not isinstance(entities, list):
            _issue(issues, "scene.entities", "moet een lijst zijn")
            entities = []
        elif len(entities) > MAX_ENTITIES:
            _issue(issues, "scene.entities", f"mag maximaal {MAX_ENTITIES} entities bevatten")
        for index, entity in enumerate(entities):
            _validate_entity(entity, f"scene.entities[{index}]", issues, parameter_names)
    ids = [e.get("id") for e in entities if isinstance(e, dict) and isinstance(e.get("id"), str)]
    if len(ids) != len(set(ids)):
        _issue(issues, "scene.entities", "entity-id's moeten uniek zijn")
    timeline = spec.get("timeline")
    if not isinstance(timeline, list):
        _issue(issues, "timeline", "moet een lijst zijn")
    elif len(timeline) > MAX_TIMELINE_EVENTS:
        _issue(issues, "timeline", f"mag maximaal {MAX_TIMELINE_EVENTS} events bevatten")
    else:
        previous_at = 0
        for index, event in enumerate(timeline):
            previous_at = _validate_event(event, f"timeline[{index}]", duration, set(ids), previous_at, issues)
    math_section = spec.get("math")
    if not isinstance(math_section, dict):
        _issue(issues, "math", "moet een object zijn")
    provenance = spec.get("provenance")
    if not isinstance(provenance, dict):
        _issue(issues, "provenance", "moet een object zijn")
    elif provenance.get("source") not in PROVENANCE_SOURCES:
        _issue(issues, "provenance.source", f"moet een van {sorted(PROVENANCE_SOURCES)} zijn")
    _validate_interactions(spec, issues)
    _validate_presentation(spec, duration, issues)
    return issues


def _validate_presentation(spec: dict[str, Any], duration: int,
                           issues: list[AnimationIssue]) -> None:
    """WP-23D: optioneel declaratief presentatiemodel.

    ``presentation`` = {"default": <mode>, "rationale": str,
    "moments": [{"at_ms","mode","note"}]} — de ontwerper (of de
    AI) legt per moment vast welke communicatielaag past; de
    semantic-checks leven in ``presentation_check``
    (math_animation_designs), niet hier.
    """
    pres = spec.get("presentation")
    if pres is None:
        return
    if not isinstance(pres, dict) \
            or set(pres) - {"default", "rationale", "moments"}:
        _issue(issues, "presentation",
               "moet een object zijn met keys default/"
               "rationale/moments")
        return
    default = pres.get("default")
    moments = pres.get("moments")
    if default is None and moments is None:
        _issue(issues, "presentation",
               "vereist ten minste 'default' of 'moments'")
    if default is not None and default not in PRESENTATION_MODES:
        _issue(issues, "presentation.default",
               f"moet een van {sorted(PRESENTATION_MODES)} zijn")
    if "rationale" in pres and not (
            isinstance(pres["rationale"], str)
            and len(pres["rationale"]) <= 300):
        _issue(issues, "presentation.rationale",
               "moet een string van max 300 tekens zijn")
    if moments is not None:
        if not isinstance(moments, list) or len(moments) > 32:
            _issue(issues, "presentation.moments",
                   "moet een lijst van max 32 momenten zijn")
            return
        for mi, m in enumerate(moments):
            mp = f"presentation.moments[{mi}]"
            if not isinstance(m, dict) \
                    or set(m) - {"at_ms", "mode", "note"}:
                _issue(issues, mp,
                       "moet {at_ms,mode,note?} zijn")
                continue
            if not isinstance(m.get("at_ms"), int) \
                    or isinstance(m.get("at_ms"), bool) \
                    or not 0 <= m["at_ms"] <= duration:
                _issue(issues, f"{mp}.at_ms",
                       f"moet een geheel getal in [0,{duration}] zijn")
            if m.get("mode") not in PRESENTATION_MODES:
                _issue(issues, f"{mp}.mode",
                       f"moet een van {sorted(PRESENTATION_MODES)} zijn")
            if "note" in m and not (isinstance(m["note"], str)
                                    and len(m["note"]) <= 200):
                _issue(issues, f"{mp}.note",
                       "moet een string van max 200 tekens zijn")


def validate_or_raise(spec: Any) -> dict[str, Any]:
    issues = validate_animation_spec(spec)
    if issues:
        raise AnimationValidationError(issues)
    return copy.deepcopy(spec)


def migrate_animation_spec(spec: Any) -> dict[str, Any]:
    """Pure migration entrypoint. Unknown/future versions are rejected.

    Version 1 has no predecessor.  Keeping this dispatch now makes future
    additions explicit instead of silently rewriting user data.
    """
    if not isinstance(spec, dict):
        raise AnimationValidationError([AnimationIssue("spec", "moet een object zijn")])
    version = spec.get("schema_version")
    if version == SCHEMA_VERSION:
        return copy.deepcopy(spec)
    if not isinstance(version, int) or isinstance(version, bool) or version > SCHEMA_VERSION:
        raise AnimationValidationError([AnimationIssue("schema_version", "onbekende toekomstige schema-versie")])
    raise AnimationValidationError([AnimationIssue("schema_version", f"geen migrator beschikbaar voor versie {version!r}")])


def dumps_animation_spec(spec: Any) -> str:
    """Validate then produce deterministic JSON suitable for storage/transport."""
    clean = validate_or_raise(spec)
    return json.dumps(clean, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def loads_animation_spec(raw: str | bytes | bytearray) -> dict[str, Any]:
    """Decode, migrate and validate JSON without performing I/O."""
    try:
        decoded = json.loads(raw)
    except (TypeError, ValueError, UnicodeDecodeError) as exc:
        raise AnimationValidationError([AnimationIssue("spec", "bevat geen geldige JSON")]) from exc
    return validate_or_raise(migrate_animation_spec(decoded))


__all__ = ["ACTION_TYPES", "AnimationIssue", "AnimationValidationError", "ENTITY_TYPES",
           "FORMAT", "INTERPOLATIONS", "MAX_DURATION_MS", "MAX_ENTITIES", "MAX_JSON_BYTES",
           "MAX_TIMELINE_EVENTS", "PRESENTATION_MODES", "SCHEMA_VERSION",
           "dumps_animation_spec", "loads_animation_spec",
           "migrate_animation_spec", "validate_animation_spec", "validate_or_raise"]
