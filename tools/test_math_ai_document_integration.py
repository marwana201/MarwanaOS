"""B6-MS5 — MARWANA AI → Math Studio document integratie.

Test de ÉCHTE keten: ``core.math_document_gen.build_worksheet`` →
``math_content.validate`` → ``open_math_studio(document=…)`` →
``ChatWorksheetFlowMixin._worksheet_workflow_step``.

Mocks alleen op de externe grenzen: ``open_math_studio`` (UI-venster)
in de flow-tests en fault-injectie in ``generate_questions``.
Geen live Ollama nodig — de pipeline is deterministisch.
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_ai_doc_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import math_document_gen as mdg  # noqa: E402
from core import math_studio as ms  # noqa: E402
from core.math_content import validate as mvalidate  # noqa: E402
from core.math_content import serialize as mserialize  # noqa: E402
from apps.marwana_chat_parts.worksheet_flow import (  # noqa: E402
    ChatWorksheetFlowMixin, is_request)


def _doc_texts(document):
    from core.math_content import display as mdisp
    out = []
    for b in document.get("blocks", []):
        out.append(mdisp.block_field_display(b, "prompt"))
    return out


# ---------------------------------------------------------------------------
# A. Documentgeneratie
# ---------------------------------------------------------------------------

class TestDocumentgeneratie:
    def test_single_topic_multiple_questions(self):
        b = mdg.build_worksheet("werkblad over breuken, 5 vragen")
        assert b.questions == 5
        assert b.topics == ("Breuken",)
        q_blocks = [x for x in b.document["blocks"]
                    if (x.get("type") or x.get("kind")) == "question"]
        assert len(q_blocks) == 5
        # elke vraag heeft een berekend antwoord + uitleg
        for qb in q_blocks:
            assert mdisp_answer(qb)
            assert mdisp_expl(qb)

    def test_mixed_topics_split(self):
        b = mdg.build_worksheet(
            "werkblad over breuken en procenten, 8 vragen")
        assert b.topics == ("Breuken", "Procenten")
        assert b.questions == 8
        prompts = "\n".join(_doc_texts(b.document))
        assert "/" in prompts and "% van" in prompts

    def test_level_and_amount_parsing(self):
        b = mdg.build_worksheet("oefenblad over statistiek, "
                                "tien oefeningen, moeilijk")
        assert b.level == "Uitdaging"
        assert b.questions == 10

    def test_assessment_kind(self):
        b = mdg.build_worksheet("toets over vergelijkingen, 4 sommen")
        assert b.kind == "assessment"
        assert b.document["kind"] == "assessment"
        assert "Toets" in b.title

    def test_geometry_and_volume_figures(self):
        b = mdg.build_worksheet("werkblad over meetkunde, 3 vragen")
        figs = [x.get("figure") for x in b.document["blocks"]
                if x.get("figure")]
        assert figs and all(f in ("rectangle", "triangle", "circle",
                                  "cuboid") for f in figs)
        b2 = mdg.build_worksheet("werkblad over oppervlakte en "
                                 "inhoud, 3 vragen")
        assert any(x.get("figure") == "cuboid"
                   for x in b2.document["blocks"])

    def test_explicit_parameters(self):
        b = mdg.build_worksheet(topic="Statistiek", level="Basis",
                                amount=3, title="Eigen titel")
        assert b.document["title"] == "Eigen titel"
        assert b.questions == 3 and b.level == "Basis"

    def test_empty_and_unknown_requests(self):
        with pytest.raises(mdg.WorksheetSpecError):
            mdg.build_worksheet("")
        with pytest.raises(mdg.WorksheetSpecError):
            mdg.build_worksheet("werkblad over quantumentheorie")
        with pytest.raises(mdg.WorksheetSpecError):
            mdg.build_worksheet(topic="Onzin")

    def test_amount_clamped(self):
        b = mdg.build_worksheet(topic="Procenten", amount=999)
        assert b.questions <= mdg.MAX_AMOUNT


def mdisp_answer(block):
    from core.math_content import display as mdisp
    return mdisp.block_field_display(block, "answer").strip()


def mdisp_expl(block):
    from core.math_content import display as mdisp
    return mdisp.block_field_display(block, "explanation").strip()


# ---------------------------------------------------------------------------
# B. Schema-integriteit
# ---------------------------------------------------------------------------

class TestSchemaIntegriteit:
    def test_generated_document_valid(self):
        b = mdg.build_worksheet("werkblad over breuken, 4 vragen")
        issues = mvalidate.validate_document(b.document)
        errors = [i for i in issues if i.severity == "error"]
        assert not errors, [i.to_dict() for i in errors]

    def test_document_is_v2(self):
        b = mdg.build_worksheet("werkblad over procenten, 2 vragen")
        assert b.document["schema_version"] == 2
        assert mserialize.is_v2_document(b.document)

    def test_provenance_marked(self):
        b = mdg.build_worksheet("werkblad over breuken, 2 vragen")
        assert b.document["meta"]["origin"] == "marwanai"
        for blk in b.document["blocks"]:
            assert blk.get("provenance", {}).get("origin") == "marwanai"

    def test_invalid_level_rejected(self):
        with pytest.raises(mdg.WorksheetSpecError):
            mdg.build_worksheet(topic="Breuken", level="Onbekend")

    def test_tampered_document_reports_issues(self):
        b = mdg.build_worksheet("werkblad over breuken, 2 vragen")
        doc = copy.deepcopy(b.document)
        doc["blocks"].append({"type": "bogus_type",
                              "content": {"format": "inline",
                                          "segments": [
                                              {"t": "text",
                                               "v": "x"}]}})
        doc["blocks"].append({"type": "question",
                              "content": {"format": "inline",
                                          "segments": [
                                              {"t": "alien",
                                               "v": "y"}]}})
        issues = mvalidate.validate_document(doc)
        msgs = " ".join(i.message for i in issues)
        assert "bogus_type" in msgs or "onbekend blocktype" in msgs
        assert "alien" in msgs or "onbekend segmenttype" in msgs

    def test_validate_document_non_dict(self):
        issues = mdg.validate_document("geen dict")
        assert issues and issues[0].severity == "error"


# ---------------------------------------------------------------------------
# C. Wiskundige verificatie
# ---------------------------------------------------------------------------

class TestWiskundigeVerificatie:
    def test_equations_independently_verified(self):
        b = mdg.build_worksheet("toets over vergelijkingen, 6 sommen")
        v = b.verification
        assert v["verified"] == 6
        assert v["incorrect"] == 0
        assert v["computed"] == 0

    def test_computed_answers_other_topics(self):
        b = mdg.build_worksheet("werkblad over breuken, 4 vragen")
        v = b.verification
        assert v["computed"] == 4
        assert v["verified"] == 0  # geen her-verificatie claim

    def test_incorrect_answer_detected(self):
        doc = {"blocks": [
            {"type": "question",
             "content": {"format": "inline", "segments": [
                 {"t": "text", "v": "Los op: 2x + 3 = 7"}]},
             "answer": {"final": {"format": "inline", "segments": [
                 {"t": "text", "v": "x = 99"}]}}}]}
        v = mdg.verification_report(doc)
        assert v["incorrect"] == 1

    def test_correct_answer_verified(self):
        doc = {"blocks": [
            {"type": "question",
             "content": {"format": "inline", "segments": [
                 {"t": "text", "v": "Los op: 2x + 3 = 7"}]},
             "answer": {"final": {"format": "inline", "segments": [
                 {"t": "text", "v": "x = 2"}]}}}]}
        v = mdg.verification_report(doc)
        assert v["verified"] == 1

    def test_unverifiable_blocks_counted(self):
        doc = {"blocks": [
            {"type": "text", "content": {"format": "inline",
             "segments": [{"t": "text", "v": "inleidend"}]}},
            {"type": "question",
             "content": {"format": "inline", "segments": [
                 {"t": "text", "v": "Wat is het answers?"}]},
             "answer": {"final": {"format": "inline", "segments": [
                 {"t": "text", "v": "iets"}]}}}]}
        v = mdg.verification_report(doc)
        # tekstblok telt niet mee; vraag zonder deterministisch
        # antwoordpad → computed (generator-contract)
        assert v["total"] == 1

    def test_verification_report_robust(self):
        assert mdg.verification_report(None)["total"] == 0
        assert mdg.verification_report({"blocks": "kapot"})["total"] == 0
        assert mdg.verification_report(
            {"blocks": [42, "x", None]})["total"] == 0


# ---------------------------------------------------------------------------
# D. Inhoudsbehoud
# ---------------------------------------------------------------------------

class TestInhoudsbehoud:
    def test_content_roundtrip_through_serialize(self):
        b = mdg.build_worksheet("werkblad over procenten, 3 vragen")
        doc2 = mserialize.document_to_dict(
            mserialize.document_from_dict(b.document)) \
            if hasattr(mserialize, "document_from_dict") else b.document
        prompts = _doc_texts(doc2)
        assert any("% van" in p for p in prompts)

    def test_answers_stay_with_questions(self):
        b = mdg.build_worksheet("werkblad over breuken, 4 vragen")
        q = [x for x in b.document["blocks"]
             if (x.get("type") or x.get("kind")) == "question"]
        # antwoord zit in hetzelfde blok als de vraag
        for qb in q:
            assert mdisp_answer(qb)
            assert "/" in mdisp_prompt_flat(qb)

    def test_intro_block_first(self):
        b = mdg.build_worksheet("werkblad over breuken, 2 vragen")
        first = b.document["blocks"][0]
        assert (first.get("type") or first.get("kind")) == "text"
        assert "Werkblad over Breuken" in _doc_texts(
            {"blocks": [first]})[0]

    def test_metadata_preserved(self):
        b = mdg.build_worksheet("werkblad over statistiek, 2 vragen")
        meta = b.document["meta"]
        assert meta["origin"] == "marwanai"
        assert meta["generator"] == "core.math_document_gen"
        assert meta["topics"] == ["Statistiek"]

    def test_source_not_mutated(self):
        message = "werkblad over breuken, 3 vragen"
        before = copy.deepcopy(message)
        mdg.build_worksheet(message)
        assert message == before

    def test_repeated_generation_unique_ids(self):
        b1 = mdg.build_worksheet("werkblad over breuken, 3 vragen")
        b2 = mdg.build_worksheet("werkblad over breuken, 3 vragen")
        assert b1.document["id"] != b2.document["id"]
        ids1 = {x.get("id") for x in b1.document["blocks"]}
        ids2 = {x.get("id") for x in b2.document["blocks"]}
        assert ids1.isdisjoint(ids2)

    def test_not_written_to_storage(self):
        b = mdg.build_worksheet("werkblad over breuken, 2 vragen")
        docs = ms.load_documents()
        assert all(d.get("id") != b.document["id"]
                   for d in docs if isinstance(d, dict))


def mdisp_prompt_flat(block):
    from core.math_content import display as mdisp
    return mdisp.block_field_display(block, "prompt")


# ---------------------------------------------------------------------------
# E. Integratie — echte adapter/validator/model, gemockte UI-grens
# ---------------------------------------------------------------------------

class _SyncWindow:
    """Minimale window-stub: ``after`` voert de callback direct uit
    (in de worker-thread) zodat de async worksheet-flow in tests
    deterministisch afloopt zonder Tk-eventloop."""

    def after(self, _delay, fn, *args):
        fn(*args)


class _StubChat(ChatWorksheetFlowMixin):
    """Minimale MarwanaChat-staande voor de worksheet-mixin."""

    def __init__(self, app=None):
        self.session = {"id": "sess-test"}
        self.app = app if app is not None else object()
        self.window = _SyncWindow()
        self.replies = []

    def _handle_local_response(self, message, response, intent,
                               **kw):
        self.replies.append({"message": message, "response": response,
                             "intent": intent})


_StubFlow = _StubChat


def _wait_replies(chat, n, timeout=15.0):
    """Wacht tot de async worksheet-worker minstens ``n`` replies
    heeft afgeleverd (thinking + uitkomst)."""
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if len(chat.replies) >= n:
            return True
        time.sleep(0.02)
    return len(chat.replies) >= n


@pytest.fixture
def _no_ai_spec(monkeypatch):
    """Worksheet-flow tests dekken de flow, niet de AI-spec-extractie:
    forceer de deterministische fallback zodat geen provider nodig is."""
    from core import ai_spec_extract as ase
    monkeypatch.setattr(ase, "extract_worksheet_spec",
                        lambda message: None)
    return ase


class TestWorksheetFlow:
    def test_detect_request(self):
        from apps.marwana_chat_parts.worksheet_flow import is_request
        assert is_request("Maak een werkblad over breuken")
        assert is_request("Ik wil een toets over procenten")
        assert is_request("geef mij een oefenblad over statistiek")
        assert not is_request("Wat is een breuk?")
        assert not is_request("les over lineaire verbanden")
        assert not is_request("")

    def test_preview_then_confirm_opens(self, monkeypatch, _no_ai_spec):
        opened = []
        import apps.math_studio as ms_app
        monkeypatch.setattr(
            ms_app, "open_math_studio",
            lambda app=None, document_id=None, document=None:
            opened.append(document))
        chat = _StubFlow()
        assert chat._worksheet_workflow_step(
            "Maak een werkblad over breuken, 3 vragen") is True
        # G8.x: de preview arriveert async via de spec/build-worker
        assert _wait_replies(chat, 2)
        assert "WERKBLADVOORSTEL" in chat.replies[-1]["response"]
        assert opened == []
        assert chat._worksheet_workflow_step("ja") is True
        assert len(opened) == 1
        doc = opened[0]
        assert doc["meta"]["origin"] == "marwanai"
        assert "werkblad" in chat.replies[-1]["intent"]

    def test_cancel_opens_nothing(self, monkeypatch, _no_ai_spec):
        opened = []
        import apps.math_studio as ms_app
        monkeypatch.setattr(
            ms_app, "open_math_studio",
            lambda *a, **k: opened.append(1))
        chat = _StubFlow()
        chat._worksheet_workflow_step("Maak een werkblad over procenten")
        assert _wait_replies(chat, 2)
        assert chat._worksheet_workflow_step("annuleer") is True
        assert opened == []
        assert "geannuleerd" in chat.replies[-1]["response"].lower()

    def test_unknown_topic_clarifies(self, _no_ai_spec):
        chat = _StubFlow()
        assert chat._worksheet_workflow_step(
            "Maak een werkblad over quantumentheorie") is True
        assert _wait_replies(chat, 2)
        assert "Ondersteunde onderwerpen" in \
            chat.replies[-1]["response"]

    def test_open_failure_keeps_flow_retryable(self, monkeypatch,
                                              _no_ai_spec):
        import apps.math_studio as ms_app
        calls = []

        def boom(app=None, document_id=None, document=None):
            calls.append(1)
            raise RuntimeError("geen display")
        monkeypatch.setattr(ms_app, "open_math_studio", boom)
        chat = _StubFlow()
        chat._worksheet_workflow_step("Maak een werkblad over breuken")
        assert _wait_replies(chat, 2)
        assert chat._worksheet_workflow_step("ja") is True
        assert "Kon Math Studio niet openen" in \
            chat.replies[-1]["response"]
        # flow blijft preview → retry mogelijk
        assert chat._worksheet_workflow_step("ja") is True
        assert len(calls) == 2

    def test_unrelated_message_passes_through(self):
        chat = _StubFlow()
        assert chat._worksheet_workflow_step(
            "Wat is de hoofdstad van Frankrijk?") is False
        assert chat.replies == []

    def test_generation_failure_reported(self, monkeypatch, _no_ai_spec):
        import core.math_studio as ms_core
        monkeypatch.setattr(
            ms_core, "generate_questions",
            lambda *a, **k: (_ for _ in ()).throw(
                RuntimeError("generator dood")))
        chat = _StubFlow()
        assert chat._worksheet_workflow_step(
            "Maak een werkblad over breuken") is True
        assert _wait_replies(chat, 2)
        assert "kon niet worden opgebouwd" in \
            chat.replies[-1]["response"]


# ---------------------------------------------------------------------------
# F. Math Studio-integratie — echte CTk-grens
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def root(tk_root):
    yield tk_root


class TestMathStudioOpening:
    def test_open_with_generated_document(self, root):
        import customtkinter as ctk  # noqa: F401
        from apps.math_studio import MathStudio
        b = mdg.build_worksheet("werkblad over breuken, 3 vragen")
        studio = MathStudio(root, document=b.document)
        studio.window.withdraw()
        try:
            assert studio.document["id"] == b.document["id"]
            assert studio.document["title"] == b.title
            q = [x for x in studio.document["blocks"]
                 if (x.get("type") or x.get("kind")) == "question"]
            assert len(q) == 3
            # nog niet in de bibliotheek — opslaan is gebruikersactie
            assert all(d.get("id") != b.document["id"]
                       for d in studio.documents
                       if isinstance(d, dict))
        finally:
            try:
                studio._on_close()
            except Exception:
                pass
            try:
                studio.window.destroy()
            except Exception:
                pass

    def test_open_without_document_unchanged(self, root):
        import customtkinter as ctk  # noqa: F401
        from apps.math_studio import MathStudio
        studio = MathStudio(root)
        studio.window.withdraw()
        try:
            assert studio.document.get("title") == "Nieuw werkblad"
        finally:
            try:
                studio._on_close()
            except Exception:
                pass
            try:
                studio.window.destroy()
            except Exception:
                pass

    def test_open_math_studio_signature(self):
        import inspect
        from apps.math_studio import open_math_studio
        params = inspect.signature(open_math_studio).parameters
        assert "document" in params and "document_id" in params
