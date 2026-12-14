"""Regression tests for Math Studio → Whiteboard animation transfer."""
from core.math_animation_studio import animation_block, blank_animation_spec
from core.whiteboard_bridge import document_to_items


def test_animation_block_becomes_one_independent_whiteboard_item():
    block = animation_block(blank_animation_spec(), title="Parabola")
    items = document_to_items({"title": "Les", "blocks": [block]})
    animation = next(item for item in items if item.get("kind") == "animation")
    assert animation["spec"] == block["animation"]
    assert animation["width"] > 0
    assert animation["height"] > 0


def test_invalid_animation_is_not_transferred_as_a_runtime_object():
    items = document_to_items({"blocks": [{"type": "animation", "animation": {}}]})
    assert not any(item.get("kind") == "animation" for item in items)


def test_lesson_payload_target_document_id_passthrough():
    """ANIMATION_08: target_document_id landt in de lespayload voor
    plaatsing op een bestaande les; validate_lesson_spec accepteert
    een geldige string en weigert ongeldige types."""
    from core.math_animation_gen import (build_animation,
                                         animation_lesson_payload,
                                         lesson_placement_request)
    from core.lesson_whiteboard import validate_lesson_spec
    build = build_animation("animatie over pythagoras", allow_ai=False)
    spec = animation_lesson_payload(build, target_document_id="doc-42")
    assert spec["target_document_id"] == "doc-42"
    assert validate_lesson_spec(spec) == []
    req = lesson_placement_request(build, target_document_id="doc-42")
    assert req["arguments"]["lesson_spec"]["target_document_id"] == "doc-42"
    # zonder target: geen key
    spec2 = animation_lesson_payload(build)
    assert "target_document_id" not in spec2
    # ongeldige targets geweigerd
    bad = dict(spec); bad["target_document_id"] = 42
    assert validate_lesson_spec(bad)
    bad2 = dict(spec); bad2["target_document_id"] = "x" * 100
    assert validate_lesson_spec(bad2)
