"""Deterministic, declarative runtime for MarwanaMathAnimation specs.

It is intentionally renderer-agnostic. A WebView canvas adapter can consume
``SceneState`` later, while this pure Python implementation remains useful for
validation-adjacent previews and deterministic tests. No expressions or user
code are evaluated here.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from core.math_animation import INTERPOLATIONS, validate_or_raise


class AnimationEngineError(ValueError):
    pass


class Renderer(Protocol):
    def render(self, state: "SceneState") -> None: ...


@dataclass(frozen=True)
class SceneState:
    time_ms: int
    entities: dict[str, dict[str, Any]]
    camera: dict[str, Any] = field(default_factory=dict)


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
    """Pure state evaluator; each ``state_at`` call starts from the spec."""
    def __init__(self, spec: dict[str, Any], registry: ObjectRegistry | None = None) -> None:
        self.spec = validate_or_raise(spec)
        self.registry = registry or DEFAULT_REGISTRY
        self.duration_ms = self.spec["duration_ms"]
        self.loop = self.spec["loop"]
        self._initial = {item["id"]: self.registry.normalize(item)
                         for item in self.spec["scene"]["entities"]}
        self._events = tuple(self.spec["timeline"])

    def _normalized_time(self, time_ms: int | float) -> int:
        if not isinstance(time_ms, (int, float)) or isinstance(time_ms, bool) or not math.isfinite(time_ms):
            raise AnimationEngineError("tijd moet eindig zijn")
        time_ms = max(0, int(time_ms))
        return time_ms % self.duration_ms if self.loop else min(time_ms, self.duration_ms)

    def state_at(self, time_ms: int | float) -> SceneState:
        now = self._normalized_time(time_ms)
        entities = copy.deepcopy(self._initial)
        camera: dict[str, Any] = {}
        for event in self._events:
            at = event["at_ms"]
            if at > now: break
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
        return SceneState(now, entities, camera)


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
