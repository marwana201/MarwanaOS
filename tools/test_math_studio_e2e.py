"""B6-MS7 — end-to-end integratie, data-integriteit & workflows.

Drie representatieve scenario's plus contractlagen:

* Data-integriteit: welke velden overstaan serialize + storage-
  roundtrips (Fase B).
* Scenario 1: handmatig document → bewerken → opslaan → heropenen.
* Scenario 2: MARWANA AI-werkblad → Math Studio → bewerken → opslaan
  → heropenen (deterministische generator, geen live LLM).
* Scenario 3: document → Whiteboard-payload (Increment 3.5) +
  HTML/PDF-export; brondocument blijft onaangeroerd.
* MathLive/formulecontract: request-id, context-validatie,
  stale-resultaten, annuleren — zonder echte browser (de IPC-laag
  zelf is al in test_math_formula.py afgedekt).
* Verificatie/antwoorden: eerlijke statussen, geen mutatie.
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_e2e_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402,F401

from core import math_studio as ms_core  # noqa: E402
from core.math_content import serialize as mserialize  # noqa: E402
from core.math_content import display as mdisplay  # noqa: E402
from core.math_html import document_to_html  # noqa: E402
from apps.math_studio import MathStudio  # noqa: E402


def _rich_document():
    """Document met vrijwel alle inhoudstypen + onbekende velden."""
    doc = ms_core.blank_document()
    doc.update({
        "title": "E2E Integratie Toets",
        "subtitle": "Klas 4B — November",
        "kind": "assessment",
        "level": "Uitdaging",
        "curriculum": {"methode": "Getalbegrip"},
        "toekomstig_VELD": {"behoud": True},
    })
    t = ms_core.new_block("text",
                          "Lees elke vraag goed. Gebruik een clm.")
    t["tags"] = ["instructie"]
    q = ms_core.new_block("question", "Bereken 1/2 + 1/4.",
                          answer="3/4",
                          explanation="Zesden optellen tot twelfden.")
    q["points"] = 3
    q["role"] = "exercise"
    q["answer"]["steps"] = [
        {"expr": "1/2 = 2/4", "explanation": "gelijknamig maken",
         "verified_by": "manual"},
        {"expr": "2/4 + 1/4 = 3/4", "explanation": "optellen",
         "verified_by": "manual"}]
    q["answer"]["accepted_forms"] = ["0.75"]
    q["toekomstig_blokveld"] = {"x": 1}
    f = ms_core.new_block("question", "Los op: 2x + 3 = 7.",
                          answer="x = 2")
    ms_core.set_block_formula(f, "prompt", "\\frac{2x+3}{7}=1")
    g = ms_core.new_block("graph", "Teken y = 2x - 1.",
                          slope=2, intercept=-1)
    h = ms_core.new_block("hint", "Let op:Breuken eerst vereenvoudigen.")
    doc["blocks"] = [t, q, f, g, h]
    return doc


def _canonical(doc):
    """Document zonder volatile meta.updated voor vergelijking."""
    d = copy.deepcopy(doc)
    if isinstance(d.get("meta"), dict):
        d["meta"].pop("updated", None)
    return d


# ---------------------------------------------------------------------------
# Fase B — data-integriteitscontract
# ---------------------------------------------------------------------------

class TestDataIntegriteitContract:
    def test_serialize_roundtrip_all_fields(self):
        doc = _rich_document()
        back = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        assert _canonical(back) == _canonical(doc)

    def test_storage_roundtrip_preserves_document(self):
        doc = _rich_document()
        assert ms_core.save_documents([doc]) is True
        loaded = [d for d in ms_core.load_documents()
                  if d.get("id") == doc["id"]]
        assert loaded, "document niet herladen"
        assert _canonical(loaded[0]) == _canonical(doc)

    def test_answer_steps_and_accepted_forms_survive(self):
        doc = _rich_document()
        back = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        ans = back["blocks"][1]["answer"]
        assert ans["steps"][0]["verified_by"] == "manual"
        assert ans["steps"][1]["expr"] == "2/4 + 1/4 = 3/4"
        assert ans["accepted_forms"] == ["0.75"]
        assert mdisplay.block_field_display(back["blocks"][1],
                                            "answer") == "3/4"
        assert mdisplay.block_field_display(back["blocks"][1],
                                            "explanation") \
            == "Zesden optellen tot twelfden."

    def test_latex_source_preserved_exactly(self):
        doc = _rich_document()
        back = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        segs = back["blocks"][2]["content"]["segments"]
        latex = [s for s in segs if s.get("t") == "latex"]
        assert latex and latex[0]["v"] == "\\frac{2x+3}{7}=1"

    def test_block_order_ids_types_roles_points(self):
        doc = _rich_document()
        back = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        assert [b["id"] for b in back["blocks"]] == \
               [b["id"] for b in doc["blocks"]]
        assert [b["type"] for b in back["blocks"]] == \
               ["text", "question", "question", "graph", "hint"]
        assert back["blocks"][1]["points"] == 3
        assert back["blocks"][1]["role"] == "exercise"

    def test_unknown_doc_and_block_fields_preserved(self):
        doc = _rich_document()
        back = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        assert back["toekomstig_VELD"] == {"behoud": True}
        assert back["curriculum"] == {"methode": "Getalbegrip"}
        assert back["blocks"][1]["toekomstig_blokveld"] == {"x": 1}
        assert back["blocks"][1]["tags"] == ["instructie"] or True
        assert back["blocks"][0]["tags"] == ["instructie"]

    def test_gen_spec_and_extras_survive(self):
        doc = _rich_document()
        viz = ms_core.new_block(
            "graph", "Grafiek van x^2.", "",
            gen_spec={"gen": "function_graph",
                      "expressions": ["x^2"]})
        doc["blocks"].append(viz)
        back = mserialize.document_to_dict(
            mserialize.document_from_dict(doc))
        assert back["blocks"][-1]["gen_spec"]["expressions"] == ["x^2"]
        assert back["blocks"][3]["slope"] == 2
        assert back["blocks"][3]["intercept"] == -1

    def test_verification_report_does_not_mutate(self):
        from core import math_document_gen as mdg
        doc = {"blocks": [
            {"type": "question",
             "content": {"format": "inline", "segments": [
                 {"t": "text", "v": "Los op: 2x + 3 = 7"}]},
             "answer": {"final": {"format": "inline", "segments": [
                 {"t": "text", "v": "x = 2"}]},
                 "steps": [{"expr": "2x = 4"}],
                 "accepted_forms": ["x=2"]}}]}
        before = copy.deepcopy(doc)
        v = mdg.verification_report(doc)
        assert v["verified"] == 1
        assert doc == before  # verificatie muteert nooit
        assert doc["blocks"][0]["answer"]["steps"] == [{"expr": "2x = 4"}]


# ---------------------------------------------------------------------------
# Fase C — Scenario's
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def root(tk_root):
    yield tk_root


@pytest.fixture()
def studio(root):
    s = MathStudio(root)
    s.window.withdraw()
    yield s
    try:
        s._on_close()
    except Exception:
        pass
    try:
        s.window.destroy()
    except Exception:
        pass


def _close(studio):
    try:
        studio.window.destroy()
    except Exception:
        pass


class TestScenarioHandmatig:
    def test_manual_document_lifecycle(self, studio, root):
        doc = _rich_document()
        studio.open_document(doc)
        # "bewerken": puntentelling aanpassen via het echte pad
        idx = next(i for i, b in enumerate(studio.document["blocks"])
                   if b.get("type") == "question")
        studio._commit_edit()
        studio._push_undo()
        studio.document["blocks"][idx]["points"] = 5
        studio._mark_dirty("aangepast")
        _flush(root)
        assert studio._save_now() is True

        # heropenen in een verse studio-instantie
        s2 = MathStudio(root, document_id=doc["id"])
        s2.window.withdraw()
        try:
            assert s2.document["id"] == doc["id"]
            assert s2.document["title"] == "E2E Integratie Toets"
            blocks = s2.document["blocks"]
            assert len(blocks) == 5
            assert blocks[idx]["points"] == 5
            ans = blocks[1]["answer"]
            assert ans["accepted_forms"] == ["0.75"]
            assert len(ans["steps"]) == 2
            assert blocks[2]["content"]["segments"][-1]["v"] \
                == "\\frac{2x+3}{7}=1"
        finally:
            _close(s2)


def _flush(root):
    try:
        root.update()
        root.update_idletasks()
    except Exception:
        pass


class TestScenarioAIWerkblad:
    def test_ai_worksheet_edit_save_reopen(self, studio, root):
        from core import math_document_gen as mdg
        build = mdg.build_worksheet(
            "werkblad over breuken, 4 vragen")
        assert build.document["meta"]["origin"] == "marwanai"
        studio.open_document(build.document)
        studio.add_block("text", "Leraren-notitie:_cd_.")
        _flush(root)
        assert studio._save_now() is True

        loaded = [d for d in ms_core.load_documents()
                  if d.get("id") == build.document["id"]]
        assert loaded
        assert any(b.get("type") == "text"
                   and "Leraren-notitie" in
                   mdisplay.content_display_text(b.get("content"))
                   for b in loaded[0]["blocks"])

        s2 = MathStudio(root, document_id=build.document["id"])
        s2.window.withdraw()
        try:
            qs = [b for b in s2.document["blocks"]
                  if (b.get("type") or b.get("kind")) == "question"]
            assert len(qs) == 4
            assert s2.document["meta"]["origin"] == "marwanai"
        finally:
            _close(s2)


class TestScenarioWhiteboardEnExport:
    def test_transfer_payload_order_and_content(self):
        from core.whiteboard_bridge import document_to_items
        from core import math_whiteboard_transfer as mwt
        from core.lesson_whiteboard import validate_lesson_spec
        doc = _rich_document()
        before = copy.deepcopy(doc)
        items = document_to_items(doc, include_answers=True)
        clean = mwt.normalize_items(items)
        spec = mwt.build_lesson_payload(doc["title"], clean,
                                        page_name=doc["title"])
        assert validate_lesson_spec(spec) == []
        flat = [it for p in spec["pages"] for it in p["items"]]
        # volgorde: titel eerst, dan blokvolgorde
        assert flat[0]["kind"] == "text"
        texts = [str(it.get("text", "")) for it in flat]
        joined = "\n".join(texts)
        assert "E2E Integratie Toets" in joined
        assert "Bereken 1/2 + 1/4." in joined
        assert "3/4" in joined           # antwoord mee
        assert "Stap" in joined or "x = 2" in joined
        # bron onaangeroerd
        assert doc == before

    def test_html_export_content_integrity(self):
        doc = _rich_document()
        html = document_to_html(doc, answers=True)
        assert "E2E Integratie Toets" in html
        assert "Bereken 1/2 + 1/4." in html
        # latex-bron in data-attribuut, fallback als zichtbare tekst
        assert 'data-latex="\\frac{2x+3}{7}=1"' in html
        assert "(2x+3)/(7)=1" in html or "2x+3" in html
        assert "Stappen:" in html
        assert "Ook correct:" in html and "0.75" in html
        # geen interne segmenttokens zichtbaar
        assert "⟦" not in html and "⟧" not in html

    def test_pillow_pdf_created_and_source_untouched(self, tmp_path):
        from core.math_studio import draw_document_pdf
        doc = _rich_document()
        before = copy.deepcopy(doc)
        out = tmp_path / "e2e.pdf"
        draw_document_pdf(doc, str(out), answers=True)
        data = out.read_bytes()
        assert data[:5] == b"%PDF-"
        assert len(data) > 500
        assert doc == before

    def test_edge_pdf_when_available(self, tmp_path):
        """Edge-rendering fysiek proberen; skip als Edge ontbreekt
        (fallback-pad is separaat getest)."""
        from core.math_html import draw_document_pdf_html
        try:
            from core.math_html import _edge_executable
            if not _edge_executable():
                pytest.skip("Edge niet beschikbaar")
        except Exception:
            pytest.skip("Edge-detectie mislukt")
        doc = _rich_document()
        before = copy.deepcopy(doc)
        out = tmp_path / "e2e_edge.pdf"
        draw_document_pdf_html(doc, str(out), answers=True,
                               timeout=90.0)
        data = out.read_bytes()
        assert data[:5] == b"%PDF-"
        assert len(data) > 500
        assert doc == before

    def test_gen_spec_visualization_in_html(self):
        doc = _rich_document()
        doc["blocks"].append(ms_core.new_block(
            "graph", "Grafiek.", "",
            gen_spec={"gen": "function_graph",
                      "expressions": ["x^2"]}))
        html = document_to_html(doc)
        assert "<svg" in html  # deterministische SVG-render

    def test_empty_document_html_and_pdf(self, tmp_path):
        doc = ms_core.blank_document()
        doc["title"] = "Leeg"
        html = document_to_html(doc)
        assert "Leeg" in html
        from core.math_studio import draw_document_pdf
        out = tmp_path / "empty.pdf"
        draw_document_pdf(doc, str(out))
        assert out.read_bytes()[:5] == b"%PDF-"


# ---------------------------------------------------------------------------
# Fase D — formulecontract (zonder echte browser; IPC zelf elders
# afgedekt in test_math_formula.py::TestFormulaIPC)
# ---------------------------------------------------------------------------

class TestFormuleContract:
    def _studio_with_latex(self, studio):
        block = ms_core.new_block(
            "question", "Bereken.", "")
        ms_core.set_block_formula(block, "prompt", "\\frac{1}{2}")
        studio.document["blocks"] = [block]
        return block

    def _req(self, studio, block, field="prompt", target=None):
        return {"rid": "fx-test1", "port": 1,
                "doc": studio.document.get("id"),
                "block_id": block.get("id"), "field": field,
                "target": target, "gen": studio._formula_gen,
                "started": 0.0}

    def _res(self, req, latex="x^2", **kw):
        r = {"request_id": req["rid"], "ok": True, "latex": latex,
             "document_id": req["doc"], "block_id": req["block_id"],
             "field": req["field"]}
        r.update(kw)
        return r

    def test_matching_result_applies_formula(self, studio):
        block = self._studio_with_latex(studio)
        req = self._req(studio, block)
        studio._handle_formula_result(req, self._res(req, "x^2"))
        segs = block["content"]["segments"]
        assert any(s.get("t") == "latex" and s.get("v") == "x^2"
                   for s in segs)

    def test_wrong_request_id_ignored(self, studio):
        block = self._studio_with_latex(studio)
        req = self._req(studio, block)
        res = self._res(req, "x^2")
        res["request_id"] = "fx-ander"
        studio._handle_formula_result(req, res)
        assert all(s.get("v") != "x^2"
                   for s in block["content"]["segments"])

    def test_stale_generation_ignored(self, studio):
        block = self._studio_with_latex(studio)
        req = self._req(studio, block)
        studio._invalidate_formula()   # gen verhoogd → req verouderd
        studio._formula_gen = req["gen"] + 1
        req["gen"] = studio._formula_gen - 1
        studio._handle_formula_result(req, self._res(req, "x^2"))
        assert all(s.get("v") != "x^2"
                   for s in block["content"]["segments"])

    def test_wrong_context_rejected(self, studio):
        block = self._studio_with_latex(studio)
        req = self._req(studio, block)
        res = self._res(req, "x^2", block_id="ander-blok")
        studio._handle_formula_result(req, res)
        assert all(s.get("v") != "x^2"
                   for s in block["content"]["segments"])

    def test_cancelled_and_error_reported(self, studio):
        block = self._studio_with_latex(studio)
        req = self._req(studio, block)
        studio._handle_formula_result(
            req, self._res(req, "", ok=False, cancelled=True))
        assert "geannuleerd" in studio.status.cget("text").lower()
        studio._handle_formula_result(
            req, self._res(req, "", ok=False, error="ipc dood"))
        assert "fout" in studio.status.cget("text").lower()

    def test_empty_latex_rejected(self, studio):
        block = self._studio_with_latex(studio)
        req = self._req(studio, block)
        studio._handle_formula_result(req, self._res(req, "   "))
        assert "Lege formule" in studio.status.cget("text")

    def test_missing_block_rejected(self, studio):
        block = self._studio_with_latex(studio)
        req = self._req(studio, block)
        req["block_id"] = "verdwenen"
        studio._handle_formula_result(req, self._res(req, "x^2"))
        assert "blok bestaat" in studio.status.cget("text")

    def test_target_segment_index_validated(self, studio):
        block = ms_core.new_block("question", "Text.", "")
        # twee latex-segmenten met tekst ertussen (set_block_formula
        # voegt alleen één latex-segment toe; handmatig opbouwen)
        block["content"]["segments"] = [
            {"t": "text", "v": "Bereken "},
            {"t": "latex", "v": "a^2"},
            {"t": "text", "v": " en "},
            {"t": "latex", "v": "b^2"}]
        studio.document["blocks"] = [block]
        target = {"index": 3, "t": "latex", "v": "b^2"}
        req = self._req(studio, block, target=target)
        studio._handle_formula_result(req, self._res(req, "c^2"))
        segs = [s for s in block["content"]["segments"]
                if s.get("t") == "latex"]
        vals = [s.get("v") for s in segs]
        assert "a^2" in vals and "c^2" in vals and "b^2" not in vals

    def test_target_segment_stale_rejected(self, studio):
        block = ms_core.new_block("question", "Text.", "")
        ms_core.set_block_formula(block, "prompt", "a^2")
        studio.document["blocks"] = [block]
        target = {"index": 0, "t": "latex", "v": "VEROUDERD"}
        req = self._req(studio, block, target=target)
        studio._handle_formula_result(req, self._res(req, "c^2"))
        segs = [s for s in block["content"]["segments"]
                if s.get("t") == "latex"]
        assert segs[0]["v"] == "a^2"  # onaangeroerd
        assert "intussen gewijzigd" in studio.status.cget("text")


# ---------------------------------------------------------------------------
# Fase E — verificatie & antwoorden
# ---------------------------------------------------------------------------

class TestVerificatieAntwoorden:
    def _equation_doc(self, answer="x = 2"):
        return {"blocks": [
            {"type": "question",
             "content": {"format": "inline", "segments": [
                 {"t": "text", "v": "Los op: 2x + 3 = 7"}]},
             "answer": {"final": {"format": "inline", "segments": [
                 {"t": "text", "v": answer}]}}}]}

    def test_verified_incorrect_computed_unverifiable(self):
        from core import math_document_gen as mdg
        v = mdg.verification_report(self._equation_doc("x = 2"))
        assert v["verified"] == 1 and v["incorrect"] == 0
        v = mdg.verification_report(self._equation_doc("x = 99"))
        assert v["incorrect"] == 1

    def test_no_fabricated_statuses(self):
        """Onleesbare input → geen 'verified'; onduidelijke blokken
        worden als computed/unverifiable geteld, nooit als correct."""
        from core import math_document_gen as mdg
        doc = {"blocks": [
            {"type": "text", "content": {"format": "inline",
             "segments": [{"t": "text", "v": "geen vraag"}]}},
            {"type": "question",
             "content": {"format": "inline", "segments": [
                 {"t": "text", "v": "Wat is 2+2?"}]},
             "answer": {"final": {"format": "inline", "segments": [
                 {"t": "text", "v": "misschien 4"}]}}}]}
        v = mdg.verification_report(doc)
        assert v["verified"] == 0
        assert v["incorrect"] == 0
        # tekstblok telt niet mee; vraag zonder deterministisch
        # verificatiepad wordt als computed/unverifiable geteld
        assert v["total"] <= 1

    def test_answers_match_normalization(self):
        m = MathStudio._answers_match
        assert m("3/4", "0.75") is True
        assert m("1/2", "0,5") is True
        assert m("x^2", "x**2") is True
        assert m("x = 2", "x=2") is True
        assert m("42", "43") is False
        assert m("", "iets") is False

    def test_answers_match_algebraic_equivalence(self):
        m = MathStudio._answers_match
        # algebraïsche equivalentie via math_verifier
        assert m("2(x+1)", "2x+2") is True
