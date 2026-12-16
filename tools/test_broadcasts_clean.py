"""Guard: repo broadcasts.json must stay a clean production feed.

The file is committed to main and published to clients via
core/broadcast_sync.py (raw.githubusercontent fetch). Test/dev
broadcasts must never ship in a release — the release pipeline
blocks on them, and this test catches regressions earlier.
"""

import json
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BROADCASTS = PROJECT_ROOT / "broadcasts.json"

TEST_MARKERS = ("HI WORLD", '"title": "Test"', "hello world")


class BroadcastsCleanTest(unittest.TestCase):
    def test_file_is_valid_json_list(self):
        data = json.loads(BROADCASTS.read_text(encoding="utf-8"))
        self.assertIsInstance(data, list)

    def test_no_test_data_markers(self):
        text = BROADCASTS.read_text(encoding="utf-8")
        for marker in TEST_MARKERS:
            self.assertNotIn(marker, text,
                             f"broadcasts.json contains test marker: {marker}")

    def test_pipeline_guard_would_pass(self):
        # Mirror of core/release_pipeline.py prepare/validate checks.
        text = BROADCASTS.read_text(encoding="utf-8", errors="replace")
        self.assertNotIn("HI WORLD", text)
        self.assertNotIn('"test"', text.lower())


if __name__ == "__main__":
    unittest.main()
