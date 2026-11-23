"""Unit tests for the MarwanaOS Atomic Storage Service."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.storage import atomic_write, read_json, safe_modify_json, write_json


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_atomic_write_text_and_binary(self):
        txt_path = self.base_path / "hello.txt"
        self.assertTrue(atomic_write(txt_path, "Hello MarwanaOS!"))
        self.assertEqual(txt_path.read_text(encoding="utf-8"), "Hello MarwanaOS!")

        bin_path = self.base_path / "data.bin"
        self.assertTrue(atomic_write(bin_path, b"\x00\xFF\xAA\x55"))
        self.assertEqual(bin_path.read_bytes(), b"\x00\xFF\xAA\x55")

    def test_write_and_read_json(self):
        json_path = self.base_path / "config.json"
        data = {
            "app": "MarwanaOS",
            "version": "3.0",
            "items": [1, 2, 3],
            "unicode": "Wiskunde & Meetkunde ∫ α ± √x",
        }
        self.assertTrue(write_json(json_path, data))

        loaded = read_json(json_path)
        self.assertEqual(loaded, data)

    def test_read_missing_and_corrupt_json(self):
        # Missing
        missing_path = self.base_path / "non_existent.json"
        self.assertIsNone(read_json(missing_path))
        self.assertEqual(read_json(missing_path, default={"empty": True}), {"empty": True})

        # Corrupted
        corrupt_path = self.base_path / "corrupt.json"
        corrupt_path.write_text("{invalid_json: true,", encoding="utf-8")
        self.assertEqual(read_json(corrupt_path, default="fallback"), "fallback")

    def test_safe_modify_json(self):
        doc_path = self.base_path / "notebook.json"
        write_json(doc_path, {"pages": 1})

        def add_page(doc):
            doc["pages"] += 1
            return doc

        self.assertTrue(safe_modify_json(doc_path, add_page))
        self.assertEqual(read_json(doc_path)["pages"], 2)


if __name__ == "__main__":
    unittest.main()
