"""Fase 4D.9 — BQ-1/BQ-3 Whiteboard storage-safety tests (live webview).

Drives a REAL whiteboard host on an isolated MARWANAOS_DATA_DIR with
incompressible inserts, then asserts the new /__wb_state fields:
  save_state, has_unsaved_changes, doc_bytes, storage_warning,
  last_save_error.

Coverage:
  test_01_initial_state_clean      A + I + E (velden aanwezig, geen warn)
  test_02_growth_triggers_warning  B (doc_bytes >= 4MiB -> warning)
  test_03_quota_error_state        C + D (opslaan faalt -> error+unsaved)
  test_04_error_state_bounded      G (herhaalde fouten: bounded report)
  test_05_fields_document_bound    H (velden staan bij document_id)

F (herstel na fout) en J (export bij fout) zijn CODE-VERIFIED in
het 4D.9-rapport — de QuotaExceededError is in deze runtime niet
controlled weg te nemen, dus een live error->saved-transitie is
hier niet reproduceerbaar.

Run: .venv/Scripts/python.exe tools/test_4d9_storage_safety.py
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

WARN_BYTES = 4 * 1024 * 1024
REPORT_KEYS = {
    "document_id", "document_name", "page_count", "page_names",
    "active_page", "lesson_mode", "save_state", "has_unsaved_changes",
    "doc_bytes", "storage_warning", "last_save_error",
}


def _insert(h, batch, n=200, chars=4000):
    st, _ = P._http(h.base + "/__wb_insert", "POST",
                    P.make_items(n, chars, f"bq{batch}", random_text=True))
    return st


def _state(h):
    st, body = h.state()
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


class TestStorageSafety(unittest.TestCase):
    """Één host-sessie; tests lopen alfabetisch in de bedoelde volgorde."""

    @classmethod
    def setUpClass(cls):
        cls.storage = Path(tempfile.mkdtemp(prefix="marwana_wb_bq_"))
        cls.port = P._free_port()
        cls.host = P.Host(cls.storage, cls.port)
        if not cls.host.wbport:
            raise RuntimeError("wb-host start mislukt")
        P._http(cls.host.base + "/__wb_show", "POST")
        cls.host.wait_state()
        cls._require_live_drain()
        cls.batch = 0

    @classmethod
    def _require_live_drain(cls):
        """Precondition: de webapp moet /__wb_pending daadwerkelijk
        pollen. De JS-poll draait alleen als ``document.hidden`` false
        is — d.w.z. het getoonde WebView2-venster mag niet geminimaliseerd
        of volledig geoccludeerd zijn (en niet gesloten). Anders blijft
        de insert-queue staan en zou elke test als timeout falen terwijl
        de opslagcode zelf niet het probleem is.

        Probe: kleine insert + doc_bytes-groei als bewijs dat de queue
        drains. Faalt dit, dan is de HOST-omgeving ontoereikend — een
        expliciete skip, geen verborgen timeout-FAIL.
        """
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

    def _next_batch(self):
        type(self).batch += 1
        return _insert(self.host, type(self).batch)

    # --- A + E + I: initiële staat is clean, velden aanwezig -------------
    def test_01_initial_state_clean(self):
        s = _wait_for(self.host, lambda d: d.get("save_state") == "saved",
                      timeout=40)
        self.assertIsNotNone(s, "geen state-report ontvangen")
        self.assertTrue(REPORT_KEYS <= set(s),
                        f"ontbrekende velden: {REPORT_KEYS - set(s)}")
        self.assertIn(s["save_state"], ("saved", "dirty", "saving"))
        self.assertFalse(s["storage_warning"], "warn bij klein doc?")
        self.assertLess(s["doc_bytes"], WARN_BYTES)
        self.assertIsNone(s["last_save_error"])
        self.assertIsInstance(s["has_unsaved_changes"], bool)

    # --- B: groei voorbij 4MiB triggert de waarschuwing ------------------
    def test_02_growth_triggers_warning(self):
        s = None
        for _ in range(12):
            self.assertEqual(self._next_batch(), 204)
            s = _wait_for(
                self.host,
                lambda d: (d.get("doc_bytes") or 0) >= WARN_BYTES,
                timeout=15)
            if s and s.get("doc_bytes", 0) >= WARN_BYTES:
                break
            time.sleep(2)
        self.assertIsNotNone(s)
        self.assertGreaterEqual(s["doc_bytes"], WARN_BYTES,
                                "doc_bytes kwam niet over 4MiB")
        self.assertTrue(s["storage_warning"],
                        "storage_warning niet actief boven 4MiB")
        self.assertEqual(s["save_state"], "saved",
                         "opslaan zou nog moeten slagen onder quota")

    # --- C + D: quota-fout -> error + unsaved blijft staan ---------------
    def test_03_quota_error_state(self):
        s = None
        for _ in range(18):
            self._next_batch()
            s = _wait_for(
                self.host,
                lambda d: d.get("save_state") == "error",
                timeout=20)
            if s and s.get("save_state") == "error":
                break
            time.sleep(2)
        self.assertIsNotNone(s, "nooit error-state bereikt (quota?)")
        self.assertEqual(s["save_state"], "error")
        self.assertTrue(s["has_unsaved_changes"],
                        "error-state moet unsaved_changes=true geven")
        self.assertTrue(s["last_save_error"],
                        "last_save_error moet de fout benoemen")
        self.assertLess(len(s["last_save_error"]), 400,
                        "foutmelding te lang (lek?)")
        self.assertTrue(s["storage_warning"])

    # --- G: herhaalde fouten blijven bounded, geen growth -----------------
    def test_04_error_state_bounded(self):
        before = _state(self.host)
        self.assertIsNotNone(before)
        size0 = len(json.dumps(before))
        for _ in range(3):
            self._next_batch()
            time.sleep(4)
        after = _wait_for(self.host,
                          lambda d: d.get("save_state") == "error",
                          timeout=15)
        self.assertIsNotNone(after)
        self.assertEqual(after["save_state"], "error")
        self.assertEqual(set(after) - {"_reported_at"},
                         set(before) - {"_reported_at"},
                         "report veldenSET veranderde")
        self.assertLess(len(json.dumps(after)), 4096,
                        "state-report growt onbegrensd")
        self.assertTrue(after["has_unsaved_changes"])

    # --- H: storage-velden zijn aan document_id gebonden ------------------
    def test_05_fields_document_bound(self):
        s = _state(self.host)
        self.assertIsNotNone(s)
        self.assertTrue(s.get("document_id"), "document_id ontbreekt")
        # alle storage-velden rapporteren over DIT document
        self.assertIn("doc_bytes", s)
        self.assertIn("storage_warning", s)
        self.assertIn("save_state", s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
