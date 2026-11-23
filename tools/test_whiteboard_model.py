"""Comprehensive unit test suite for MARWANAOS Whiteboard 1.0 Document Engine & Object Model."""
from __future__ import annotations

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.whiteboard import (
    DOCUMENT_FORMAT,
    CURRENT_FORMAT_VERSION,
    EllipseObject,
    GeometryObject,
    HandleType,
    LineObject,
    MathFormulaObject,
    PageBackground,
    PointObject,
    PolygonObject,
    RectangleObject,
    SelectionManager,
    StrokeObject,
    TextObject,
    WhiteboardDocument,
    WhiteboardPage,
    create_object_from_dict,
)


def test_document_lifecycle():
    print("--- Test 1: Document & Pagina Lifecycle ---")
    doc = WhiteboardDocument(title="Meetkunde Les 1")
    assert doc.title == "Meetkunde Les 1"
    assert doc.format == DOCUMENT_FORMAT
    assert doc.version == CURRENT_FORMAT_VERSION
    assert len(doc.pages) == 1
    assert doc.active_page_index == 0

    # Actieve pagina
    p1 = doc.current_page()
    assert p1.name == "Pagina 1"
    assert p1.background.bg_type == "grid"

    # Pagina toevoegen met achtergrond
    bg_lined = PageBackground(bg_type="lined", size=30.0, color="#ABCDEF")
    p2 = doc.add_page("Algebra Opgaven", background=bg_lined)
    assert len(doc.pages) == 2
    assert doc.active_page_index == 1
    assert doc.current_page().name == "Algebra Opgaven"
    assert doc.current_page().background.bg_type == "lined"

    # Diverse achtergronden
    for bg_type in ("blank", "grid", "lined", "dotted", "isometric"):
        p = doc.add_page(f"Test {bg_type}", background=PageBackground(bg_type=bg_type))
        assert p.background.bg_type == bg_type

    # Pagina dupliceren
    count_before = len(doc.pages)
    clone = doc.duplicate_page(1)
    assert clone is not None
    assert len(doc.pages) == count_before + 1
    assert "(kopie)" in clone.name
    assert clone.id != p2.id

    # Pagina herordenen (move)
    first_id = doc.pages[0].id
    doc.move_page(0, 2)
    assert doc.pages[2].id == first_id

    # Pagina verwijderen
    removed = doc.remove_page(len(doc.pages) - 1)
    assert removed is not None

    # Garandeer dat minimaal 1 pagina altijd overblijft
    while len(doc.pages) > 1:
        doc.remove_page(0)
    assert len(doc.pages) == 1
    assert doc.remove_page(0) is None  # Weigert laatste pagina te wissen
    assert len(doc.pages) == 1
    print("✓ Document & Pagina lifecycle geslaagd!")


def test_stroke_object():
    print("--- Test 2: StrokeObject (Pen & Highlighter) ---")
    pts = [(10.0, 10.0), (20.0, 30.0), (50.0, 40.0)]
    stroke = StrokeObject(points=pts, stroke="#58D6E8", stroke_width=4.0)
    bx1, by1, bx2, by2 = stroke.bounds()
    assert bx1 <= 10.0 and by1 <= 10.0 and bx2 >= 50.0 and by2 >= 40.0

    # Translatie
    stroke.translate(10.0, -5.0)
    assert stroke.points[0] == (20.0, 5.0)

    # Schaling
    stroke.scale(2.0, 2.0, origin_x=0.0, origin_y=0.0)
    assert stroke.points[0] == (40.0, 10.0)

    # Hit-testing
    # Punt ligt direct op segment (40, 10) - (60, 50)
    mid_x, mid_y = (40.0 + 60.0) / 2.0, (10.0 + 50.0) / 2.0
    assert stroke.hit_test(mid_x, mid_y, tolerance=3.0)
    # Punt ver weg
    assert not stroke.hit_test(500.0, 500.0, tolerance=5.0)

    # Highlighter
    hl = StrokeObject(points=pts, is_highlighter=True, stroke_width=12.0)
    assert hl.is_highlighter is True
    print("✓ StrokeObject geslaagd!")


