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
