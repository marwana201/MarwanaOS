from core.math_animation_studio import (blank_animation_spec, animation_block,
    get_animation_spec, set_animation_spec, duplicate_animation_block,
    replace_entity, remove_entity, replace_timeline_event)
from core.math_animation_studio import remove_timeline_event, duplicate_entity
from core.math_animation_studio import update_entity_properties, move_timeline_event, duplicate_timeline_event
from core.math_animation_studio import timeline_tracks, timeline_time_at


def test_animation_block_roundtrip_and_duplicate_ids():
    block = animation_block(title="Parabool")
    assert get_animation_spec(block)["format"] == "MarwanaMathAnimation"
    clone = duplicate_animation_block(block)
    assert clone["id"] != block["id"]
    assert clone["animation"]["id"] != block["animation"]["id"]


def test_animation_update_is_validated_and_preserves_unrelated_fields():
    block = animation_block()
    block["tags"] = ["algebra"]
    spec = blank_animation_spec(); spec["duration_ms"] = 6000
    assert set_animation_spec(block, spec)
    assert block["tags"] == ["algebra"] and get_animation_spec(block)["duration_ms"] == 6000


def test_object_timeline_and_parameter_edits_remain_validated():
    spec = blank_animation_spec()
    spec = replace_entity(spec, {"id": "P", "type": "point", "position": {"x": 1, "y": 2}})
    spec["scene"]["parameters"] = {"a": {"min": 0, "max": 4, "value": 1, "step": 0.5}}
    spec = replace_timeline_event(spec, None, {"at_ms": 100, "action": "move", "target": "P", "to": {"x": 2, "y": 3}})
    assert get_animation_spec(animation_block(spec))["timeline"][0]["target"] == "P"
    assert remove_entity(spec, "P")["timeline"] == []


def test_duplicate_and_remove_timeline_event_are_stable():
    spec = replace_entity(blank_animation_spec(), {"id": "A", "type": "point", "position": {"x": 0, "y": 0}})
    spec = duplicate_entity(spec, "A", "B")
    spec = replace_timeline_event(spec, None, {"at_ms": 10, "action": "show", "target": "B"})
    assert [e["id"] for e in spec["scene"]["entities"]] == ["A", "B"]
    assert remove_timeline_event(spec, 0)["timeline"] == []


def test_editor_mutations_preserve_other_entities_parameters_and_order():
    spec = blank_animation_spec()
    spec = replace_entity(spec, {"id": "A", "type": "point", "position": {"x": 0, "y": 0}})
    spec = replace_entity(spec, {"id": "B", "type": "point", "position": {"x": 1, "y": 1}})
    spec["scene"]["parameters"] = {"a": {"min": 0, "max": 2, "value": 1, "step": 1}}
    spec = replace_timeline_event(spec, None, {"at_ms": 900, "action": "show", "target": "A"})
    spec = replace_timeline_event(spec, None, {"at_ms": 100, "action": "show", "target": "B"})
    assert [e["at_ms"] for e in spec["timeline"]] == [100, 900]
    assert remove_entity(spec, "A")["scene"]["parameters"]["a"]["value"] == 1


def test_property_and_visual_timeline_mutations_are_validated():
    spec = replace_entity(blank_animation_spec(), {"id": "P", "type": "point", "position": {"x": 0, "y": 0}})
    spec = update_entity_properties(spec, "P", position={"x": 2, "y": 3}, style={"color": "#568DD1"})
    spec = replace_timeline_event(spec, None, {"at_ms": 0, "action": "show", "target": "P"})
    spec = move_timeline_event(spec, 0, 400, interpolation="ease_in")
    spec = duplicate_timeline_event(spec, 0, 800)
    assert spec["scene"]["entities"][0]["id"] == "P"
    assert [event["at_ms"] for event in spec["timeline"]] == [400, 800]


def test_timeline_layout_and_coordinate_conversion_stay_bounded():
    spec = replace_entity(blank_animation_spec(), {"id": "P", "type": "point", "position": {"x": 0, "y": 0}})
    spec = replace_timeline_event(spec, None, {"at_ms": 2000, "action": "show", "target": "P"})
    track = timeline_tracks(spec, 400)[0]
    assert track["track"] == 0 and 36 <= track["x"] <= 388
    assert timeline_time_at(spec, -20, 400) == 0
    assert timeline_time_at(spec, 9999, 400) == spec["duration_ms"]
