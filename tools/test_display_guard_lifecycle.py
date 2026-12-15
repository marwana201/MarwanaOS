"""Fase 5 — Display Guard 25-cycle open/use/close lifecycle test.

Real Tk windows on the primary test machine. Each cycle:
open -> brief use -> close -> verify cleanup. After 25 cycles asserts:
no display-guard threads, no shared watcher, no leftover listeners,
no OPEN_WINDOWS entries, bounded memory growth.

Run: ``python tools/test_display_guard_lifecycle.py``
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="dgf5lc_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CYCLES = 25


class TestLifecycle25(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            cls.root = tk.Tk()
            cls.root.withdraw()
        except Exception as exc:
            raise unittest.SkipTest(f"no Tk display: {exc}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def _pump(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            try:
                self.root.update()
            except Exception:
                break
            time.sleep(0.02)

    def test_25_open_use_close_cycles(self):
        import apps.display_guard as dg
        from core.display_guard import runtime as dg_runtime
        from core.window_manager import OPEN_WINDOWS
        import psutil

        dg._instance = None
        proc = psutil.Process(os.getpid())
        proc.memory_info()          # warm
        rss_start = proc.memory_info().rss
        watcher_seen = 0
        max_dg_threads = 0
        failures = []

        for i in range(CYCLES):
            try:
                inst = dg.open_display_guard(self.root)
                self._pump(0.35)
                # "use": engine queue poll + a manual detect path
                inst.refresh_engine()
                self._pump(0.45)
                if dg_runtime.shared_watcher() is not None:
                    watcher_seen += 1
                inst.on_close()
                self._pump(0.55)

                # per-cycle invariants
                dg_threads = [t.name for t in
                              __import__("threading").enumerate()
                              if t.name.startswith("display-guard-")]
                max_dg_threads = max(max_dg_threads, len(dg_threads))
                leftovers = [w for w in OPEN_WINDOWS
                             if getattr(w, "_w", None)
                             == getattr(inst, "_w", None)]
                if leftovers:
                    failures.append(f"cycle {i}: window still registered")
                if dg._instance is not None:
                    failures.append(f"cycle {i}: singleton not cleared")
            except Exception as exc:
                failures.append(f"cycle {i}: {exc!r}")
                try:
                    dg._instance = None
                except Exception:
                    pass

        # final steady-state assertions
        dg_threads = [t.name for t in
                      __import__("threading").enumerate()
                      if t.name.startswith("display-guard-")]
        listeners = len(getattr(dg_runtime, "_listeners", []))
        watcher = dg_runtime.shared_watcher()
        rss_end = proc.memory_info().rss
        growth_mb = (rss_end - rss_start) / (1024 * 1024)

        print(f"\n[lifecycle] cycles={CYCLES} watcher_active_cycles="
              f"{watcher_seen} max_dg_threads={max_dg_threads} "
              f"final_threads={len(dg_threads)} listeners={listeners} "
              f"watcher={watcher} rss_growth={growth_mb:+.1f}MB")

        self.assertEqual(failures, [], f"cycle failures: {failures[:5]}")
        self.assertEqual(dg_threads, [], f"leftover threads: {dg_threads}")
        self.assertEqual(listeners, 0, "leftover runtime listeners")
        self.assertIsNone(watcher, "watcher still running after close")
        # GC may lag; allow generous bound — real leak would be MBs/cycle
        self.assertLess(growth_mb, 150.0,
                        f"RSS grew {growth_mb:.1f}MB over {CYCLES} cycles")


if __name__ == "__main__":
    unittest.main(verbosity=1)
