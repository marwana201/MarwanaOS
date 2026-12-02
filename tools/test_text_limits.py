"""Tests for core.text_limits — centralized input limits, paste
guard and counters. Tk widgets are exercised for real (hidden)."""

import unittest

from core import text_limits


class ValidateTextTests(unittest.TestCase):
    def test_empty_ok(self):
        for kind in text_limits.KINDS:
            self.assertTrue(text_limits.validate_text("", kind).ok, kind)

    def test_normal_ok(self):
        self.assertTrue(text_limits.validate_text("hello", "title").ok)
        self.assertTrue(
            text_limits.validate_text("x" * 1000, "chat_message").ok)

    def test_exact_limit_ok(self):
        for kind, limit in text_limits.KINDS.items():
            chk = text_limits.validate_text("a" * limit, kind)
            self.assertTrue(chk.ok, kind)
            self.assertEqual(chk.length, limit)

    def test_one_over_rejected(self):
        for kind, limit in text_limits.KINDS.items():
            chk = text_limits.validate_text("a" * (limit + 1), kind)
            self.assertFalse(chk.ok, kind)
            self.assertEqual(chk.limit, limit)

    def test_unicode_and_emoji_count_as_characters(self):
        # len() counts code points: emoji = 1, combining safe.
        s = "héllo 😀🎉" * 3
        chk = text_limits.validate_text(s, "title")
        self.assertTrue(chk.ok)
        self.assertEqual(chk.length, len(s))

    def test_large_string_fast(self):
        import time
        s = "x" * 5_000_000
        t0 = time.time()
        chk = text_limits.validate_text(s, "note_body")
        self.assertFalse(chk.ok)
        self.assertLess(time.time() - t0, 0.5)

    def test_non_string_safe(self):
        self.assertTrue(text_limits.validate_text(None, "title").ok)
        self.assertTrue(text_limits.validate_text(123, "title").ok)

    def test_message_has_limit(self):
        chk = text_limits.validate_text("x" * 999999, "note_body")
        self.assertIn("500.000", chk.message)


class GuardPasteTests(unittest.TestCase):
    """Real tk.Text/tk.Entry widgets, hidden — paste guard verified."""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def _paste(self, widget, text):
        widget.clipboard_clear()
        widget.clipboard_append(text)
        try:
            widget.focus_force()
        except Exception:
            pass
        self.root.update()
        widget.event_generate("<<Paste>>")
        self.root.update()

    def test_oversized_paste_blocked_content_preserved(self):
        import tkinter as tk
        w = tk.Text(self.root)
        w.pack()
        w.insert("1.0", "keep me")
        limit = text_limits.limit_for("title")
        rejected = []
        text_limits.guard_paste(
            w, "title", on_reject=lambda c: rejected.append(c))
        self._paste(w, "x" * (limit + 1))
        self.assertEqual(w.get("1.0", "end-1c"), "keep me")
        self.assertEqual(len(rejected), 1)
        self.assertFalse(rejected[0].ok)
        w.destroy()

    def test_normal_paste_inserts(self):
        import tkinter as tk
        w = tk.Text(self.root)
        w.pack()
        w.insert("1.0", "keep me")
        rejected = []
        text_limits.guard_paste(
            w, "title", on_reject=lambda c: rejected.append(c))
        self._paste(w, " and more")
        self.assertIn("and more", w.get("1.0", "end-1c"))
        self.assertEqual(rejected, [])
        w.destroy()

    def test_entry_guard_logic_and_binding(self):
        """Entry <<Paste>> delivery needs real OS focus, so verify the
        decision logic directly plus that the binding was installed."""
        import tkinter as tk
        e = tk.Entry(self.root)
        e.pack()
        e.insert(0, "a@b.c")
        limit = text_limits.limit_for("email")
        rejected = []
        text_limits.guard_paste(
            e, "email", on_reject=lambda c: rejected.append(c))
        # binding registered on the widget
        self.assertIn("on_paste", e.bind("<<Paste>>"))
        # decision logic: oversized paste would be rejected
        chk = text_limits.would_exceed(e, "x" * (limit + 1), "email")
        self.assertIsNotNone(chk)
        self.assertFalse(chk.ok)
        # normal paste allowed
        self.assertIsNone(text_limits.would_exceed(e, "short", "email"))
        e.destroy()

    def test_unicode_paste_counts_characters(self):
        import tkinter as tk
        w = tk.Text(self.root)
        w.pack()
        limit = text_limits.limit_for("title")
        rejected = []
        text_limits.guard_paste(
            w, "title", on_reject=lambda c: rejected.append(c))
        # limit emojis = exactly at limit -> allowed
        self._paste(w, "😀" * limit)
        self.assertEqual(len(rejected), 0)
        w.destroy()


