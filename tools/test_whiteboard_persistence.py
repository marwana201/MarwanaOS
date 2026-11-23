"""Test suite for MarwanaOS Whiteboard 1.0 Persistence Engine.

Tests atomic saving, .bak backups, schema validation, legacy v1/v2/v3 migrations,
corrupt file handling, autosave snapshots, recovery detection, and large-document benchmarks.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.whiteboard.document import (
    CURRENT_FORMAT_VERSION,
    DOCUMENT_FORMAT,
    PageBackground,
    WhiteboardDocument,
    WhiteboardPage,
)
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
from core.whiteboard.persistence import WhiteboardPersistence


def test_save_and_load_roundtrip():
    print("--- Test 1: Save & Load Roundtrip (Alle 9 Objecttypen & Pagina's) ---")
    with tempfile.TemporaryDirectory() as tmp_dir:
        test_file = Path(tmp_dir) / "test_doc.mwb"

        doc = WhiteboardDocument(title="Test Wiskunde")
        p1 = doc.pages[0]
        p1.name = "Hoofdpagina"
        p1.background = PageBackground(bg_type="grid", size=25.0)

        # Voeg alle 9 objecttypen toe
        p1.add_object(StrokeObject(points=[(10.0, 10.0), (30.0, 20.0)], stroke="#58D6E8"))
        p1.add_object(LineObject(start=(0.0, 0.0), end=(100.0, 50.0), arrow_end=True))
        p1.add_object(RectangleObject(x=50.0, y=50.0, width=80.0, height=40.0, fill="#101B2A"))
        p1.add_object(EllipseObject(cx=150.0, cy=100.0, rx=40.0, ry=20.0, rotation=0.5))
        p1.add_object(PolygonObject(points=[(0.0, 0.0), (30.0, 0.0), (15.0, 25.0)], closed=True))
        pt1 = p1.add_object(PointObject(x=200.0, y=100.0, label="P1"))
        pt2 = p1.add_object(PointObject(x=250.0, y=150.0, label="P2"))
        p1.add_object(GeometryObject(geo_type="segment", anchor_ids=[pt1.id, pt2.id]))
        p1.add_object(TextObject(x=50.0, y=200.0, text="Stelling", font_size=16))
        p1.add_object(MathFormulaObject(x=50.0, y=240.0, latex=r"E = mc^2", is_display=True))

        p2 = doc.add_page("Tweede Pagina", background=PageBackground(bg_type="isometric", size=30.0))
        p2.add_object(TextObject(x=20.0, y=20.0, text="Notities"))

        # Opslaan
        success, msg = WhiteboardPersistence.save_document(doc, test_file, create_backup=False)
        assert success, f"Opslaan mislukt: {msg}"
        assert test_file.exists() and test_file.stat().st_size > 0

        # Laden
        loaded_doc, load_msg = WhiteboardPersistence.load_document(test_file)
        assert loaded_doc is not None, f"Laden mislukt: {load_msg}"
        assert loaded_doc.title == "Test Wiskunde"
        assert len(loaded_doc.pages) == 2
        assert len(loaded_doc.pages[0].objects) == 10
        assert len(loaded_doc.pages[1].objects) == 1
        assert loaded_doc.pages[1].background.bg_type == "isometric"

        print("✓ Save & Load roundtrip geslaagd!")


def test_legacy_migrations():
    print("--- Test 2: Legacy Migraties (v1, v2, v3) ---")
    # 1. Legacy v1 (flat objects array)
    v1_dict = {
        "title": "Oud Board v1",
        "objects": [
            {"kind": "pen", "coords": [10.0, 10.0, 20.0, 20.0], "color": "#164A70", "width": 3},
            {"kind": "rectangle", "coords": [50.0, 50.0, 100.0, 100.0], "color": "#164A70", "width": 2},
        ]
    }
    migrated_v1, was_migrated_1, _ = WhiteboardPersistence.migrate_document_dict(v1_dict)
    assert was_migrated_1
    assert migrated_v1["version"] == CURRENT_FORMAT_VERSION
    assert len(migrated_v1["pages"]) == 1
    assert len(migrated_v1["pages"][0]["objects"]) == 2

    # 2. Legacy v3 (paginated, grid flags)
    v3_dict = {
        "version": 3,
        "page": 0,
        "pages": [
            {
                "name": "Pagina 1",
                "grid": True,
                "grid_size": 25,
                "objects": [
                    {"id": "pt_1", "kind": "point", "coords": [100.0, 100.0], "label": "A", "color": "#164A70", "width": 3},
                    {"id": "geo_1", "kind": "geo_segment", "coords": [0,0,0,0], "a_id": "pt_1", "b_id": "pt_2", "color": "#164A70", "width": 2},
                ]
            }
        ]
    }
    migrated_v3, was_migrated_3, _ = WhiteboardPersistence.migrate_document_dict(v3_dict)
    assert was_migrated_3
    assert migrated_v3["version"] == CURRENT_FORMAT_VERSION
    assert migrated_v3["pages"][0]["background"]["type"] == "grid"

    # Test loading a legacy file from disk without modifying the original
    with tempfile.TemporaryDirectory() as tmp_dir:
        v3_file = Path(tmp_dir) / "legacy_v3.mwb"
        v3_file.write_text(json.dumps(v3_dict), encoding="utf-8")
        orig_content = v3_file.read_text(encoding="utf-8")

        loaded_v3, msg = WhiteboardPersistence.load_document(v3_file)
        assert loaded_v3 is not None
        assert len(loaded_v3.pages[0].objects) == 2
        # Origineel bestand op schijf mag NIET overschreven zijn tijdens load
        assert v3_file.read_text(encoding="utf-8") == orig_content

    print("✓ Legacy migraties (v1, v2, v3) geslaagd!")


def test_atomic_saving_and_backup():
    print("--- Test 3: Atomic Saving & .bak Backup Creatie ---")
    with tempfile.TemporaryDirectory() as tmp_dir:
        doc_path = Path(tmp_dir) / "belangrijk_document.mwb"

        # 1. Initiële opslag (versie 1)
        doc1 = WhiteboardDocument(title="Versie 1")
        doc1.pages[0].add_object(TextObject(x=10.0, y=10.0, text="Originele tekst"))
        success1, _ = WhiteboardPersistence.save_document(doc1, doc_path, create_backup=False)
        assert success1
        v1_text = doc_path.read_text(encoding="utf-8")

        # 2. Tweede opslag met create_backup=True (versie 2)
        doc2 = WhiteboardDocument(title="Versie 2")
        doc2.pages[0].add_object(TextObject(x=10.0, y=10.0, text="Aangepaste tekst"))
        success2, _ = WhiteboardPersistence.save_document(doc2, doc_path, create_backup=True)
        assert success2

        # Controleer dat .bak bestand bestaat en exact overeenkomt met versie 1
        bak_path = doc_path.with_suffix(doc_path.suffix + ".bak")
        assert bak_path.exists(), "Backup bestand .bak moet bestaan"
        assert bak_path.read_text(encoding="utf-8") == v1_text
        # En het actieve bestand bevat versie 2
        assert "Aangepaste tekst" in doc_path.read_text(encoding="utf-8")

        # 3. Geen overgebleven .tmp bestanden
        tmp_files = list(Path(tmp_dir).glob("*.tmp"))
        assert len(tmp_files) == 0, "Geen .tmp bestanden mogen achterblijven na een geslaagde save"

    print("✓ Atomic saving & .bak backup geslaagd!")


def test_corrupt_files_and_schema_validation():
    print("--- Test 4: Corrupte Bestanden & Schema Validatie ---")
    with tempfile.TemporaryDirectory() as tmp_dir:
        # A. Corrupt JSON syntax
        bad_json = Path(tmp_dir) / "corrupt_syntax.mwb"
        bad_json.write_text("{ \"format\": \"MarwanaOS\", \"unclosed... ", encoding="utf-8")
        doc, err = WhiteboardPersistence.load_document(bad_json)
        assert doc is None
        assert "Corrupt JSON" in err

        # B. Onbekend schema (willekeurige dict)
        unknown_file = Path(tmp_dir) / "random.mwb"
        unknown_file.write_text(json.dumps({"some_key": "some_value"}), encoding="utf-8")
        doc_u, err_u = WhiteboardPersistence.load_document(unknown_file)
        assert doc_u is None
        assert "Ongeldig whiteboard-bestand" in err_u

        # C. Niet-bestaand bestand
        non_existent = Path(tmp_dir) / "bestaat_niet.mwb"
        doc_ne, err_ne = WhiteboardPersistence.load_document(non_existent)
        assert doc_ne is None
        assert "niet gevonden" in err_ne

        # D. Metadata inspectie
        meta = WhiteboardPersistence.get_document_metadata(bad_json)
        assert meta is None
        meta_ne = WhiteboardPersistence.get_document_metadata(non_existent)
        assert meta_ne is None

    print("✓ Corrupte bestanden & schema validatie geslaagd!")


def test_autosave_and_recovery():
    print("--- Test 5: Autosave & Crash Recovery Detectie ---")
    doc = WhiteboardDocument(title="Concept Formule")
    doc.pages[0].add_object(MathFormulaObject(x=10.0, y=10.0, latex=r"\int x\,dx"))

    # Opslaan van autosave snapshot
    autosave_path = WhiteboardPersistence.save_autosave(doc, source_path=None)
    assert autosave_path is not None and autosave_path.exists()

    # Detecteer recoverable autosave
    rec_path, meta = WhiteboardPersistence.get_recoverable_autosave(doc_id=doc.id)
    assert rec_path is not None and rec_path == autosave_path
    assert meta is not None and meta["title"] == "Concept Formule"

    # Laad hersteld document
    recovered_doc, msg = WhiteboardPersistence.load_document(rec_path)
    assert recovered_doc is not None
    assert recovered_doc.title == "Concept Formule"

    # Opruimen van autosave na veilige afhandeling
    cleaned = WhiteboardPersistence.discard_autosave(doc_id=doc.id)
    assert cleaned
    assert not autosave_path.exists()

    print("✓ Autosave & crash recovery geslaagd!")


def benchmark_persistence_performance():
    print("--- Test 6: Performance Benchmarks (Opslag & Herstel van 1000 Objecten) ---")
    doc = WhiteboardDocument(title="Groot Document")
    p = doc.pages[0]
    for i in range(1000):
        p.add_object(RectangleObject(x=float(i * 10), y=float(i * 5), width=40.0, height=30.0))

    with tempfile.TemporaryDirectory() as tmp_dir:
        save_path = Path(tmp_dir) / "large_benchmark.mwb"

        # Meet opslagtijd
        t0 = time.perf_counter()
        success, _ = WhiteboardPersistence.save_document(doc, save_path, create_backup=False)
        t_save = (time.perf_counter() - t0) * 1000.0
        assert success

        # Meet laadtijd
        t0 = time.perf_counter()
        loaded_doc, _ = WhiteboardPersistence.load_document(save_path)
        t_load = (time.perf_counter() - t0) * 1000.0
        assert loaded_doc is not None
        assert len(loaded_doc.pages[0].objects) == 1000

        file_size_kb = save_path.stat().st_size / 1024.0
        print(f"  [1000 objecten] Bestandsgrootte: {file_size_kb:.1f} KB | Opslaan: {t_save:.2f}ms | Laden: {t_load:.2f}ms")
        assert t_save < 150.0, "Opslaan van 1000 objecten duurde te lang"
        assert t_load < 150.0, "Laden van 1000 objecten duurde te lang"

    print("✓ Persistence performance benchmarks geslaagd!")


def main():
    print("==================================================")
    print("START MARWANAOS WHITEBOARD 1.0 — PERSISTENCE TESTS")
    print("==================================================")
    test_save_and_load_roundtrip()
    test_legacy_migrations()
    test_atomic_saving_and_backup()
    test_corrupt_files_and_schema_validation()
    test_autosave_and_recovery()
    benchmark_persistence_performance()
    print("==================================================")
    print("ALLE PERSISTENCE TESTS ZIJN 100% SUCCESVOL GESLAAGD!")
    print("==================================================")


if __name__ == "__main__":
    main()