def test_shapes():
    print("--- Test 3: Shapes (Line, Rectangle, Ellipse, Polygon) ---")
    # 3a. LineObject
    line = LineObject(start=(0.0, 0.0), end=(100.0, 0.0), stroke_width=2.0)
    assert line.hit_test(50.0, 0.5, tolerance=2.0)
    assert not line.hit_test(50.0, 10.0, tolerance=2.0)
    line.translate(0.0, 50.0)
    assert line.start == (0.0, 50.0) and line.end == (100.0, 50.0)

    # 3b. RectangleObject
    rect = RectangleObject(x=10.0, y=20.0, width=80.0, height=60.0, fill="transparent")
    # On perimeter
    assert rect.hit_test(10.0, 40.0, tolerance=3.0)
    # Inside unfilled rectangle should not hit with strict tolerance
    assert not rect.hit_test(50.0, 50.0, tolerance=1.0)
    # Inside filled rectangle
    rect.fill = "#101B2A"
    assert rect.hit_test(50.0, 50.0, tolerance=1.0)
    # Scale
    rect.scale(2.0, 2.0, origin_x=10.0, origin_y=20.0)
    assert rect.width == 160.0 and rect.height == 120.0

    # 3c. EllipseObject (Circle when rx == ry)
    circle = EllipseObject(cx=100.0, cy=100.0, rx=50.0, ry=50.0, fill="transparent")
    # On boundary: (150, 100)
    assert circle.hit_test(150.0, 100.0, tolerance=2.0)
    # Inside center when unfilled
    assert not circle.hit_test(100.0, 100.0, tolerance=2.0)
    circle.fill = "#58D6E8"
    assert circle.hit_test(100.0, 100.0, tolerance=2.0)

    # 3d. PolygonObject (Triangle)
    tri = PolygonObject(points=[(0.0, 0.0), (100.0, 0.0), (50.0, 80.0)], closed=True, fill="#58D6E8")
    bx1, by1, bx2, by2 = tri.bounds()
    assert bx1 <= 0.0 and by1 <= 0.0 and bx2 >= 100.0 and by2 >= 80.0
    # Inside centroid
    assert tri.hit_test(50.0, 30.0, tolerance=2.0)
    # Outside
    assert not tri.hit_test(50.0, 120.0, tolerance=2.0)
    print("✓ Shapes geslaagd!")


def test_geometry_primitives():
    print("--- Test 4: Geometry Objects (Point & Construction) ---")
    pt = PointObject(x=45.0, y=60.0, label="A", point_style="dot", radius=5.0)
    assert pt.hit_test(45.0, 60.0, tolerance=1.0)
    assert pt.hit_test(48.0, 62.0, tolerance=3.0)
    assert not pt.hit_test(80.0, 80.0, tolerance=3.0)

    # Fixed point cannot translate
    pt.fixed = True
    pt.translate(10.0, 10.0)
    assert pt.x == 45.0 and pt.y == 60.0
    pt.fixed = False
    pt.translate(10.0, 10.0)
    assert pt.x == 55.0 and pt.y == 70.0

    # Construction GeometryObject (e.g. segment between points)
    geom = GeometryObject(
        geo_type="segment",
        anchor_ids=["pt-1", "pt-2"],
        coords=[10.0, 10.0, 90.0, 10.0],
        show_measurement=True,
        measurement_value=80.0,
    )
    assert geom.hit_test(50.0, 10.0, tolerance=2.0)
    assert not geom.hit_test(50.0, 40.0, tolerance=2.0)
    print("✓ Geometry Objects geslaagd!")


