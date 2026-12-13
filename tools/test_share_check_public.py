"""WP-SHARE-08 — SSRF-hardening tests voor check_public.

_test surface:_ ``apps.whiteboard_window._url_matches_origin`` en
``_check_public_url`` — de desktop-side beschikbaarheidscheck die de
puur lokale HTTP(S)-bestemming strikt tot de official share-origin
beperkt. Geen externe systems; redirect-tests gebruiken lokale
``http.server``-instanties op 127.0.0.1.

Run: PYTHONPATH=. python -m pytest tools/test_share_check_public.py
"""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apps import whiteboard_window as wbw  # noqa: E402


ORIGIN = "https://lessen.marwanaos.example"


class UrlMatchTests(unittest.TestCase):
    """Pure URL↔origin-validatie — geen netwerk."""

    def ok(self, url, origin=ORIGIN):
        return wbw._url_matches_origin(url, origin)

    def test_official_host_accepted(self):
        self.assertTrue(self.ok(f"{ORIGIN}/les/abc123_-XYZ"))
        self.assertTrue(self.ok(f"{ORIGIN}/les/t?x=1"))

    def test_unknown_external_host_rejected(self):
        self.assertFalse(self.ok("https://evil.example/les/t"))
        self.assertFalse(self.ok("https://lessen.marwanaos.example.evil.com/les/t"))
        self.assertFalse(self.ok("https://sub.lessen.marwanaos.example/les/t"))

    def test_http_rejected_when_origin_https(self):
        self.assertFalse(self.ok("http://lessen.marwanaos.example/les/t"))

    def test_loopback_private_linklocal_rejected(self):
        for h in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254",
                  "[::1]", "[fd00::1]", "localhost"):
            self.assertFalse(self.ok(f"https://{h}/les/t"), h)
            self.assertFalse(self.ok(f"http://{h}:8080/x"), h)

    def test_userinfo_rejected(self):
        self.assertFalse(self.ok("https://user:pw@lessen.marwanaos.example/les/t"))
        self.assertFalse(self.ok("https://lessen.marwanaos.example@evil.com/"))

    def test_unexpected_ports_rejected(self):
        self.assertFalse(self.ok("https://lessen.marwanaos.example:8443/les/t"))
        self.assertFalse(self.ok("https://lessen.marwanaos.example:4430/les/t"))
        self.assertTrue(self.ok("https://lessen.marwanaos.example:443/les/t"))

    def test_scheme_case_and_default_port(self):
        self.assertTrue(self.ok("HTTPS://LESSEN.MARWANAOS.EXAMPLE/les/t"))
        self.assertFalse(self.ok("ftp://lessen.marwanaos.example/les/t"))
        self.assertFalse(self.ok("lessen.marwanaos.example/les/t"))  # geen scheme

    def test_origin_with_explicit_port(self):
        o = "http://127.0.0.1:47832"
        self.assertTrue(self.ok("http://127.0.0.1:47832/app/x", o))
        self.assertFalse(self.ok("http://127.0.0.1:9999/app/x", o))
        self.assertFalse(self.ok("http://localhost:47832/app/x", o))

    def test_empty_and_garbage(self):
        for u in ("", "not a url", "http://", "https://"):
            self.assertFalse(self.ok(u), u)


