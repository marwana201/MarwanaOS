"""Unit tests for the MarwanaOS Backup and Snapshot Service."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.backup import BackupManager


class TestBackup(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.temp_dir.name)

        # Create mock user data
        self.data_dir = self.base_path / "user_data"
        self.data_dir.mkdir()
        (self.data_dir / "notes.json").write_text('{"title": "Note 1"}', encoding="utf-8")
        (self.data_dir / "whiteboard.mwb").write_text('{"pages": [{"bg": "blank"}]}', encoding="utf-8")

        self.backup_dir = self.base_path / "backups"
        self.manager = BackupManager(backup_dir=self.backup_dir)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_and_verify_snapshot(self):
        archive = self.manager.create_snapshot([self.data_dir], label="test_snap")
        self.assertIsNotNone(archive)
        self.assertTrue(archive.is_file())

        valid, msg = self.manager.verify_snapshot(archive)
        self.assertTrue(valid)
        self.assertIn("Verified OK", msg)

    def test_corrupted_snapshot_detection(self):
        archive = self.manager.create_snapshot([self.data_dir], label="corrupt_snap")
        self.assertIsNotNone(archive)

        # Corrupt archive byte content
        data = bytearray(archive.read_bytes())
        data[len(data) // 2] ^= 0xFF
        archive.write_bytes(bytes(data))

        valid, msg = self.manager.verify_snapshot(archive)
        self.assertFalse(valid)

    def test_restore_snapshot(self):
        archive = self.manager.create_snapshot([self.data_dir], label="restore_snap")
        self.assertIsNotNone(archive)

        restore_target = self.base_path / "restored"
        ok, msg = self.manager.restore_snapshot(archive, restore_target)
        self.assertTrue(ok)

        restored_note = restore_target / "user_data" / "notes.json"
        self.assertTrue(restored_note.is_file())
        self.assertIn('"title": "Note 1"', restored_note.read_text(encoding="utf-8"))

    def test_retention_pruning(self):
        # Create 4 snapshots with max_retention=2
        archives = []
        for i in range(4):
            arc = self.manager.create_snapshot([self.data_dir], label="retention_test", max_retention=2)
            archives.append(arc)

        existing = list(self.backup_dir.glob("retention_test_*.mbak"))
        self.assertLessEqual(len(existing), 2)


if __name__ == "__main__":
    unittest.main()
