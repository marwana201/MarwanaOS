"""G4.7.4 — lesson_whiteboard + whiteboard IPC tests.

Covers: LessonContent → IPC payload building, structural validation,
the /__wb_lesson + /__wb_state endpoints on the real _Handler, the
apps.whiteboard client helpers, and catalog tool registration.
The JS-side insertLesson() is covered by the browser harness
whiteboard/app/test/lesson-ipc-test.html.
"""
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(os.path.dirname(
                          os.path.abspath(__file__))), ".test_data"))

from core.lesson_generator import plan_lesson
from core.lesson_content import generate_content
from core.lesson_whiteboard import (
    content_to_lesson_spec, validate_lesson_spec, SPEC_VERSION,
)


def _spec(msg="les over procenten voor vmbo 2", **kw):
    plan = plan_lesson(msg, **kw)
    content = generate_content(plan)
    return content_to_lesson_spec(content)


class _Server:
    """Real _Handler on an ephemeral port (no pywebview needed —
    the handler is plain http.server)."""

    def __init__(self):
        import apps.whiteboard_window as ww
        self.ww = ww
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), ww._Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       daemon=True)
        self.thread.start()
        # reset module-level IPC state
        with ww._pending_lock:
            ww._pending.clear()
        with ww._lesson_results_lock:
            ww._lesson_results.clear()
        with ww._state_report_lock:
            ww._state_report.clear()
        with ww._lesson_rids_lock:
            ww._lesson_rids.clear()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def post(self, path, obj, raw=None):
        data = raw if raw is not None else json.dumps(obj).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}",
                    timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()


class TestLessonSpec(unittest.TestCase):
    def test_spec_shape(self):
        spec = _spec()
        self.assertEqual(spec["spec_version"], SPEC_VERSION)
        self.assertTrue(spec["title"].startswith("Les:"))
        self.assertTrue(spec["pages"])
        for p in spec["pages"]:
            self.assertIsInstance(p["name"], str)
            self.assertTrue(p["name"])
            self.assertIsInstance(p["items"], list)
            self.assertTrue(p["items"])
            for it in p["items"]:
                self.assertIn(it["kind"],
                              {"text", "formula", "function", "segment",
                               "circle", "triangle", "polygon",
                               "ellipse", "point", "expressie"})

    def test_page_count_preserved(self):
        # explicit "3 pagina's" → page plans honored
        spec = _spec("maak drie pagina's met uitleg en oefeningen "
                     "over breuken")
        content_pages = len(generate_content(
            plan_lesson("maak drie pagina's met uitleg en "
                        "oefeningen over breuken")).pages)
        self.assertEqual(len(spec["pages"]), content_pages)
        self.assertGreaterEqual(len(spec["pages"]), 1)

    def test_validate_clean(self):
        spec = _spec()
        self.assertEqual(validate_lesson_spec(spec), [])

    def test_validate_problems(self):
        self.assertTrue(validate_lesson_spec({}))
        self.assertTrue(validate_lesson_spec(
            {"title": "x", "pages": [{"name": "p",
                                      "items": [{"kind": "script"}]}]}))
        self.assertTrue(validate_lesson_spec(
            {"title": "x", "pages": [{"name": "p", "items": [
                {"kind": "text", "x": "abc"}]}]}))

    def test_json_serializable_and_bounded(self):
        spec = _spec("les over kwadratische functies voor havo 3")
        raw = json.dumps({"request_id": "t", "payload": spec},
                         ensure_ascii=False).encode()
        self.assertLess(len(raw), 2 * 1024 * 1024)
        self.assertLessEqual(len(spec["pages"]), 30)
        for p in spec["pages"]:
            self.assertLessEqual(len(p["items"]), 400)

    def test_empty_content_raises(self):
        class _Empty:
            sections = ()
            pages = ()
            topic = "x"
        with self.assertRaises(ValueError):
            content_to_lesson_spec(_Empty())

    def test_stats_reported(self):
        spec = _spec()
        st = spec["stats"]
        self.assertEqual(st["page_count"], len(spec["pages"]))
        self.assertGreater(st["item_count"], 0)
        self.assertIn("skipped_items", st)


