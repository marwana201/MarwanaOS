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
    return issues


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
           "MAX_TIMELINE_EVENTS", "SCHEMA_VERSION", "dumps_animation_spec", "loads_animation_spec",
           "migrate_animation_spec", "validate_animation_spec", "validate_or_raise"]