class ClipboardRegressionTests(unittest.TestCase):
    """Phase II: repeated pastes, selection-replace accounting, and
    non-paste clipboard ops must keep working."""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def _paste(self, widget, text):
        widget.clipboard_clear()
        widget.clipboard_append(text)
        try:
            widget.focus_force()
        except Exception:
            pass
        self.root.update()
        widget.event_generate("<<Paste>>")
        self.root.update()

    def test_repeated_oversized_pastes_stay_fast_and_safe(self):
        import time
        import tkinter as tk
        w = tk.Text(self.root)
        w.pack()
        w.insert("1.0", "seed")
        rejected = []
        text_limits.guard_paste(
            w, "note_body", on_reject=lambda c: rejected.append(c))
        big = "x" * (text_limits.limit_for("note_body") + 10)
        t0 = time.time()
        for _ in range(10):
            self._paste(w, big)
        elapsed = time.time() - t0
        self.assertEqual(w.get("1.0", "end-1c"), "seed")
        self.assertEqual(len(rejected), 10)
        # 10 rejections of a ~500k clipboard must not take seconds
        self.assertLess(elapsed, 10.0)
        w.destroy()

    def test_selection_replace_accounted(self):
        """Pasting over a selection counts the selection as replaced,
        not added — a paste that fits after replacement must pass."""
        import tkinter as tk
        w = tk.Text(self.root)
        w.pack()
        limit = text_limits.limit_for("title")
        w.insert("1.0", "y" * limit)
        w.tag_add("sel", "1.0", "1.end")
        # selection replaces the whole line: 250 - 250 + 100 = 100 <= limit
        self.assertIsNone(text_limits.would_exceed(w, "z" * 100, "title"))
        # without the selection the same paste would exceed
        w.tag_remove("sel", "1.0", "end")
        chk = text_limits.would_exceed(w, "z" * 100, "title")
        self.assertIsNotNone(chk)
        self.assertFalse(chk.ok)
        w.destroy()

    def test_copy_cut_unaffected(self):
        import tkinter as tk
        w = tk.Text(self.root)
        w.pack()
        w.insert("1.0", "clip me")
        text_limits.guard_paste(w, "title")
        w.tag_add("sel", "1.0", "1.7")
        w.event_generate("<<Copy>>")
        self.root.update()
        self.assertEqual(w.clipboard_get(), "clip me")
        w.destroy()

    def test_paste_after_rejection_still_works(self):
        import tkinter as tk
        w = tk.Text(self.root)
        w.pack()
        w.insert("1.0", "keep")
        rejected = []
        # on_reject avoids the default modal messagebox, which would
        # block this headless test run indefinitely.
        text_limits.guard_paste(
            w, "title", on_reject=lambda c: rejected.append(c))
        limit = text_limits.limit_for("title")
        self._paste(w, "x" * (limit + 5))   # rejected
        self.assertEqual(len(rejected), 1)
        self._paste(w, " ok")               # normal paste works after
        self.assertIn(" ok", w.get("1.0", "end-1c"))
        w.destroy()


class CounterTests(unittest.TestCase):
    def test_counter_kinds_subset(self):
        for kind in ("chat_message", "ai_prompt", "note_body"):
            self.assertIn(kind, text_limits.COUNTER_KINDS)
        self.assertNotIn("email", text_limits.COUNTER_KINDS)
        self.assertNotIn("title", text_limits.COUNTER_KINDS)


if __name__ == "__main__":
    unittest.main()
