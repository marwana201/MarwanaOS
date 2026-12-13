"""B6-MS4 — Math Studio → Whiteboard document roundtrip contract.

Test de ÉCHTE overdracht ``core.whiteboard_bridge.document_to_items`` /
``algebra_result_to_items`` plus de UI-wiring ``send_to_whiteboard`` /
``send_algebra_to_whiteboard`` (Increment 3.5: preview → bevestiging →
``math_whiteboard_transfer.deliver`` op de IPC-grens gemockt) en het
``/__wb_lesson``-contract via ``core.math_whiteboard_transfer``.

Contract (document → neutrale items in pagina-coördinaten):
- title/subtitle → text-items
- text → text; question/graph/geometry/stats → genummerde tekst
- hint → "Hint:"-label; steps → "Uitwerking:"-label; onbekende types
  → zichtbare type-label, nooit stil weggelaten
- enkelse latex-segment → formula-item; gemengd → platte displaytekst
- graph → function-item + label; figure → polygon/triangle/circle/
  segment-items + caption (onbekende figure → caption, niet stil)
- include_answers → Antwoord/Uitleg + answer.steps-regels
- brondocument wordt nooit gemuteerd; deterministisch; geen duplicaten
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_roundtrip_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import math_studio as ms  # noqa: E402
from core.whiteboard_bridge import (  # noqa: E402
    algebra_result_to_items, document_to_items)

KNOWN_KINDS = {"text", "formula", "expressie", "function", "segment",
               "circle", "triangle", "polygon", "ellipse"}


def _doc(blocks, title="Toets", subtitle=""):
    return {"title": title, "subtitle": subtitle, "blocks": blocks}


def _blk(kind, prompt="", answer="", explanation="", **kw):
    return ms.new_block(kind, prompt, answer=answer,
                        explanation=explanation, **kw)


def _texts(items):
    return [i.get("text", "") for i in items if i.get("kind") == "text"]


def _kinds(items):
    return [i.get("kind") for i in items]


# ---------------------------------------------------------------------------
# A. Basale overdracht
# ---------------------------------------------------------------------------

class TestBasaleOverdracht:
    def test_single_text_block(self):
        items = document_to_items(_doc([_blk("text", "Lesstof-herhaling")]))
        assert items[0]["kind"] == "text" and items[0]["text"] == "Toets"
        assert any(t == "Lesstof-herhaling" for t in _texts(items))

    def test_mixed_block_types_all_present(self):
        doc = _doc([
            _blk("text", "Introductie"),
            _blk("question", "Wat is 2 + 2?", answer="4"),
            _blk("hint", "Denk aan de tabel"),
            _blk("steps", "Eerst vereenvoudigen"),
        ])
        items = document_to_items(doc)
        joined = "\n".join(_texts(items))
        for needle in ("Introductie", "Wat is 2 + 2?", "Denk aan de tabel",
                       "Eerst vereenvoudigen"):
            assert needle in joined
        # hint/steps zijn geen genummerde vragen
        assert "1. Wat is 2 + 2?" in joined
        assert "Hint: Denk aan de tabel" in joined
        assert "Uitwerking: Eerst vereenvoudigen" in joined

    def test_empty_document(self):
        # lege doc → alleen de fallback-titel, geen crash
        items = document_to_items({"title": "", "blocks": []})
        assert items == [{"kind": "text", "x": 0.0, "y": 0.0,
                          "text": "Werkblad", "size": 24.0,
                          "color": "#EAF3F8"}]

    def test_empty_and_partial_blocks(self):
        doc = _doc([
            {},                                  # geen type/content
            {"type": "question"},                # type maar geen content
            _blk("question", ""),                # lege prompt
            _blk("question", "Echte vraag", points=3),
        ])
        items = document_to_items(doc)
        joined = "\n".join(_texts(items))
        assert "Echte vraag" in joined
        assert "(3 pt)" in joined

    def test_non_dict_blocks_skipped(self):
        doc = _doc([42, "tekst", None, _blk("text", "Echte tekst")])
        items = document_to_items(doc)
        assert "Echte tekst" in _texts(items)
        assert len(items) == 2  # titel + tekstblok


# ---------------------------------------------------------------------------
# B. Wiskundige inhoud
# ---------------------------------------------------------------------------

class TestWiskundigeInhoud:
    def _latex_block(self, latex, fmt="inline"):
        b = _blk("question", "p")
        ms.update_block_segment_fields(
            b, {"prompt": [{"t": "latex", "v": latex, "format": fmt}]})
        return b

    def test_pure_latex_inline_becomes_formula(self):
        items = document_to_items(_doc([self._latex_block(r"\frac{a}{b}")]))
        assert any(i["kind"] == "formula" and i["latex"] == r"\frac{a}{b}"
                   for i in items)

    def test_pure_latex_display_becomes_formula(self):
        items = document_to_items(_doc([self._latex_block(
            r"\int_0^1 x\,dx", fmt="display")]))
        assert any(i["kind"] == "formula"
                   and i["latex"] == r"\int_0^1 x\,dx" for i in items)

    def test_mixed_segments_flat_readable_text(self):
        b = _blk("question", "p")
        ms.update_block_segment_fields(b, {"prompt": [
            {"t": "text", "v": "Bereken "},
            {"t": "latex", "v": r"\frac{a}{b}"},
            {"t": "text", "v": " plus "},
            {"t": "expr", "v": "x^2+1"},
            {"t": "ref", "v": "zie figuur 2"},
            {"t": "text", "v": " klaar"}]})
        items = document_to_items(_doc([b]))
        joined = "\n".join(_texts(items))
        assert "x^2+1" in joined and "zie figuur 2" in joined
        assert "⟦" not in joined and "\\frac" not in joined
        # gemengd veld → géén formula-item voor de prompt
        assert not any(i["kind"] == "formula" for i in items)

    def test_answers_only_with_flag(self):
        b = _blk("question", "Wat is 3 × 4?", answer="12",
                 explanation="3 groepen van 4")
        without = document_to_items(_doc([b]))
        assert not any("Antwoord" in t for t in _texts(without))
        with_ans = document_to_items(_doc([b]), include_answers=True)
        joined = "\n".join(_texts(with_ans))
        assert "Antwoord: 12" in joined
        assert "Uitleg: 3 groepen van 4" in joined

    def test_answer_steps_transferred(self):
        b = _blk("question", "Los op: 2x + 3 = 7")
        b["answer"] = {
            "steps": [
                {"expr": "2x = 4", "explanation": "3 naar rechts",
                 "verified_by": "manual"},
                {"expr": "x = 2", "explanation": "deel door 2",
                 "verified_by": "manual"}],
            "accepted_forms": [],
        }
        items = document_to_items(_doc([b]), include_answers=True)
        joined = "\n".join(_texts(items))
        assert "2x = 4" in joined and "3 naar rechts" in joined
        assert "x = 2" in joined and "deel door 2" in joined
        # zonder flag: geen uitwerking
        without = document_to_items(_doc([b]))
        assert "2x = 4" not in "\n".join(_texts(without))

    def test_answer_only_block_shown_with_flag(self):
        # blok zonder prompt maar mét answer → met flag wél zichtbaar
        b = {"type": "question",
             "answer": {"final": {"format": "inline", "segments": [
                 {"t": "text", "v": "42"}]},
                 "steps": [], "accepted_forms": []}}
        without = document_to_items(_doc([b]))
        assert "Antwoord" not in "\n".join(_texts(without))
        with_ans = document_to_items(_doc([b]), include_answers=True)
        assert "Antwoord: 42" in "\n".join(_texts(with_ans))

    def test_graph_block_function_item(self):
        b = _blk("graph", "Schets de lijn", slope=2, intercept=1)
        items = document_to_items(_doc([b]))
        funcs = [i for i in items if i["kind"] == "function"]
        assert funcs and funcs[0]["expr"] == "2*x+(1)"
        assert funcs[0]["label"] == "y = 2x + 1"
        assert any(i["kind"] == "formula" and "y = 2x" in i["latex"]
                   for i in items)

    def test_graph_defaults_and_bad_values(self):
        # ontbrekende slope/intercept → defaults, geen crash
        items = document_to_items(_doc([_blk("graph", "lijn")]))
        assert any(i["kind"] == "function" for i in items)
        # ongeldige waarde → geen crash, andere blokken blijven staan
        bad = _blk("graph", "kapot", slope="abc")
        good = _blk("text", "Na de grafiek")
        items = document_to_items(_doc([bad, good]))
        assert "Na de grafiek" in _texts(items)

    def test_figures_drawn_with_caption(self):
        for figure, want in (("rectangle", "polygon"),
                             ("triangle", "triangle"),
                             ("circle", "circle"),
                             ("cuboid", "polygon")):
            b = _blk("geometry", "Figuurvraag", figure=figure)
            items = document_to_items(_doc([b]))
            assert any(i["kind"] == want for i in items), figure
            assert any(f"Figuur: {figure}" in t for t in _texts(items))

    def test_unknown_figure_visible_not_silent(self):
        b = _blk("geometry", "Figuurvraag", figure="pentagon")
        items = document_to_items(_doc([b]))
        # geen pentagon-object bestaat → maar de figuur-vermelding is
        # wél zichtbaar als caption, niet stil weggelaten
        assert any("Figuur: pentagon" in t for t in _texts(items))

    def test_unknown_block_type_visible(self):
        b = {"type": "video", "content": {"format": "inline",
               "segments": [{"t": "text", "v": "Bekijk de film"}]}}
        items = document_to_items(_doc([b]))
        joined = "\n".join(_texts(items))
        assert "Bekijk de film" in joined
        assert "Video" in joined  # type-label maaktUnsupported zichtbaar


# ---------------------------------------------------------------------------
# C. Integriteit
# ---------------------------------------------------------------------------

class TestIntegriteit:
    def test_order_preserved(self):
        doc = _doc([
            _blk("text", "EERST"),
            _blk("question", "TWEEDE"),
            _blk("hint", "DERDE"),
            _blk("text", "VIERDE"),
        ])
        items = document_to_items(doc)
        joined = "\n".join(_texts(items))
        pos = [joined.index(s) for s in ("EERST", "TWEEDE", "DERDE", "VIERDE")]
        assert pos == sorted(pos)

    def test_formula_latex_exact(self):
        b = _blk("question", "p")
        ms.set_block_formula(b, "prompt", r"\sqrt{x^2+1}", replace=True)
        items = document_to_items(_doc([b]))
        f = [i for i in items if i["kind"] == "formula"]
        assert f and f[0]["latex"] == r"\sqrt{x^2+1}"

    def test_deterministic_no_duplicates(self):
        doc = _doc([_blk("question", "Vraag", answer="9"),
                    _blk("graph", "Grafiek", slope=-1, intercept=2)])
        a = document_to_items(doc, include_answers=True)
        b = document_to_items(doc, include_answers=True)
        assert a == b
        # herhaalde overdracht = zelfde items, geen impliciete dedup/slijtage
        assert len(a) == len(b) > 0

    def test_source_document_not_mutated(self):
        doc = _doc([_blk("question", "Behoud mij", answer="1",
                         explanation="uitleg", points=5),
                    _blk("graph", "Lijn", slope=3, intercept=-2,
                         figure="rectangle")])
        doc["custom_field"] = {"keep": True}
        before = copy.deepcopy(doc)
        document_to_items(doc, include_answers=True)
        assert doc == before

    def test_unknown_document_fields_untouched(self):
        doc = _doc([_blk("text", "x")], title="T")
        doc["level"] = "Uitdaging"
        doc["curriculum"] = {"topic": "breuken"}
        doc["blocks"][0]["custom_meta"] = "behoud"
        before = copy.deepcopy(doc)
        document_to_items(doc)
        assert doc == before  # conversie is read-only

    def test_all_items_known_kinds(self):
        doc = _doc([_blk("question", "Q", answer="1"),
                    _blk("graph", "G", slope=1, intercept=0),
                    _blk("geometry", "F", figure="triangle")])
        items = document_to_items(doc, include_answers=True)
        assert items
        assert set(_kinds(items)) <= KNOWN_KINDS


# ---------------------------------------------------------------------------
# D. Foutafhandeling
# ---------------------------------------------------------------------------

class TestFoutafhandeling:
    @pytest.mark.parametrize("bad", [None, "tekst", 42, [], True])
    def test_non_dict_document_returns_empty(self, bad):
        assert document_to_items(bad) == []

    @pytest.mark.parametrize("bad_blocks", [None, "abc", 42, {"a": 1},
                                            True])
    def test_non_list_blocks_returns_title_only(self, bad_blocks):
        items = document_to_items({"title": "T", "blocks": bad_blocks})
        assert all(i["kind"] == "text" for i in items)

    def test_missing_fields_no_crash(self):
        doc = {"blocks": [{"type": "graph"}, {"type": "question"},
                          {"answer": {"steps": "geen-lijst"}}]}
        items = document_to_items(doc, include_answers=True)
        assert isinstance(items, list)

    def test_answer_steps_non_list_ignored(self):
        b = _blk("question", "Vraag")
        b["answer"] = {"steps": "kapot", "accepted_forms": []}
        items = document_to_items(_doc([b]), include_answers=True)
        assert isinstance(items, list)

    def test_algebra_result_to_items_robust(self):
        items = algebra_result_to_items(None)
        assert items and items[0]["kind"] == "text"
        assert "Algebra" in items[0]["text"]

    def test_algebra_result_real_engine(self):
        from core.algebra_engine import AlgebraEngine
        res = AlgebraEngine.solve_equation("2x+3=7")
        assert not res.error
        items = algebra_result_to_items(res)
        blob = json.dumps(items, ensure_ascii=False)
        assert "x" in blob  # oplossing/stappen aanwezig
        assert set(_kinds(items)) <= KNOWN_KINDS


# ---------------------------------------------------------------------------
# E. Bestaande integratie — echte wiring met gemockte IPC-grens
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def root(tk_root):
    yield tk_root


@pytest.fixture()
def studio(root):
    import customtkinter as ctk  # noqa: F401
    from apps.math_studio import MathStudio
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


@pytest.fixture(autouse=True)
def _no_autosave(monkeypatch):
    import apps.math_studio as ms_app
    monkeypatch.setattr(ms_app, "AUTOSAVE_MS", 3_600_000)


@pytest.fixture()
def captured_whiteboard(monkeypatch):
    """Mock de deliver_lesson-IPC-grens (Increment 3.5): de preview-dialoog
    wordt echt bevestigd, ``mwt.deliver`` legt spec+request_id vast."""
    calls = []
    import core.math_whiteboard_transfer as mwt

    def fake_deliver(spec, request_id=None, timeout=30.0):
        calls.append({"spec": spec, "request_id": request_id})
        return {"ok": True, "document_name": "WB Test",
                "object_count": sum(len(p.get("items", []))
                                    for p in spec.get("pages", [])),
                "request_id": request_id}

    monkeypatch.setattr(mwt, "deliver", fake_deliver)
    return calls


def _spec_items(call):
    """Alle items over alle pagina's van een Cheats-legte spec."""
    return [it for p in call["spec"]["pages"] for it in p["items"]]