class _Handler(BaseHTTPRequestHandler):
    routes = {}

    def do_GET(self):  # noqa: N802
        body, code, loc = self.routes.get(
            self.path, (b"ok", 200, None))
        if loc:
            self.send_response(302)
            self.send_header("Location", loc)
            self.end_headers()
            return
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class CheckPublicIntegrationTests(unittest.TestCase):
    """Echte lokale servers — redirect- en host-validatie end-to-end."""

    @classmethod
    def setUpClass(cls):
        cls.s1 = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.s2 = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port1, cls.port2 = (s.server_address[1] for s in (cls.s1, cls.s2))
        cls.origin = f"http://127.0.0.1:{cls.port1}"
        for t in (threading.Thread(target=cls.s1.serve_forever, daemon=True),
                  threading.Thread(target=cls.s2.serve_forever, daemon=True)):
            t.start()

    @classmethod
    def tearDownClass(cls):
        cls.s1.shutdown(); cls.s2.shutdown()

    def set_routes(self, r1, r2=None):
        _Handler.routes = dict(r1)
        if r2 is not None:
            _Handler.routes.update(r2)

    def check(self, url, origin=None):
        return wbw._check_public_url(url, origin or self.origin)

    def test_same_origin_200(self):
        self.set_routes({"/les/t": (b"viewer", 200, None)})
        r = self.check(f"{self.origin}/les/t")
        self.assertTrue(r["ok"])
        self.assertEqual(r["data"]["http_status"], 200)
        self.assertTrue(r["data"]["reachable"])

    def test_same_origin_redirect_followed(self):
        self.set_routes({
            "/les/t": (b"", 302, "/les/final"),
            "/les/final": (b"viewer", 200, None)})
        r = self.check(f"{self.origin}/les/t")
        self.assertEqual(r["data"]["http_status"], 200)

    def test_redirect_to_other_port_not_followed(self):
        # self.origin is port1; redirect naar port2 (andere 'host:port')
        # mag niet gevolgd worden → 302 als eindstatus.
        self.set_routes({
            "/les/t": (b"", 302, f"http://127.0.0.1:{self.port2}/internal")})
        r = self.check(f"{self.origin}/les/t")
        self.assertTrue(r["ok"])
        self.assertEqual(r["data"]["http_status"], 302)

    def test_foreign_host_rejected_without_network(self):
        # Moet bad_url geven zonder dat er überhaupt een connectie
        # geprobeerd wordt (andere host ≠ origin).
        with mock.patch("urllib.request.build_opener") as bo:
            r = self.check("https://evil.example/les/t")
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "bad_url")
        bo.assert_not_called()

    def test_private_ip_rejected_without_network(self):
        with mock.patch("urllib.request.build_opener") as bo:
            r = self.check("http://169.254.169.254/latest/meta-data")
            r2 = self.check("http://192.168.0.1/")
            r3 = self.check("http://[::1]/")
        for x in (r, r2, r3):
            self.assertFalse(x["ok"])
            self.assertEqual(x["code"], "bad_url")
        bo.assert_not_called()

    def test_userinfo_and_port_rejected(self):
        for u in (f"http://u:p@127.0.0.1:{self.port1}/x",
                  f"http://127.0.0.1:{self.port1+1}/x"):
            with mock.patch("urllib.request.build_opener") as bo:
                r = self.check(u)
            self.assertEqual(r["code"], "bad_url", u)
            bo.assert_not_called()

    def test_unreachable_returns_offline_not_error(self):
        # Gesloten poort → reachable:false, offline:true (retryable).
        # Origin = de dode poort zelf (zelfde host:port-regel).
        r = self.check("http://127.0.0.1:1/les/t",
                       origin="http://127.0.0.1:1")
        self.assertTrue(r["ok"])
        self.assertFalse(r["data"]["reachable"])
        self.assertTrue(r["offline"])

    def test_dispatch_requires_config(self):
        # check_public zonder share_config → unavailable (geen SomeUrl).
        with mock.patch.object(wbw, "_share_public_origin", return_value=None):
            r = wbw.wb_share_dispatch({"action": "check_public",
                                       "url": "https://x/"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "unavailable")

    def test_dispatch_rejects_foreign_url(self):
        with mock.patch.object(wbw, "_share_public_origin",
                               return_value=ORIGIN):
            r = wbw.wb_share_dispatch(
                {"action": "check_public", "url": "https://evil.example/x"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "bad_url")


if __name__ == "__main__":
    unittest.main()
