"""WP-CT-01 — Classroom Timer presentation-mode progress regression tests.

Covers the confirmed defect where ``present()`` crashed on
``CTkProgressBar.cget("value")`` (unsupported in customtkinter 6.0.0),
freezing the presentation progress bar. The fix reads the value via
``CTkProgressBar.get()``.
"""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="ct01_test_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps import classroom_timer as ct  # noqa: E402


class SourceContractCase(unittest.TestCase):
    """Headless guards on the timer source."""

    @classmethod
    def setUpClass(cls):
        cls.src = Path(ct.__file__).read_text(encoding="utf-8")

    def test_no_unsupported_cget_value(self):
        self.assertNotIn('cget("value")', self.src)
        self.assertNotIn("cget('value')", self.src)

    def test_progress_read_via_get(self):
        self.assertIn("progress.get()", self.src)

    def test_open_signature_unchanged(self):
        import inspect
        sig = inspect.signature(ct.open_classroom_timer)
        self.assertEqual(list(sig.parameters), ["app"])


class RealTkPresentationCase(unittest.TestCase):
    """Real-Tk verification of the presentation mirror loop."""

    def setUp(self):
        try:
            import customtkinter as ctk
            self.ctk = ctk
        except Exception as exc:  # pragma: no cover - env dependent
            self.skipTest(f"customtkinter unavailable: {exc}")
        try:
            self.root = ctk.CTk()
        except Exception as exc:  # pragma: no cover - no display
            self.skipTest(f"Tk display unavailable: {exc}")
        self.root.withdraw()
        self._cb_errors = []
        import tkinter
        self._orig_report = tkinter.Tk.report_callback_exception
        tkinter.Tk.report_callback_exception = (
            lambda self_, exc, val, tb: self._cb_errors.append(exc))

    def tearDown(self):
        import tkinter
        tkinter.Tk.report_callback_exception = self._orig_report
        try:
            self.root.destroy()
        except Exception:
            pass

    def _buttons(self, widget):
        found = []
        for ch in widget.winfo_children():
            if isinstance(ch, self.ctk.CTkButton):
                found.append(ch)
            found.extend(self._buttons(ch))
        return found

    def _present_button(self, window):
        for b in self._buttons(window):
            if b.cget("text") == "PRESENTATIEMODE":
                return b
        self.fail("PRESENTATIEMODE button not found")

    def test_present_mode_tracks_progress_without_crash(self):
        window = ct.open_classroom_timer(self.root)
        self.root.update_idletasks()

        # Start the countdown so progress moves.
        texts = {b.cget("text"): b for b in self._buttons(window)}
        self.assertIn("START", texts, f"buttons: {list(texts)}")
        texts["START"].invoke()
        self.root.update()

        present_btn = self._present_button(window)
        # With the old code this raised ValueError synchronously.
        present_btn.invoke()
        self.root.update()

        # Let the 200ms mirror loop tick a few times.
        for _ in range(3):
            time.sleep(0.25)
            self.root.update()

        self.assertEqual(self._cb_errors, [],
                         f"Tk callback errors: {self._cb_errors}")

        # The presentation bar mirrors the main progress bar value.
        screens = [w for w in window.winfo_children()
                   if isinstance(w, self.ctk.CTkToplevel)
                   and w is not window]
        self.assertTrue(screens, "presentation screen not created")
        screen = screens[0]
        bars = [w for w in screen.winfo_children()
                if isinstance(w, self.ctk.CTkProgressBar)]
        # bar is packed directly on screen; find recursively.
        if not bars:
            def _find(widget):
                for ch in widget.winfo_children():
                    if isinstance(ch, self.ctk.CTkProgressBar):
                        bars.append(ch)
                    _find(ch)
            _find(screen)
        self.assertTrue(bars, "presentation progress bar not found")
        main_bars = []
        def _find_main(widget):
            for ch in widget.winfo_children():
                if isinstance(ch, self.ctk.CTkProgressBar):
                    main_bars.append(ch)
                _find_main(ch)
        _find_main(window)
        self.assertTrue(main_bars)
        # Mirror polls every 200ms while the countdown ticks every 1s,
        # so allow up to ~3 ticks of lag.
        self.assertAlmostEqual(bars[0].get(), main_bars[0].get(),
                               delta=0.01)

        screen.destroy()
        window.destroy()

    def _find(self, widget, kind, text=None):
        for ch in widget.winfo_children():
            if isinstance(ch, kind) and (text is None or ch.cget("text") == text):
                return ch
            found = self._find(ch, kind, text)
            if found is not None:
                return found
        return None

    def _pump(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.root.update()
            time.sleep(0.05)

    def test_timer_lifecycle_pause_resume_reset_complete(self):
        window = ct.open_classroom_timer(self.root)
        self.root.update_idletasks()

        import re
        labels = []
        def _collect(w):
            for ch in w.winfo_children():
                if isinstance(ch, self.ctk.CTkLabel):
                    labels.append(ch)
                _collect(ch)
        _collect(window)
        timed = [l for l in labels
                 if re.fullmatch(r"\d{2}:\d{2}", l.cget("text") or "")]
        self.assertTrue(timed, f"timer display not found: {[l.cget('text') for l in labels]}")
        display = timed[0]
        bars = []
        def _bars(w):
            for ch in w.winfo_children():
                if isinstance(ch, self.ctk.CTkProgressBar):
                    bars.append(ch)
                _bars(ch)
        _bars(window)
        self.assertTrue(bars)
        bar = bars[0]

        start_btn = self._find(window, self.ctk.CTkButton, "START")
        reset_btn = self._find(window, self.ctk.CTkButton, "RESET")
        self.assertIsNotNone(start_btn)
        self.assertIsNotNone(reset_btn)

        # Initial state: full progress.
        self.assertAlmostEqual(bar.get(), 1.0, places=3)

        # Start → countdown runs, progress drops below 1.
        start_btn.invoke()
        self._pump(1.3)
        self.assertLess(bar.get(), 1.0)
        running_text = display.cget("text")

        # Pause → progress frozen across two ticks.
        start_btn.invoke()  # same button toggles to PAUSE/RESUME label
        v1 = bar.get()
        self._pump(1.1)
        self.assertAlmostEqual(bar.get(), v1, places=3,
                               msg="progress must freeze while paused")

        # Resume → progress decreases again.
        start_btn.invoke()
        self._pump(1.2)
        self.assertLess(bar.get(), v1)

        # Reset → back to full progress and START label.
        start_btn.invoke()  # pause first so reset is deterministic
        reset_btn.invoke()
        self.root.update()
        self.assertAlmostEqual(bar.get(), 1.0, places=3)
        self.assertEqual(display.cget("text"), "05:00")

        # Completion: tiny duration → alarm + progress 0.
        # The duration entry is only read by RESET/presets, so reset
        # after editing, then start.
        entry = self._find(window, self.ctk.CTkEntry)
        entry.delete(0, "end")
        entry.insert(0, "0.02")  # int(0.02) -> 0 minutes
        reset_btn.invoke()
        self.root.update()
        self.assertEqual(display.cget("text"), "00:00")
        start_btn.invoke()
        self._pump(0.5)
        self.assertEqual(display.cget("text"), "00:00")
        self.assertAlmostEqual(bar.get(), 0.0, places=3)

        # Stop alarm/timer loops before teardown to avoid stray
        # after-callbacks on the destroyed window.
        reset_btn.invoke()
        window.update()
        window.destroy()


if __name__ == "__main__":
    unittest.main()
