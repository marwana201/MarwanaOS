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

    def test_restore_preserves_subdirectory(self):
        """Bestanden in submappen (bv. ai_lab/chat_sessions.json) moeten
        op hetzelfde relatieve pad terugkomen — geen flattening naar de
        root van de restore-bestemming."""
        import os
        os.environ["MARWANAOS_DATA_DIR"] = str(self.base_path)
        try:
            sub = self.data_dir / "ai_lab"
            sub.mkdir()
            chat_file = sub / "chat_sessions.json"
            chat_file.write_text('{"sessions": []}', encoding="utf-8")

            archive = self.manager.create_snapshot([chat_file], label="subdir_snap")
            self.assertIsNotNone(archive)

            restore_target = self.base_path / "restored_sub"
            ok, msg = self.manager.restore_snapshot(archive, restore_target)
            self.assertTrue(ok, msg)
            expected = restore_target / "user_data" / "ai_lab" / "chat_sessions.json"
            self.assertTrue(expected.is_file(), f"ontbreekt: {expected}")
            self.assertIn('"sessions"', expected.read_text(encoding="utf-8"))
            # en níet los in de root beland
            self.assertFalse((restore_target / "chat_sessions.json").exists())
        finally:
            os.environ.pop("MARWANAOS_DATA_DIR", None)

    def test_same_second_snapshots_do_not_overwrite(self):
        """Twee backups binnen dezelfde seconde krijgen.unique id's."""
        a1 = self.manager.create_snapshot([self.data_dir], label="same_sec", max_retention=10)
        a2 = self.manager.create_snapshot([self.data_dir], label="same_sec", max_retention=10)
        self.assertIsNotNone(a1)
        self.assertIsNotNone(a2)
        self.assertNotEqual(a1.name, a2.name)
        self.assertTrue(a1.is_file() and a2.is_file())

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
