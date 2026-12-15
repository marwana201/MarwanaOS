"""Deterministic, declarative runtime for MarwanaMathAnimation specs.

It is intentionally renderer-agnostic. A WebView canvas adapter can consume
``SceneState`` later, while this pure Python implementation remains useful for
validation-adjacent previews and deterministic tests. No expressions or user
code are evaluated here.
"""
from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from core.math_animation import INTERPOLATIONS, validate_or_raise

_BINDING_WHOLE = re.compile(r"^\{([^{}]{1,200})\}$")
_BINDING_PART = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")
_BINDING_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _fmt_param(value: float) -> str:
    """JS-String() equivalent: 13.0 → '13', 13.42 → '13.42'."""
    f = float(value)
    return str(int(f)) if f.is_integer() else str(f)


def _substitute_params(expr: str, params: dict[str, float]) -> str:
    """Vervang parameter-namen in een expressie door hun waarden.

    Langste namen eerst zodat 'a2' nooit als 'a'+'2' matcht.
    """
    names = sorted(params, key=len, reverse=True)
    out = expr
    for name in names:
        out = re.sub(rf"\b{re.escape(name)}\b",
                     repr(float(params[name])), out)
    return out


def eval_parameter_expr(expr: str, params: dict[str, float]
                        ) -> float | None:
    """Veilige expressie-evaluatie via math_visualizer.parse_expr.

    Retourneert None bij syntaxfouten of niet-eindige resultaten —
    de caller behoudt dan de vorige parameterwaarde. De parameter
    ``params`` wordt door ``_substitute_params`` geïnjecteerd.
    """
    from core.math_visualizer import parse_expr
    try:
        value = parse_expr(_substitute_params(expr, params)).f(0.0)
    except Exception:
        return None
    return value if math.isfinite(value) else None


_eval_expr = eval_parameter_expr


class AnimationEngineError(ValueError):
    pass


class Renderer(Protocol):
    def render(self, state: "SceneState") -> None: ...


@dataclass(frozen=True)
class SceneState:
    time_ms: int
    entities: dict[str, dict[str, Any]]
    camera: dict[str, Any] = field(default_factory=dict)
    parameters: dict[str, float] = field(default_factory=dict)


def _ease(name: str, t: float) -> float:
    t = min(1.0, max(0.0, t))
    if name == "step": return 1.0 if t >= 1.0 else 0.0
    if name == "ease_in": return t * t
    if name == "ease_out": return 1.0 - (1.0 - t) * (1.0 - t)
    if name == "ease_in_out": return 2 * t * t if t < .5 else 1 - ((-2 * t + 2) ** 2) / 2
    return t


def _blend(before: Any, after: Any, t: float) -> Any:
    if isinstance(before, (int, float)) and not isinstance(before, bool) and isinstance(after, (int, float)) and not isinstance(after, bool):
        value = float(before) + (float(after) - float(before)) * t
        return value if math.isfinite(value) else before
    if isinstance(before, dict) and isinstance(after, dict):
        return {key: _blend(before.get(key), value, t) if key in before else copy.deepcopy(value)
                for key, value in after.items()} | {key: copy.deepcopy(value) for key, value in before.items() if key not in after}
    return copy.deepcopy(after) if t >= 1 else copy.deepcopy(before)


class ObjectRegistry:
    """Explicit registry: future renderers may add object adapters safely."""
    def __init__(self) -> None:
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}

    def register(self, object_type: str, normalizer: Callable[[dict[str, Any]], dict[str, Any]] | None = None) -> None:
        if not isinstance(object_type, str) or not object_type:
            raise AnimationEngineError("object_type moet een niet-lege string zijn")
        if object_type in self._handlers:
            raise AnimationEngineError(f"objecttype al geregistreerd: {object_type}")
        self._handlers[object_type] = normalizer or (lambda item: copy.deepcopy(item))

    def normalize(self, entity: dict[str, Any]) -> dict[str, Any]:
        try:
            return self._handlers[entity["type"]](entity)
        except KeyError as exc:
            raise AnimationEngineError(f"geen engine-handler voor {entity.get('type')!r}") from exc


DEFAULT_REGISTRY = ObjectRegistry()
for _type in ("point", "segment", "line", "circle", "polygon", "curve", "label", "formula",
              "vector", "area", "axes", "surface", "solid", "matrix", "histogram", "distribution", "arrow", "plane"):
    DEFAULT_REGISTRY.register(_type)


