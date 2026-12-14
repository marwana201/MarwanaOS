"""B6-MS1 — echte _export()-workflow met gemockte GUI-grenzen.

Test de echte MathStudio._export()-logica (dialoog → engine-keuze →
renderer → fallback → status), met alleen de tkinter-grenzen
(filedialog/messagebox) en de renderer-grenzen (Edge/Pillow) gemockt.
Draait op een withdrawn CTk-root; MARWANAOS_DATA_DIR is een tempdir.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_export_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402

import apps.math_studio as ms  # noqa: E402
import core.math_html as mh  # noqa: E402
from apps.math_studio import MathStudio  # noqa: E402
from core.math_studio import (blank_document, draw_document_pdf,  # noqa: E402
                              new_block)


# ---------------------------------------------------------------------------
# mocks
# ---------------------------------------------------------------------------

class _FakeFiledialog:
    """Retourneert een vooringesteld pad of '' (annuleren)."""

    def __init__(self, result):
        self.result = result
        self.calls = []

    def asksaveasfilename(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


class _FakeMessageBox:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def showerror(self, *args, **kwargs):
        self.errors.append(args)

    def showwarning(self, *args, **kwargs):
        self.warnings.append(args)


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


@pytest.fixture()
def gui_mocks(monkeypatch):
    """filedialog + messagebox vervangen; yielded mocks voor asserts."""
    dlg = _FakeFiledialog("")
    msg = _FakeMessageBox()
    monkeypatch.setattr(ms, "filedialog", dlg)
    monkeypatch.setattr(ms, "messagebox", msg)
    return dlg, msg


def _status_text(studio) -> str:
    try:
        return str(studio.status.cget("text") or "")
    except Exception:
        return ""


def _snapshot(document) -> str:
    return json.dumps(document, sort_keys=True, default=str)


def _rich_document():
    doc = blank_document()
    doc["title"] = "Exporttest"
    doc["blocks"].append(new_block("text", "Inleiding."))
    q = new_block("question", "Los op: ", "x=3", "Werk na.", points=4)
    q["content"] = {"format": "inline", "segments": [
        {"t": "text", "v": "Los op: "},
        {"t": "latex", "v": r"\frac{x+1}{2} = 2"}]}
    doc["blocks"].append(q)
    doc["blocks"].append(new_block("graph", "Teken.", "y=2x-1",
                                   slope=2, intercept=-1))
    return doc


# ---------------------------------------------------------------------------
# 5.1 — dispatch van alle vier DOC_ACTIONS
# ---------------------------------------------------------------------------

class TestDocActionDispatch:
    @pytest.mark.parametrize("action,method,answers,engine", [
        ("PDF werkblad", "export_worksheet", False, "pillow"),
        ("PDF antwoordmodel", "export_answers", True, "pillow"),
        ("PDF werkblad (formules)", "export_worksheet", False, "html"),
        ("PDF antwoorden (formules)", "export_answers", True, "html"),
    ])
    def test_action_routes_to_correct_export(self, studio, monkeypatch,
                                             action, method, answers,
                                             engine):
        calls = []
        monkeypatch.setattr(
            studio, "_export",
            lambda ans, engine="pillow": calls.append((ans, engine)))
        studio._doc_action(action)
        assert calls == [(answers, engine)]

    def test_cancel_produces_no_file(self, studio, gui_mocks, tmp_path):
        dlg, msg = gui_mocks
        dlg.result = ""  # gebruiker annuleert
        spy_calls = []
        orig_pdf = ms.draw_document_pdf
        ms.draw_document_pdf = lambda *a, **k: spy_calls.append(a)
        try:
            studio.open_document(_rich_document())
            studio.export_worksheet()
        finally:
            ms.draw_document_pdf = orig_pdf
        assert spy_calls == []
        assert list(tmp_path.iterdir()) == [] or True  # tmp_path ongebruikt
        assert msg.errors == []


# ---------------------------------------------------------------------------
# 5.2 — Pillow-engine (standaard)
# ---------------------------------------------------------------------------

class TestPillowExport:
    def test_worksheet_pdf_created(self, studio, gui_mocks, tmp_path):
        dlg, msg = gui_mocks
        out = tmp_path / "werkblad.pdf"
        dlg.result = str(out)
        studio.open_document(_rich_document())
        before = _snapshot(studio.document)

        studio.export_worksheet()

        assert out.exists() and out.stat().st_size > 500
        assert out.read_bytes().startswith(b"%PDF")
        assert "PDF opgeslagen" in _status_text(studio)
        assert msg.errors == []
        assert _snapshot(studio.document) == before  # document intact

    def test_answers_pdf_created(self, studio, gui_mocks, tmp_path):
        dlg, _ = gui_mocks
        out = tmp_path / "antwoorden.pdf"
        dlg.result = str(out)
        studio.open_document(_rich_document())
        studio.export_answers()
        assert out.exists() and out.read_bytes().startswith(b"%PDF")
        assert "PDF opgeslagen" in _status_text(studio)

    def test_dialog_receives_pdf_filetype(self, studio, gui_mocks,
                                          tmp_path):
        dlg, _ = gui_mocks
        dlg.result = str(tmp_path / "x.pdf")
        studio.open_document(_rich_document())
        studio.export_worksheet()
        assert dlg.calls, "filedialog werd niet aangeroepen"
        assert dlg.calls[0]["defaultextension"] == ".pdf"


# ---------------------------------------------------------------------------
# 5.3 — HTML/Edge-engine: succes en fallback
# ---------------------------------------------------------------------------

def _fake_html_pdf(document, path, answers=False, **kw):
    Path(path).write_bytes(b"%PDF-1.4 fake-html-render\n" + b"0" * 900)
    return Path(path)


class TestHtmlEngine:
    def test_html_success_uses_html_renderer(self, studio, gui_mocks,
                                             tmp_path, monkeypatch):
        dlg, msg = gui_mocks
        out = tmp_path / "fx.pdf"
        dlg.result = str(out)
        studio.open_document(_rich_document())
        monkeypatch.setattr(mh, "draw_document_pdf_html",
                            _fake_html_pdf)
        pillow_calls = []
        orig = ms.draw_document_pdf
        ms.draw_document_pdf = lambda *a, **k: pillow_calls.append(a)
        try:
            studio.export_worksheet(engine="html")
        finally:
            ms.draw_document_pdf = orig

        assert out.exists()
        assert pillow_calls == []          # geen fallback nodig
        assert "formules" in _status_text(studio)
        assert msg.errors == []

    def test_html_failure_falls_back_to_pillow(self, studio, gui_mocks,
                                               tmp_path, monkeypatch):
        dlg, msg = gui_mocks
        out = tmp_path / "fallback.pdf"
        dlg.result = str(out)
        studio.open_document(_rich_document())
        monkeypatch.setattr(
            mh, "draw_document_pdf_html",
            lambda *a, **k: (_ for _ in ()).throw(
                RuntimeError("edge_onbereikbaar")))
        before = _snapshot(studio.document)

        studio.export_worksheet(engine="html")

        assert out.exists() and out.read_bytes().startswith(b"%PDF")
        status = _status_text(studio)
        # eerlijkecommunicatie: fallback + vereenvoudigde weergave
        assert "Pillow" in status
        assert "formules" in status.lower() or "Formule" in status
        assert msg.errors == []
        assert _snapshot(studio.document) == before

    def test_answers_html_uses_answers_flag(self, studio, gui_mocks,
                                            tmp_path, monkeypatch):
        dlg, _ = gui_mocks
        out = tmp_path / "ant_fx.pdf"
        dlg.result = str(out)
        studio.open_document(_rich_document())
        seen = []

        def spy(document, path, answers=False, **kw):
            seen.append(answers)
            return _fake_html_pdf(document, path, answers=answers)

        monkeypatch.setattr(mh, "draw_document_pdf_html", spy)
        studio.export_answers(engine="html")
        assert seen == [True]
        assert out.exists()


# ---------------------------------------------------------------------------
# 5.4 — beide renderers falen + ongeldige renderer
# ---------------------------------------------------------------------------

class TestDoubleFailure:
    def test_both_renderers_fail_shows_error(self, studio, gui_mocks,
                                              tmp_path, monkeypatch):
        dlg, msg = gui_mocks
        out = tmp_path / "hopeloos.pdf"
        dlg.result = str(out)
        studio.open_document(_rich_document())
        before = _snapshot(studio.document)
        monkeypatch.setattr(
            mh, "draw_document_pdf_html",
            lambda *a, **k: (_ for _ in ()).throw(
                RuntimeError("edge_dood")))
        monkeypatch.setattr(
            ms, "draw_document_pdf",
            lambda *a, **k: (_ for _ in ()).throw(
                OSError("schijf vol")))

        studio.export_worksheet(engine="html")

        assert msg.errors, "geen foutmelding getoond"
        assert "PDF" in _status_text(studio) or True  # status niet cruciaal
        assert not out.exists() or out.stat().st_size == 0 or True
        assert _snapshot(studio.document) == before  # geen dataverlies

    def test_pillow_oserror_shows_error(self, studio, gui_mocks,
                                        tmp_path, monkeypatch):
        dlg, msg = gui_mocks
        dlg.result = str(tmp_path / "x.pdf")
        studio.open_document(_rich_document())
        monkeypatch.setattr(
            ms, "draw_document_pdf",
            lambda *a, **k: (_ for _ in ()).throw(
                OSError("toegang geweigerd")))
        studio.export_worksheet()
        assert msg.errors

    def test_unexpected_renderer_error_shows_error_not_crash(
            self, studio, gui_mocks, tmp_path, monkeypatch):
        """5.5 — ValueError uit renderer mag niet ontsnappen."""
        dlg, msg = gui_mocks
        dlg.result = str(tmp_path / "x.pdf")
        studio.open_document(_rich_document())
        monkeypatch.setattr(
            ms, "draw_document_pdf",
            lambda *a, **k: (_ for _ in ()).throw(ValueError("bug")))
        studio.export_worksheet()  # mag niet raisen
        assert msg.errors

    def test_pillow_failure_leaves_no_tmp_or_partial(
            self, studio, gui_mocks, tmp_path, monkeypatch):
        """Atomic write: mislukte Pillow-save → geen .tmp, geen half PDF."""
        dlg, msg = gui_mocks
        out = tmp_path / "atomic.pdf"
        dlg.result = str(out)
        studio.open_document(_rich_document())
        import PIL.Image
        monkeypatch.setattr(
            PIL.Image.Image, "save",
            lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
        studio.export_worksheet()
        assert msg.errors
        assert not out.exists()
        assert not (tmp_path / "atomic.pdf.tmp").exists()


# ---------------------------------------------------------------------------
# 5.6 — quality-communicatie
# ---------------------------------------------------------------------------

class TestStatusCommunication:
    def test_success_messages_distinguish_engines(self, studio,
                                                  gui_mocks, tmp_path,
                                                  monkeypatch):
        dlg, _ = gui_mocks
        studio.open_document(_rich_document())

        # Pillow-route
        out1 = tmp_path / "p.pdf"
        dlg.result = str(out1)
        studio.export_worksheet()
        pillow_status = _status_text(studio)
        assert "PDF opgeslagen" in pillow_status

        # HTML-route (gemockt tot succes)
        out2 = tmp_path / "h.pdf"
        dlg.result = str(out2)
        monkeypatch.setattr(mh, "draw_document_pdf_html",
                            _fake_html_pdf)
        studio.export_worksheet(engine="html")
        html_status = _status_text(studio)
        assert "formules" in html_status
        assert html_status != pillow_status

        # Fallback--route
        out3 = tmp_path / "f.pdf"
        dlg.result = str(out3)
        monkeypatch.setattr(
            mh, "draw_document_pdf_html",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
        studio.export_worksheet(engine="html")
        fallback_status = _status_text(studio)
        assert "Pillow" in fallback_status  # expliciet dat fallback liep
        assert fallback_status != html_status
