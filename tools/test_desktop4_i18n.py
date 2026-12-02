"""Desktop 4.0 Increment 3 — localization completeness tests."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestLocaleParity(unittest.TestCase):
    """nl.json and en.json must stay key-complete against each other."""

    @classmethod
    def setUpClass(cls):
        cls.nl = json.loads((ROOT / "locales" / "nl.json").read_text(encoding="utf-8"))
        cls.en = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))

    def test_both_parse_and_nonempty(self):
        self.assertGreater(len(self.nl), 500)
        self.assertGreater(len(self.en), 500)

    def test_key_parity(self):
        self.assertEqual(set(self.nl), set(self.en),
                         f"nl-only={sorted(set(self.nl)-set(self.en))[:5]} "
                         f"en-only={sorted(set(self.en)-set(self.nl))[:5]}")

    def test_no_empty_translations(self):
        for lang, cat in (("nl", self.nl), ("en", self.en)):
            empty = [k for k, v in cat.items() if not str(v).strip()]
            self.assertEqual(empty, [], f"{lang} empty keys: {empty[:5]}")

    def test_desktop_keys_present(self):
        # Spot-check keys the desktop surfaces rely on.
        for key in ("settings.notifications", "notif.cat.all"):
            self.assertIn(key, self.nl)
            self.assertIn(key, self.en)


if __name__ == "__main__":
    unittest.main(verbosity=2)
