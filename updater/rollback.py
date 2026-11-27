"""Recoverable directory backup helpers for an external updater process."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
import time


class RollbackError(RuntimeError):
    pass


_RETRY_ATTEMPTS = 30
_RETRY_DELAY = 0.5


def _retry_lock(operation, attempts: int = _RETRY_ATTEMPTS,
                delay: float = _RETRY_DELAY):
    """Run ``operation`` retrying transient Windows file locks.

    Only ``PermissionError`` (WinError 5/32/33 surface as this on Windows)
    is retried; every other error propagates immediately.  After
    ``attempts`` the last error is re-raised unchanged so callers keep the
    original exception and its chaining.
    """
    last_error = None
    for _ in range(attempts):
        try:
            return operation()
        except PermissionError as error:
            last_error = error
            time.sleep(delay)
    raise last_error


def _restore_quarantine(quarantined: Path | None, installation: Path) -> None:
    """Best-effort: move the quarantined install back when the target is free.

    Never deletes ``.failed`` or the backup, and a failed restore attempt
    is swallowed so the original ``RollbackError`` is what propagates.
    The replace itself gets bounded transient-lock retries.
    """
    if quarantined is None or not quarantined.exists():
        return
    try:
        if not installation.exists():
            _retry_lock(lambda: quarantined.replace(installation))
    except OSError:
        pass


def _copy_restoring(backup: Path, installation: Path,
                    quarantined: Path | None) -> None:
    """``copytree`` with bounded transient-lock retries.

    ``copytree`` is not resumable: after a partial copy the incomplete
    ``installation`` is deleted — strictly, a failed ``rmtree`` aborts the
    retry immediately — before the next attempt.  Before every retry the
    quarantined old install (``.failed``) and the backup are re-checked;
    if either is unexpectedly gone the restore stops rather than continuing
    into an uncertain state.
    """
    last_error = None
    for _ in range(_RETRY_ATTEMPTS):
        try:
            shutil.copytree(backup, installation)
            return
        except PermissionError as error:
            last_error = error
            if not backup.is_dir() or (quarantined is not None
                                       and not quarantined.exists()):
                raise RollbackError(
                    "Rollback aborted: backup or quarantined install lost "
                    "during restore.") from error
            if installation.exists():
                # Strict on purpose: if the partial restore cannot be
                # removed, the state is uncertain — stop, never retry
                # copytree into it (no ignore_errors here).
                shutil.rmtree(installation)
            time.sleep(_RETRY_DELAY)
        except Exception as error:
            _restore_quarantine(quarantined, installation)
            raise RollbackError(f"Rollback failed: {error}") from error
    _restore_quarantine(quarantined, installation)
    raise RollbackError(
        f"Rollback failed after {_RETRY_ATTEMPTS} attempts: {last_error}"
    ) from last_error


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
    quarantined: Path | None = None
    try:
        if failed.exists():
            _retry_lock(lambda: shutil.rmtree(failed))
        if installation.exists():
            _retry_lock(lambda: installation.replace(failed))
            quarantined = failed
        _copy_restoring(backup, installation, quarantined)
    except RollbackError:
        raise
    except Exception as error:
        raise RollbackError(f"Rollback failed: {error}") from error
