"""Recoverable directory backup helpers for an external updater process."""

from datetime import datetime, timezone
from pathlib import Path
import shutil


class RollbackError(RuntimeError):
    pass


def create_backup(installation: Path, backup_root: Path) -> Path:
    installation, backup_root = Path(installation), Path(backup_root)
    if not installation.is_dir():
        raise RollbackError("Installation directory does not exist.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = backup_root / f"marwanaos-{stamp}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(installation, backup)
    return backup


def restore_backup(backup: Path, installation: Path) -> None:
    backup, installation = Path(backup), Path(installation)
    if not backup.is_dir():
        raise RollbackError("Backup directory does not exist.")
    failed = installation.with_name(installation.name + ".failed")
    if failed.exists():
        shutil.rmtree(failed)
    if installation.exists():
        installation.replace(failed)
    try:
        shutil.copytree(backup, installation)
    except Exception as error:
        if failed.exists() and not installation.exists():
            failed.replace(installation)
        raise RollbackError(f"Rollback failed: {error}") from error