def test_text_and_math():
    print("--- Test 5: Text & Math Formula Objects ---")
    txt = TextObject(x=20.0, y=30.0, text="Stelling van Pythagoras\na² + b² = c²", font_size=18.0)
    bx1, by1, bx2, by2 = txt.bounds()
    assert bx2 > bx1 and by2 > by1
    assert txt.hit_test(25.0, 35.0, tolerance=2.0)
    txt.translate(10.0, 20.0)
    assert txt.x == 30.0 and txt.y == 50.0

    # MathFormulaObject
    math_obj = MathFormulaObject(
        x=50.0,
        y=70.0,
        latex=r"\int_0^3 x^2 dx = 9",
        rendered_text="∫[0 → 3] x² dx = 9",
        font_size=20.0,
    )
    mbx1, mby1, mbx2, mby2 = math_obj.bounds()
    assert mbx2 > mbx1 and mby2 > mby1
    assert math_obj.hit_test(55.0, 75.0, tolerance=2.0)
    print("✓ Text & Math Formula Objects geslaagd!")


def test_rotations_and_scales():
    print("--- Test 6: Rotaties & Transformaties ---")
    line = LineObject(start=(0.0, 0.0), end=(10.0, 0.0))
    # Rotate 90 degrees around (0, 0): (10, 0) -> (0, 10)
    line.rotate(90.0, origin_x=0.0, origin_y=0.0)
    assert abs(line.end[0] - 0.0) < 1e-5
    assert abs(line.end[1] - 10.0) < 1e-5

    # Scale non-uniformly around center
    rect = RectangleObject(x=0.0, y=0.0, width=50.0, height=50.0)
    rect.scale(2.0, 0.5, origin_x=0.0, origin_y=0.0)
    assert rect.width == 100.0
    assert rect.height == 25.0

    # Negative coordinates
    pt_neg = PointObject(x=-150.0, y=-250.0)
    pt_neg.translate(50.0, 100.0)
    assert pt_neg.x == -100.0 and pt_neg.y == -150.0
    print("✓ Rotaties & Transformaties geslaagd!")


def test_selection_manager():
    print("--- Test 7: SelectionManager & Bounding Handles ---")
    page = WhiteboardPage(name="Test Pagina")
    o1 = page.add_object(RectangleObject(x=10.0, y=10.0, width=40.0, height=40.0, fill="#ffffff"))
    o2 = page.add_object(EllipseObject(cx=100.0, cy=100.0, rx=20.0, ry=20.0, fill="#ffffff"))
    o3 = page.add_object(PointObject(x=200.0, y=200.0))

    sm = SelectionManager()
    assert len(sm.selected_ids) == 0

    # Single select
    sm.select(o1.id)
    assert sm.is_selected(o1.id)
    assert not sm.is_selected(o2.id)

    # Additive multiselect
    sm.select(o2.id, additive=True)
    assert sm.is_selected(o1.id) and sm.is_selected(o2.id)
    assert len(sm.selected_ids) == 2

    # Toggle
    sm.toggle(o1.id)
    assert not sm.is_selected(o1.id)
    assert sm.is_selected(o2.id)

    # Hit test page (z-order)
    hit = sm.hit_test_page(100.0, 100.0, page)
    assert hit is not None and hit.id == o2.id

    # Select in rect
    sm.clear()
    matched = sm.select_in_rect((0.0, 0.0, 150.0, 150.0), page)
    assert o1.id in matched and o2.id in matched
    assert o3.id not in matched

    # Selection composite bounds
    b = sm.selection_bounds(page)
    assert b is not None
    assert b[0] <= 10.0 and b[2] >= 120.0

    # Transform handles
    handles = sm.get_handles(page)
    assert len(handles) == 9
    assert HandleType.TOP_LEFT in handles
    assert HandleType.ROTATION in handles

    # Hit test handles
    tl = handles[HandleType.TOP_LEFT]
    assert sm.hit_test_handle(tl.x, tl.y, page) == HandleType.TOP_LEFT
    rot = handles[HandleType.ROTATION]
    assert sm.hit_test_handle(rot.x, rot.y, page) == HandleType.ROTATION

    # Select all
    sm.select_all(page)
    assert len(sm.selected_ids) == 3
    print("✓ SelectionManager geslaagd!")


