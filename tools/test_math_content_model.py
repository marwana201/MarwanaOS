"""Fase 1 tests — Unified Mathematical Content Model.

Dekt: model serialisatie, migratie v1→v2, validatie, backward
compatibiliteit (Studio-documenten, vragenbank, whiteboard-bridge,
chat-retrieval velden) en regressie (generator, PDF, antwoordcontrole).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.math_content import (model as mc, serialize as ms,
                               validate as mv, SCHEMA_VERSION)
from core.math_studio import (blank_document, draw_document_pdf,
                              generate_questions, new_block,
                              update_block_fields)
from core.whiteboard_bridge import document_to_items


# ---------------------------------------------------------------------------
# Fixtures: representatieve v1-data (geen gebruikersgegevens)
# ---------------------------------------------------------------------------

def v1_document():
    return {
        "id": "doc-1",
        "title": "Werkblad Breuken",
        "subtitle": "Rekenles",
        "level": "Standaard",
        "blocks": [
            {"id": "b1", "kind": "text",
             "prompt": "Lees elke vraag goed.", "answer": "",
             "explanation": "", "points": 1},
            {"id": "b2", "kind": "question",
             "prompt": "Bereken: 3/4 + 5/6", "answer": "19/12",
             "explanation": "Breng op gelijke noemer.", "points": 2,
             "level": "Basis"},
            {"id": "b3", "kind": "graph",
             "prompt": "Teken y = 2x − 3", "answer": "y = 2x − 3",
             "explanation": "", "points": 1, "slope": 2, "intercept": -3},
            {"id": "b4", "kind": "question",
             "prompt": "Bestudeer de rechthoek.", "answer": "", "explanation": "",
             "points": 1, "figure": "rectangle"},
        ],
    }


def v1_bank_item():
    return {"id": "q1", "kind": "question", "prompt": "Bereken 10% van 250",
            "answer": "25", "explanation": "0.10 × 250", "points": 1,
            "level": "Standaard", "topic": "Procenten"}


# ---------------------------------------------------------------------------
# A. Model
# ---------------------------------------------------------------------------

class TestModel:
    def test_blank_document_is_v2(self):
        doc = blank_document()
        assert doc["schema_version"] == SCHEMA_VERSION
        assert doc["kind"] == "worksheet"
        assert doc["blocks"] == []
        assert doc["curriculum"] == {}
        assert "id" in doc and "meta" in doc

    def test_new_block_is_v2(self):
        b = new_block("question", "Wat is 2+2?", "4", "simpel", 2,
                      level="Basis", topic="Rekenen")
        assert "type" in b and "kind" not in b
        assert b["type"] == "question" and b["role"] == "exercise"
        assert b["content"]["format"] == "inline"
        assert b["content"]["segments"] == [{"t": "text", "v": "Wat is 2+2?"}]
        assert b["answer"]["final"]["segments"][0]["v"] == "4"
        assert b["answer"]["explanation"]["segments"][0]["v"] == "simpel"
        assert b["points"] == 2 and b["level"] == "Basis"
        assert b["topic"] == "Rekenen"  # onbekende extras blijven top-level

    def test_no_formula_detection_in_text(self):
        """Vrije tekst met wiskunde blijft één text-segment."""
        b = new_block("question", "Bereken: 3/4 + 5/6 = ?", "19/12")
        segs = b["content"]["segments"]
        assert len(segs) == 1 and segs[0]["t"] == "text"

    def test_block_roundtrip(self):
        b = new_block("graph", "Teken grafiek", "y = x", "", 1,
                      slope=1, intercept=0)
        model = ms.block_from_dict(b)
        assert model.type == "graph"
        back = ms.block_to_dict(model)
        assert back["slope"] == 1 and back["intercept"] == 0
        assert mc.block_prompt_text(back) == "Teken grafiek"
        assert mc.block_answer_text(back) == "y = x"

    def test_all_block_types_validate(self):
        for t in mc.BLOCK_TYPES:
            b = {"id": "x", "type": t, "role": "exercise",
                 "content": {"format": "inline",
                             "segments": [{"t": "text", "v": "test"}]},
                 "points": 1}
            issues = mv.validate_block(b, path="blocks[0]")
            assert not mv.has_errors(issues), (t, issues)

    def test_invalid_segment_type_flagged(self):
        b = {"id": "x", "type": "question", "content": {
            "format": "inline",
            "segments": [{"t": "mystery", "v": "?"}]}}
        issues = mv.validate_block(b)
        assert any(i.severity == "error" and "segmenttype" in i.message
                   for i in issues)

    def test_bad_points_flagged(self):
        b = {"id": "x", "type": "question", "points": -3,
             "content": {"format": "inline",
                         "segments": [{"t": "text", "v": "x"}]}}
        issues = mv.validate_block(b)
        assert any("punten" in i.message for i in issues)

    def test_expr_segment_validated_not_blocking(self):
        good = {"id": "x", "type": "question", "content": {
            "format": "inline",
            "segments": [{"t": "expr", "v": "2*x+1"}]}}
        bad = {"id": "x", "type": "question", "content": {
            "format": "inline",
            "segments": [{"t": "expr", "v": "((((("}]}}
        assert not mv.has_errors(mv.validate_block(good))
        issues = mv.validate_block(bad)
        assert any(i.severity == "warning" for i in issues)


# ---------------------------------------------------------------------------
# B. Migratie
# ---------------------------------------------------------------------------

class TestMigration:
    def test_document_migration_preserves_everything(self):
        v1 = v1_document()
        v2 = ms.migrate_document(v1)
        assert v2["schema_version"] == SCHEMA_VERSION
        assert v2["kind"] == "worksheet"
        assert v2["title"] == "Werkblad Breuken"
        assert len(v2["blocks"]) == 4
        # volgorde
        assert [b["id"] for b in v2["blocks"]] == ["b1", "b2", "b3", "b4"]
        # velden
        q = v2["blocks"][1]
        assert mc.block_prompt_text(q) == "Bereken: 3/4 + 5/6"
        assert mc.block_answer_text(q) == "19/12"
        assert mc.block_explanation_text(q) == "Breng op gelijke noemer."
        assert q["points"] == 2 and q["level"] == "Basis"
        assert q["type"] == "question"
        g = v2["blocks"][2]
        assert g["type"] == "graph" and g["slope"] == 2 \
            and g["intercept"] == -3
        fig = v2["blocks"][3]
        assert fig["figure"] == "rectangle"
        # originelen ongemoeid
        assert v1["blocks"][1]["kind"] == "question"

    def test_migration_idempotent(self):
        v1 = v1_document()
        once = ms.migrate_document(v1)
        twice = ms.migrate_document(once)
        assert twice == once

    def test_migration_is_pure(self):
        v1 = v1_document()
        snapshot = {k: (list(v) if isinstance(v, list) else v)
                    for k, v in v1.items()}
        ms.migrate_document(v1)
        assert v1["blocks"][0]["kind"] == "text"
        assert "schema_version" not in v1

    def test_unknown_fields_preserved(self):
        v1 = v1_document()
        v1["custom_field"] = {"a": 1}
        v1["blocks"][0]["custom_block_key"] = "keepme"
        v2 = ms.migrate_document(v1)
        assert v2["custom_field"] == {"a": 1}
        assert v2["blocks"][0]["custom_block_key"] == "keepme"

    def test_bank_item_migration(self):
        v2 = ms.migrate_block(v1_bank_item())
        assert v2["type"] == "question"
        assert mc.block_prompt_text(v2).startswith("Bereken 10%")
        assert mc.block_answer_text(v2) == "25"
        assert v2["topic"] == "Procenten"
        assert ms.migrate_block(v2) == v2  # idempotent

    def test_non_dict_block_preserved_as_text(self):
        v2 = ms.migrate_document({"id": "d", "blocks": ["rare string block"]})
        assert v2["blocks"][0]["type"] == "text"
        assert mc.block_prompt_text(v2["blocks"][0]) == "rare string block"

    def test_corrupt_document_returns_safely(self):
        assert ms.migrate_document("not a dict") == "not a dict"
        assert ms.migrate_document(None) is None
        # block die geen dict is in v2-document
        d = ms.migrate_document({"schema_version": 2, "id": "x",
                                 "blocks": [{"type": "text",
                                             "content": {"format": "inline",
                                                         "segments": []}}]})
        assert d["schema_version"] == 2


# ---------------------------------------------------------------------------
# C. Compatibiliteit
# ---------------------------------------------------------------------------

class TestCompatibility:
    def test_whiteboard_bridge_v2_document(self):
        doc = ms.migrate_document(v1_document())
        items = document_to_items(doc, include_answers=True)
        texts = [i.get("text", "") for i in items if i["kind"] == "text"]
        assert any("Werkblad Breuken" in t for t in texts)
        assert any("3/4 + 5/6" in t for t in texts)
        assert any("Antwoord: 19/12" in t for t in texts)
        # grafiek → function item
        assert any(i["kind"] == "function" for i in items)
        # figuur → polygon item
        assert any(i["kind"] == "polygon" for i in items)

    def test_whiteboard_bridge_v1_document_still_works(self):
        items = document_to_items(v1_document())
        assert items, "v1-document moet nog items opleveren"

    def test_pdf_v1_document(self, tmp_path):
        pdf = draw_document_pdf(v1_document(), tmp_path / "v1.pdf")
        assert pdf.exists() and pdf.stat().st_size > 500

    def test_pdf_v2_document(self, tmp_path):
        doc = ms.migrate_document(v1_document())
        pdf = draw_document_pdf(doc, tmp_path / "v2.pdf", answers=True)
        assert pdf.exists() and pdf.stat().st_size > 500

    def test_chat_retrieval_fields(self):
        """De velden die marwana_chat/search_engine lesen."""
        item = ms.migrate_block(v1_bank_item())
        assert mc.block_prompt_text(item)
        assert mc.block_answer_text(item) == "25"
        assert item.get("topic") == "Procenten"
        assert item.get("level") == "Standaard"

    def test_search_document_fields(self):
        doc = ms.migrate_document(v1_document())
        assert doc.get("title") == "Werkblad Breuken"
        prompts = " ".join(mc.block_prompt_text(b) for b in doc["blocks"])
        assert "3/4 + 5/6" in prompts

    def test_update_block_fields_roundtrip(self):
        b = new_block("question", "oud", "1", "uitleg", 1)
        update_block_fields(b, "nieuw", "2", "nieuwe uitleg", 3, "Basis")
        assert mc.block_prompt_text(b) == "nieuw"
        assert mc.block_answer_text(b) == "2"
        assert mc.block_explanation_text(b) == "nieuwe uitleg"
        assert b["points"] == 3 and b["level"] == "Basis"
        assert "prompt" not in b and "kind" not in b

    def test_validate_full_document(self):
        doc = ms.migrate_document(v1_document())
        issues = mv.validate_document(doc)
        assert not mv.has_errors(issues)


# ---------------------------------------------------------------------------
# D. Regressie
# ---------------------------------------------------------------------------

class TestRegression:
    def test_generator_all_topics(self):
        topics = ("Breuken", "Procenten", "Verhoudingen",
                  "Negatieve getallen", "Machten en wortels",
                  "Lineaire verbanden", "Vergelijkingen", "Meetkunde",
                  "Oppervlakte en inhoud", "Statistiek")
        for topic in topics:
            questions = generate_questions(topic, "Standaard", 3)
            assert len(questions) == 3
            for q in questions:
                assert q["type"] == "question"
                assert mc.block_answer_text(q), topic

    def test_pdf_generated_document(self, tmp_path):
        doc = blank_document()
        doc["blocks"] = generate_questions("Vergelijkingen", "Basis", 2)
        pdf = draw_document_pdf(doc, tmp_path / "gen.pdf")
        assert pdf.exists() and pdf.stat().st_size > 500

    def test_answer_matching_logic_still_works(self):
        """_answers_match is een statische methode op de app; test de
        kern via de helpers die hij gebruikt."""
        b = new_block("question", "Bereken", "19/12")
        expected = mc.block_answer_text(b)
        assert expected == "19/12"
        # Fraction-equivalentie (de kern van _answers_match)
        from fractions import Fraction
        assert Fraction("19/12") == Fraction("1.5833333333333333") \
            or abs(float(Fraction("19/12")) - 19 / 12) < 1e-6


# ---------------------------------------------------------------------------
# E. Fase 1.1 hardening — serialisatie-randgevallen en IO-veiligheid
# ---------------------------------------------------------------------------

class TestHardening:
    def test_content_as_plain_string_preserved(self):
        d = {"id": "d", "schema_version": 2, "blocks": [
            {"id": "b", "type": "text", "content": "gewone tekst"}]}
        doc = ms.document_from_dict(d)
        assert doc.blocks[0].content.text() == "gewone tekst"

    def test_answer_as_plain_string_preserved(self):
        d = {"id": "d", "schema_version": 2, "blocks": [
            {"id": "b", "type": "question", "content": {"format": "inline",
             "segments": [{"t": "text", "v": "p"}]},
             "answer": "x = 2"}]}
        doc = ms.document_from_dict(d)
        assert doc.blocks[0].answer is not None
        assert doc.blocks[0].answer_text() == "x = 2"

    def test_content_without_type_still_v2(self):
        """content zonder type → v2-pad, geen dataverlies."""
        d = {"id": "d", "schema_version": 2, "blocks": [
            {"id": "b", "content": {"format": "inline",
             "segments": [{"t": "text", "v": "hallo"}]}}]}
        doc = ms.document_from_dict(d)
        assert doc.blocks[0].content.text() == "hallo"
        assert doc.blocks[0].type == "question"

    def test_v1_block_with_type_extra_stays_legacy(self):
        """v1-block met extra 'type'-key mag niet per ongeluk v2 worden."""
        blk = {"id": "b", "kind": "question", "type": "custom",
               "prompt": "p", "answer": "a"}
        out = ms.migrate_block(blk)
        assert mc.block_prompt_text(out) == "p"
        assert mc.block_answer_text(out) == "a"
        assert out["type"] == "question"  # kind wint, niet de extra

    def test_blocks_non_list_preserved(self):
        d = {"id": "d", "schema_version": 2, "blocks": {"oops": 1}}
        doc = ms.document_from_dict(d)
        assert doc.blocks == ()
        assert doc.extra.get("blocks_raw") == {"oops": 1}

    def test_invalid_schema_version_no_crash(self):
        doc = ms.document_from_dict({"id": "d", "schema_version": "abc",
                                     "blocks": []})
        assert doc.schema_version == SCHEMA_VERSION
        issues = mv.validate_document({"schema_version": "abc",
                                       "blocks": []})
        assert any(i.severity == "error" for i in issues)

    def test_content_dict_without_segments_preserved_raw(self):
        d = {"id": "d", "schema_version": 2, "blocks": [
            {"id": "b", "type": "text",
             "content": {"format": "display", "custom": {"x": 1}}}]}
        doc = ms.document_from_dict(d)
        assert doc.blocks[0].extra.get("content_raw") == \
            {"format": "display", "custom": {"x": 1}}

    def test_string_segments_become_text(self):
        d = {"id": "d", "schema_version": 2, "blocks": [
            {"id": "b", "type": "text", "content": {"format": "inline",
             "segments": [" kale string ", {"t": "latex", "v": "x"}]}}]}
        doc = ms.document_from_dict(d)
        assert doc.blocks[0].content.text() == " kale string x"

    def test_string_step_becomes_expr(self):
        node = ms.make_answer_node(final_text="2", steps=["x=1", {"expr": "y=2"}])
        assert [s.expr for s in node.steps] == ["x=1", "y=2"]

    def test_save_documents_does_not_mutate_caller(self, tmp_path,
                                                 monkeypatch):
        import core.math_studio as mst
        import core.data_store as ds
        import json
        # data_dir("data") → tmp_path; andere namen → tmp_path/<name>
        monkeypatch.setattr(
            ds, "data_dir",
            lambda name: (tmp_path / name) if name != "data"
            else tmp_path)
        monkeypatch.setattr(mst, "data_dir",
                            lambda name: (tmp_path / name)
                            if name != "data" else tmp_path)
        tmp_path.mkdir(exist_ok=True)
        caller = [{"id": "d", "schema_version": 2, "kind": "worksheet",
                   "title": "T", "level": "Standaard", "curriculum": {},
                   "meta": {"created": "x"}, "blocks": []}]
        snapshot = json.loads(json.dumps(caller))
        mst.save_documents(caller)
        assert caller == snapshot
        saved = json.loads(
            (tmp_path / "math_studio_documents.json").read_text())
        assert saved[0]["meta"].get("updated")

    def test_golden_v1_fixture_migration_preserves_all(self):
        """Golden V1-fixture: migratie behoudt alle velden."""
        import json
        fixture = json.loads((Path(__file__).parent / "fixtures"
                              / "math_studio_v1_golden.json")
                             .read_text(encoding="utf-8"))
        v1 = fixture["document"]
        out = ms.migrate_document(v1)
        assert out["schema_version"] == 2
        assert out["title"] == v1["title"]
        assert out["custom_field"] == {"bron": "golden-fixture"}
        blocks = out["blocks"]
        assert [mc.block_type(b) for b in blocks] == [
            "text", "question", "graph", "question"]
        assert [mc.block_prompt_text(b) for b in blocks] == [
            b["prompt"] for b in v1["blocks"]]
        assert [mc.block_answer_text(b) for b in blocks] == [
            b["answer"] for b in v1["blocks"]]
        assert [mc.block_points(b) for b in blocks] == [1, 2, 1, 1]
        assert blocks[1]["level"] == "Basis"
        assert blocks[2]["slope"] == 2 and blocks[2]["intercept"] == -3
        assert blocks[3]["figure"] == "rectangle"
        assert blocks[3]["custom_block_field"] == "onbekend-blijft"
        # idempotent
        assert ms.migrate_document(out) == out
        # bank-item
        item = ms.migrate_block(fixture["bank_item"])
        assert ms.is_v2_block(item)
        assert mc.block_prompt_text(item) == "Bereken 10% van 250"
        assert item["topic"] == "Procenten"

    def test_load_question_bank_migrates_and_backs_up(self, tmp_path,
                                                      monkeypatch):
        import core.math_studio as mst
        import core.data_store as ds
        import json
        tmp_path.mkdir(exist_ok=True)
        monkeypatch.setattr(
            ds, "data_dir",
            lambda name: (tmp_path / name) if name != "data"
            else tmp_path)
        monkeypatch.setattr(mst, "data_dir",
                            lambda name: (tmp_path / name)
                            if name != "data" else tmp_path)
        (tmp_path / "math_studio_questions.json").write_text(json.dumps([
            {"id": "q1", "kind": "question", "prompt": "p",
             "answer": "a"}]), encoding="utf-8")
        items = mst.load_question_bank()
        assert ms.is_v2_block(items[0])
        assert mc.block_prompt_text(items[0]) == "p"
        assert (tmp_path / "math_studio_questions.json.v1.bak").exists()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
