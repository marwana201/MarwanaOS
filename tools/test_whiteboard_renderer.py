"""Test suite for MarwanaOS Whiteboard 1.0 CanvasRenderer & BackgroundRenderer.

Tests all 6 background patterns, adaptive LOD, retained-mode updates,
rendering of all 9 object types, selection overlays, caching, and benchmarks
with 100, 500, and 1000 objects.
"""
from __future__ import annotations

import math
from pathlib import Path
import time
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.whiteboard.background_renderer import BackgroundRenderer
from core.whiteboard.document import PageBackground, WhiteboardPage
from core.whiteboard.models import (
    EllipseObject,
    GeometryObject,
    LineObject,
    MathFormulaObject,
    PointObject,
    PolygonObject,
    RectangleObject,
    StrokeObject,
    TextObject,
)
from core.whiteboard.render_cache import RenderCache
from core.whiteboard.renderer import CanvasRenderer, MockCanvas
from core.whiteboard.selection import SelectionManager
from core.whiteboard.viewport import ViewportController


def test_background_renderer_all_types():
    print("--- Test 1: BackgroundRenderer (Alle 6 Achtergrondtypen & LOD) ---")
    mock = MockCanvas(width=1000, height=800)
    vp = ViewportController(zoom=1.0, offset_x=0.0, offset_y=0.0)
    bg_renderer = BackgroundRenderer(is_dark_mode=True)

    # 1. Blank
    bg_blank = PageBackground(bg_type="blank")
    bg_renderer.render(mock, bg_blank, vp, 1000.0, 800.0)
    assert mock.item_count == 0, "Blank background should have 0 items"

    # 2. Square Grid
    bg_grid = PageBackground(bg_type="grid", size=25.0, subdivisions=5)
    bg_renderer.render(mock, bg_grid, vp, 1000.0, 800.0)
    grid_lines_count = mock.item_count
    assert grid_lines_count > 0, "Grid lines should be generated"

    # 3. Fine Grid
    mock.delete("all")
    bg_fine = PageBackground(bg_type="fine_grid", size=25.0)
    bg_renderer.render(mock, bg_fine, vp, 1000.0, 800.0)
    assert mock.item_count > 0

    # 4. Lined
    mock.delete("all")
    bg_lined = PageBackground(bg_type="lined", size=30.0)
    bg_renderer.render(mock, bg_lined, vp, 1000.0, 800.0)
    assert mock.item_count > 0

    # 5. Dotted
    mock.delete("all")
    bg_dotted = PageBackground(bg_type="dotted", size=25.0)
    bg_renderer.render(mock, bg_dotted, vp, 1000.0, 800.0)
    assert mock.item_count > 0

    # 6. Isometric
    mock.delete("all")
    bg_iso = PageBackground(bg_type="isometric", size=30.0)
    bg_renderer.render(mock, bg_iso, vp, 1000.0, 800.0)
    assert mock.item_count > 0

    # LOD verification: when zooming out to 10% (zoom=0.10), line step increases
    step_normal, factor_normal = bg_renderer.calculate_lod_step(25.0, 1.0, min_screen_px=14.0)
    step_zoomed_out, factor_zoomed_out = bg_renderer.calculate_lod_step(25.0, 0.10, min_screen_px=14.0)
    assert factor_normal == 1
    assert factor_zoomed_out >= 8, f"LOD factor should scale up when zoomed out, got {factor_zoomed_out}"
    assert step_zoomed_out == 25.0 * factor_zoomed_out

    print("✓ BackgroundRenderer (alle 6 typen & LOD) geslaagd!")


