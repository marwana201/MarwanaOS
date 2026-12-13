"""WP-Connected-4 — /__wb_open_doc IPC contract tests."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class ValidateDocTests(unittest.TestCase):
    def test_valid_native_rejected_by_host_validator(self):
        # host validator enforces the CANONICAL share shape only as a
        # sanity gate; the webapp does the real format check.
        from apps.whiteboard import validate_wb_document
        good = {"format": "MarwanaOS Whiteboard", "version": 5,
                "pages": []}
        self.assertIsNone(validate_wb_document(good))
        self.assertIsNotNone(validate_wb_document({}))
        self.assertIsNotNone(validate_wb_document(
            {"format": "MarwanaOS Whiteboard", "pages": []}))
        self.assertIsNotNone(validate_wb_document(
            {"format": "X", "version": 1, "pages": []}))
        self.assertIsNotNone(validate_wb_document(
            {"format": "MarwanaOS Whiteboard", "version": 0,
             "pages": []}))

    def test_open_shared_document_rejects_bad_doc(self):
        from apps.whiteboard import open_shared_document
        res = open_shared_document(doc=None)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "invalid_document")
        res = open_shared_document(doc={"foo": 1})
        self.assertFalse(res["ok"])


class ContractPresenceTests(unittest.TestCase):
    def test_both_hosts_implement_endpoints(self):
        for f in ("apps/whiteboard_window.py", "apps/whiteboard.py"):
            src = (ROOT / f).read_text(encoding="utf-8")
            for ep in ("/__wb_open_doc", "/__wb_doc_result",
                       "__wb_doc__"):
                self.assertIn(ep, src, f"{f} missing {ep}")

    def test_webapp_drains_doc_envelopes(self):
        src = (ROOT / "whiteboard/app/src/main.js").read_text(
            encoding="utf-8")
        for needle in ("__wb_doc__", "openSharedDocument",
                       "/__wb_doc_result", "has_unsaved_changes",
                       "unsupported_format"):
            self.assertIn(needle, src)

    def test_connected_uses_ipc_for_native_docs(self):
        src = (ROOT / "ui/connected_window.py").read_text(
            encoding="utf-8")
        self.assertIn("open_shared_document", src)
        self.assertIn("format_version", src)


if __name__ == "__main__":
    unittest.main()


class NetErrorClassificationTests(unittest.TestCase):
    """Part A — beta.5 backend-unavailable diagnostics."""

    def _cls(self, err):
        from core.connected.http import HttpClient
        return HttpClient._classify_net_error(err)

    def test_connection_refused(self):
        import urllib.error, socket
        err = urllib.error.URLError(
            ConnectionRefusedError(10061, "connection refused"))
        code, _ = self._cls(err)
        self.assertEqual(code, "connection_refused")

    def test_dns_failure(self):
        import urllib.error, socket
        err = urllib.error.URLError(
            socket.gaierror(-2, "Name or service not known"))
        code, _ = self._cls(err)
        self.assertEqual(code, "dns_failure")

    def test_timeout(self):
        import urllib.error
        err = urllib.error.URLError(TimeoutError("timed out"))
        code, _ = self._cls(err)
        self.assertEqual(code, "timeout")

    def test_tls_failure(self):
        import urllib.error, ssl
        err = urllib.error.URLError(
            ssl.SSLCertVerificationError("certificate verify failed"))
        code, _ = self._cls(err)
        self.assertEqual(code, "tls_error")

    def test_default_config_is_localhost_dev(self):
        """Documents the beta.5 root cause: no hosted backend exists,
        so an installed build defaults to localhost:8000."""
        from core.connected.config import get_config, DEFAULT_BASE_URL
        self.assertEqual(DEFAULT_BASE_URL, "http://localhost:8000")
        cfg = get_config()
        self.assertTrue(cfg.base_url.startswith("http"))
