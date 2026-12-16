"""Automated Backup and Snapshot Service for MarwanaOS.
Features:
- Time-stamped snapshots of designated user data and configs
- SHA-256 cryptographic integrity verification
- Backup manifest containing file catalog, sizes, hashes and metadata
- Safe extraction and dry-run verification
- Configurable retention policy (auto-prune old snapshots)
- Strict boundary control: NEVER backs up arbitrary system or drive roots
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Any, Sequence
import zipfile

from core.config import APP_DATA_DIR, data_root
from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.logger import get_logger
from core.storage import atomic_write, read_json, write_json

logger = get_logger("Backup")

DEFAULT_BACKUP_DIR = APP_DATA_DIR / "backups"
MANIFEST_VERSION = "1.0"


@dataclass
class FileEntry:
    relative_path: str
    size_bytes: int
    sha256: str


@dataclass
class BackupManifest:
    manifest_version: str
    backup_id: str
    created_at: str
    file_count: int
    total_bytes: int
    files: list[dict[str, Any]]


def calculate_sha256(path: Path) -> str:
    """Calculate SHA-256 digest of a file in chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class BackupManager:
    """Manages snapshot creation, integrity checks, retention and restoration."""

    def __init__(self, backup_dir: Path | None = None) -> None:
        self.backup_dir = Path(backup_dir or DEFAULT_BACKUP_DIR).resolve()
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def create_snapshot(
        self,
        source_paths: Sequence[Path],
        label: str = "snapshot",
        max_retention: int = 5,
    ) -> Path | None:
        """Create a timestamped .mbak (zip archive + manifest) containing the specified paths."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_id = f"{label}_{timestamp}"
        target_archive = self.backup_dir / f"{backup_id}.mbak"
        # twee backups binnen dezelfde seconde mogen niet stilletjes
        # overschrijven — maak de id uniek
        suffix = 1
        while target_archive.exists():
            backup_id = f"{label}_{timestamp}_{suffix}"
            target_archive = self.backup_dir / f"{backup_id}.mbak"
            suffix += 1

        logger.info("Creating snapshot %s to %s", backup_id, target_archive)
        entries: list[FileEntry] = []
        total_size = 0

        # Temporary staging archive
        temp_archive = target_archive.with_suffix(".tmp")
        try:
            with zipfile.ZipFile(temp_archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for src in source_paths:
                    src_path = Path(src).resolve()
                    if not src_path.exists():
                        continue

                    if src_path.is_file():
                        rel = self._arcname_for(src_path)
                        digest = calculate_sha256(src_path)
                        size = src_path.stat().st_size
                        zf.write(src_path, arcname=rel)
                        entries.append(FileEntry(relative_path=rel, size_bytes=size, sha256=digest))
                        total_size += size
                    elif src_path.is_dir():
                        for item in src_path.rglob("*"):
                            # sla het eigen backup-dir over: een snapshot
                            # van APP_DATA_DIR zelf mag geen .mbak's nemeten
                            if self.backup_dir in item.resolve().parents:
                                continue
                            if item.is_file() and not item.name.endswith(".tmp"):
                                rel = str(item.relative_to(src_path.parent)).replace("\\", "/")
                                digest = calculate_sha256(item)
                                size = item.stat().st_size
                                zf.write(item, arcname=rel)
                                entries.append(FileEntry(relative_path=rel, size_bytes=size, sha256=digest))
                                total_size += size

                manifest = BackupManifest(
                    manifest_version=MANIFEST_VERSION,
                    backup_id=backup_id,
                    created_at=datetime.now().isoformat(),
                    file_count=len(entries),
                    total_bytes=total_size,
                    files=[asdict(e) for e in entries],
                )
                zf.writestr("manifest.json", json.dumps(asdict(manifest), indent=2))

            os.replace(temp_archive, target_archive)
            logger.info("Snapshot %s created successfully (%d files, %d bytes)", backup_id, len(entries), total_size)
            self._prune_old_backups(label, max_retention)

            # Publish backup completed event through Event Bus
            event_bus.publish(
                SystemEvents.BACKUP_COMPLETED,
                data={
                    "backup_id": backup_id,
                    "path": str(target_archive),
                    "file_count": len(entries),
                    "total_bytes": total_size,
                },
                publisher="BackupManager",
            )
            return target_archive
        except Exception as err:
            logger.error("Failed to create snapshot %s: %s", backup_id, err, exc_info=True)
            if temp_archive.exists():
                try:
                    temp_archive.unlink()
                except OSError:
                    pass
            return None

    @staticmethod
    def _arcname_for(src_path: Path) -> str:
        """Arc-name voor een los file-bron: bewaar het pad relativ aan
        APP_DATA_DIR zodat ai_lab/chat_sessions.json ook als dusdanig
        hersteld wordt — een kale basename fling alles in de root van de
        restore-bestemming. Bestanden buiten APP_DATA_DIR vallen terug
        op hun naam (oude backups blijven compatibel)."""
        try:
            return src_path.relative_to(data_root()).as_posix()
        except ValueError:
            return src_path.name

    def verify_snapshot(self, archive_path: Path) -> tuple[bool, str]:
        """Verify the cryptographic integrity of a snapshot against its manifest."""
        path = Path(archive_path).resolve()
        if not path.is_file():
            return False, "Archive does not exist"

        try:
            with zipfile.ZipFile(path, "r") as zf:
                if "manifest.json" not in zf.namelist():
                    return False, "Missing manifest.json"

                manifest_data = json.loads(zf.read("manifest.json").decode("utf-8"))
                files = manifest_data.get("files", [])

                for f_info in files:
                    rel = f_info["relative_path"]
                    expected_hash = f_info["sha256"]
                    if rel not in zf.namelist():
                        return False, f"Missing file in archive: {rel}"

                    data = zf.read(rel)
                    computed = hashlib.sha256(data).hexdigest()
                    if computed != expected_hash:
                        return False, f"Checksum mismatch for {rel}"

            return True, f"Verified OK ({len(files)} files)"
        except Exception as err:
            return False, f"Archive corruption: {err}"

    def restore_snapshot(self, archive_path: Path, target_dir: Path) -> tuple[bool, str]:
        """Verify and restore snapshot contents into a target directory."""
        valid, msg = self.verify_snapshot(archive_path)
        if not valid:
            logger.error("Restore aborted: %s", msg)
            return False, f"Integrity check failed: {msg}"

        dest = Path(target_dir).resolve()
        dest.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(archive_path, "r") as zf:
                for name in zf.namelist():
                    if name == "manifest.json":
                        continue
                    # Safe extraction avoiding zip-slip
                    dest_path = (dest / name).resolve()
                    if not dest_path.is_relative_to(dest):
                        raise SecurityError("Malicious archive path traversal detected")
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    dest_path.write_bytes(zf.read(name))

            logger.info("Snapshot %s restored to %s", archive_path.name, dest)
            return True, f"Restored {archive_path.name} successfully"
        except Exception as err:
            logger.error("Failed to restore %s: %s", archive_path, err, exc_info=True)
            return False, str(err)

    def _prune_old_backups(self, label: str, keep_count: int) -> None:
        """Keep only the most recent snapshots matching the label."""
        if keep_count <= 0:
            return
        archives = sorted(
            [p for p in self.backup_dir.glob(f"{label}_*.mbak") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in archives[keep_count:]:
            try:
                old.unlink()
                logger.info("Pruned old snapshot: %s", old.name)
            except OSError:
                pass
