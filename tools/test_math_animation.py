"""Isolated tests for the MarwanaMathAnimation specification foundation."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from core.math_animation import (
    AnimationValidationError, FORMAT, MAX_DURATION_MS, dumps_animation_spec,
    loads_animation_spec, migrate_animation_spec, validate_animation_spec,
)


FIXTURE = Path(__file__).parent / "fixtures" / "math_animation_valid.json"


def valid_minimal():
    return {"format": FORMAT, "schema_version": 1, "id": "minimal",
            "title_key": "math_animation.minimal", "duration_ms": 1000,
            "loop": False, "scene": {"entities": []}, "timeline": [],
            "math": {}, "provenance": {"source": "manual"}}


def messages(spec):
    return "\n".join(f"{i.path}: {i.message}" for i in validate_animation_spec(spec))


def test_valid_minimal_animation():
    assert validate_animation_spec(valid_minimal()) == []


def test_valid_complex_fixture():
    spec = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert validate_animation_spec(spec) == []


@pytest.mark.parametrize("field", ["format", "schema_version", "id", "title_key", "duration_ms", "loop", "scene", "timeline", "math", "provenance"])
def test_required_fields(field):
    spec = valid_minimal()
    del spec[field]
    assert field in messages(spec)


def test_wrong_types_and_non_finite_values_rejected():
    spec = valid_minimal()
    spec.update({"duration_ms": True, "loop": "no", "scene": {"entities": [{"id": "p", "type": "point", "position": {"x": float("inf"), "y": 0}}]}})
    result = messages(spec)
    assert "duration_ms" in result and "loop" in result and "position.x" in result


def test_unknown_entity_and_action_rejected():
    spec = valid_minimal()
    spec["scene"]["entities"] = [{"id": "x", "type": "shell"}]
    spec["timeline"] = [{"at_ms": 0, "action": "execute", "target": "x"}]
    result = messages(spec)
    assert "onbekend entitytype" in result and "onbekende actie" in result


def test_timeline_validation():
    spec = valid_minimal()
    spec["scene"]["entities"] = [{"id": "x", "type": "point"}]
    spec["timeline"] = [
        {"at_ms": 900, "action": "show", "target": "missing"},
        {"at_ms": 500, "action": "move", "target": "x", "duration_ms": 600},
    ]
    result = messages(spec)
    assert "bekende entity" in result and "niet-afnemende" in result and "eindigt na" in result


def test_limits_and_future_versions_rejected():
    spec = valid_minimal()
    spec["duration_ms"] = MAX_DURATION_MS + 1
    assert "duration_ms" in messages(spec)
    spec = valid_minimal()
    spec["schema_version"] = 99
    assert "niet-ondersteunde" in messages(spec)
    with pytest.raises(AnimationValidationError):
        migrate_animation_spec(spec)


def test_migration_is_pure_and_idempotent():
    spec = valid_minimal()
    before = copy.deepcopy(spec)
    once = migrate_animation_spec(spec)
    twice = migrate_animation_spec(once)
    assert spec == before
    assert once == twice and once is not spec


def test_json_roundtrip_preserves_data():
    spec = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert loads_animation_spec(dumps_animation_spec(spec)) == spec


def test_invalid_json_and_oversized_spec_rejected():
    with pytest.raises(AnimationValidationError):
        loads_animation_spec("not json")
    spec = valid_minimal()
    spec["math"] = {"padding": "x" * (256 * 1024)}
    assert "groter" in messages(spec)


def test_curve_expression_is_validated_with_existing_safe_parser():
    spec = valid_minimal()
    spec["scene"]["entities"] = [{"id": "curve", "type": "curve", "expression": "sin(x) + x^2", "data": {"domain": [-4, 4]}}]
    assert validate_animation_spec(spec) == []
    spec["scene"]["entities"][0]["expression"] = "__import__('os')"
    assert "curve-expressie" in messages(spec)


def test_declarative_parameters_and_timeline_parameter_target():
    spec = valid_minimal()
    spec["scene"]["parameters"] = {"t": {"min": -2, "max": 2, "step": 0.5, "value": 0}}
    spec["timeline"] = [{"at_ms": 0, "action": "set", "target": "@param:t", "to": {"value": 1}}]
    assert validate_animation_spec(spec) == []
    spec["scene"]["parameters"]["t"]["value"] = 3
    assert "binnen het bereik" in messages(spec)


def test_curve_parameter_template_is_checked_against_declared_parameters():
    spec = valid_minimal()
    spec["scene"]["parameters"] = {"a": {"min": 0, "max": 4, "step": 0, "value": 1}}
    spec["scene"]["entities"] = [{"id": "curve", "type": "curve", "expression": "{a}*x^2"}]
    assert validate_animation_spec(spec) == []
    spec["scene"]["entities"][0]["expression"] = "{unknown}*x"
    assert "curve-expressie" in messages(spec)
