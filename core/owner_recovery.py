"""Controlled Owner credential recovery for MarwanaOS.

Implements a transactional, auditable, rollbackable procedure that replaces
the Owner Master Passphrase while preserving owner identity (owner_id,
owner_handle), broadcast/audit history and all existing security controls.

Safety model:
- Runs only as an explicit local CLI transaction (tools/recover_owner.py).
- Preflight refuses to run while MarwanaOS is active (named mutex check),
  which also guarantees all in-memory owner sessions are dead.
- Every step is journaled to ``security/recovery_journal.json``; an
  interrupted transaction is detected and rolled back on the next run.
- Original security files are archived (never deleted/overwritten silently)
  under ``security/archive/<txid>/`` before any change is applied.
- No passphrase, salt, hash or token is ever written to logs or audit data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import ctypes
import hashlib
import json
import os
import secrets
import shutil
from pathlib import Path
from typing import Any

from core.logger import get_logger
from core.storage import atomic_write, read_json, write_json

logger = get_logger("OwnerRecovery")

import core.owner_auth as _auth

JOURNAL_NAME = "recovery_journal.json"
ARCHIVE_DIR_NAME = "archive"
_APP_MUTEX = "MarwanaOS_SingleInstance"
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 16384, 8, 1
_MIN_PASSPHRASE_LEN = 10


class RecoveryError(RuntimeError):
    """Raised when recovery cannot proceed safely."""


@dataclass
class PreflightReport:
    ok: bool
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    owner_handle: str | None = None
    owner_id: str | None = None

    def render(self) -> str:
        lines = []
        for p in self.problems:
            lines.append(f"  [BLOCK] {p}")
        for w in self.warnings:
            lines.append(f"  [warn ] {w}")
        if not self.problems:
            lines.append("  [ ok  ] All preflight checks passed.")
        return "\n".join(lines)


def _paths() -> dict[str, Path]:
    """Resolve security paths dynamically so tests can redirect them."""
    sec = Path(_auth.SECURITY_DIR)
    return {
        "dir": sec,
        "registry": Path(_auth.OWNER_DATA_FILE),
        "lock": Path(_auth.OWNER_LOCK_FILE),
        "audit": Path(_auth.AUDIT_LOG_FILE),
        "journal": sec / JOURNAL_NAME,
        "archive_root": sec / ARCHIVE_DIR_NAME,
    }


_MUTEX_SYNCHRONIZE = 0x00100000
_ERROR_FILE_NOT_FOUND = 2
_ERROR_ALREADY_EXISTS = 183


def _kernel32():
    return ctypes.WinDLL("kernel32", use_last_error=True)


def _close_mutex(handle: int) -> None:
    try:
        _kernel32().CloseHandle(handle)
    except Exception:
        pass


def _open_app_mutex():
    """Open the app mutex without acquiring. Returns (handle, last_error)."""
    k = _kernel32()
    k.OpenMutexW.restype = ctypes.c_void_p
    k.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int,
                             ctypes.c_wchar_p]
    handle = k.OpenMutexW(_MUTEX_SYNCHRONIZE, False, _APP_MUTEX)
    return handle, ctypes.get_last_error()


def _app_is_running() -> bool:
    """True when another MarwanaOS instance holds the single-instance mutex.

    Fail-closed: any undetermined state counts as "running" — recovery may
    never assume the app is closed without proof.
    """
    if os.name != "nt":
        return False  # mutex concept does not exist; same as main.py guard
    try:
        handle, err = _open_app_mutex()
    except Exception:
        return True
    if handle:
        _close_mutex(handle)
        return True
    # ERROR_FILE_NOT_FOUND -> provably absent. Any other error -> unknown,
    # treat as running rather than risk racing a live instance.
    return err != _ERROR_FILE_NOT_FOUND


def _acquire_app_mutex():
    """Try to hold the app mutex for the duration of the transaction.

    Returns the mutex handle when acquired, ``False`` on platforms where the
    mutex does not apply, and ``None`` when another instance already holds it.
    Raises RecoveryError when the mutex state cannot be determined — without
    proven mutual exclusion, recovery must not proceed.

    While held, MarwanaOS cannot start: its own single-instance guard sees
    ERROR_ALREADY_EXISTS and exits. This closes the preflight race window.
    """
    if os.name != "nt":
        return False
    try:
        k = _kernel32()
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                   ctypes.c_wchar_p]
        handle = k.CreateMutexW(None, False, _APP_MUTEX)
        if not handle:
            raise RecoveryError("Cannot create single-instance mutex.")
        if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
            _close_mutex(handle)
            return None
        return handle
    except RecoveryError:
        raise
    except Exception as exc:
        raise RecoveryError(f"Mutex state undetermined: {exc}") from exc


def _scrypt_hash(secret: str, salt: str) -> str:
    """Match owner_auth.authenticate: scrypt salt = hex-string utf-8 bytes."""
    return hashlib.scrypt(
        secret.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P,
        maxmem=32 * 1024 * 1024,
    ).hex()


def validate_new_passphrase(secret: str) -> str | None:
    """Return an error string, or None when the passphrase is acceptable."""
    if not isinstance(secret, str) or len(secret.strip()) < _MIN_PASSPHRASE_LEN:
        return f"Passphrase must be at least {_MIN_PASSPHRASE_LEN} characters."
    return None


def preflight() -> PreflightReport:
    """Verify every precondition before touching any security file."""
    report = PreflightReport(ok=True)
    p = _paths()

    if _app_is_running():
        report.ok = False
        report.problems.append(
            "MarwanaOS is currently running — close it before recovery "
            "(sessions must be dead and files unlocked).")

    registry = read_json(p["registry"], default=None)
    if not isinstance(registry, dict) or not registry.get("is_provisioned"):
        report.ok = False
        report.problems.append(
            "owner_registry.json is missing, unreadable or not provisioned — "
            "nothing safe to recover.")
    else:
        report.owner_handle = registry.get("owner_handle")
        report.owner_id = registry.get("owner_id")
        if not registry.get("password_hash") or not registry.get("salt"):
            report.warnings.append(
                "Registry lacks password_hash/salt — profile may be damaged.")

    audit = read_json(p["audit"], default=None)
    if audit is not None and not isinstance(audit, list):
        report.warnings.append(
            "owner_audit.json is not a JSON list — it will be preserved as-is.")

    # Journal classification runs BEFORE the writability probe so an
    # invalid journal blocks recovery without touching any file.
    jstate, journal = _journal_file_state()
    if jstate == "unresolved":
        report.ok = False
        report.problems.append(
            f"Unresolved recovery transaction {journal.get('txid')} "
            f"(status={journal.get('status')}) — run recovery once to "
            "resolve it, then retry.")
    elif jstate == "invalid":
        report.ok = False
        report.problems.append(
            "recovery_journal.json exists but is corrupt, not a JSON "
            "object, or has an unknown status — refusing to recover on "
            "an unreliable journal. Inspect or remove it manually.")

    sec_dir = p["dir"]
    try:
        sec_dir.mkdir(parents=True, exist_ok=True)
        probe = sec_dir / ".recovery_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except Exception as exc:
        report.ok = False
        report.problems.append(f"Security directory not writable: {exc}")

    try:
        free_mb = shutil.disk_usage(sec_dir).free // (1024 * 1024)
        if free_mb < 5:
            report.ok = False
            report.problems.append(f"Less than 5 MB free disk space ({free_mb} MB).")
    except Exception:
        pass

    if not p["lock"].exists():
        report.warnings.append(
            "owner_lock.json is absent — recovery will recreate it.")

    return report


# ---------------------------------------------------------------------------
# Transaction journal
# ---------------------------------------------------------------------------

def _journal_path() -> Path:
    return _paths()["journal"]


def _read_journal() -> dict[str, Any] | None:
    data = read_json(_journal_path(), default=None)
    return data if isinstance(data, dict) else None


_TERMINAL_STATUSES = ("done", "rolled_back", "aborted")
_UNRESOLVED_STATUSES = ("in_progress", "rollback_failed")


def _journal_file_state() -> tuple[str, dict[str, Any] | None]:
    """Classify the on-disk recovery journal — fail-closed.

    Returns ``(state, journal)`` where state is:

    - ``"absent"``     — no journal file; normal first-run situation.
    - ``"terminal"``   — valid journal with a finished status
                         (``done`` / ``rolled_back`` / ``aborted``).
    - ``"unresolved"`` — valid journal needing rollback
                         (``in_progress`` / ``rollback_failed``).
    - ``"invalid"``    — file exists but is corrupt, not a JSON object,
                         missing ``status``, or carries an unknown status.
                         NEVER treat this as a normal starting state.
    """
    path = _journal_path()
    if not path.exists():
        return "absent", None
    data = read_json(path, default=None)
    if not isinstance(data, dict):
        return "invalid", None
    status = data.get("status")
    if status in _UNRESOLVED_STATUSES:
        return "unresolved", data
    if status in _TERMINAL_STATUSES:
        return "terminal", data
    return "invalid", data


def _write_journal(journal: dict[str, Any], *, required: bool = True) -> bool:
    """Persist the journal. Returns False on failure; raises RecoveryError
    when ``required`` — a transaction step may never continue unjournaled."""
    ok = write_json(_journal_path(), journal, indent=2)
    if required and not ok:
        raise RecoveryError("Failed to persist recovery journal.")
    return ok


def _journal_mark(journal: dict[str, Any], step: str,
                  **extra: Any) -> None:
    journal.setdefault("steps", {})[step] = {
        "at": datetime.now().isoformat(), **extra}
    journal["updated_at"] = datetime.now().isoformat()
    _write_journal(journal)


# ---------------------------------------------------------------------------
# Archive / rollback
# ---------------------------------------------------------------------------

def _archive_security_files(txid: str, journal: dict[str, Any]) -> Path:
    """Copy every present security artifact into archive/<txid>/."""
    p = _paths()
    p["archive_root"].mkdir(parents=True, exist_ok=True)
    archive_dir = p["archive_root"] / txid
    try:
        archive_dir.mkdir(exist_ok=False)  # never reuse an existing archive
    except FileExistsError as exc:
        raise RecoveryError(
            f"Archive directory already exists: {archive_dir}") from exc
    archived: list[str] = []
    for name, src in (("owner_registry.json", p["registry"]),
                      ("owner_audit.json", p["audit"]),
                      ("owner_lock.json", p["lock"]),
                      ("provisioning.token", _auth.PROVISIONING_TOKEN_FILE)):
        if Path(src).exists():
            shutil.copy2(src, archive_dir / name)
            archived.append(name)
    journal["archive_dir"] = str(archive_dir)
    journal["archived_files"] = archived
    _journal_mark(journal, "archived", files=archived)
    return archive_dir


def _restore_from_archive(archive_dir: Path) -> list[str]:
    """Copy archived files back over the live security dir. Returns restored names."""
    p = _paths()
    restored: list[str] = []
    failed: list[str] = []
    name_map = {
        "owner_registry.json": p["registry"],
        "owner_audit.json": p["audit"],
        "owner_lock.json": p["lock"],
        "provisioning.token": _auth.PROVISIONING_TOKEN_FILE,
    }
    for name, dest in name_map.items():
        src = archive_dir / name
        if not src.exists():
            continue
        content = src.read_bytes()
        # Only restore when the live file is missing or already differs —
        # never clobber a file that still matches the archive.
        try:
            current = Path(dest).read_bytes() if Path(dest).exists() else None
        except Exception:
            current = None
        if current != content:
            if not atomic_write(dest, content):
                failed.append(name)
                continue
            # Verify the restore actually landed — never claim a file was
            # restored without proof.
            try:
                verified = Path(dest).read_bytes() == content
            except Exception:
                verified = False
            (restored if verified else failed).append(name)
    if failed:
        raise RecoveryError(
            "Rollback incomplete — could not restore: "
            + ", ".join(failed))
    return restored


def _rollback(journal: dict[str, Any], reason: str) -> None:
    archive_dir = Path(journal.get("archive_dir", ""))
    restored: list[str] = []
    rollback_error: str | None = None
    if archive_dir.is_dir():
        try:
            restored = _restore_from_archive(archive_dir)
        except Exception as exc:
            rollback_error = str(exc)
            logger.error("Recovery rollback failed: %s", exc)
    journal["status"] = ("rolled_back" if rollback_error is None
                         else "rollback_failed")
    journal["rolled_back_at"] = datetime.now().isoformat()
    journal["rollback_reason"] = reason
    if rollback_error:
        journal["rollback_error"] = rollback_error
    journal.setdefault("steps", {})["rollback"] = {
        "at": datetime.now().isoformat(), "restored": restored,
        "error": rollback_error}
    # Non-required: if this write fails the on-disk journal keeps its last
    # truthful state (in_progress / rollback_failed), which is retried later.
    if not _write_journal(journal, required=False):
        logger.error("Rollback journal write failed — on-disk journal "
                     "still records an unresolved transaction.")
    logger.warning("Owner recovery rolled back: %s (restored %s)",
                   reason, restored)


def resolve_interrupted() -> str:
    """Resolve an unfinished recovery journal. Returns a message.

    Never silently returns "" for an existing but invalid journal —
    an unreliable journal state must surface to the operator.
    """
    state, journal = _journal_file_state()
    if state in ("absent", "terminal"):
        return ""
    if state == "invalid":
        return ("Recovery journal exists but is corrupt or has an unknown "
                "status — refusing to guess. Inspect "
                "recovery_journal.json manually before running recovery.")
    txid = journal.get("txid", "?")  # type: ignore[union-attr]
    _rollback(journal, "interrupted transaction detected at startup")
    if journal.get("status") == "rolled_back":
        return (f"Interrupted recovery transaction {txid} was rolled back. "
                "Original owner files restored; you may run recovery again.")
    return (f"Interrupted recovery transaction {txid} could NOT be fully "
            f"rolled back ({journal.get('rollback_error')}). "
            "Check recovery_journal.json before retrying.")


# ---------------------------------------------------------------------------
# Recovery execution
# ---------------------------------------------------------------------------

def _append_recovery_audit(journal: dict[str, Any], ok: bool,
                           detail: str) -> None:
    """Append OWNER_CREDENTIAL_RECOVERY with non-secret metadata only."""
    p = _paths()
    log = read_json(p["audit"], default=[])
    if not isinstance(log, list):
        log = []
    log.append({
        "timestamp": datetime.now().isoformat(),
        "action": "OWNER_CREDENTIAL_RECOVERY",
        "details": detail,
        "success": ok,
    })
    if len(log) > 200:
        log = log[-200:]
    if not write_json(p["audit"], log, indent=2):
        raise RecoveryError("Failed to persist owner audit log.")

    # Tamper-evident hash-chained companion entry (Phase A). Never raises.
    try:
        from core import audit_chain
        audit_chain.append_event(
            p["audit"],
            action="OWNER_CREDENTIAL_RECOVERY",
            details=detail,
            success=ok,
        )
    except Exception:
        pass


def run_recovery(new_secret: str, *, method: str = "cli_manual") -> dict[str, Any]:
    """Execute the full recovery transaction. Returns a result dict.

    Raises RecoveryError on any unsafe or failed step (rollback applied).
    """
    report = preflight()
    if not report.ok:
        raise RecoveryError("Preflight failed:\n" + report.render())

    err = validate_new_passphrase(new_secret)
    if err:
        raise RecoveryError(err)

    # Hold the app mutex for the whole transaction: while we own it,
    # MarwanaOS cannot start (its single-instance guard exits on
    # ERROR_ALREADY_EXISTS), which closes the preflight race window.
    mutex = _acquire_app_mutex()
    if mutex is None:
        raise RecoveryError(
            "MarwanaOS is currently running — close it before recovery "
            "(sessions must be dead and files unlocked).")

    # Preflight guarantees the journal is absent or terminal here —
    # unresolved and invalid journals were blocked above.
    txid = secrets.token_hex(8)
    journal = {
        "txid": txid,
        "status": "in_progress",
        "method": method,
        "started_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "steps": {},
        "owner_id": report.owner_id,
        "owner_handle": report.owner_handle,
    }

    try:
        _write_journal(journal)  # required — never transact unjournaled

        # 1. Archive originals (never delete/overwrite silently).
        archive_dir = _archive_security_files(txid, journal)

        # 2. Build the replacement registry preserving identity fields.
        #    The passphrase is hashed RAW — identical to owner_auth's
        #    provision/authenticate path (strip is for validation only).
        p = _paths()
        old = read_json(p["registry"], default={})
        salt = secrets.token_hex(32)
        new_registry = {
            "owner_id": old.get("owner_id"),
            "owner_handle": old.get("owner_handle"),
            "password_hash": _scrypt_hash(new_secret, salt),
            "salt": salt,
            "registered_at": old.get("registered_at"),
            "is_provisioned": True,
            "public_signing_key": old.get("public_signing_key", ""),
            "credentials_replaced_at": datetime.now().isoformat(),
            "credential_recovery_txid": txid,
        }
        tmp_registry = p["dir"] / f".owner_registry.{txid}.tmp"
        if not atomic_write(tmp_registry,
                            json.dumps(new_registry, indent=2)):
            raise RecoveryError("Failed to stage new owner registry.")
        # Atomic-ish replace: write tmp then rename over target.
        os.replace(tmp_registry, p["registry"])
        _journal_mark(journal, "registry_replaced")

        # 3. Recreate the owner lock consistently with preserved identity.
        lock_data = {
            "lock_active": True,
            "owner_id": old.get("owner_id"),
            "owner_handle": old.get("owner_handle"),
            "locked_at": datetime.now().isoformat(),
            "recovery_txid": txid,
        }
        if not atomic_write(p["lock"], json.dumps(lock_data, indent=2)):
            raise RecoveryError("Failed to write owner lock file.")
        _journal_mark(journal, "lock_recreated")

        # 4. Invalidate every live owner session (same-process safety net;
        #    the CLI path normally runs while the app — and its sessions —
        #    is fully closed).
        try:
            _auth.owner_auth_service._active_sessions.clear()
        except Exception:
            pass

        # 5. Audit event — non-secret metadata only.
        _append_recovery_audit(
            journal, True,
            f"Owner credential recovery completed (txid={txid}, "
            f"method={method}, owner_id={old.get('owner_id')}).")
        _journal_mark(journal, "audit_appended")

        journal["status"] = "done"
        journal["completed_at"] = datetime.now().isoformat()
        _write_journal(journal)  # required — no done without proof
        logger.info("Owner credential recovery %s completed.", txid)

        return {
            "ok": True,
            "txid": txid,
            "owner_handle": report.owner_handle,
            "owner_id": report.owner_id,
            "archive_dir": str(archive_dir),
            "message": "Owner passphrase replaced. Old credentials are "
                       "invalid; sign in with the new passphrase.",
        }

    except Exception as exc:
        logger.error("Owner recovery %s failed: %s", txid, exc)
        try:
            _rollback(journal, f"failure during transaction: {exc}")
        except Exception as rb_exc:
            logger.error("Rollback itself failed: %s", rb_exc)
        state = ("rolled back" if journal.get("status") == "rolled_back"
                 else "rollback FAILED — files may be in a mixed state; "
                      "see recovery_journal.json")
        # Best-effort failure audit — non-secret metadata only. A failed
        # audit write must never mask the original error.
        try:
            _append_recovery_audit(
                journal, False,
                f"Owner credential recovery failed and rolled back "
                f"(txid={txid}, method={method}, "
                f"error={type(exc).__name__}).")
        except Exception:
            pass
        raise RecoveryError(
            f"Recovery failed; {state}: {exc}") from exc
    finally:
        if mutex:
            _close_mutex(mutex)


def recovery_status() -> dict[str, Any] | None:
    """Return the current journal state, or None."""
    return _read_journal()
