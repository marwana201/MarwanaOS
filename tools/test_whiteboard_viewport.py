"""Test suite for MarwanaOS Whiteboard 1.0 ViewportController.

Tests world/screen transformations, cursor-pinned zoom invariance, pan deltas,
min/max zoom boundaries, negative world coordinates, zoom-to-fit, and state persistence.
"""
from __future__ import annotations

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.whiteboard.viewport import ViewportController


def test_coordinate_transforms():
    print("--- Test 1: Coordinate Transforms (World <-> Screen) ---")
    vp = ViewportController(zoom=2.0, offset_x=100.0, offset_y=50.0)

    # World -> Screen
    sx, sy = vp.world_to_screen(50.0, 30.0)
    assert sx == 50.0 * 2.0 + 100.0 == 200.0
    assert sy == 30.0 * 2.0 + 50.0 == 110.0

    # Screen -> World
    wx, wy = vp.screen_to_world(sx, sy)
    assert math.isclose(wx, 50.0, abs_tol=1e-9)
    assert math.isclose(wy, 30.0, abs_tol=1e-9)

    # Distances
    assert vp.world_to_screen_distance(25.0) == 50.0
    assert vp.screen_to_world_distance(50.0) == 25.0

    # Rect transforms
    s_rect = vp.world_to_screen_rect((10.0, 20.0, 60.0, 80.0))
    assert s_rect == (120.0, 90.0, 220.0, 210.0)
    w_rect = vp.screen_to_world_rect(s_rect)
    assert math.isclose(w_rect[0], 10.0, abs_tol=1e-9)
    assert math.isclose(w_rect[1], 20.0, abs_tol=1e-9)
    assert math.isclose(w_rect[2], 60.0, abs_tol=1e-9)
    assert math.isclose(w_rect[3], 80.0, abs_tol=1e-9)
    print("✓ Coordinate transforms geslaagd!")


def test_cursor_pinned_zoom():
    print("--- Test 2: Cursor-Pinned Zoom Invariance ---")
    # CRITICAL REQUIREMENT: Point under mouse cursor must stay at the exact same screen position
    vp = ViewportController(zoom=1.0, offset_x=0.0, offset_y=0.0)

    cursor_positions = [
        (400.0, 300.0),  # center of 800x600 screen
        (100.0, 80.0),   # top-left
        (750.0, 580.0),  # bottom-right
        (0.0, 0.0),      # origin
    ]

    for cx, cy in cursor_positions:
        # Initial world point under cursor
        initial_wx, initial_wy = vp.screen_to_world(cx, cy)

        # Zoom in by 1.5x
        vp.zoom_at(1.5, cx, cy)
        after_zoom_in_wx, after_zoom_in_wy = vp.screen_to_world(cx, cy)
        assert math.isclose(initial_wx, after_zoom_in_wx, abs_tol=1e-7), f"Zoom in failed at ({cx}, {cy})"
        assert math.isclose(initial_wy, after_zoom_in_wy, abs_tol=1e-7)

        # Zoom in further by 2.0x
        vp.zoom_at(2.0, cx, cy)
        after_zoom_2_wx, after_zoom_2_wy = vp.screen_to_world(cx, cy)
        assert math.isclose(initial_wx, after_zoom_2_wx, abs_tol=1e-7)
        assert math.isclose(initial_wy, after_zoom_2_wy, abs_tol=1e-7)

        # Zoom out by 0.5x
        vp.zoom_at(0.5, cx, cy)
        after_zoom_out_wx, after_zoom_out_wy = vp.screen_to_world(cx, cy)
        assert math.isclose(initial_wx, after_zoom_out_wx, abs_tol=1e-7)
        assert math.isclose(initial_wy, after_zoom_out_wy, abs_tol=1e-7)

    print("✓ Cursor-pinned zoom invariance geslaagd!")


def test_pan_and_negative_coords():
    print("--- Test 3: Pan & Negative / Extreme Coordinates ---")
    vp = ViewportController(zoom=1.0, offset_x=0.0, offset_y=0.0)

    # Pan
    vp.pan(50.0, -30.0)
    assert vp.offset_x == 50.0 and vp.offset_y == -30.0
    vp.pan(-100.0, 60.0)
    assert vp.offset_x == -50.0 and vp.offset_y == 30.0

    # Negative coordinates
    neg_wx, neg_wy = -5000.0, -3200.0
    sx, sy = vp.world_to_screen(neg_wx, neg_wy)
    recovered_wx, recovered_wy = vp.screen_to_world(sx, sy)
    assert math.isclose(recovered_wx, neg_wx, abs_tol=1e-9)
    assert math.isclose(recovered_wy, neg_wy, abs_tol=1e-9)

    # Extreme world coordinates (1 million units)
    ext_wx, ext_wy = 1_000_000.0, -750_000.0
    vp.zoom = 0.5
    sx_ext, sy_ext = vp.world_to_screen(ext_wx, ext_wy)
    rec_ext_wx, rec_ext_wy = vp.screen_to_world(sx_ext, sy_ext)
    assert math.isclose(rec_ext_wx, ext_wx, abs_tol=1e-6)
    assert math.isclose(rec_ext_wy, ext_wy, abs_tol=1e-6)

    print("✓ Pan & extreme coördinaten geslaagd!")


