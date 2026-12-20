"""MS-06d.2 Fase 4 — deterministic quota/error-path test for the
whiteboard DocumentStore, replacing the environment-dependent real
quota exhaustion of test_4d9_storage_safety (IndexedDB quota is a
fraction of free disk — unreachable without filling the drive).

Technique: the host exposes /__wb_eval which evaluates JS inside the
WebView2. ``window.__wb.docStore.backend.save`` is wrapped so it can
be toggled to reject with a DOMException named ``QuotaExceededError``
— exercising the REAL error path (flush -> catch -> state 'error' ->
state report) without touching disk quota, system settings, or real
user data. Storage dir is an isolated temp MARWANAOS_DATA_DIR.

Covered (mirrors 4D.9 C/D/F which were NOT reproducible live):
  * save failure -> save_state 'error' + has_unsaved_changes
  * last_save_error present, named, bounded (<400 chars)
  * recovery: save succeeds again after fault removed -> 'saved'

Run: .venv/Scripts/python.exe tools/test_4d9_quota_injection.py
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import wb_storage_probe as P  # noqa: E402

PATCH_JS = """(() => {
  const ds = window.__wb && window.__wb.docStore;
  if (!ds || !ds.backend) return 'NO_DOCSTORE';
  if (!ds.__origSave) ds.__origSave = ds.backend.save.bind(ds.backend);
  ds.backend.save = (j) => window.__wbQFail
    ? Promise.reject(new DOMException(
        'The quota has been exceeded.', 'QuotaExceededError'))
    : ds.__origSave(j);
  return 'PATCHED';
})()"""

SET_FAIL_JS = "window.__wbQFail = %s; 'ok'"


def _eval(h, expr):
    import urllib.parse
    st, raw = P._http(
        h.base + "/__wb_eval?expr=" + urllib.parse.quote(expr), "GET")
    try:
        body = json.loads(raw)
    except Exception:
        return None
    if st != 200 or not isinstance(body, dict):
        return None
    return body.get("result")


def _state(h):
    st, raw = P._http(h.base + "/__wb_state", "GET")
    try:
        body = json.loads(raw)
    except Exception:
        return None
    return body if st == 200 and isinstance(body, dict) else None


def _wait_for(h, pred, timeout=30.0, interval=1.0):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        last = _state(h)
        if last and pred(last):
            return last
        time.sleep(interval)
    return last


def _insert(h, tag="qf"):
    return P._http(h.base + "/__wb_insert", "POST",
                   P.make_items(5, 500, tag))


class TestQuotaInjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = Path(tempfile.mkdtemp(prefix="marwana_wb_quota_"))
        cls.port = P._free_port()
        cls.host = P.Host(cls.storage, cls.port)
        if not cls.host.wbport:
            raise RuntimeError("wb-host start mislukt")
        P._http(cls.host.base + "/__wb_show", "POST")
        cls.host.wait_state()
        cls._require_live_drain()

    @classmethod
    def _require_live_drain(cls):
        """Same precondition as test_4d9: the webapp only polls
        /__wb_pending while its WebView2 is visible — otherwise every
        assertion would timeout for environmental reasons. Explicit
        skip, never a hidden FAIL."""
        base = _state(cls.host) or {}
        base_bytes = base.get("doc_bytes") or 0
        P._http(cls.host.base + "/__wb_insert", "POST",
                P.make_items(3, 200, "drainprobe"))
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            s = _state(cls.host)
            if s and (s.get("doc_bytes") or 0) > base_bytes:
                return
            time.sleep(1)
        try:
            cls.host.shutdown()
        except Exception:
            pass
        raise unittest.SkipTest(
            "live whiteboard host vereist een zichtbare, niet-"
            "geoccludeerde WebView2 (pending-queue drain inactive)")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.host.shutdown()
        except Exception:
            pass

    def test_01_patch_backend(self):
        result = _eval(self.host, PATCH_JS)
        self.assertEqual(result, "PATCHED",
                         f"backend patch mislukt: {result!r}")

    def test_02_quota_error_state(self):
        _eval(self.host, SET_FAIL_JS % "true")
        try:
            _insert(self.host, "qf-err")
            s = _wait_for(
                self.host,
                lambda d: d.get("save_state") == "error",
                timeout=40)
            self.assertIsNotNone(s, "save_state 'error' nooit bereikt")
            self.assertEqual(s["save_state"], "error")
            self.assertTrue(s["has_unsaved_changes"],
                            "error-state moet unsaved_changes=true geven")
            err = s.get("last_save_error") or ""
            self.assertTrue(err, "last_save_error ontbreekt")
            self.assertIn("QuotaExceededError", err)
            self.assertLess(len(err), 400,
                            "foutmelding te lang (lek?)")
        finally:
            _eval(self.host, SET_FAIL_JS % "false")

    def test_03_recovery_after_fault(self):
        # Fout is in test_02 weer uitgeschakeld; nieuwe insert moet
        # weer 'saved' worden — de live error->saved-transitie die de
        # 4D.9-suite-code-verified noemde maar niet kon reproduceren.
        _insert(self.host, "qf-rec")
        s = _wait_for(
            self.host,
            lambda d: d.get("save_state") == "saved",
            timeout=40)
        self.assertIsNotNone(s, "save_state 'saved' nooit herreikt")
        self.assertEqual(s["save_state"], "saved")
        self.assertFalse(s["has_unsaved_changes"])
        self.assertIsNone(s.get("last_save_error"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