class TestWhiteboardIpc(unittest.TestCase):
    def setUp(self):
        self.srv = _Server()

    def tearDown(self):
        self.srv.close()

    def test_lesson_accepted_and_queued(self):
        spec = _spec()
        code, _ = self.srv.post("/__wb_lesson",
                                {"request_id": "r1", "payload": spec})
        self.assertEqual(code, 202)
        code, body = self.srv.get("/__wb_pending")
        self.assertEqual(code, 200)
        jobs = json.loads(body)
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0]["__lesson__"])
        self.assertEqual(jobs[0]["request_id"], "r1")
        self.assertEqual(jobs[0]["payload"]["title"], spec["title"])
        # queue drained
        code, body = self.srv.get("/__wb_pending")
        self.assertEqual(json.loads(body), [])

    def test_lesson_rejects_bad_requests(self):
        code, _ = self.srv.post("/__wb_lesson", {"payload": {}})
        self.assertEqual(code, 400)  # geen request_id
        code, _ = self.srv.post("/__wb_lesson",
                                {"request_id": "r", "payload": "x"})
        self.assertEqual(code, 400)
        code, _ = self.srv.post("/__wb_lesson",
                                {"request_id": "x" * 100,
                                 "payload": {"title": "t"}})
        self.assertEqual(code, 400)

    def test_lesson_payload_limit(self):
        big = {"request_id": "r",
               "payload": {"title": "t", "pad": "x" * (2 * 1024 * 1024)}}
        code, _ = self.srv.post("/__wb_lesson", big)
        self.assertEqual(code, 413)

    def test_duplicate_request_id_queues_once(self):
        """H: dubbele IPC-request met zelfde request_id → één job."""
        spec = _spec()
        for _ in range(2):
            code, _ = self.srv.post("/__wb_lesson",
                                    {"request_id": "dup1",
                                     "payload": spec})
            self.assertEqual(code, 202)
        code, body = self.srv.get("/__wb_pending")
        jobs = [j for j in json.loads(body) if j.get("__lesson__")]
        self.assertEqual(len(jobs), 1)
        # andere request_id → wél nieuwe job
        code, _ = self.srv.post("/__wb_lesson",
                                {"request_id": "dup2",
                                 "payload": spec})
        self.assertEqual(code, 202)
        code, body = self.srv.get("/__wb_pending")
        jobs = [j for j in json.loads(body) if j.get("__lesson__")]
        self.assertEqual(len(jobs), 1)

    def test_result_roundtrip(self):
        res = {"request_id": "r9", "ok": True, "page_count": 2,
               "object_count": 40}
        code, _ = self.srv.post("/__wb_lesson_result", res)
        self.assertEqual(code, 204)
        code, body = self.srv.get("/__wb_lesson_result?request_id=r9")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["ok"])
        code, _ = self.srv.get("/__wb_lesson_result?request_id=none")
        self.assertEqual(code, 404)

    def test_state_report_and_read(self):
        code, _ = self.srv.get("/__wb_state")
        self.assertEqual(code, 404)  # nog geen rapport
        code, _ = self.srv.post("/__wb_state_report", {
            "document_id": "d1", "document_name": "Les",
            "page_count": 3, "page_names": ["a", "b", "c"],
            "active_page": 0})
        self.assertEqual(code, 204)
        code, body = self.srv.get("/__wb_state")
        self.assertEqual(code, 200)
        st = json.loads(body)
        self.assertEqual(st["document_id"], "d1")
        self.assertEqual(st["page_count"], 3)
        self.assertIn("_reported_at", st)


class TestClientHelpers(unittest.TestCase):
    def setUp(self):
        self.srv = _Server()
        from apps import whiteboard as wb
        self.wb = wb
        self._old_port = wb._port
        wb._port = self.srv.port

    def tearDown(self):
        self.wb._port = self._old_port
        self.srv.close()

    def test_post_and_get_lesson_result(self):
        ok = self.wb.post_lesson(self.srv.port, "c1", {"title": "t"})
        self.assertTrue(ok)
        # simuleer webapp-result
        code, _ = self.srv.post("/__wb_lesson_result",
                                {"request_id": "c1", "ok": True})
        res = self.wb.get_lesson_result(self.srv.port, "c1",
                                        timeout=3.0)
        self.assertIsNotNone(res)
        self.assertTrue(res["ok"])

    def test_get_whiteboard_state(self):
        st = self.wb.get_whiteboard_state(self.srv.port)
        self.assertIsNone(st)  # nog geen rapport → 404 → None
        self.srv.post("/__wb_state_report", {"document_id": "d"})
        st = self.wb.get_whiteboard_state(self.srv.port)
        self.assertEqual(st["document_id"], "d")


class TestCatalogTools(unittest.TestCase):
    def test_tools_registered(self):
        from core.ai_tools.catalog import build_catalog
        reg = build_catalog()
        for name in ("whiteboard.get_state", "whiteboard.add_lesson"):
            t = reg.get(name)
            self.assertIsNotNone(t, name)
        self.assertEqual(reg.get("whiteboard.get_state")
                         .permission_level, 0)
        self.assertTrue(reg.get("whiteboard.add_lesson").mutating)

    def test_get_state_unavailable_without_host(self):
        from core.ai_tools import catalog as cat
        from apps import whiteboard as wb
        old_port = wb._port
        old_host, old_fb = wb._ensure_host, wb._ensure_fallback
        try:
            wb._port = None
            wb._ensure_host = lambda: None
            wb._ensure_fallback = lambda: None
            out = cat._h_whiteboard_get_state()
            self.assertFalse(out["available"])
            self.assertEqual(out["error"],
                             "whiteboard_host_onbereikbaar")
        finally:
            wb._port = old_port
            wb._ensure_host, wb._ensure_fallback = old_host, old_fb

    def test_add_lesson_rejects_invalid_spec(self):
        from core.ai_tools import catalog as cat
        with self.assertRaises(ValueError):
            cat._h_whiteboard_add_lesson({"bogus": True})

    def test_add_lesson_delivers_valid_spec(self):
        from core.ai_tools import catalog as cat
        from apps import whiteboard as wb
        spec = _spec()
        captured = {}
        old = wb.deliver_lesson
        try:
            def _fake(payload, timeout=30.0, request_id=None):
                captured["payload"] = payload
                captured["request_id"] = request_id
                return {"ok": True, "page_count": 1}
            wb.deliver_lesson = _fake
            out = cat._h_whiteboard_add_lesson(spec)
            self.assertTrue(out["ok"])
            self.assertEqual(captured["payload"]["title"], spec["title"])
        finally:
            wb.deliver_lesson = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