def test_serialization_and_legacy_migration():
    print("--- Test 8: Serialisatie & Deserialisatie ---")
    doc = WhiteboardDocument(title="Examen Training Wiskunde")
    p1 = doc.current_page()
    p1.add_object(StrokeObject(points=[(10.0, 20.0), (30.0, 40.0)], stroke="#123456"))
    p1.add_object(RectangleObject(x=50.0, y=50.0, width=100.0, height=80.0, corner_radius=8.0))
    p1.add_object(EllipseObject(cx=200.0, cy=150.0, rx=40.0, ry=30.0))
    p1.add_object(LineObject(start=(0.0, 0.0), end=(50.0, 50.0), arrow_end=True))
    p1.add_object(PointObject(x=300.0, y=300.0, label="P"))
    p1.add_object(TextObject(x=10.0, y=200.0, text="Voorbeeldtekst"))
    p1.add_object(MathFormulaObject(x=10.0, y=250.0, latex=r"\sqrt{x^2+y^2}"))

    doc.add_page("Pagina 2", background=PageBackground(bg_type="isometric"))
    doc.current_page().add_object(PolygonObject(points=[(0.0, 0.0), (10.0, 0.0), (5.0, 10.0)]))

    # Round trip
    doc_dict = doc.to_dict()
    restored = WhiteboardDocument.from_dict(doc_dict)
    assert restored.title == "Examen Training Wiskunde"
    assert len(restored.pages) == 2
    assert len(restored.pages[0].objects) == 7
    assert len(restored.pages[1].objects) == 1
    assert restored.pages[1].background.bg_type == "isometric"
    assert restored.pages[0].objects[1].kind == "rectangle"
    assert restored.pages[0].objects[6].kind == "math_formula"

    # Legacy v3 migration test: {"version": 3, "page": 0, "pages": [{"name": "P1", "grid": true, "grid_size": 25, "objects": [...]}]}
    legacy_v3 = {
        "version": 3,
        "page": 0,
        "pages": [{
            "name": "Oude Pagina",
            "grid": True,
            "grid_size": 20,
            "objects": [
                {"id": "o1", "kind": "pen", "coords": [10, 10, 20, 20, 30, 30], "color": "#164A70", "width": 3},
                {"id": "o2", "kind": "rectangle", "coords": [50, 50, 150, 100], "color": "#164A70", "width": 2},
                {"id": "o3", "kind": "circle", "coords": [100, 100, 200, 200], "color": "#FF0000", "width": 1},
                {"id": "o4", "kind": "geo_segment", "coords": [0, 0, 0, 0], "a_id": "p1", "b_id": "p2", "color": "#111", "width": 2},
            ]
        }]
    }
    migrated_v3 = WhiteboardDocument.from_dict(legacy_v3)
    assert len(migrated_v3.pages) == 1
    assert migrated_v3.pages[0].background.bg_type == "grid"
    assert len(migrated_v3.pages[0].objects) == 4
    assert migrated_v3.pages[0].objects[0].kind == "stroke"
    assert migrated_v3.pages[0].objects[1].kind == "rectangle"
    assert migrated_v3.pages[0].objects[2].kind == "ellipse"
    assert migrated_v3.pages[0].objects[3].kind == "geometry"

    # Edge case: corrupt or empty dicts
    empty_doc = WhiteboardDocument.from_dict({})
    assert len(empty_doc.pages) == 1
    assert empty_doc.pages[0].background.bg_type == "grid"
    print("✓ Serialisatie & Deserialisatie geslaagd!")


def main():
    print("==================================================")
    print("START MARWANAOS WHITEBOARD 1.0 — FASE 1 TEST SUITE")
    print("==================================================")
    test_document_lifecycle()
    test_stroke_object()
    test_shapes()
    test_geometry_primitives()
    test_text_and_math()
    test_rotations_and_scales()
    test_selection_manager()
    test_serialization_and_legacy_migration()
    print("==================================================")
    print("ALLE FASE 1 TESTS ZIJN 100% SUCCESVOL GESLAAGD!")
    print("==================================================")


if __name__ == "__main__":
    main()
