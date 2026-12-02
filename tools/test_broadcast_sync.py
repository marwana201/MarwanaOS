"""Tests for Phase A.2 F4: accurate broadcast sync commit messages."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.broadcast_sync import _commit_message


class TestCommitMessage(unittest.TestCase):
    def test_publish_message(self):
        items = [{"title": "Maintenance window"}]
        msg = _commit_message(items, "publish")
        self.assertIn("publish", msg)
        self.assertIn("Maintenance window", msg)
        self.assertTrue(msg.startswith("chore(broadcast):"))

    def test_retract_message(self):
        items = [{"title": "Old announcement"}]
        msg = _commit_message(items, "retract")
        self.assertIn("retract", msg)
        self.assertNotIn("publish", msg)
        self.assertIn("Old announcement", msg)

    def test_unknown_action_falls_back_to_publish(self):
        """Only whitelisted verbs reach the commit message."""
        items = [{"title": "X"}]
        msg = _commit_message(items, "rm -rf ; evil")
        self.assertIn("publish", msg)
        self.assertNotIn("rm -rf", msg)
        self.assertNotIn("evil", msg)

    def test_empty_items(self):
        msg = _commit_message([], "retract")
        self.assertIn("retract", msg)
        self.assertIn("broadcast", msg)

    def test_long_title_truncated(self):
        items = [{"title": "T" * 200}]
        msg = _commit_message(items, "publish")
        self.assertLessEqual(len(msg), len("chore(broadcast): publish ''") + 60)


if __name__ == "__main__":
    unittest.main()
