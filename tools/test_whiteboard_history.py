"""Test suite for MarwanaOS Whiteboard 1.0 History Engine (Undo / Redo).

Tests command execution, undo, redo, multiselect composite actions, page modifications,
background changes, redo invalidation, history depth limits, and dirty-state tracking.
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.whiteboard.document import PageBackground, WhiteboardDocument, WhiteboardPage
from core.whiteboard.history import (
    AddObjectCommand,
    AddPageCommand,
    ChangeBackgroundCommand,
    ChangePropertiesCommand,
    Command,
    CompositeCommand,
    RemoveObjectCommand,
    RemoveObjectsCommand,
    RemovePageCommand,
    ReorderPagesCommand,
    TransformObjectsCommand,
    WhiteboardHistory,
)
from core.whiteboard.models import PointObject, RectangleObject, StrokeObject


def test_basic_undo_redo():
    print("--- Test 1: Basic Undo & Redo (Object Add / Remove) ---")
    doc = WhiteboardDocument(title="History Test")
    p1 = doc.pages[0]
    history = WhiteboardHistory(max_depth=50)

    assert not history.can_undo
    assert not history.can_redo
    assert not history.is_dirty

    # 1. Add object via command
    rect = RectangleObject(x=50.0, y=50.0, width=100.0, height=80.0)
    cmd_add = AddObjectCommand(p1.id, rect)
    history.execute(cmd_add, doc)

    assert len(p1.objects) == 1
    assert p1.objects[0].id == rect.id
    assert history.can_undo
    assert not history.can_redo
    assert history.is_dirty

    # 2. Undo
    undone = history.undo(doc)
    assert undone == cmd_add
    assert len(p1.objects) == 0
    assert not history.can_undo
    assert history.can_redo

    # 3. Redo
    redone = history.redo(doc)
    assert redone == cmd_add
    assert len(p1.objects) == 1
    assert p1.objects[0].id == rect.id
    assert history.can_undo
    assert not history.can_redo

    print("✓ Basic undo & redo geslaagd!")


def test_transform_objects_command():
    print("--- Test 2: TransformObjectsCommand (Lichtgewicht Delta-State) ---")
    doc = WhiteboardDocument(title="Transform Test")
    p1 = doc.pages[0]
    history = WhiteboardHistory()

    r1 = p1.add_object(RectangleObject(x=10.0, y=10.0, width=50.0, height=50.0))
    r2 = p1.add_object(RectangleObject(x=100.0, y=100.0, width=60.0, height=60.0))

    # Capture before state
    before_states = [(r1.id, {"x": 10.0, "y": 10.0}), (r2.id, {"x": 100.0, "y": 100.0})]

    # Move objects
    r1.translate(20.0, 30.0)
    r2.translate(20.0, 30.0)
    after_states = [(r1.id, {"x": 30.0, "y": 40.0}), (r2.id, {"x": 120.0, "y": 130.0})]

    cmd_trans = TransformObjectsCommand(p1.id, before_states, after_states)
    history.record(cmd_trans)

    assert r1.x == 30.0 and r1.y == 40.0
    assert r2.x == 120.0 and r2.y == 130.0

    # Undo transform
    history.undo(doc)
    assert r1.x == 10.0 and r1.y == 10.0
    assert r2.x == 100.0 and r2.y == 100.0

    # Redo transform
    history.redo(doc)
    assert r1.x == 30.0 and r1.y == 40.0
    assert r2.x == 120.0 and r2.y == 130.0

    print("✓ TransformObjectsCommand delta-state geslaagd!")


def test_multiselect_composite_command():
    print("--- Test 3: Composite Command (Batch / Multiselect Acties) ---")
    doc = WhiteboardDocument(title="Composite Test")
    p1 = doc.pages[0]
    history = WhiteboardHistory()

    p_a = p1.add_object(PointObject(x=10.0, y=10.0, label="A"))
    p_b = p1.add_object(PointObject(x=20.0, y=20.0, label="B"))
    p_c = p1.add_object(PointObject(x=30.0, y=30.0, label="C"))

    # Verwijder A en C in één logische stap
    cmd_remove_a = RemoveObjectCommand(p1.id, p_a, index=0)
    cmd_remove_c = RemoveObjectCommand(p1.id, p_c, index=2)
    composite = CompositeCommand([cmd_remove_a, cmd_remove_c], description="Verwijder A en C")

    history.execute(composite, doc)
    assert len(p1.objects) == 1
    assert p1.objects[0].id == p_b.id

    # Undo herstelt beide objecten in 1 klik
    history.undo(doc)
    assert len(p1.objects) == 3
    assert {o.label for o in p1.objects} == {"A", "B", "C"}

    # Redo verwijdert beide weer
    history.redo(doc)
    assert len(p1.objects) == 1
    assert p1.objects[0].id == p_b.id

    print("✓ Composite command geslaagd!")


def test_page_lifecycle_commands():
    print("--- Test 4: Pagina Operaties (Toevoegen, Verwijderen, Herordenen) ---")
    doc = WhiteboardDocument(title="Pagina Test")
    history = WhiteboardHistory()

    # 1. Add page command
    new_page = WhiteboardPage(name="Pagina 2", background=PageBackground(bg_type="lined"))
    cmd_add_page = AddPageCommand(new_page, index=1)
    history.execute(cmd_add_page, doc)

    assert len(doc.pages) == 2
    assert doc.pages[1].name == "Pagina 2"

    history.undo(doc)
    assert len(doc.pages) == 1

    history.redo(doc)
    assert len(doc.pages) == 2

    # 2. Change background command
    old_bg = doc.pages[1].background
    new_bg = PageBackground(bg_type="isometric", size=40.0)
    cmd_bg = ChangeBackgroundCommand(doc.pages[1].id, old_bg, new_bg)
    history.execute(cmd_bg, doc)

    assert doc.pages[1].background.bg_type == "isometric"
    history.undo(doc)
    assert doc.pages[1].background.bg_type == "lined"
    history.redo(doc)
    assert doc.pages[1].background.bg_type == "isometric"

    # 3. Reorder pages command
    p1_id = doc.pages[0].id
    p2_id = doc.pages[1].id
    cmd_reorder = ReorderPagesCommand(old_order_ids=[p1_id, p2_id], new_order_ids=[p2_id, p1_id])
    history.execute(cmd_reorder, doc)

    assert doc.pages[0].id == p2_id
    assert doc.pages[1].id == p1_id

    history.undo(doc)
    assert doc.pages[0].id == p1_id
    assert doc.pages[1].id == p2_id

    print("✓ Pagina operaties geslaagd!")


def test_redo_invalidation_on_new_action():
    print("--- Test 5: Redo Invalidatie na Nieuwe Actie ---")
    doc = WhiteboardDocument(title="Redo Invalidation")
    p1 = doc.pages[0]
    history = WhiteboardHistory()

    # Voer actie 1 en 2 uit
    o1 = RectangleObject(x=10.0, y=10.0)
    o2 = RectangleObject(x=20.0, y=20.0)
    history.execute(AddObjectCommand(p1.id, o1), doc)
    history.execute(AddObjectCommand(p1.id, o2), doc)

    # Undo actie 2
    history.undo(doc)
    assert len(p1.objects) == 1
    assert history.can_redo

    # Voer nieuwe actie 3 uit -> Redo toekomst moet direct worden gewist!
    o3 = RectangleObject(x=30.0, y=30.0)
    history.execute(AddObjectCommand(p1.id, o3), doc)

    assert len(p1.objects) == 2
    assert not history.can_redo, "Nieuwe actie moet redo-stack ongeldig maken"
    assert p1.objects[1].id == o3.id

    print("✓ Redo invalidatie geslaagd!")


def test_dirty_state_tracking():
    print("--- Test 6: Dirty State Tracking & Save Points ---")
    doc = WhiteboardDocument(title="Dirty Test")
    p1 = doc.pages[0]
    history = WhiteboardHistory()

    assert not history.is_dirty

    # Voer actie uit -> dirty
    history.execute(AddObjectCommand(p1.id, PointObject(x=5.0, y=5.0)), doc)
    assert history.is_dirty

    # Simuleer opslaan
    history.mark_saved()
    assert not history.is_dirty

    # Voer tweede actie uit -> dirty
    history.execute(AddObjectCommand(p1.id, PointObject(x=15.0, y=15.0)), doc)
    assert history.is_dirty

    # Undo terug naar het opgeslagen punt -> moet weer NIET dirty zijn!
    history.undo(doc)
    assert not history.is_dirty, "Terugkeren naar save point moet dirty opheffen"

    # Undo voorbij save point -> weer dirty
    history.undo(doc)
    assert history.is_dirty

    # Redo terug naar save point -> weer niet dirty
    history.redo(doc)
    assert not history.is_dirty

    print("✓ Dirty state tracking geslaagd!")


def test_history_max_depth_truncation():
    print("--- Test 7: Max Depth Truncatie ---")
    doc = WhiteboardDocument(title="Depth Test")
    p1 = doc.pages[0]
    history = WhiteboardHistory(max_depth=5)

    # Voeg 10 acties toe
    for i in range(10):
        cmd = AddObjectCommand(p1.id, PointObject(x=float(i), y=float(i)), description=f"Add {i}")
        history.execute(cmd, doc)

    # De stack mag maximaal 5 commando's bevatten
    assert len(history.undo_stack) == 5
    # De oudste nog beschikbare actie moet 'Add 5' zijn
    assert history.undo_stack[0].description == "Add 5"
    assert history.undo_stack[-1].description == "Add 9"

    print("✓ Max depth truncatie geslaagd!")


def main():
    print("==================================================")
    print("START MARWANAOS WHITEBOARD 1.0 — HISTORY TESTS")
    print("==================================================")
    test_basic_undo_redo()
    test_transform_objects_command()
    test_multiselect_composite_command()
    test_page_lifecycle_commands()
    test_redo_invalidation_on_new_action()
    test_dirty_state_tracking()
    test_history_max_depth_truncation()
    print("==================================================")
    print("ALLE HISTORY TESTS ZIJN 100% SUCCESVOL GESLAAGD!")
    print("==================================================")


if __name__ == "__main__":
    main()