def _confirm_wb(studio):
    """Klik 'VERSTUUR' in de openstaande preview-dialog."""
    import customtkinter as ctk

    def walk(w):
        for c in w.winfo_children():
            try:
                if isinstance(c, ctk.CTkButton) and \
                        str(c.cget("text")).strip().upper() == "VERSTUUR":
                    c.invoke()
                    return True
            except Exception:
                pass
            if walk(c):
                return True
        return False

    assert walk(studio.window), "preview-dialog niet gevonden"


def _wait_calls(calls, n=1, timeout=3.0):
    import time
    t0 = time.time()
    while time.time() - t0 < timeout:
        if len(calls) >= n:
            return
        time.sleep(0.02)
    raise AssertionError(f"deliver niet aangeroepen ({len(calls)} calls)")


class TestBestaandeIntegratie:
    def test_send_to_whiteboard_real_path(self, studio, captured_whiteboard):
        studio.document["title"] = "Integratie Toets"
        studio.document["blocks"] = [
            _blk("text", "Starttekst"),
            _blk("question", "Bereken 5 + 5", answer="10"),
            _blk("graph", "Lijn", slope=1, intercept=0),
        ]
        before = copy.deepcopy(studio.document)
        studio.send_to_whiteboard()
        _confirm_wb(studio)
        _wait_calls(captured_whiteboard)
        call = captured_whiteboard[0]
        assert call["spec"]["spec_version"] == "1.0"
        assert call["request_id"] and call["request_id"].startswith("ms-")
        items = _spec_items(call)
        assert items and set(_kinds(items)) <= KNOWN_KINDS
        joined = "\n".join(_texts(items))
        assert "Integratie Toets" in joined and "Bereken 5 + 5" in joined
        # overdracht muteert het brondocument niet
        assert studio.document == before
        assert "Whiteboard" in studio.status.cget("text")

    def test_send_to_whiteboard_respects_answers_flag(
            self, studio, captured_whiteboard):
        studio.document["blocks"] = [
            _blk("question", "Antwoordvraag", answer="GEHEIM")]
        studio.answers_var.set(False)
        studio.send_to_whiteboard()
        _confirm_wb(studio)
        _wait_calls(captured_whiteboard, 1)
        items = _spec_items(captured_whiteboard[-1])
        assert "GEHEIM" not in "\n".join(_texts(items))
        studio.answers_var.set(True)
        studio.send_to_whiteboard()
        _confirm_wb(studio)
        _wait_calls(captured_whiteboard, 2)
        items = _spec_items(captured_whiteboard[-1])
        assert "GEHEIM" in "\n".join(_texts(items))

    def test_wb_preview_cancel_sends_nothing(
            self, studio, captured_whiteboard):
        """Annuleren in de preview mag niets deliveren (spec 2.3)."""
        studio.document["blocks"] = [_blk("text", "Blijft home")]
        studio.send_to_whiteboard()
        import customtkinter as ctk

        def find_cancel(w):
            for c in w.winfo_children():
                try:
                    if isinstance(c, ctk.CTkButton) and \
                            str(c.cget("text")).strip().upper() \
                            == "ANNULEREN":
                        c.invoke()
                        return True
                except Exception:
                    pass
                if find_cancel(c):
                    return True
            return False

        assert find_cancel(studio.window), "preview-dialog niet gevonden"
        import time
        time.sleep(0.2)
        assert captured_whiteboard == []

    def test_send_to_whiteboard_empty_document_no_send(
            self, studio, captured_whiteboard):
        studio.document["blocks"] = []
        studio.send_to_whiteboard()
        assert captured_whiteboard == []
        assert "Voeg eerst" in studio.status.cget("text")

    def test_send_single_block_to_whiteboard(
            self, studio, captured_whiteboard):
        studio.document["blocks"] = [
            _blk("text", "Niet meekomen"),
            _blk("question", "Alleen deze", answer="1"),
        ]
        target = studio.document["blocks"][1]
        studio.send_to_whiteboard(block=target)
        _confirm_wb(studio)
        _wait_calls(captured_whiteboard)
        items = _spec_items(captured_whiteboard[0])
        joined = "\n".join(_texts(items))
        assert "Alleen deze" in joined
        assert "Niet meekomen" not in joined

    def test_send_to_whiteboard_failure_keeps_document(
            self, studio, captured_whiteboard, monkeypatch):
        studio.document["blocks"] = [_blk("text", "Blijft")]
        import core.whiteboard_bridge as wb_bridge
        monkeypatch.setattr(wb_bridge, "document_to_items",
                            lambda *a, **k: (_ for _ in ()).throw(
                                RuntimeError("ipc kapot")))
        errors = []
        import tkinter.messagebox as tk_mb
        monkeypatch.setattr(tk_mb, "showerror",
                            lambda *a, **k: errors.append(a))
        before = copy.deepcopy(studio.document)
        studio.send_to_whiteboard()
        assert errors, "foutpad moet dialog tonen"
        assert studio.document == before  # document onaangeroerd

    def test_send_algebra_to_whiteboard_real(self, studio,
                                             captured_whiteboard,
                                             monkeypatch):
        block = _blk("question", "2x + 3 = 7")
        monkeypatch.setattr(studio, "_selected_block",
                            lambda: block)
        studio.send_algebra_to_whiteboard()
        _confirm_wb(studio)
        _wait_calls(captured_whiteboard)
        assert captured_whiteboard, "algebra-pad moet deliver raken"
        items = _spec_items(captured_whiteboard[0])
        assert items and set(_kinds(items)) <= KNOWN_KINDS
        blob = json.dumps(items, ensure_ascii=False)
        assert "Algebra" in blob
        assert "Whiteboard" in studio.status.cget("text")

    def test_post_items_payload_shape(self, monkeypatch):
        """/__wb_insert krijgt de items als JSON-array-body."""
        import apps.whiteboard as wb
        seen = {}

        class _Resp:
            def read(self):
                return b"ok"

        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            seen["body"] = json.loads(req.data.decode("utf-8"))
            return _Resp()

        monkeypatch.setattr(wb.urllib.request, "urlopen", fake_urlopen)
        wb._post_items(4321, [{"kind": "text", "x": 0, "y": 0,
                               "text": "hallo"}])
        assert seen["url"] == "http://127.0.0.1:4321/__wb_insert"
        assert seen["body"] == [{"kind": "text", "x": 0, "y": 0,
                                 "text": "hallo"}]