class AnimationEngine:
    """Pure state evaluator; each ``state_at`` call starts from the spec.

    Parameters (``scene.parameters``) behave like the JS-runtime:
    ``{name}`` in text interpoleert, ``{expr}`` als volledige string
    evalueert numeriek, en ``expr``-definities zijn afgeleide
    parameters die na elke ``set_parameter`` opnieuw worden
    berekend.
    """
    def __init__(self, spec: dict[str, Any], registry: ObjectRegistry | None = None) -> None:
        self.spec = validate_or_raise(spec)
        self.registry = registry or DEFAULT_REGISTRY
        self.duration_ms = self.spec["duration_ms"]
        self.loop = self.spec["loop"]
        self._param_defs = self.spec["scene"].get("parameters") or {}
        self.parameters = {
            name: self._clamp(defn, defn["value"])
            for name, defn in self._param_defs.items()}
        self._apply_derived()
        self._initial = {item["id"]: self.registry.normalize(item)
                         for item in self.spec["scene"]["entities"]}
        self._events = tuple(self.spec["timeline"])

    # ------------------------------------------------ parameters --
    @staticmethod
    def _clamp(defn: dict[str, Any], value: float) -> float:
        v = max(float(defn["min"]), min(float(defn["max"]), float(value)))
        step = defn.get("step") or 0
        if step > 0:
            v = float(defn["min"]) + round((v - float(defn["min"])) / step) * step
        # stap-snap introduceert binaire ruis (13.2 → 13.2000…001);
        # afronden op 6 decimalen is ruim voldoende voor weergave.
        return round(v, 6)

    @staticmethod
    def _is_derived(defn: dict[str, Any]) -> bool:
        return isinstance(defn.get("expr"), str) and bool(defn["expr"].strip())

    def _apply_derived(self, params: dict[str, float] | None = None
                       ) -> None:
        """Herbereken afgeleide parameters (``expr``) tot stabiel.

        Maximaal 4 passes dekken ketens als c=f(a), d=g(c); cycli
        convergeren niet maar worden daarom bounded. ``params``
        maak een lokale mapping mogelijk (timeline-tweens)."""
        params = self.parameters if params is None else params
        for _ in range(4):
            changed = False
            for name, defn in self._param_defs.items():
                if not self._is_derived(defn):
                    continue
                value = _eval_expr(defn["expr"], params)
                if value is None:
                    continue
                new = self._clamp(defn, round(value, 2))
                if params.get(name) != new:
                    params[name] = new
                    changed = True
            if not changed:
                break

    def set_parameter(self, name: str, value: float) -> float:
        """Stel een parameter in; afgeleide parameters zijn readonly."""
        defn = self._param_defs.get(name)
        if defn is None:
            raise AnimationEngineError(f"onbekende parameter: {name}")
        if self._is_derived(defn):
            raise AnimationEngineError(
                f"parameter {name} is afgeleid en niet bewerkbaar")
        if not isinstance(value, (int, float)) or isinstance(value, bool) \
                or not math.isfinite(value):
            raise AnimationEngineError("parameterwaarde moet eindig zijn")
        self.parameters[name] = self._clamp(defn, value)
        self._apply_derived()
        return self.parameters[name]

    def parameter_values(self) -> dict[str, float]:
        return dict(self.parameters)

    # ------------------------------------------------- binding --
    def _bind(self, value: Any,
              params: dict[str, float] | None = None) -> Any:
        """Spiegel van animationDynamics.bind(): ``{expr}`` als
        volledige string wordt numeriek, ``{name}`` in tekst
        interpoleert."""
        params = self.parameters if params is None else params
        if isinstance(value, str):
            whole = _BINDING_WHOLE.fullmatch(value)
            if whole:
                result = _eval_expr(whole.group(1), params)
                if result is not None:
                    return result
            return _BINDING_PART.sub(
                lambda m: (_fmt_param(params[m.group(1)])
                           if m.group(1) in params
                           else m.group(0)),
                value)
        if isinstance(value, list):
            return [self._bind(v, params) for v in value]
        if isinstance(value, dict):
            return {k: self._bind(v, params) for k, v in value.items()}
        return value

    def _resolve_entities(self, entities: dict[str, dict[str, Any]],
                          params: dict[str, float] | None = None
                          ) -> dict[str, dict[str, Any]]:
        return {eid: self._bind(e, params)
                for eid, e in entities.items()}

    def _normalized_time(self, time_ms: int | float) -> int:
        if not isinstance(time_ms, (int, float)) or isinstance(time_ms, bool) or not math.isfinite(time_ms):
            raise AnimationEngineError("tijd moet eindig zijn")
        time_ms = max(0, int(time_ms))
        return time_ms % self.duration_ms if self.loop else min(time_ms, self.duration_ms)

    def state_at(self, time_ms: int | float) -> SceneState:
        now = self._normalized_time(time_ms)
        entities = copy.deepcopy(self._initial)
        camera: dict[str, Any] = {}
        self._apply_derived()
        # WP-12: @param:-events tweenen parameters over
        # duration_ms (spiegel van de JS-runtime). De tween werkt
        # op een LOCAL Mapping — ``self.parameters`` (de
        # slider-toestand) blijft onaangeroerd.
        params = dict(self.parameters)
        for event in self._events:
            at = event["at_ms"]
            if at > now: break
            target_name = event.get("target")
            if isinstance(target_name, str) and target_name.startswith("@param:"):
                name = target_name[7:]
                if event["action"] in {"set", "morph"}:
                    defn = self._param_defs.get(name)
                    raw = event.get("to")
                    to_raw = raw.get("value") if isinstance(raw, dict) else raw
                    # "@user" = de persistent ingestelde waarde
                    # (slider/definitie), niet de timeline-stand.
                    if to_raw == "@user":
                        to_val = self.parameters.get(name)
                    elif defn is not None and isinstance(
                            to_raw, (int, float)) \
                            and not isinstance(to_raw, bool) \
                            and math.isfinite(to_raw):
                        to_val = self._clamp(defn, float(to_raw))
                    else:
                        continue
                    if to_val is None:
                        continue
                    dur = event.get("duration_ms") or 0
                    end = at + dur
                    if dur > 0 and now < end:
                        start = params.get(name, to_val)
                        ratio = _ease(event.get("interpolation", "linear"),
                                      (now - at) / dur)
                        params[name] = self._clamp(
                            defn, start + (to_val - start) * ratio)
                    else:
                        params[name] = to_val
                continue
            target = camera if event["action"] == "camera" else entities[event["target"]]
            action, end = event["action"], at + event.get("duration_ms", 0)
            if action in {"show", "create"}: target["visible"] = True
            elif action in {"hide", "remove"}: target["visible"] = False
            elif action == "highlight": target["highlighted"] = True
            elif action == "unhighlight": target["highlighted"] = False
            elif action in {"move", "morph", "set", "camera"}:
                after = event.get("to", {})
                if now >= end or end == at:
                    target.update(copy.deepcopy(after))
                else:
                    ratio = _ease(event.get("interpolation", "linear"), (now - at) / (end - at))
                    target.update(_blend(target, after, ratio))
        self._apply_derived(params)
        return SceneState(now, self._resolve_entities(entities, params),
                          camera, params)