def test_zoom_clamps():
    print("--- Test 4: Zoom Clamps (Min 10% / Max 1000%) ---")
    vp = ViewportController(zoom=1.0)
    assert vp.min_zoom == 0.10
    assert vp.max_zoom == 10.0

    # Extreme zoom-in (attempt factor 100)
    vp.zoom_at(100.0, 400.0, 300.0)
    assert vp.zoom == 10.0

    # Extreme zoom-out (attempt factor 0.001)
    vp.zoom_at(0.001, 400.0, 300.0)
    assert vp.zoom == 0.10

    # Invalid negative or NaN factors ignored
    vp.zoom = 1.0
    vp.zoom_at(-2.0, 400.0, 300.0)
    assert vp.zoom == 1.0
    vp.zoom_at(float("nan"), 400.0, 300.0)
    assert vp.zoom == 1.0

    print("✓ Zoom clamps geslaagd!")


def test_reset_and_zoom_to_fit():
    print("--- Test 5: Reset & Zoom-to-Fit ---")
    vp = ViewportController(zoom=3.5, offset_x=450.0, offset_y=-200.0)

    # Reset
    vp.reset(target_zoom=1.0, center_wx=0.0, center_wy=0.0, screen_w=800.0, screen_h=600.0)
    assert vp.zoom == 1.0
    # World (0, 0) should be at center of screen (400, 300)
    sx0, sy0 = vp.world_to_screen(0.0, 0.0)
    assert sx0 == 400.0 and sy0 == 300.0

    # Zoom to fit content bounds
    # Content: 400w x 200h, from (100, 100) to (500, 300)
    content_bounds = (100.0, 100.0, 500.0, 300.0)
    screen_w, screen_h = 1000.0, 600.0
    padding = 50.0
    vp.zoom_to_fit(content_bounds, screen_w=screen_w, screen_h=screen_h, padding=padding)

    # Avail width = 1000 - 100 = 900 -> 900 / 400 = 2.25
    # Avail height = 600 - 100 = 500 -> 500 / 200 = 2.5
    # Expected fit zoom = min(2.25, 2.5) = 2.25
    assert math.isclose(vp.zoom, 2.25, abs_tol=1e-5)

    # Content center world (300, 200) should be at screen center (500, 300)
    center_sx, center_sy = vp.world_to_screen(300.0, 200.0)
    assert math.isclose(center_sx, 500.0, abs_tol=1e-5)
    assert math.isclose(center_sy, 300.0, abs_tol=1e-5)

    print("✓ Reset & Zoom-to-Fit geslaagd!")


def test_visible_world_rect_and_persistence():
    print("--- Test 6: Visible World Rect & Persistence ---")
    vp = ViewportController(zoom=2.0, offset_x=100.0, offset_y=50.0)

    # Screen dimensions 800 x 600
    vx1, vy1, vx2, vy2 = vp.get_visible_world_rect(800.0, 600.0)
    # sx=0 -> wx = (0 - 100) / 2 = -50
    # sy=0 -> wy = (0 - 50) / 2 = -25
    # sx=800 -> wx = (800 - 100) / 2 = 350
    # sy=600 -> wy = (600 - 50) / 2 = 275
    assert math.isclose(vx1, -50.0, abs_tol=1e-9)
    assert math.isclose(vy1, -25.0, abs_tol=1e-9)
    assert math.isclose(vx2, 350.0, abs_tol=1e-9)
    assert math.isclose(vy2, 275.0, abs_tol=1e-9)

    # Persistence to_dict / from_dict
    state = vp.to_dict()
    assert state["zoom"] == 2.0
    assert state["offset_x"] == 100.0
    assert state["offset_y"] == 50.0

    new_vp = ViewportController()
    new_vp.from_dict(state)
    assert new_vp.zoom == 2.0
    assert new_vp.offset_x == 100.0
    assert new_vp.offset_y == 50.0

    print("✓ Visible world rect & persistence geslaagd!")


def main():
    print("==================================================")
    print("START MARWANAOS WHITEBOARD 1.0 — VIEWPORT TESTS")
    print("==================================================")
    test_coordinate_transforms()
    test_cursor_pinned_zoom()
    test_pan_and_negative_coords()
    test_zoom_clamps()
    test_reset_and_zoom_to_fit()
    test_visible_world_rect_and_persistence()
    print("==================================================")
    print("ALLE VIEWPORT TESTS ZIJN 100% SUCCESVOL GESLAAGD!")
    print("==================================================")


if __name__ == "__main__":
    main()
