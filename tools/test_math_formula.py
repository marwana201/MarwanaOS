"""Fase 2.2 tests — formule-contentmodel, display-conversie en
request-specifieke MathLive-IPC (fallback-host).

Draait zonder GUI; gebruikt een tijdelijke MARWANAOS_DATA_DIR.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_formula_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.math_content import display as mdisplay  # noqa: E402
from core.math_content.serialize import (block_from_dict,  # noqa: E402
                                        block_to_dict,
                                        migrate_document,
                                        is_v2_document)
from core.math_studio import (FORMULA_FIELDS, field_formula,  # noqa: E402
                              field_segments, new_block,
                              set_block_formula,
                              update_block_text_fields)


# ---------------------------------------------------------------------------
# latex_to_text / display
# ---------------------------------------------------------------------------

class TestDisplay:
    @pytest.mark.parametrize("latex,expected", [
        (r"x^{2}+1", "x²+1"),
        (r"\frac{a+b}{2}", "(a+b)/(2)"),
        (r"\sqrt{x-1}", "√(x-1)"),
        (r"y = \alpha x + \beta", "y = α x + β"),
        (r"3 \times 4 \le 12", "3 × 4 ≤ 12"),
        ("", ""),
        ("   ", ""),
    ])
    def test_latex_to_text(self, latex, expected):
        assert mdisplay.latex_to_text(latex) == expected

    def test_display_mixed_segments(self):
        content = {"format": "inline", "segments": [
            {"t": "text", "v": "Bereken "},
            {"t": "latex", "v": r"x^{2}"},
            {"t": "text", "v": " + 1"}]}
        assert mdisplay.content_display_text(content) == "Bereken x² + 1"

    def test_display_invalid_latex_fallback(self):
        # ongeldige/rauwe LaTeX blijft leesbare tekst, crasht niet
        out = mdisplay.latex_to_text(r"\frac{{{{")
        assert isinstance(out, str)

    def test_block_field_display_legacy(self):
        b = {"prompt": "legacy tekst", "answer": "42"}
        assert mdisplay.block_field_display(b, "prompt") == "legacy tekst"
        assert mdisplay.block_field_display(b, "answer") == "42"


# ---------------------------------------------------------------------------
# set_block_formula / field_formula
# ---------------------------------------------------------------------------

class TestFormulaSegments:
    def test_set_formula_empty_field(self):
        b = new_block("question", "p")
        assert set_block_formula(b, "answer", r"x^{2}", {"k": 1})
        segs = field_segments(b, "answer")
        assert len(segs) == 1 and segs[0]["t"] == "latex"
        assert segs[0]["v"] == r"x^{2}"
        assert segs[0]["mathjson"] == {"k": 1}

    def test_set_formula_updates_single_latex(self):
        b = new_block("question", "p")
        set_block_formula(b, "prompt", r"x^{2}")
        set_block_formula(b, "prompt", r"x^{3}")
        segs = field_segments(b, "prompt")
        latex_segs = [s for s in segs if s["t"] == "latex"]
        assert len(latex_segs) == 1
        assert latex_segs[0]["v"] == r"x^{3}"

    def test_set_formula_appends_to_text(self):
        b = new_block("question", "Bereken het antwoord.")
        set_block_formula(b, "prompt", r"y=2x")
        segs = field_segments(b, "prompt")
        assert [s["t"] for s in segs] == ["text", "latex"]
        assert segs[0]["v"] == "Bereken het antwoord."

    def test_set_formula_replace_answer(self):
        b = new_block("question", "p", "21", "uitleg")
        set_block_formula(b, "answer", r"\frac{1}{2}", replace=True)
        segs = field_segments(b, "answer")
        assert len(segs) == 1 and segs[0]["t"] == "latex"
        # explanation blijft behouden
        assert mdisplay.block_field_display(b, "explanation") == "uitleg"

    def test_set_formula_append_answer_default(self):
        b = new_block("question", "p", "21")
        set_block_formula(b, "answer", r"x")
        segs = field_segments(b, "answer")
        assert [s["t"] for s in segs] == ["text", "latex"]

    def test_clear_formula_keeps_text(self):
        b = new_block("question", "tekst")
        set_block_formula(b, "prompt", r"x")
        assert set_block_formula(b, "prompt", "")
        segs = field_segments(b, "prompt")
        assert [s["t"] for s in segs] == ["text"]

    def test_legacy_string_answer_preserved(self):
        b = {"id": "b1", "type": "question",
             "content": {"format": "inline",
                         "segments": [{"t": "text", "v": "p"}]},
             "answer": "42"}
        set_block_formula(b, "answer", r"x", replace=True)
        assert isinstance(b["answer"], dict)
        # de '42' is weg replace=True — maar mét explanationbehoud?
        # replace vervangt final; test de mixvariant:
        b2 = {"id": "b2", "type": "question",
              "content": {"format": "inline",
                          "segments": [{"t": "text", "v": "p"}]},
              "answer": "42"}
        set_block_formula(b2, "explanation", r"x+1")
        ans = b2["answer"]
        assert isinstance(ans, dict)
        assert ans.get("final") is not None  # '42' behouden als final
        expl_segs = ans["explanation"]["segments"]
        assert expl_segs[0]["t"] == "latex"

    def test_field_formula_roundtrip(self):
        b = new_block("question", "p")
        set_block_formula(b, "explanation", r"\alpha", {"m": 1})
        latex, mj = field_formula(b, "explanation")
        assert latex == r"\alpha" and mj == {"m": 1}

    def test_invalid_field_rejected(self):
        b = new_block("question", "p")
        assert not set_block_formula(b, "bogus", "x")
        assert field_formula(b, "bogus") == ("", None)


# ---------------------------------------------------------------------------
# update_block_text_fields — segmentbehoud
# ---------------------------------------------------------------------------

class TestTextFieldUpdate:
    def test_prompt_only_touched(self):
        b = new_block("question", "oud", "1", "uitleg")
        set_block_formula(b, "answer", r"x^{2}", replace=True)
        update_block_text_fields(b, {"prompt": "nieuw"})
        # answer-formule bleef behouden
        segs = field_segments(b, "answer")
        assert segs and segs[0]["t"] == "latex"
        assert b["content"]["segments"][0]["v"] == "nieuw"

    def test_answer_text_preserves_explanation_rich(self):
        b = new_block("question", "p")
        set_block_formula(b, "explanation", r"\beta")
        update_block_text_fields(b, {"answer": "7"})
        # explanation latex behouden
        expl = b["answer"]["explanation"]["segments"]
        assert expl[0]["t"] == "latex"
        assert b["answer"]["final"]["segments"][0]["v"] == "7"

    def test_steps_accepted_forms_preserved(self):
        b = new_block("question", "p", "1")
        b["answer"]["steps"] = [{"expr": "1+1", "explanation": "t",
                                 "verified_by": "manual"}]
        b["answer"]["accepted_forms"] = ["1", "1.0"]
        update_block_text_fields(b, {"answer": "2"})
        assert b["answer"]["steps"]
        assert b["answer"]["accepted_forms"] == ["1", "1.0"]


# ---------------------------------------------------------------------------
# Serialisatie round-trip met latex/mathjson
# ---------------------------------------------------------------------------

class TestSerialization:
    def test_latex_segment_roundtrip(self):
        b = new_block("question", "Bereken.")
        set_block_formula(b, "prompt", r"x^{2}", {"k": [1, 2]})
        d = block_to_dict(block_from_dict(b))
        seg = [s for s in d["content"]["segments"]
               if s["t"] == "latex"][0]
        assert seg["v"] == r"x^{2}"
        assert seg["mathjson"] == {"k": [1, 2]}

    def test_mixed_v1_v2_document_migration(self):
        doc = {"schema_version": 2, "id": "d1", "kind": "worksheet",
               "title": "T", "blocks": [
                   {"id": "v1", "kind": "question", "prompt": "p",
                    "answer": "1"},
                   new_block("question", "p2")]}
        out = migrate_document(doc)
        assert is_v2_document(out)
        # ongewijzigd gelaten als al v2? doc is gemixed → gemigreerd
        assert out["blocks"][0]["type"] == "question"

    def test_unknown_segment_type_preserved(self):
        b = new_block("question", "p")
        b["content"]["segments"].append(
            {"t": "custom", "v": "behoud"})
        d = block_to_dict(block_from_dict(b))
        types = [s["t"] for s in d["content"]["segments"]]
        assert "custom" in types

    def test_empty_and_invalid_latex(self):
        b = new_block("question", "p")
        set_block_formula(b, "answer", "")
        assert field_segments(b, "answer") == []
        set_block_formula(b, "answer", "{{{{")
        segs = field_segments(b, "answer")
        assert segs[0]["v"] == "{{{{"  # ongewijzigd opgeslagen


# ---------------------------------------------------------------------------
# IPC: request-specifieke formule-resultaten (fallback-host)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def wb_port():
    from apps import whiteboard as wb
    port = wb._ensure_fallback()
    assert port, "fallback-server niet gestart"
    return port


def _post(port, path, data):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=5).status
    except urllib.error.HTTPError as e:
        return e.code


class TestFormulaIPC:
    def test_roundtrip(self, wb_port):
        rid = "fx-test-1"
        assert _post(wb_port, "/__wb_formula_result",
                     {"request_id": rid, "ok": True, "latex": "x^2",
                      "mathjson": {"a": 1}, "document_id": "d",
                      "block_id": "b", "field": "answer"}) == 204
        res = wb_get(wb_port, rid)
        assert res["latex"] == "x^2"
        assert res["mathjson"] == {"a": 1}

    def test_parallel_requests_isolated(self, wb_port):
        _post(wb_port, "/__wb_formula_result",
              {"request_id": "fx-pA", "ok": True, "latex": "alpha"})
        _post(wb_port, "/__wb_formula_result",
              {"request_id": "fx-pB", "ok": False, "cancelled": True})
        assert wb_get(wb_port, "fx-pA")["latex"] == "alpha"
        assert wb_get(wb_port, "fx-pB")["cancelled"] is True

    def test_reversed_order_results(self, wb_port):
        _post(wb_port, "/__wb_formula_result",
              {"request_id": "fx-r1", "ok": True, "latex": "1"})
        _post(wb_port, "/__wb_formula_result",
              {"request_id": "fx-r2", "ok": True, "latex": "2"})
        assert wb_get(wb_port, "fx-r1")["latex"] == "1"
        assert wb_get(wb_port, "fx-r2")["latex"] == "2"

    def test_missing_request_id_400(self, wb_port):
        assert _post(wb_port, "/__wb_formula_result",
                     {"ok": True, "latex": "x"}) == 400
        assert _post(wb_port, "/__wb_formula_result",
                     {"request_id": "", "ok": True}) == 400
        assert _post(wb_port, "/__wb_formula_result",
                     {"request_id": "x" * 100, "ok": True}) == 400

    def test_missing_ok_400(self, wb_port):
        assert _post(wb_port, "/__wb_formula_result",
                     {"request_id": "fx-noOk", "latex": "x"}) == 400

    def test_unknown_rid_404(self, wb_port):
        assert wb_get(wb_port, "fx-nope") is None

    def test_oversized_payload_413(self, wb_port):
        big = "x" * (300 * 1024)
        assert _post(wb_port, "/__wb_formula_result",
                     {"request_id": "fx-big", "ok": True,
                      "latex": big}) == 413

    def test_invalid_json_400(self, wb_port):
        req = urllib.request.Request(
            f"http://127.0.0.1:{wb_port}/__wb_formula_result",
            data=b"{not json", headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=5)
            code = 204
        except urllib.error.HTTPError as e:
            code = e.code
        assert code == 400


def wb_get(port, rid):
    from apps.whiteboard import get_formula_result
    return get_formula_result(port, rid)


# ---------------------------------------------------------------------------
# Fase 2.3 — segmentveilige bewerking (edit-tokens)
# ---------------------------------------------------------------------------

from core.math_studio import (field_edit_text, edit_text_to_segments,  # noqa: E402
                              update_block_segment_fields)


class TestSegmentSafety:
    def _rich_block(self):
        b = new_block("question", "Bereken.")
        set_block_formula(b, "prompt", r"\alpha x + \beta",
                          {"m": 1})
        return b

    def test_edit_text_roundtrip(self):
        b = self._rich_block()
        txt = field_edit_text(b, "prompt")
        assert "⟦latex:" in txt
        segs = edit_text_to_segments(txt, field_segments(b, "prompt"))
        assert segs == field_segments(b, "prompt")

    def test_text_edit_preserves_latex(self):
        b = self._rich_block()
        txt = field_edit_text(b, "prompt").replace("Bereken", "Los op")
        segs = edit_text_to_segments(txt, field_segments(b, "prompt"))
        update_block_segment_fields(b, {"prompt": segs})
        types = [s["t"] for s in field_segments(b, "prompt")]
        assert types == ["text", "latex"]
        latex = [s for s in field_segments(b, "prompt")
                 if s["t"] == "latex"][0]
        assert latex["v"] == r"\alpha x + \beta"
        assert latex["mathjson"] == {"m": 1}  # extra behouden

    def test_multiple_formulas_preserved(self):
        b = self._rich_block()
        # handmatig een tweede latex-segment toevoegen (segment-API)
        segs = field_segments(b, "prompt") + [
            {"t": "latex", "v": r"x^{2}", "mathjson": {"n": 2}}]
        update_block_segment_fields(b, {"prompt": segs})
        txt = field_edit_text(b, "prompt")
        assert txt.count("⟦latex:") == 2
        back = edit_text_to_segments(txt, field_segments(b, "prompt"))
        assert back == field_segments(b, "prompt")

    def test_token_edit_drops_stale_mathjson(self):
        b = self._rich_block()
        txt = field_edit_text(b, "prompt").replace(
            r"\alpha x + \beta", r"\gamma x")
        segs = edit_text_to_segments(txt, field_segments(b, "prompt"))
        latex = [s for s in segs if s["t"] == "latex"][0]
        assert latex["v"] == r"\gamma x"
        assert "mathjson" not in latex  # stale mathjson niet mee

    def test_token_delete_removes_formula(self):
        b = self._rich_block()
        txt = field_edit_text(b, "prompt")
        import re
        txt = re.sub(r"⟦latex:.*?⟧", "", txt)
        segs = edit_text_to_segments(txt, field_segments(b, "prompt"))
        assert all(s["t"] == "text" for s in segs)

    def test_adjacent_text_merged(self):
        segs = edit_text_to_segments("a⟦latex:x⟧b", [])
        assert [s["t"] for s in segs] == ["text", "latex", "text"]

    def test_text_segment_extra_preserved(self):
        b = new_block("question", "p")
        b["content"]["segments"] = [
            {"t": "text", "v": "let op: ", "bold": True},
            {"t": "latex", "v": "x"}]
        txt = field_edit_text(b, "prompt")
        segs = edit_text_to_segments(txt, field_segments(b, "prompt"))
        assert segs[0].get("bold") is True

    def test_answer_field_segments(self):
        b = new_block("question", "p", "21", "uitleg")
        set_block_formula(b, "explanation", r"\beta", replace=True)
        txt = field_edit_text(b, "explanation")
        assert "⟦latex:\\beta⟧" in txt
        update_block_segment_fields(
            b, {"explanation": edit_text_to_segments(
                txt + " extra", field_segments(b, "explanation"))})
        segs = field_segments(b, "explanation")
        assert segs[-1]["t"] == "text" and "extra" in segs[-1]["v"]
        # answer.final onaangeroerd
        assert field_segments(b, "answer")[0]["v"] == "21"


# ---------------------------------------------------------------------------
# Fase 2.3 Audit D — golden rendering-fixtures (latex_to_text fallback)
# ---------------------------------------------------------------------------

from core.math_content.display import latex_to_text  # noqa: E402


class TestRenderingFixtures:
    """Representatieve formules: de tekstfallback moet leesbaar zijn en
    mag nooit raw LaTeX-commando's lekken. Matrix/multiline degraderen
    gedocumenteerd (geen native typesetting in de desktopbuild)."""

    FIXTURES = [
        r"x^{2} + 3x + 2 = 0",
        r"\frac{a+b}{c-d}",
        r"\sqrt{x^{2}+1}",
        r"\begin{cases} x+y=3 \\ x-y=1 \end{cases}",
        r"\int_{0}^{1} x^{2}\,dx",
        r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}",
        r"\alpha x + \beta = \gamma",
        r"y = mx + b \quad \text{met } m \neq 0",
        r"\sum_{i=1}^{n} i = \frac{n(n+1)}{2}",
        r"E = mc^{2}",
    ]

    def test_fixtures_readable_no_raw_commands(self):
        for latex in self.FIXTURES:
            out = latex_to_text(latex)
            assert out, f"lege render voor {latex!r}"
            # geen blokkerende LaTeX-structuur meer zichtbaar
            assert "\\begin" not in out
            assert "\\end" not in out
            assert "\\frac" not in out
            assert "\\sqrt" not in out
            assert "{" not in out and "}" not in out

    def test_golden_outputs(self):
        assert latex_to_text(r"x^{2} + 3x + 2 = 0") == "x² + 3x + 2 = 0"
        assert latex_to_text(r"\frac{a+b}{c-d}") == "(a+b)/(c-d)"
        assert latex_to_text(r"\sqrt{x^{2}+1}") == "√(x²+1)"
        assert "α" in latex_to_text(r"\alpha")
        assert "∫" in latex_to_text(r"\int_{0}^{1} x\,dx")
        assert "Σ" in latex_to_text(r"\sum_{i=1}^{n} i")
        assert latex_to_text(r"E = mc^{2}") == "E = mc²"

    def test_invalid_latex_degrades_readably(self):
        out = latex_to_text(r"\frac{1}{")
        assert isinstance(out, str)  # nooit crashen
        out = latex_to_text(",,,,,")
        assert out == ",,,,,"
        assert latex_to_text("") == ""
        assert latex_to_text(None) == ""


# ---------------------------------------------------------------------------
# Fase 2.4 — gerichte segment-bewerking (chips)
# ---------------------------------------------------------------------------

from core.math_studio import set_block_segment_formula  # noqa: E402


class TestSegmentTargeting:
    def _two_formula_block(self):
        b = new_block("question", "Bereken.")
        update_block_segment_fields(b, {"prompt": [
            {"t": "text", "v": "Bereken "},
            {"t": "latex", "v": r"\alpha", "mathjson": {"a": 1}},
            {"t": "text", "v": " en "},
            {"t": "latex", "v": r"x^{2}", "mathjson": {"k": 1}},
            {"t": "text", "v": " klaar"}]})
        return b

    def test_replace_specific_segment_only(self):
        b = self._two_formula_block()
        segs = field_segments(b, "prompt")
        idx = [i for i, s in enumerate(segs) if s.get("v") == r"x^{2}"][0]
        assert set_block_segment_formula(b, "prompt", idx, r"y^{3}",
                                         {"n": 9})
        segs2 = field_segments(b, "prompt")
        assert segs2[idx]["v"] == r"y^{3}"
        assert segs2[idx]["mathjson"] == {"n": 9}
        # andere segmenten identiek
        for i, s in enumerate(segs):
            if i != idx:
                assert segs2[i] == s

    def test_remove_segment_on_empty_latex(self):
        b = self._two_formula_block()
        segs = field_segments(b, "prompt")
        idx = [i for i, s in enumerate(segs) if s.get("v") == r"x^{2}"][0]
        assert set_block_segment_formula(b, "prompt", idx, "")
        segs2 = field_segments(b, "prompt")
        assert len(segs2) == len(segs) - 1
        assert all(s.get("v") != r"x^{2}" for s in segs2)

    def test_stale_mathjson_dropped_on_edit(self):
        b = self._two_formula_block()
        segs = field_segments(b, "prompt")
        idx = [i for i, s in enumerate(segs) if s.get("v") == r"x^{2}"][0]
        set_block_segment_formula(b, "prompt", idx, r"z")
        assert "mathjson" not in field_segments(b, "prompt")[idx]

    def test_invalid_index_and_type_rejected(self):
        b = self._two_formula_block()
        segs = field_segments(b, "prompt")
        text_idx = [i for i, s in enumerate(segs)
                    if s.get("t") == "text"][0]
        assert not set_block_segment_formula(b, "prompt", text_idx, "q")
        assert not set_block_segment_formula(b, "prompt", 999, "q")
        assert not set_block_segment_formula(b, "prompt", -1, "q")
        assert not set_block_segment_formula(b, "bogus", 0, "q")

    def test_no_change_returns_false(self):
        b = self._two_formula_block()
        segs = field_segments(b, "prompt")
        idx = [i for i, s in enumerate(segs) if s.get("v") == r"\alpha"][0]
        assert not set_block_segment_formula(
            b, "prompt", idx, r"\alpha", {"a": 1})


# ---------------------------------------------------------------------------
# Fase 2.4 — export/bridge: geen interne tokens, leesbare weergave
# ---------------------------------------------------------------------------


class TestExportHygiene:
    def test_whiteboard_items_no_tokens_readable(self):
        from core.whiteboard_bridge import document_to_items
        b = new_block("question", "p")
        update_block_segment_fields(b, {"prompt": [
            {"t": "text", "v": "Bereken "},
            {"t": "latex", "v": r"\frac{a}{b}"},
            {"t": "text", "v": " en "},
            {"t": "latex", "v": r"x^{2}"},
            {"t": "text", "v": " klaar"}]})
        doc = {"title": "T", "blocks": [b]}
        items = document_to_items(doc)
        blob = json.dumps(items, ensure_ascii=False)
        assert "⟦" not in blob and "⟧" not in blob
        # gemengd veld → displaytekst, niet rauwe LaTeX
        texts = [i.get("text") for i in items if i.get("kind") == "text"]
        joined = " ".join(t for t in texts if t)
        assert "(a)/(b)" in joined and "x²" in joined
        assert "\\frac" not in joined

    def test_pure_latex_still_formula_item(self):
        from core.whiteboard_bridge import document_to_items
        b = new_block("question", "p")
        set_block_formula(b, "prompt", r"x^{2}", replace=True)
        items = document_to_items({"title": "T", "blocks": [b]})
        assert any(i.get("kind") == "formula"
                   and i.get("latex") == r"x^{2}" for i in items)
