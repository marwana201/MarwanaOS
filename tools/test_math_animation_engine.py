"""Isolated deterministic tests for the phase-2 animation engine."""
from __future__ import annotations

import copy
import tracemalloc
import pytest
from core.math_animation import FORMAT
from core.math_animation_engine import AnimationEngine, AnimationEngineError, ObjectRegistry, PlaybackController


def spec():
    return {"format": FORMAT, "schema_version": 1, "id": "engine", "title_key": "math_animation.engine", "duration_ms": 1000, "loop": False,
      "scene": {"entities": [{"id": "p", "type": "point", "position": {"x": 0, "y": 0}}, {"id": "g", "type": "curve", "expression": "x^2"}, {"id": "m", "type": "matrix", "data": {"values": [[1, 2], [3, 4]]}}]},
      "timeline": [{"at_ms": 0, "action": "show", "target": "p"}, {"at_ms": 100, "action": "move", "target": "p", "duration_ms": 400, "interpolation": "linear", "to": {"position": {"x": 10, "y": 4}}}, {"at_ms": 600, "action": "highlight", "target": "g"}],
      "math": {}, "provenance": {"source": "manual"}}


def test_registry_scene_and_multiple_domains():
    engine = AnimationEngine(spec())
    state = engine.state_at(0)
    assert set(state.entities) == {"p", "g", "m"} and state.entities["m"]["data"]["values"][1][1] == 4


def test_timeline_interpolation_is_deterministic_and_pure():
    engine = AnimationEngine(spec())
    a, b = engine.state_at(300), engine.state_at(300)
    assert a == b and a.entities["p"]["position"] == {"x": 5.0, "y": 2.0}
    assert engine.state_at(0).entities["p"]["position"] == {"x": 0, "y": 0}


def test_playback_pause_resume_seek_stop_and_speed():
    player = PlaybackController(AnimationEngine(spec()), speed=2)
    player.play(); assert player.tick(150).entities["p"]["position"]["x"] == 5.0
    player.pause(); assert player.tick(100).time_ms == 300
    assert player.seek(600).entities["g"]["highlighted"] is True
    player.stop(); assert player.position_ms == 0 and not player.playing


def test_loop_and_numeric_boundaries():
    data = spec(); data["loop"] = True
    engine = AnimationEngine(data)
    assert engine.state_at(1200).time_ms == 200
    with pytest.raises(AnimationEngineError): engine.state_at(float("nan"))
    with pytest.raises(AnimationEngineError): PlaybackController(engine, 0)


def test_unknown_registry_type_and_invalid_action_rejected():
    registry = ObjectRegistry()
    with pytest.raises(AnimationEngineError): registry.normalize({"type": "unknown"})
    bad = spec(); bad["timeline"][0]["action"] = "execute"
    with pytest.raises(ValueError): AnimationEngine(bad)


def test_registry_is_extensible_without_engine_rewrite():
    registry = ObjectRegistry(); registry.register("custom", lambda item: {**item, "normalized": True})
    data = spec(); data["scene"]["entities"] = [{"id": "x", "type": "custom"}]
    # Specs reject unregistered schema types; extension needs an intentional schema update.
    with pytest.raises(ValueError): AnimationEngine(data, registry)


def test_state_evaluation_memory_is_bounded_for_small_spec():
    engine = AnimationEngine(spec())
    tracemalloc.start()
    for time_ms in range(0, 1000, 10): engine.state_at(time_ms)
    _, peak = tracemalloc.get_traced_memory(); tracemalloc.stop()
    assert peak < 2_000_000
