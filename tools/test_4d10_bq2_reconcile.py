"""Fase 4D.10 — BQ-2 index/doc reconciliatie (live WebView2).

Start een echte whiteboard-host met MARWANAOS_WB_PAGE=/app/test/
storage-bq2.html op een geïsoleerde storage. De browser-harness
injecteert de index-fout in het échte WebStorageBackend en POSTet
resultaten naar /__wb_state_report.

Run: .venv/Scripts/python.exe tools/test_4d10_bq2_reconcile.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import wb_storage_probe as P  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PAGE = "/app/test/storage-bq2.html"


class _PageHost:
    "Host met MARWANAOS_WB_PAGE —kopie van wb_storage_probe.Host"

    def __init__(self, storage: Path, port: int):
        env = dict(os.environ)
        env["MARWANAOS_DATA_DIR"] = str(storage)
        env["MARWANAOS_WB_PAGE"] = PAGE
        env["PYTHONUTF8"] = "1"
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "apps.whiteboard_window", str(port)],
            cwd=str(REPO), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", env=env)
        self.wbport = None
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            line = self.proc.stdout.readline() if self.proc.stdout else ""
            if line:
                if line.startswith("WBPORT "):
                    self.wbport = int(line.split()[1])
                    break
            elif self.proc.poll() is not None:
                break
            else:
                time.sleep(0.05)
        import threading
        def _drain():
            try:
                for _l in self.proc.stdout:
                    pass
            except Exception:
                pass
        threading.Thread(target=_drain, daemon=True).start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.wbport}"

    def state(self):
        st, body = P._http(self.base + "/__wb_state")
        try:
            return st, json.loads(body)
        except Exception:
            return st, None

    def shutdown(self, timeout=45.0):
        P._http(self.base + "/__wb_shutdown", "POST")
        try:
            return self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return self.proc.wait()


class TestBQ2Reconcile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = Path(tempfile.mkdtemp(prefix="marwana_wb_bq2_"))
        cls.port = P._free_port()
        cls.host = _PageHost(cls.storage, cls.port)
        if not cls.host.wbport:
            raise RuntimeError("wb-host start mislukt")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.host.shutdown()
        except Exception:
            pass

    def test_browser_harness_results(self):
        """Wacht tot de testpagina haar results POSTet."""
        deadline = time.monotonic() + 120
        body = None
        while time.monotonic() < deadline:
            st, body = self.host.state()
            if st == 200 and isinstance(body, dict) and \
                    body.get("__bq2_test"):
                break
            time.sleep(1.0)
        self.assertIsNotNone(body, "geen testresultaten ontvangen")
        self.assertTrue(body.get("__bq2_test"))
        results = body.get("results") or []
        failed = [r for r in results if not r.get("pass")]
        for r in results:
            print(("PASS " if r["pass"] else "FAIL ") +
                  r["name"] + (" — " + r.get("detail", "")
                               if r.get("detail") else ""))
        self.assertEqual(body.get("failed"), 0,
                         f"{len(failed)} tests gefaald")
        self.assertGreaterEqual(body.get("total"), 20,
                                "te weinig scenarios gedraaid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
