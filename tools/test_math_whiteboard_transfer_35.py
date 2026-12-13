"""Increment 3.5 — Math Studio → Whiteboard transfer-contract tests.

Headless tests voor ``core.math_whiteboard_transfer``: item-normalisatie,
payload-build + validatie, paginering, preview-summary, request-id's en
de deliver-wrapper. Geen Tk, geen netwerken — deliver is gemockt.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t35_")
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import math_whiteboard_transfer as mwt


def _item(kind="text", **kw):
    base = {"kind": kind, "x": 10.0, "y": 20.0}
    if kind == "text":
        base["text"] = "hallo"
    if kind == "formula":
        base["latex"] = "x^2"
    if kind == "function":
        base["expr"] = "2*x+1"
    if kind in ("segment", "triangle", "polygon", "point"):
        base["pts"] = [[0, 0], [5, 5]]
    base.update(kw)
    return base


class TestNormalizeItem(unittest.TestCase):
    def test_valid_text_passes(self):
        n = mwt.normalize_item(_item("text", text="test"))
        self.assertIsNotNone(n)
        self.assertEqual(n["kind"], "text")
        self.assertEqual(n["text"], "test")

    def test_unknown_kind_dropped(self):
        self.assertIsNone(mwt.normalize_item(_item("script")))
        self.assertIsNone(mwt.normalize_item({"kind": "exec"}))
        self.assertIsNone(mwt.normalize_item("not-a-dict"))
        self.assertIsNone(mwt.normalize_item(None))

    def test_missing_payload_per_kind(self):
        self.assertIsNone(mwt.normalize_item({"kind": "text", "x": 1}))
        self.assertIsNone(mwt.normalize_item({"kind": "formula"}))
        self.assertIsNone(mwt.normalize_item({"kind": "function"}))
        self.assertIsNone(mwt.normalize_item({"kind": "segment"}))

    def test_string_fields_clamped(self):
        n = mwt.normalize_item(_item("text", text="x" * 9000))
        self.assertEqual(len(n["text"]), mwt.MAX_TEXT)

    def test_nan_and_inf_coords_dropped(self):
        n = mwt.normalize_item(_item("text", x=float("nan"),
                                     y=float("inf")))
        self.assertIsNotNone(n)
        self.assertNotIn("x", n)
        self.assertNotIn("y", n)

    def test_pts_sanitized(self):
        n = mwt.normalize_item(_item("polygon",
                                     pts=[[1, 2], ["a", "b"], [3, 4]]))
        self.assertEqual(n["pts"], [[1.0, 2.0], [3.0, 4.0]])

    def test_extra_fields_dropped(self):
        n = mwt.normalize_item(_item("text", evil="payload",
                                     onclick="x()"))
        self.assertNotIn("evil", n)
        self.assertNotIn("onclick", n)


class TestBuildPayload(unittest.TestCase):
    def test_empty_items_rejected(self):
        with self.assertRaises(ValueError):
            mwt.build_lesson_payload("T", [])
        with self.assertRaises(ValueError):
            mwt.build_lesson_payload("T", [{"kind": "bogus"}])

    def test_valid_payload_structure(self):
        spec = mwt.build_lesson_payload("Toets", [_item("text")])
        self.assertEqual(spec["spec_version"], "1.0")
        self.assertEqual(spec["title"], "Toets")
        self.assertEqual(len(spec["pages"]), 1)
        self.assertEqual(spec["pages"][0]["items"][0]["kind"], "text")
        # moet door de échte lesson_whiteboard-validator
        from core.lesson_whiteboard import validate_lesson_spec
        self.assertEqual(validate_lesson_spec(spec), [])

    def test_pagination_over_page_limit(self):
        items = [_item("text", text=f"r{i}")
                 for i in range(mwt.MAX_ITEMS_PER_PAGE + 5)]
        spec = mwt.build_lesson_payload("Groot", items)
        self.assertEqual(len(spec["pages"]), 2)
        self.assertLessEqual(len(spec["pages"][0]["items"]),
                             mwt.MAX_ITEMS_PER_PAGE)
        self.assertTrue(spec["pages"][1]["name"].endswith("(2)"))
        from core.lesson_whiteboard import validate_lesson_spec
        self.assertEqual(validate_lesson_spec(spec), [])

    def test_title_clamped(self):
        spec = mwt.build_lesson_payload("x" * 500, [_item()])
        self.assertLessEqual(len(spec["title"]), mwt.MAX_TITLE)

    def test_all_item_kinds_roundtrip(self):
        kinds = ["text", "formula", "expressie", "function", "segment",
                 "circle", "triangle", "polygon", "point"]
        items = []
        for k in kinds:
            it = _item(k)
            if k == "expressie":
                it = {"kind": "expressie", "x": 1, "y": 1,
                      "text": "2x+1"}
            if k in ("circle",):
                it = {"kind": "circle", "cx": 5, "cy": 5, "rx": 3}
            items.append(it)
        spec = mwt.build_lesson_payload("K", items)
        got = {i["kind"] for i in spec["pages"][0]["items"]}
        self.assertEqual(got, set(kinds))


class TestPreviewSummary(unittest.TestCase):
    def test_summary_counts_and_labels(self):
        spec = mwt.build_lesson_payload(
            "T", [_item("text"), _item("text"), _item("formula")])
        s = mwt.preview_summary(spec, "Heel werkblad", True)
        self.assertEqual(s["item_count"], 3)
        self.assertEqual(s["page_count"], 1)
        self.assertIn("tekst", s["kinds_nl"])
        self.assertIn("formules", s["kinds_nl"])
        self.assertTrue(s["include_answers"])
        self.assertEqual(s["destination"], "nieuw document")


class TestRequestId(unittest.TestCase):
    def test_unique_prefixed(self):
        a, b = mwt.new_request_id(), mwt.new_request_id()
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith("ms-"))
        self.assertLessEqual(len(a), 80)


class TestDeliver(unittest.TestCase):
    def test_deliver_delegates_to_whiteboard(self):
        import apps.whiteboard as wb
        seen = {}

        def fake(spec, request_id=None, timeout=30.0):
            seen["spec"] = spec
            seen["rid"] = request_id
            return {"ok": True, "document_name": "D"}

        orig = wb.deliver_lesson
        wb.deliver_lesson = fake
        try:
            spec = mwt.build_lesson_payload("T", [_item()])
            res = mwt.deliver(spec, request_id="ms-x")
        finally:
            wb.deliver_lesson = orig
        self.assertTrue(res["ok"])
        self.assertEqual(seen["rid"], "ms-x")
        self.assertIs(seen["spec"], spec)

    def test_deliver_never_raises(self):
        import apps.whiteboard as wb
        orig = wb.deliver_lesson
        wb.deliver_lesson = lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("host dood"))
        try:
            res = mwt.deliver({"title": "x"})
        finally:
            wb.deliver_lesson = orig
        self.assertFalse(res["ok"])
        self.assertIn("error", res)


if __name__ == "__main__":
    unittest.main()