class PlaybackController:
    """Clock-independent player; callers provide monotonic milliseconds."""
    def __init__(self, engine: AnimationEngine, speed: float = 1.0) -> None:
        self.engine, self.speed, self.position_ms, self.playing = engine, 1.0, 0, False
        self.set_speed(speed)

    def set_speed(self, speed: float) -> None:
        if not isinstance(speed, (int, float)) or isinstance(speed, bool) or not math.isfinite(speed) or not 0 < speed <= 16:
            raise AnimationEngineError("speed moet eindig zijn en tussen 0 en 16 liggen")
        self.speed = float(speed)

    def play(self) -> None: self.playing = True
    def pause(self) -> None: self.playing = False
    def stop(self) -> None: self.playing, self.position_ms = False, 0
    def seek(self, time_ms: int | float) -> SceneState:
        self.position_ms = self.engine._normalized_time(time_ms)
        return self.state()
    def tick(self, elapsed_ms: int | float) -> SceneState:
        if self.playing: self.position_ms = self.engine._normalized_time(self.position_ms + elapsed_ms * self.speed)
        return self.state()
    def state(self) -> SceneState: return self.engine.state_at(self.position_ms)


__all__ = ["AnimationEngine", "AnimationEngineError", "DEFAULT_REGISTRY", "ObjectRegistry", "PlaybackController", "Renderer", "SceneState"]
