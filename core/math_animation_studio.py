"""Pure Math Studio helpers for MarwanaMathAnimation blocks.

The UI stores one validated spec in an ordinary Math Studio block; no second
document database or animation-specific persistence layer is introduced.
"""
from __future__ import annotations

import copy
from uuid import uuid4

from core.math_animation import FORMAT, SCHEMA_VERSION, validate_or_raise


def blank_animation_spec(title_key: str = "math_animation.untitled") -> dict:
    return {"format": FORMAT, "schema_version": SCHEMA_VERSION,
            "id": "anim_" + uuid4().hex, "title_key": title_key,
            "duration_ms": 4000, "loop": False,
            "scene": {"coordinate_system": {"xmin": -6, "xmax": 6, "ymin": -4, "ymax": 4},
                      "parameters": {}, "entities": []},
            "timeline": [], "math": {}, "provenance": {"source": "manual"}}


def animation_block(spec: dict | None = None, *, title: str = "") -> dict:
    clean = validate_or_raise(spec or blank_animation_spec())
    return {"id": uuid4().hex, "type": "animation", "role": "example",
            "content": {"format": "inline", "segments": [{"t": "text", "v": title or "Math Animation"}]},
            "points": 0, "provenance": {"origin": "studio"},
            "animation": clean}


def get_animation_spec(block: dict) -> dict:
    if not isinstance(block, dict) or block.get("type") != "animation":
        raise ValueError("block is geen animation-block")
    return validate_or_raise(block.get("animation"))


def set_animation_spec(block: dict, spec: dict) -> bool:
    clean = validate_or_raise(spec)
    if block.get("animation") == clean:
        return False
    block["animation"] = copy.deepcopy(clean)
    return True


def duplicate_animation_block(block: dict) -> dict:
    out = copy.deepcopy(block)
    out["id"] = uuid4().hex
    spec = get_animation_spec(out)
    spec["id"] = "anim_" + uuid4().hex
    out["animation"] = spec
    return out


def edit_animation_spec(spec: dict, *, entities: list | None = None,
                        parameters: dict | None = None,
                        timeline: list | None = None,
                        duration_ms: int | None = None,
                        loop: bool | None = None) -> dict:
    """Return a validated copy for UI editors; never mutates caller data."""
    out = copy.deepcopy(validate_or_raise(spec))
    scene = dict(out["scene"])
    if entities is not None:
        scene["entities"] = copy.deepcopy(entities)
    if parameters is not None:
        scene["parameters"] = copy.deepcopy(parameters)
    out["scene"] = scene
    if timeline is not None:
        out["timeline"] = copy.deepcopy(timeline)
    if duration_ms is not None:
        out["duration_ms"] = duration_ms
    if loop is not None:
        out["loop"] = loop
    return validate_or_raise(out)


def replace_entity(spec: dict, entity: dict) -> dict:
    """Insert or replace an entity by stable id, then validate the complete spec."""
    if not isinstance(entity, dict) or not isinstance(entity.get("id"), str):
        raise ValueError("entity heeft een stabiel id nodig")
    current = validate_or_raise(spec)
    entities = [e for e in current["scene"]["entities"] if e.get("id") != entity["id"]]
    entities.append(copy.deepcopy(entity))
    return edit_animation_spec(current, entities=entities)


def remove_entity(spec: dict, entity_id: str) -> dict:
    current = validate_or_raise(spec)
    entities = [e for e in current["scene"]["entities"] if e.get("id") != entity_id]
    timeline = [event for event in current["timeline"]
                if event.get("target") != entity_id]
    return edit_animation_spec(current, entities=entities, timeline=timeline)


def replace_timeline_event(spec: dict, index: int | None, event: dict) -> dict:
    current = validate_or_raise(spec)
    timeline = list(current["timeline"])
    if index is None:
        timeline.append(copy.deepcopy(event))
    elif 0 <= index < len(timeline):
        timeline[index] = copy.deepcopy(event)
    else:
        raise IndexError("timeline-event bestaat niet")
    timeline.sort(key=lambda value: value.get("at_ms", 0))
    return edit_animation_spec(current, timeline=timeline)


def remove_timeline_event(spec: dict, index: int) -> dict:
    current = validate_or_raise(spec)
    timeline = list(current["timeline"])
    if not 0 <= index < len(timeline):
        raise IndexError("timeline-event bestaat niet")
    del timeline[index]
    return edit_animation_spec(current, timeline=timeline)


def duplicate_entity(spec: dict, entity_id: str, new_id: str) -> dict:
    current = validate_or_raise(spec)
    source = next((e for e in current["scene"]["entities"] if e.get("id") == entity_id), None)
    if source is None:
        raise KeyError("entity bestaat niet")
    if any(e.get("id") == new_id for e in current["scene"]["entities"]):
        raise ValueError("entity-id bestaat al")
    clone = copy.deepcopy(source)
    clone["id"] = new_id
    return replace_entity(current, clone)


def update_entity_properties(spec: dict, entity_id: str, **changes) -> dict:
    """Apply an allowlisted UI property update without changing identity."""
    current = validate_or_raise(spec)
    entity = next((e for e in current["scene"]["entities"] if e.get("id") == entity_id), None)
    if entity is None:
        raise KeyError("entity bestaat niet")
    allowed = {"position", "points", "expression", "text_key", "radius", "style", "data", "visible", "interactive"}
    if any(key not in allowed for key in changes):
        raise ValueError("eigenschap is niet bewerkbaar")
    replacement = copy.deepcopy(entity)
    replacement.update(copy.deepcopy(changes))
    return replace_entity(current, replacement)


def move_timeline_event(spec: dict, index: int, at_ms: int,
                        duration_ms: int | None = None,
                        interpolation: str | None = None) -> dict:
    current = validate_or_raise(spec)
    if not 0 <= index < len(current["timeline"]):
        raise IndexError("timeline-event bestaat niet")
    event = copy.deepcopy(current["timeline"][index])
    event["at_ms"] = at_ms
    if duration_ms is not None:
        event["duration_ms"] = duration_ms
    if interpolation is not None:
        event["interpolation"] = interpolation
    return replace_timeline_event(current, index, event)


def duplicate_timeline_event(spec: dict, index: int, at_ms: int | None = None) -> dict:
    current = validate_or_raise(spec)
    if not 0 <= index < len(current["timeline"]):
        raise IndexError("timeline-event bestaat niet")
    event = copy.deepcopy(current["timeline"][index])
    if at_ms is not None:
        event["at_ms"] = at_ms
    return replace_timeline_event(current, None, event)


def timeline_tracks(spec: dict, width: int, *, left: int = 36,
                    right: int = 12) -> list[dict]:
    """Pure layout data for a visual timeline; coordinates stay duration-bounded."""
    current = validate_or_raise(spec)
    usable = max(1, int(width) - left - right)
    duration = current["duration_ms"]
    tracks = {entity["id"]: index for index, entity in
              enumerate(current["scene"]["entities"])}
    return [{"index": index, "track": tracks.get(event.get("target"), -1),
             "x": left + usable * event["at_ms"] / duration,
             "at_ms": event["at_ms"]}
            for index, event in enumerate(current["timeline"])]


def timeline_time_at(spec: dict, x: float, width: int, *, left: int = 36,
                     right: int = 12) -> int:
    current = validate_or_raise(spec)
    usable = max(1, int(width) - left - right)
    fraction = min(1.0, max(0.0, (float(x) - left) / usable))
    return round(fraction * current["duration_ms"])
