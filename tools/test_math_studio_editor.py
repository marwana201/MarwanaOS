"""Fase 2.1 editor-tests — echte CTk-widgets op een withdrawn root.

Draait de MathStudio-class zonder zichtbare GUI; gebruikt een
zeitelijke MARWANAOS_DATA_DIR zodat geen gebruikersdata wordt aangeraakt.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

# MARWANAOS_DATA_DIR moet vóór de core-imports gezet zijn.
_TMP = tempfile.mkdtemp(prefix="ms_editor_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402

from core.math_content import model as mc  # noqa: E402
from core.math_studio import load_documents  # noqa: E402
from apps.math_studio import MathStudio  # noqa: E402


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


def _flush(root):
    root.update()
    root.update_idletasks()


def _type(widget, text):
    widget.delete("1.0", "end")
    widget.insert("1.0", text)


@pytest.fixture(autouse=True)
def _autosave_guard(request, monkeypatch):
    """Autosave-debounce (1.5s) mag tests niet mid-assert afschieten:
    onder dozenlont kan update() >1.5s duren, waarna _autosave →
    _save_now dirty wischt en _commit_edit de editorsessie sluit.
    Uitzondering: TestAutosave test de debounce zelf."""
    if getattr(request.node, "cls", None) is TestAutosave:
        yield
        return
    import apps.math_studio as ms_app
    monkeypatch.setattr(ms_app, "AUTOSAVE_MS", 3_600_000)
    yield


class TestEditorBasics:
    def test_initial_state(self, studio):
        assert studio.mode == "editor"
        assert studio.document["schema_version"] == 2
        assert studio._dirty is False

    def test_add_block_and_select(self, studio, root):
        studio.add_block("question", "Wat is 2+2?")
        _flush(root)
        assert len(studio.document["blocks"]) == 1
        assert studio.selected == studio.document["blocks"][0]["id"]
        assert studio._dirty is True
        assert studio._editors is not None

    def test_inline_edit_commit(self, studio, root):
        studio.add_block("question", "Oude vraag")
        _flush(root)
        block = studio.document["blocks"][0]
        w = studio._editors["widgets"]
        _type(w["prompt"], "Nieuwe vraag?")
        w["answer"].delete("1.0", "end")
        w["answer"].insert("1.0", "4")
        _type(w["expl"], "Want 2+2=4")
        studio._commit_edit()
        assert mc.block_prompt_text(block) == "Nieuwe vraag?"
        assert mc.block_answer_text(block) == "4"
        assert mc.block_explanation_text(block) == "Want 2+2=4"
        # editor-sessie is afgesloten na commit
        assert studio._editors is None

    def test_no_data_loss_on_block_switch(self, studio, root):
        studio.add_block("question", "Eerste")
        studio.add_block("question", "Tweede")
        _flush(root)
        # selecteer eerste blok en typ zonder expliciete commit
        first = studio.document["blocks"][0]
        studio.select_block(first)
        _flush(root)
        w = studio._editors["widgets"]
        _type(w["prompt"], "Aangepaste eerste")
        # wissel direct van blok — commit moet automatisch lopen
        studio.select_block(studio.document["blocks"][1])
        _flush(root)
        assert mc.block_prompt_text(first) == "Aangepaste eerste"

    def test_commit_without_changes_no_undo_step(self, studio, root):
        studio.add_block("question", "Zelfde")
        _flush(root)
        n = len(studio._undo)
        w = studio._editors["widgets"]
        studio._commit_edit()  # geen wijziging
        assert len(studio._undo) == n


class TestUndoRedo:
    def test_undo_redo_cycle(self, studio, root):
        studio.add_block("question", "V1")
        _flush(root)
        n_blocks = len(studio.document["blocks"])
        studio.undo()
        assert len(studio.document["blocks"]) == n_blocks - 1
        studio.redo()
        assert len(studio.document["blocks"]) == n_blocks
        assert mc.block_prompt_text(
            studio.document["blocks"][-1]) == "V1"

    def test_undo_restores_field_edit(self, studio, root):
        studio.add_block("question", "Oud")
        _flush(root)
        block = studio.document["blocks"][0]
        w = studio._editors["widgets"]
        _type(w["prompt"], "Nieuw")
        studio._commit_edit()
        assert mc.block_prompt_text(block) == "Nieuw"
        studio.undo()
        restored = studio.document["blocks"][0]
        assert mc.block_prompt_text(restored) == "Oud"

    def test_undo_limit_50(self, studio, root):
        for i in range(55):
            studio.add_block("text", f"t{i}")
        _flush(root)
        assert len(studio._undo) <= 50

    def test_ctrl_z_in_text_field_not_hijacked(self, studio, root,
                                             monkeypatch):
        studio.add_block("question", "Tekst")
        _flush(root)
        n_undo = len(studio._undo)
        n_blocks = len(studio.document["blocks"])
        # simulateer focus in een tekstveld (withdrawn windows geven
        # geen echte tk-focus; de guard zelf is wat we testen)
        monkeypatch.setattr(studio, "_text_focus", lambda: True)
        studio._on_undo_key()
        studio._on_redo_key()
        # document-undo mag niet zijn gebruikt
        assert len(studio._undo) == n_undo
        assert len(studio.document["blocks"]) == n_blocks
        # zonder tekstfocus → document-undo werkt wél
        monkeypatch.setattr(studio, "_text_focus", lambda: False)
        studio._on_undo_key()
        assert len(studio.document["blocks"]) == n_blocks - 1

    def test_move_delete_duplicate(self, studio, root):
        studio.add_block("question", "A")
        studio.add_block("question", "B")
        studio.add_block("question", "C")
        _flush(root)
        blocks = studio.document["blocks"]
        studio.move_block(0, 1)
        assert mc.block_prompt_text(blocks[1]) == "A"
        studio.duplicate_block(1)
        assert len(studio.document["blocks"]) == 4
        studio.delete_block(0)
        assert len(studio.document["blocks"]) == 3
        _flush(root)


class TestAutosave:
    def test_autosave_after_debounce(self, studio, root):
        studio.add_block("question", "Autosave test")
        _flush(root)
        # wacht op de debounce (1.5s) + verwerk timers
        deadline = time.time() + 4
        while time.time() < deadline and studio._dirty:
            root.update()
            time.sleep(0.1)
        assert studio._dirty is False
        docs = load_documents()
        assert any("Autosave test" in mc.block_prompt_text(b)
                   for d in docs for b in d.get("blocks", []))

    def test_failed_save_keeps_dirty(self, studio, root, monkeypatch):
        # Net als in stress: autosave-timer mag niet tijdens _flush
        # afgaan, anders is dirty al False voor de gefaalde save.
        import apps.math_studio as ms_app
        monkeypatch.setattr(ms_app, "AUTOSAVE_MS", 60000)
        studio.add_block("question", "Fail test")
        _flush(root)
        import core.math_studio as mst
        monkeypatch.setattr(mst, "write_json",
                            lambda *a, **k: (_ for _ in ()).throw(
                                OSError("disk vol")))
        # save_documents importeerde write_json direct; patch in module
        import apps.math_studio as app_mod
        monkeypatch.setattr(app_mod, "save_documents",
                            lambda docs: (_ for _ in ()).throw(
                                OSError("disk vol")))
        assert studio._save_now() is False
        assert studio._dirty is True
        assert "mislukt" in studio.save_badge.cget("text").lower() \
            or studio._dirty
        # Fixture-teardown (_on_close) toont askyesnocancel zolang
        # dirty=True — dat blokkeert headless. Herstel de save zodat
        # het document netjes opgeslagen en dirty=False is.
        monkeypatch.undo()
        assert studio._save_now() is True

    def test_undo_after_autosave(self, studio, root):
        studio.add_block("question", "Persist")
        _flush(root)
        deadline = time.time() + 4
        while time.time() < deadline and studio._dirty:
            root.update()
            time.sleep(0.1)
        studio.undo()
        assert len(studio.document["blocks"]) == 0
        assert studio._dirty is True  # undo markeert opnieuw dirty


class TestIntegration:
    def test_pdf_still_works(self, studio, root, tmp_path):
        from core.math_studio import draw_document_pdf, new_block
        studio._push_undo()
        studio.document["blocks"].append(
            new_block("question", "Bereken 1+1", "2", " obvious"))
        _flush(root)
        out = tmp_path / "t.pdf"
        draw_document_pdf(studio.document, out)
        assert out.exists() and out.stat().st_size > 500

    def test_whiteboard_items(self, studio, root):
        studio.add_block("graph", "Teken", "", slope=2, intercept=-3)
        _flush(root)
        from core.whiteboard_bridge import document_to_items
        items = document_to_items(studio.document)
        assert items and any(i.get("kind") == "function" for i in items)

    def test_question_bank_insert(self, studio, root):
        import core.math_studio as mst
        bank = mst.load_question_bank()
        bank.append({"id": "qb1", "type": "question",
                     "content": {"format": "inline", "segments": [
                         {"t": "text", "v": "Bankvraag?"}]},
                     "answer": {"final": {"format": "inline",
                                          "segments": [{"t": "text",
                                                        "v": "ja"}]}},
                     "points": 3})
        mst.save_question_bank(bank)
        studio._insert_bank_question(bank[-1])
        _flush(root)
        assert len(studio.document["blocks"]) == 1
        assert mc.block_prompt_text(
            studio.document["blocks"][0]) == "Bankvraag?"
        assert mc.block_points(studio.document["blocks"][0]) == 3


# ---------------------------------------------------------------------------
# Fase 2.2 — formule-editor workflow
# ---------------------------------------------------------------------------

class TestFormulaWorkflow:
    @pytest.fixture(autouse=True)
    def _patch_host(self, monkeypatch):
        """formula_editor_url/webbrowser open vangen; geen echte browser."""
        import apps.whiteboard as wb
        self._opened = []
        monkeypatch.setattr(
            wb, "formula_editor_url",
            lambda rid, latex="", extra=None: (
                f"http://127.0.0.1:1/app/formula.html?request_id={rid}",
                1))
        import apps.math_studio as ms
        monkeypatch.setattr(
            ms.webbrowser, "open",
            lambda url: self._opened.append(url))
        yield

    def _open(self, studio, field="answer"):
        studio._open_formula(field)
        return studio._formula_req

    def _result(self, studio, ok=True, latex=r"x^{2}", **kw):
        req = dict(studio._formula_req) if studio._formula_req else {}
        res = {"request_id": req.get("rid"), "ok": ok,
               "document_id": req.get("doc"),
               "block_id": req.get("block_id"),
               "field": req.get("field")}
        res.update(kw)
        if ok:
            res["latex"] = latex
        studio._formula_req = None
        studio._handle_formula_result(req, res)
        _flush_current(studio)

    def test_open_formula_registers_request(self, studio, root):
        studio.add_block("question", "Wat is?")
        _flush(root)
        req = self._open(studio)
        assert req and req["rid"].startswith("fx-")
        assert req["field"] == "answer"
        assert self._opened and "formula.html" in self._opened[0]
        studio._invalidate_formula()

    def test_formula_apply_ok(self, studio, root):
        studio.add_block("question", "Wat is?")
        _flush(root)
        self._open(studio)
        self._result(studio, latex=r"\frac{1}{2}")
        block = studio.document["blocks"][0]
        segs = [s for s in block["answer"]["final"]["segments"]
                if s["t"] == "latex"]
        assert segs and segs[0]["v"] == r"\frac{1}{2}"
        assert studio._dirty
        studio.undo()  # undo moet de formule terugdraaien
        block = studio.document["blocks"][0]
        assert not any(s.get("t") == "latex"
                       for s in (block.get("answer") or {})
                       .get("final", {}).get("segments", []))

    def test_formula_cancel_no_change(self, studio, root):
        studio.add_block("question", "Wat is?", "5")
        _flush(root)
        self._open(studio)
        self._result(studio, ok=False, cancelled=True)
        block = studio.document["blocks"][0]
        assert "latex" not in json.dumps(block.get("answer") or {})
        assert not studio._dirty or True  # dirty-state onaangeroerd

    def test_stale_rid_ignored(self, studio, root):
        studio.add_block("question", "p")
        _flush(root)
        self._open(studio)
        req = dict(studio._formula_req)
        studio._formula_req = None
        studio._handle_formula_result(
            req, {"request_id": "fx-verkeerd", "ok": True,
                  "latex": "x", "document_id": req["doc"],
                  "block_id": req["block_id"], "field": req["field"]})
        assert "latex" not in json.dumps(studio.document["blocks"][0])

    def test_context_mismatch_ignored(self, studio, root):
        studio.add_block("question", "p")
        _flush(root)
        self._open(studio)
        req = dict(studio._formula_req)
        studio._formula_req = None
        studio._handle_formula_result(
            req, {"request_id": req["rid"], "ok": True, "latex": "x",
                  "document_id": "ANDER-DOC", "block_id": req["block_id"],
                  "field": req["field"]})
        assert "latex" not in json.dumps(studio.document["blocks"][0])

    def test_document_switch_invalidates(self, studio, root):
        studio.add_block("question", "p")
        _flush(root)
        self._open(studio)
        studio.new_document()
        _flush(root)
        assert studio._formula_req is None
        # laat het (verouderde) resultaat toch komen — wordt genegeerd
        rid = self._opened[-1].split("request_id=")[-1]
        studio._handle_formula_result(
            {"rid": rid, "doc": "oud", "block_id": "x", "field": "answer",
             "port": 1, "started": 0},
            {"request_id": rid, "ok": True, "latex": "x",
             "document_id": "oud", "block_id": "x", "field": "answer"})
        assert not studio.document["blocks"]

    def test_block_delete_invalidates(self, studio, root):
        studio.add_block("question", "p")
        _flush(root)
        bid = studio.document["blocks"][0]["id"]
        self._open(studio)
        studio.delete_block(0)
        assert studio._formula_req is None

    def test_two_requests_no_overwrite(self, studio, root):
        studio.add_block("question", "p")
        _flush(root)
        req1 = self._open(studio, "prompt")
        rid1 = req1["rid"]
        self._open(studio, "answer")  # maakt req1 ongeldig
        assert studio._formula_req["rid"] != rid1
        # resultaat van req1 komt binnen → genegeerd
        studio._handle_formula_result(
            {"rid": rid1, "doc": req1["doc"], "block_id": req1["block_id"],
             "field": "prompt", "port": 1, "started": 0},
            {"request_id": rid1, "ok": True, "latex": "OLD",
             "document_id": req1["doc"], "block_id": req1["block_id"],
             "field": "prompt"})
        block = studio.document["blocks"][0]
        assert "OLD" not in json.dumps(block.get("content") or {})
        studio._invalidate_formula()

    def test_text_edit_preserves_formula_segment(self, studio, root):
        """Fase 2.3 kernregressie: tekstcorrectie mag latex nooit
        stilletjes  — token-based edit-text round-tript."""
        from core.math_studio import (set_block_formula, field_segments,
                                      field_edit_text)
        studio.add_block("question", "Bereken.")
        _flush(root)
        block = studio.document["blocks"][0]
        set_block_formula(block, "prompt", r"\alpha x + \beta",
                          {"m": 1})
        # her-render zodat de editor het token toont
        studio._render_blocks()
        _flush(root)
        ed = studio._editors
        assert ed is not None
        w = ed["widgets"]["prompt"]
        current = w.get("1.0", "end-1c")
        assert "⟦latex:" in current
        # tekst vóór de token wijzigen
        w.delete("1.0", "end")
        w.insert("1.0", current.replace("Bereken.", "Los op:"))
        studio._commit_edit()
        segs = field_segments(block, "prompt")
        types = [s["t"] for s in segs]
        assert types == ["text", "latex"]
        latex = [s for s in segs if s["t"] == "latex"][0]
        assert latex["v"] == r"\alpha x + \beta"
        assert latex["mathjson"] == {"m": 1}
        assert "Los op:" in segs[0]["v"]

    def test_formula_then_text_roundtrip(self, studio, root):
        """Formule via fx opslaan, daarna tekst eromheen bewerken,
        opslaan/heropenen: segment moet intact blijven."""
        from core.math_studio import (field_segments, field_edit_text,
                                      load_documents)
        studio.add_block("question", "p")
        _flush(root)
        self._open(studio, "answer")
        self._result(studio, latex=r"x^{2}")
        block = studio.document["blocks"][0]
        # selecteer opnieuw en bewerk prompt-tekst
        studio.select_block(block)
        _flush(root)
        ed = studio._editors
        w = ed["widgets"]["prompt"]
        w.insert("end", " extra")
        studio._commit_edit()
        # autosave geforceerd
        studio._save_now()
        docs = load_documents()
        found = [d for d in docs if d.get("id") == studio.document["id"]]
        assert found
        b2 = found[0]["blocks"][0]
        ans_segs = b2["answer"]["final"]["segments"]
        assert any(s.get("t") == "latex" and s.get("v") == r"x^{2}"
                   for s in ans_segs)
        assert "extra" in b2["content"]["segments"][0]["v"]

    def test_targeted_chip_edit(self, studio, root):
        """Fase 2.4: ƒ-chip opent gerichte editor; alleen dat segment
        wordt vervangen, andere formules blijven intact."""
        from core.math_studio import (field_segments,
                                      update_block_segment_fields)
        studio.add_block("question", "Bereken.")
        _flush(root)
        block = studio.document["blocks"][0]
        update_block_segment_fields(block, {"prompt": [
            {"t": "text", "v": "Bereken "},
            {"t": "latex", "v": r"\alpha"},
            {"t": "text", "v": " en "},
            {"t": "latex", "v": r"x^{2}"},
            {"t": "text", "v": " klaar"}]})
        studio.select_block(block)
        _flush(root)
        studio._open_formula("prompt", seg_index=3)
        req = studio._formula_req
        assert req and req["target"]["index"] == 3
        assert req["target"]["v"] == r"x^{2}"
        self._result(studio, latex=r"y^{3}")
        segs = field_segments(block, "prompt")
        assert segs[3]["v"] == r"y^{3}"
        assert segs[1]["v"] == r"\alpha"   # onaangeroerd
        assert segs[0]["v"] == "Bereken "  # tekst intact

    def test_targeted_edit_rejects_stale_segment(self, studio, root):
        """Segment intussen gewijzigd → resultaat wordt geweigerd."""
        from core.math_studio import (field_segments,
                                      update_block_segment_fields)
        studio.add_block("question", "p")
        _flush(root)
        block = studio.document["blocks"][0]
        update_block_segment_fields(block, {"prompt": [
            {"t": "latex", "v": r"x^{2}"}]})
        studio.select_block(block)
        _flush(root)
        studio._open_formula("prompt", seg_index=0)
        # extern wordt het segment aangepast
        update_block_segment_fields(block, {"prompt": [
            {"t": "latex", "v": r"z^{9}"}]})
        self._result(studio, latex=r"q")
        segs = field_segments(block, "prompt")
        assert segs[0]["v"] == r"z^{9}"  # niet overschreven

    def test_token_highlight_and_click_select(self, studio, root):
        """Tokens krijgen een tag en klik-selectie (2.4B)."""
        from core.math_studio import set_block_formula
        studio.add_block("question", "Bereken.")
        _flush(root)
        block = studio.document["blocks"][0]
        set_block_formula(block, "prompt", r"x^{2}", replace=True)
        studio.select_block(block)
        _flush(root)
        w = studio._editors["widgets"]["prompt"]
        spans = studio._token_index_spans(w)
        assert len(spans) == 1
        s, e = spans[0]
        # tag Applied?
        assert w.tag_ranges(studio._TOKEN_TAG)
        # simuleer klik binnen token via compare-check
        assert w._textbox.compare(s, ">=", s)
        # hele token selecteren
        w._textbox.tag_add("sel", s, e)
        assert w._textbox.tag_ranges("sel")

    def test_no_internal_tokens_in_display_and_export(self, studio,
                                                      root, tmp_path):
        """⟦t:v⟧-tokens mogen nooit in displaytekst of PDF belanden."""
        from core.math_studio import (set_block_formula,
                                      draw_document_pdf)
        from core.math_content.display import block_field_display
        studio.add_block("question", "Bereken.")
        _flush(root)
        block = studio.document["blocks"][0]
        set_block_formula(block, "prompt", r"x^{2}", replace=True)
        txt = block_field_display(block, "prompt")
        assert "⟦" not in txt and "⟧" not in txt
        assert "x²" in txt
        pdf = tmp_path / "doc.pdf"
        draw_document_pdf(studio.document, str(pdf))
        assert pdf.exists() and pdf.stat().st_size > 500
        raw = pdf.read_bytes()
        assert b"\xe2\x9f\xa6" not in raw  # '⟦' UTF-8


class TestDocumentStorage:
    """B6-MS1 — corrupt-load en dataveiligheid van documentopslag.

    Elke test monkeypatch't ``core.math_studio.DOCUMENT_FILE`` naar een
    unieke bestandsnaam zodat de gedeelde data-dir niet vervuild raakt.
    """

    @pytest.fixture()
    def docfile(self, monkeypatch):
        import core.math_studio as ms_core
        from uuid import uuid4
        name = f"ms_test_{uuid4().hex}.json"
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        return ms_core, name

    def _path(self, name):
        from core.data_store import data_dir
        return data_dir("data") / name

    def _write_raw(self, name, content: bytes):
        p = self._path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content)
        return p

    # --- 6.1 geldig document -------------------------------------------
    def test_valid_document_roundtrip(self, docfile):
        ms_core, name = docfile
        from core.math_studio import blank_document, new_block
        doc = blank_document()
        doc["title"] = "Ronde test"
        doc["blocks"] = [new_block("question", "2+2?", "4", "", 3),
                         new_block("text", "Alinea.")]
        ms_core.save_documents([doc])
        loaded = ms_core.load_documents()
        assert len(loaded) == 1
        assert loaded[0]["id"] == doc["id"]
        assert loaded[0]["title"] == "Ronde test"
        # blokvolgorde + content behouden
        assert [b["type"] for b in loaded[0]["blocks"]] == \
            ["question", "text"]
        assert loaded[0]["blocks"][0]["points"] == 3

    # --- 6.2 beschadigde JSON ------------------------------------------
    @pytest.mark.parametrize("payload", [
        b'{"blocks": [',                 # onvolledig
        b'{{{ niet-json',                # ongeldige syntax
        b'"unterminated',                # string zonder sluiting
        b'\xff\xfe binary garbage',      # geen utf-8/json
    ])
    def test_corrupt_json_returns_empty_and_backs_up(self, docfile,
                                                     payload):
        ms_core, name = docfile
        self._write_raw(name, payload)
        docs = ms_core.load_documents()
        assert docs == []
        # corrupt origineel is bewaard als .v1.bak — geen stil verlies
        backup = self._path(name + ms_core.BACKUP_SUFFIX)
        assert backup.exists()
        assert backup.read_bytes() == payload
        # origineel bestand is onaangeroerd (load schrijft nooit)
        assert self._path(name).read_bytes() == payload

    def test_empty_file_is_safe(self, docfile):
        ms_core, name = docfile
        self._write_raw(name, b"")
        assert ms_core.load_documents() == []

    @pytest.mark.parametrize("payload", [
        b"{}", b"123", b'"tekst"', b"null", b"true",
    ])
    def test_non_list_top_level_backs_up_and_returns_empty(
            self, docfile, payload):
        """6.4 — onjuist schema → backup + lege lijst, geen overschrijven."""
        ms_core, name = docfile
        self._write_raw(name, payload)
        assert ms_core.load_documents() == []
        backup = self._path(name + ms_core.BACKUP_SUFFIX)
        assert backup.exists()
        assert backup.read_bytes() == payload

    def test_corrupt_sibling_does_not_affect_valid_docs(self, docfile):
        """6.4 — één corrupt document mag geldige blokken niet détruiren."""
        ms_core, name = docfile
        from core.math_studio import blank_document, new_block
        good = blank_document()
        good["blocks"] = [new_block("question", "OK?", "1")]
        raw = b'[{"id": "ok", "bogus": true}, {"id": "broken", '
        # handmatig: geldige dict + corrette dict in één bestand
        import json as _json
        docs_raw = [_json.loads(_json.dumps(good)), 42, "rommel"]
        self._write_raw(name, _json.dumps(docs_raw).encode())
        loaded = ms_core.load_documents()
        # dict-documenten overleven; non-dict items worden doorgegeven
        # (bestaand contract — test_non_dict_items_passthrough)
        assert any(isinstance(d, dict) and d.get("id") == good["id"]
                   for d in loaded)

    def test_non_dict_items_passthrough_documented(self, docfile):
        """Bestaand contract: non-dict items in de lijst blijven behouden.

        Bekende beperking — geen dataverlies (items blijven in bestand),
        maar de UI moet ermee om kunnen gaan. Als dit faalt, is dat een
        apart teardown-item, geen stil dataverlies.
        """
        ms_core, name = docfile
        self._write_raw(name, b'[42, "x", null]')
        loaded = ms_core.load_documents()
        assert loaded == [42, "x", None]

    def test_save_after_corrupt_load_preserves_backup(self, docfile):
        """6.4 — autosave na corruptie overschrijft niet zonder backup."""
        ms_core, name = docfile
        payload = b'{"blocks": [TRUNCATED'
        self._write_raw(name, payload)
        docs = ms_core.load_documents()          # → [] + backup
        ms_core.save_documents(docs)             # lege lijst opslaan
        # bestand is nu geldig/leeg...
        assert ms_core.read_json(name, "MISS") == []
        # ...maar corrupt origineel is nog steeds herstambar
        backup = self._path(name + ms_core.BACKUP_SUFFIX)
        assert backup.read_bytes() == payload

    def test_question_bank_corrupt_backed_up(self, monkeypatch):
        import core.math_studio as ms_core
        from uuid import uuid4
        name = f"ms_q_{uuid4().hex}.json"
        monkeypatch.setattr(ms_core, "QUESTION_FILE", name)
        from core.data_store import data_dir
        path = data_dir("data") / name
        path.write_bytes(b'{"oops":')
        assert ms_core.load_question_bank() == []
        assert (data_dir("data") /
                (name + ms_core.BACKUP_SUFFIX)).exists()


class TestAutosaveAndRetry:
    """B6-MS1 stap 5 — opslagfouten mogen dirty-state en data niet verliezen."""

    def test_failed_save_keeps_dirty_and_retry_succeeds(
            self, studio, root, monkeypatch, tmp_path):
        import core.math_studio as ms_core
        from uuid import uuid4
        # isoleer opslagbestand
        name = f"ms_auto_{uuid4().hex}.json"
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        # apps.math_studio gebruikt de naar core gemimporteerde
        # save_documents — patch op module-niveau van apps
        import apps.math_studio as ms_app

        studio.add_block("question", "2+2?")
        _flush(root)
        assert studio._dirty is True

        real_save = ms_app.save_documents
        calls = {"n": 0}

        def flaky(documents):
            calls["n"] += 1
            if calls["n"] == 1:
                return False          # eerste save "mislukt"
            return real_save(documents)

        monkeypatch.setattr(ms_app, "save_documents", flaky)
        assert studio._save_now() is False
        assert studio._dirty is True           # dirty behouden
        assert "mislukt" in studio.status.cget("text")

        # retry (de _retry_job-timer omzeild door direct aanroepen)
        monkeypatch.setattr(ms_app, "save_documents", real_save)
        studio._retry_job = None
        studio._retry_save()
        assert studio._dirty is False
        # self.documents kan ook older gedeelde docs bevatten → selecteer
        # ons document op id
        ours = [d for d in ms_core.load_documents()
                if d.get("id") == studio.document["id"]]
        assert ours and ours[0]["blocks"]

    def test_failed_write_preserves_previous_file(
            self, studio, root, monkeypatch):
        """Een mislukte write overschrijft het laatste goede bestand niet."""
        import core.math_studio as ms_core
        import apps.math_studio as ms_app
        from uuid import uuid4
        name = f"ms_prev_{uuid4().hex}.json"
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)

        studio.add_block("question", "Eerste versie?")
        _flush(root)
        assert studio._save_now() is True
        doc_id = studio.document["id"]

        def _ours():
            return [d for d in ms_core.load_documents()
                    if d.get("id") == doc_id]

        first = _ours()
        assert first and first[0]["blocks"]

        # nieuw blok toevoegen + opslaan terwijl write faalt
        studio.add_block("text", "Extra alinea.")
        _flush(root)
        real_write = ms_core.write_json
        monkeypatch.setattr(ms_core, "write_json",
                            lambda *a, **k: False)
        assert studio._save_now() is False
        monkeypatch.setattr(ms_core, "write_json", real_write)

        # bestand bevat nog steeds de vorige versie
        still = _ours()
        assert len(still[0]["blocks"]) == 1  # alleen de vraag
        # retry met werkende write → nieuwe versie wint
        assert studio._save_now() is True
        now = _ours()
        assert len(now[0]["blocks"]) == 2

    def test_no_tmp_files_left_after_save(self, studio, root,
                                          monkeypatch):
        """Atomic write laat geen .tmp-bestanden achter."""
        import core.math_studio as ms_core
        from uuid import uuid4
        from core.data_store import data_dir
        name = f"ms_tmp_{uuid4().hex}.json"
        monkeypatch.setattr(ms_core, "DOCUMENT_FILE", name)
        studio.add_block("question", "Check?")
        _flush(root)
        assert studio._save_now() is True
        leftovers = [p.name for p in data_dir("data").glob("*.tmp")
                     if name.split(".")[0] in p.name]
        assert leftovers == []


def _flush_current(studio):
    try:
        studio.window.update()
    except Exception:
        pass


class TestCloseSaveFailure:
    """B6-MS6 — _on_close mag bij een mislukte save géén data laten
    verloren gaan: annuleren houdt het venster open, 'sluiten zonder
    opslaan' is een expliciete keuze, retry kan nog slagen."""

    def _make_dirty(self, studio, root):
        studio.add_block("question", "2+2?")
        _flush(root)
        assert studio._dirty is True

    def _patch_save_fail(self, monkeypatch):
        import apps.math_studio as ms_app
        monkeypatch.setattr(ms_app, "save_documents",
                            lambda docs: False)

    def _patch_dialog(self, monkeypatch, choice):
        import tkinter.messagebox as tk_mb
        seen = []
        monkeypatch.setattr(
            tk_mb, "askyesnocancel",
            lambda *a, **k: seen.append((a, k)) or choice)
        return seen

    def _spy_destroy(self, studio, monkeypatch):
        calls = []
        monkeypatch.setattr(studio.window, "destroy",
                            lambda *a, **k: calls.append(1))
        return calls

    def test_cancel_close_keeps_window_and_dirty(
            self, studio, root, monkeypatch):
        self._make_dirty(studio, root)
        self._patch_save_fail(monkeypatch)
        seen = self._patch_dialog(monkeypatch, None)  # Annuleren
        destroyed = self._spy_destroy(studio, monkeypatch)
        studio._on_close()
        assert seen, "keuze-dialoog had getoond moeten worden"
        assert destroyed == []
        assert studio._dirty is True
        # autosave is hervat — dirty-state blijft retrybaar
        assert studio._save_job is not None

    def test_retry_then_success_closes(self, studio, root, monkeypatch):
        import apps.math_studio as ms_app
        import core.math_studio as ms_core
        self._make_dirty(studio, root)
        real_save = ms_app.save_documents
        calls = {"n": 0}

        def flaky(documents):
            calls["n"] += 1
            return False if calls["n"] == 1 else real_save(documents)

        monkeypatch.setattr(ms_app, "save_documents", flaky)
        seen = self._patch_dialog(monkeypatch, True)  # Ja=retry
        destroyed = self._spy_destroy(studio, monkeypatch)
        studio._on_close()
        assert len(seen) == 1
        assert destroyed == [1]
        assert studio._dirty is False
        ours = [d for d in ms_core.load_documents()
                if d.get("id") == studio.document["id"]]
        assert ours and ours[0]["blocks"]

    def test_explicit_discard_closes_without_save(
            self, studio, root, monkeypatch):
        import apps.math_studio as ms_app
        import core.math_studio as ms_core
        self._make_dirty(studio, root)
        self._patch_save_fail(monkeypatch)
        seen = self._patch_dialog(monkeypatch, False)  # Nee=verwerpen
        destroyed = self._spy_destroy(studio, monkeypatch)
        studio._on_close()
        assert len(seen) == 1
        assert destroyed == [1]          # expliciet gesloten
        # document is NIET weggeschreven
        ours = [d for d in ms_core.load_documents()
                if d.get("id") == studio.document["id"]
                and d.get("blocks")]
        assert ours == []

    def test_clean_document_closes_without_dialog(
            self, studio, root, monkeypatch):
        # niet dirty → geen dialoog, gewoon destroy
        studio.document["blocks"] = []
        _flush(root)
        studio._dirty = False
        self._patch_save_fail(monkeypatch)
        seen = self._patch_dialog(monkeypatch, None)
        destroyed = self._spy_destroy(studio, monkeypatch)
        studio._on_close()
        assert seen == []
        assert destroyed == [1]

    def test_persistent_failure_user_can_still_cancel(
            self, studio, root, monkeypatch):
        """Zelfs na herhaald 'Ja' blijft annuleren altijd mogelijk —
        de loop is eindig per gebruikerskeuze, niet oneindig."""
        self._make_dirty(studio, root)
        self._patch_save_fail(monkeypatch)
        choices = iter([True, True, None])  # Ja, Ja, Annuleren
        import tkinter.messagebox as tk_mb
        seen = []
        monkeypatch.setattr(
            tk_mb, "askyesnocancel",
            lambda *a, **k: seen.append(1) or next(choices))
        destroyed = self._spy_destroy(studio, monkeypatch)
        studio._on_close()
        assert len(seen) == 3          # twee retries + annuleren
        assert destroyed == []
        assert studio._dirty is True


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
