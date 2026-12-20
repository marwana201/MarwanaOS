"""Tests for core.store_migration (MS-06b) — synthetic data only."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.store_migration import run_copy_verify_migration  # noqa: E402


def _tree(root: Path) -> None:
    (root / "data").mkdir(parents=True)
    (root / "data" / "settings.json").write_text('{"a":1}', encoding="utf-8")
    (root / "data" / "notes").mkdir()
    (root / "data" / "notes" / "n1.txt").write_text("hello", encoding="utf-8")
    (root / "empty_dir").mkdir()
    (root / "blob.bin").write_bytes(bytes(range(256)) * 4)


class TestMigration(unittest.TestCase):
    def test_completed_copies_and_verifies(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            dst = Path(td) / "dst"
            src.mkdir()
            _tree(src)
            result = run_copy_verify_migration(src, dst)
            self.assertEqual(result.status, "completed", result.blockers)
            self.assertEqual(result.mismatches, [])
            self.assertGreater(result.files_copied, 0)
            # Byte-identical copy.
            self.assertEqual(
                (dst / "data" / "settings.json").read_text(encoding="utf-8"),
                '{"a":1}')
            self.assertEqual(
                (dst / "blob.bin").read_bytes(),
                (src / "blob.bin").read_bytes())
            # Empty dirs preserved.
            self.assertTrue((dst / "empty_dir").is_dir())
            # Source untouched.
            self.assertTrue((src / "data" / "settings.json").is_file())

    def test_missing_source_fails_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            result = run_copy_verify_migration(
                Path(td) / "nope", Path(td) / "dst")
            self.assertEqual(result.status, "preflight_failed")
            self.assertTrue(any("SRC-MISSING" in b for b in result.blockers))

    def test_existing_destination_refused(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            dst = Path(td) / "dst"
            src.mkdir()
            _tree(src)
            dst.mkdir()
            (dst / "existing.txt").write_text("keep me")
            result = run_copy_verify_migration(src, dst)
            self.assertEqual(result.status, "preflight_failed")
            self.assertTrue(any("DST-EXISTS" in b for b in result.blockers))
            # Destination untouched.
            self.assertTrue((dst / "existing.txt").is_file())

    def test_real_user_data_dir_refused(self):
        local = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
        real = local / "MarwanaOS"
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td) / "dst"
            result = run_copy_verify_migration(real, dst)
            self.assertEqual(result.status, "preflight_failed")
            # Either SRC-MISSING (dir absent) or SRC-IS-REAL-USER-DATA;
            # never "completed".
            self.assertNotEqual(result.status, "completed")
            if real.is_dir():
                self.assertTrue(
                    any("SRC-IS-REAL-USER-DATA" in b for b in result.blockers))

    def test_verify_failure_rolls_back(self):
        # Corrupt a file mid-copy is hard to simulate; instead verify the
        # rollback path by pointing dst inside src is refused, and simulate
        # mismatch by pre-creating a read-only scenario is overkill — test
        # the documented invariant: dst is fully removed on verify_failed.
        # Here we force verify failure via monkeypatched inventory.
        import core.store_migration as sm
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            dst = Path(td) / "dst"
            src.mkdir()
            _tree(src)
            real_inv = sm._inventory
            calls = {"n": 0}

            def flaky(root):
                calls["n"] += 1
                inv = real_inv(root)
                if calls["n"] == 2:  # second call = dst inventory
                    inv["data/settings.json"] = "0" * 64
                return inv

            orig = sm._inventory
            sm._inventory = flaky
            try:
                result = run_copy_verify_migration(src, dst)
            finally:
                sm._inventory = orig
            self.assertEqual(result.status, "verify_failed")
            self.assertTrue(result.dst_removed_on_rollback)
            self.assertFalse(dst.exists())
            self.assertTrue(result.src_preserved)

    def test_empty_source_refused(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            src.mkdir()
            result = run_copy_verify_migration(src, Path(td) / "dst")
            self.assertEqual(result.status, "preflight_failed")
            self.assertTrue(any("SRC-EMPTY" in b for b in result.blockers))


if __name__ == "__main__":
    unittest.main()
