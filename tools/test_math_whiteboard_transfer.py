"""B6-MS6 — aanvullende contracttests voor
``core.math_whiteboard_transfer``.

``test_math_whiteboard_transfer_35.py`` (Increment 3.5) dekt de
basis-laag al: normalize-randen, payload-vorm, paginering,
summary, request-id en deliver. Dit bestand voegt alleen de
MS6-specifieke gaten toe:

* niet-mutatie van bron-items bij normalisatie;
* de boven-grens (MAX_PAGES) die een ValueError moet geven;
* gefilterde ongeldige items voor validatie;
* custom ``page_name``-paginering;
* default-titel bij blanke titel;
* end-to-end: ``document_to_items`` → payload → lesson-validator;
* empty-documentgedrag (alleen titel-item);
* NaN-coördinaten op payload-niveau.
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_wbtr_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import math_whiteboard_transfer as mwt  # noqa: E402
from core.whiteboard_bridge import document_to_items  # noqa: E402
from core.lesson_whiteboard import validate_lesson_spec  # noqa: E402


def _item(kind="text", **kw):
    base = {"kind": kind, "x": 1.0, "y": 2.0}
    if kind == "text":
        base["text"] = "hallo"
    if kind in ("segment", "triangle", "polygon", "point"):
        base["pts"] = [[0, 0], [1, 1]]
    base.update(kw)
    return base


class TestNormalisatieExtra:
    def test_source_items_not_mutated(self):
        src = [_item("text", text="bron"),
               _item("point", pts=[[0.123456, "abc"], [3, 4]])]
        before = copy.deepcopy(src)
        mwt.normalize_items(src)
        assert src == before

    def test_numeric_fields_rounded_and_dropped(self):
        out = mwt.normalize_item(
            _item("point", pts=[[0.123456, "abc"], [float("nan"), 1],
                                [5, 5]], x="geen-getal", y=2.3456))
        assert out is not None
        assert out["pts"] == [[5.0, 5.0]]
        assert out["y"] == 2.35 and "x" not in out


class TestBuildLessonPayloadExtra:
    def test_too_many_pages_rejected(self):
        n = mwt.MAX_ITEMS_PER_PAGE * (mwt.MAX_PAGES + 1)
        items = [_item("text", text="x")] * n
        with pytest.raises(ValueError):
            mwt.build_lesson_payload("Te groot", items)

    def test_invalid_items_filtered_before_validate(self):
        spec = mwt.build_lesson_payload(
            "Gemengd",
            [{"kind": "onbekend"},
             {"kind": "text"},                    # mist 'text'-payload
             _item("text", text="behouden")])
        assert spec["stats"]["item_count"] == 1
        assert spec["pages"][0]["items"][0]["text"] == "behouden"

    def test_custom_page_name_pagination(self):
        items = [_item("text", text=f"r{i}")
                 for i in range(mwt.MAX_ITEMS_PER_PAGE + 1)]
        spec = mwt.build_lesson_payload("Groot", items,
                                        page_name="Werkblad A")
        assert spec["pages"][0]["name"] == "Werkblad A"
        assert spec["pages"][1]["name"].startswith("Werkblad A")
        assert "(2)" in spec["pages"][1]["name"]

    def test_default_title_when_blank(self):
        spec = mwt.build_lesson_payload("   ", [_item()])
        assert spec["title"] == "Wiskunde"

    def test_long_page_name_clamped(self):
        spec = mwt.build_lesson_payload(
            "T", [_item()], page_name="y" * 200)
        assert len(spec["pages"][0]["name"]) <= mwt.MAX_PAGE_NAME


class TestBridgeIntegratie:
    """Echte ``document_to_items`` → normalize → payload-keten."""

    def _doc(self):
        return {
            "id": "d1", "title": "BrugToets", "subtitle": "klas 3",
            "blocks": [
                {"type": "text", "content": {"format": "inline",
                 "segments": [{"t": "text",
                               "v": "Lees goed."}]}},
                {"type": "question",
                 "content": {"format": "inline",
                             "segments": [{"t": "text",
                                           "v": "Bereken 1/2 + 1/4"}]},
                 "answer": {"final": {"format": "inline",
                                      "segments": [{"t": "text",
                                                    "v": "3/4"}]}}},
                {"type": "graph", "slope": 2, "intercept": -1,
                 "content": {"format": "inline",
                             "segments": [{"t": "text",
                                           "v": "Teken y = 2x - 1"}]}},
            ],
        }

    def test_document_items_to_valid_spec(self):
        doc = self._doc()
        items = document_to_items(doc, include_answers=True)
        assert items
        clean = mwt.normalize_items(items)
        spec = mwt.build_lesson_payload(doc["title"], clean,
                                        page_name=doc["title"])
        assert validate_lesson_spec(spec) == []
        flat = [it for p in spec["pages"] for it in p["items"]]
        assert {it["kind"] for it in flat} <= mwt._ALLOWED_KINDS
        texts = " ".join(str(it.get("text", "")) for it in flat)
        assert "Bereken 1/2 + 1/4" in texts
        assert "3/4" in texts  # antwoorden meegeleverd

    def test_empty_document_yields_title_only_item(self):
        """Een doc zonder blokken levert alleen het titel-item op —
        de payload is dus geldig (1 item), geen ValueError."""
        items = document_to_items({"blocks": []})
        assert len(items) == 1 and items[0]["kind"] == "text"
        spec = mwt.build_lesson_payload("leeg", items)
        assert spec["stats"]["item_count"] == 1
        # pas als élk item onbruikbaar is, weigert de payload
        with pytest.raises(ValueError):
            mwt.build_lesson_payload("leeg", [{"kind": "onbekend"}])

    def test_nan_coordinates_payload_level(self):
        items = [{"kind": "point",
                  "pts": [[float("nan"), 0], [float("inf"), 1],
                          [5, 5]]}]
        spec = mwt.build_lesson_payload("nan", items)
        assert spec["stats"]["item_count"] == 1
        assert spec["pages"][0]["items"][0]["pts"] == [[5.0, 5.0]]