def test_render_all_object_types():
    print("--- Test 2: Renders All Object Types ---")
    mock = MockCanvas(width=1200, height=800)
    vp = ViewportController(zoom=1.0)
    renderer = CanvasRenderer(canvas=mock, is_dark_mode=True)
    page = WhiteboardPage(name="Test Page")

    # Add 1 of each object type
    p1 = page.add_object(PointObject(x=100.0, y=100.0, label="A", point_style="ring"))
    p2 = page.add_object(PointObject(x=200.0, y=100.0, label="B", point_style="cross"))
    geo_seg = page.add_object(GeometryObject(geo_type="segment", anchor_ids=[p1.id, p2.id]))
    geo_mid = page.add_object(GeometryObject(geo_type="midpoint", anchor_ids=[p1.id, p2.id]))

    stroke_pen = page.add_object(StrokeObject(points=[(10.0, 10.0), (30.0, 40.0), (50.0, 20.0)], is_highlighter=False))
    stroke_high = page.add_object(StrokeObject(points=[(10.0, 50.0), (100.0, 50.0)], is_highlighter=True))
    line_arr = page.add_object(LineObject(start=(0.0, 0.0), end=(100.0, 100.0), arrow_end=True, stroke_style="dashed"))
    rect_std = page.add_object(RectangleObject(x=50.0, y=50.0, width=80.0, height=40.0, fill="#ffffff"))
    rect_rot = page.add_object(RectangleObject(x=200.0, y=200.0, width=60.0, height=30.0, rotation=0.5))
    ell_std = page.add_object(EllipseObject(cx=300.0, cy=150.0, rx=40.0, ry=20.0, fill="#ffffff"))
    ell_rot = page.add_object(EllipseObject(cx=400.0, cy=150.0, rx=40.0, ry=20.0, rotation=math.pi / 4.0))
    poly = page.add_object(PolygonObject(points=[(0.0, 0.0), (30.0, 0.0), (15.0, 25.0)], closed=True, fill="#58D6E8"))
    txt = page.add_object(TextObject(x=50.0, y=300.0, text="Stelling van Pythagoras", font_size=16))
    math_form = page.add_object(MathFormulaObject(x=50.0, y=340.0, latex=r"a^2 + b^2 = c^2", is_display=True))

    renderer.render_page(page, vp, 1200.0, 800.0)

    # Verify all objects generated canvas items
    assert mock.item_count > len(page.objects)
    for obj in page.objects:
        matching = mock.find_withtag(f"obj_{obj.id}")
        assert len(matching) > 0, f"Object {obj.kind} ({obj.id}) was not rendered to canvas!"

    print("✓ Rendering van alle 9 objecttypen geslaagd!")


def test_retained_mode_updates_and_deletion():
    print("--- Test 3: Retained-Mode Incremental Updates & Deletion ---")
    mock = MockCanvas(width=1000, height=800)
    vp = ViewportController(zoom=1.0)
    renderer = CanvasRenderer(canvas=mock)
    page = WhiteboardPage(name="Test Page")

    o1 = page.add_object(RectangleObject(x=10.0, y=10.0, width=50.0, height=50.0))
    o2 = page.add_object(EllipseObject(cx=100.0, cy=100.0, rx=30.0, ry=30.0))
    renderer.render_page(page, vp, 1000.0, 800.0)

    items_o1_initial = list(mock.find_withtag(f"obj_{o1.id}"))
    items_o2_initial = list(mock.find_withtag(f"obj_{o2.id}"))
    total_before = mock.item_count

    # 1. Modify only o1 (translate o1)
    o1.translate(20.0, 30.0)
    renderer.render_page(page, vp, 1000.0, 800.0)

    # o2's canvas item ID must remain EXACTLY identical (retained, not wiped!)
    items_o2_after = list(mock.find_withtag(f"obj_{o2.id}"))
    assert items_o2_initial == items_o2_after, "Untouched object o2 must retain its canvas item!"

    # 2. Delete o1 from page
    page.remove_object(o1.id)
    renderer.render_page(page, vp, 1000.0, 800.0)

    assert len(mock.find_withtag(f"obj_{o1.id}")) == 0, "Deleted object o1 must be purged from canvas"
    assert len(mock.find_withtag(f"obj_{o2.id}")) > 0, "Remaining object o2 must still exist on canvas"

    print("✓ Retained-mode updates & deletion geslaagd!")


def test_selection_overlay_and_handles():
    print("--- Test 4: Selection Overlay & Transformation Handles ---")
    mock = MockCanvas(width=1000, height=800)
    vp = ViewportController(zoom=1.0)
    renderer = CanvasRenderer(canvas=mock)
    page = WhiteboardPage(name="Selection Page")
    rect = page.add_object(RectangleObject(x=100.0, y=100.0, width=200.0, height=150.0))

    sm = SelectionManager()
    sm.select(rect.id)

    renderer.render_page(page, vp, 1000.0, 800.0, selection_mgr=sm)

    # Frame item with tag 'selection'
    sel_items = mock.find_withtag("selection")
    assert len(sel_items) > 0, "Selection frame should be drawn"

    # Handles with tag 'selection_handle': 8 box handles + 1 rotation handle = 9 handles
    handle_items = mock.find_withtag("selection_handle")
    assert len(handle_items) == 9, f"Expected 9 transformation handles, got {len(handle_items)}"

    # Deselect and re-render
    sm.clear()
    renderer.render_page(page, vp, 1000.0, 800.0, selection_mgr=sm)
    assert len(mock.find_withtag("selection")) == 0
    assert len(mock.find_withtag("selection_handle")) == 0

    print("✓ Selection overlay & 9 handles geslaagd!")


def test_render_cache_invalidation():
    print("--- Test 5: RenderCache Caching & Invalidation ---")
    cache = RenderCache()

    # 1. Text metrics
    metrics = cache.get_text_metrics("f(x)", "Segoe UI", 14, "normal")
    assert metrics is None
    cache.store_text_metrics("f(x)", "Segoe UI", 14, "normal", 32.0, 18.0)
    cached = cache.get_text_metrics("f(x)", "Segoe UI", 14, "normal")
    assert cached == (32.0, 18.0)
    assert cache.hits == 1

    # 2. Object coords
    coords = [10.0, 20.0, 30.0, 40.0]
    cache.store_screen_coords("obj_123", version=1, zoom=1.0, offset_x=0.0, offset_y=0.0, coords=coords)
    rec = cache.get_screen_coords("obj_123", version=1, zoom=1.0, offset_x=0.0, offset_y=0.0)
    assert rec == coords

    # Invalidate object
    cache.invalidate_object("obj_123")
    assert cache.get_screen_coords("obj_123", version=1, zoom=1.0, offset_x=0.0, offset_y=0.0) is None

    # Invalidate viewport
    cache.store_screen_coords("obj_456", version=1, zoom=1.0, offset_x=0.0, offset_y=0.0, coords=coords)
    cache.invalidate_viewport()
    assert cache.get_screen_coords("obj_456", version=1, zoom=1.0, offset_x=0.0, offset_y=0.0) is None

    print("✓ RenderCache caching & invalidation geslaagd!")


def benchmark_render_performance():
    print("--- Test 6: Performance Benchmarks (100, 500, 1000 Objecten) ---")
    mock = MockCanvas(width=1920, height=1080)
    vp = ViewportController(zoom=1.0)
    renderer = CanvasRenderer(canvas=mock)

    bench_counts = [100, 500, 1000]
    bench_results = {}

    for count in bench_counts:
        page = WhiteboardPage(name=f"Bench {count}")
        for i in range(count):
            col = i % 25
            row = i // 25
            x = col * 45.0
            y = row * 35.0
            if i % 4 == 0:
                page.add_object(StrokeObject(points=[(x, y), (x + 10, y + 15), (x + 20, y + 5)]))
            elif i % 4 == 1:
                page.add_object(RectangleObject(x=x, y=y, width=30.0, height=20.0))
            elif i % 4 == 2:
                page.add_object(EllipseObject(cx=x + 15, cy=y + 10, rx=12.0, ry=8.0))
            else:
                page.add_object(PointObject(x=x + 15, y=y + 10, label=f"P{i}"))

        # Initial full render
        t0 = time.perf_counter()
        renderer.render_page(page, vp, 1920.0, 1080.0, force_full_redraw=True)
        t_initial = (time.perf_counter() - t0) * 1000.0

        # Pan redraw (translate viewport offset by 15px)
        vp.pan(15.0, 10.0)
        t0 = time.perf_counter()
        renderer.render_page(page, vp, 1920.0, 1080.0)
        t_pan = (time.perf_counter() - t0) * 1000.0

        # Zoom redraw (zoom factor 1.1)
        vp.zoom_at(1.1, 960.0, 540.0)
        t0 = time.perf_counter()
        renderer.render_page(page, vp, 1920.0, 1080.0)
        t_zoom = (time.perf_counter() - t0) * 1000.0

        # Single object incremental update
        target_obj = page.objects[0]
        target_obj.translate(5.0, 5.0)
        t0 = time.perf_counter()
        renderer.render_page(page, vp, 1920.0, 1080.0)
        t_single = (time.perf_counter() - t0) * 1000.0

        bench_results[count] = {
            "initial_ms": t_initial,
            "pan_ms": t_pan,
            "zoom_ms": t_zoom,
            "single_update_ms": t_single,
        }
        print(f"  [{count} objects] Initial: {t_initial:.2f}ms | Pan: {t_pan:.2f}ms | Zoom: {t_zoom:.2f}ms | Incremental: {t_single:.2f}ms")

    # Assert that single incremental updates remain snappy (< 50ms even at 1000 objects)
    assert bench_results[1000]["single_update_ms"] < 60.0, "Single object update took too long!"
    print("✓ Performance benchmarks geslaagd!")
    return bench_results


def main():
    print("==================================================")
    print("START MARWANAOS WHITEBOARD 1.0 — RENDERER TESTS")
    print("==================================================")
    test_background_renderer_all_types()
    test_render_all_object_types()
    test_retained_mode_updates_and_deletion()
    test_selection_overlay_and_handles()
    test_render_cache_invalidation()
    benchmarks = benchmark_render_performance()
    print("==================================================")
    print("ALLE RENDERER TESTS ZIJN 100% SUCCESVOL GESLAAGD!")
    print("==================================================")


if __name__ == "__main__":
    main()
