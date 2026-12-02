"""Alembic migration tests — run in a subprocess against a scratch DB."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
VENV_PY = BACKEND_DIR.parent / ".venv" / "Scripts" / "python.exe"
PY = str(VENV_PY if VENV_PY.exists() else Path(sys.executable))


def _alembic(db_path: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["MARWANA_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["MARWANA_REGISTRATION_ENABLED"] = "false"
    env["MARWANA_DEV_MODE"] = "false"
    return subprocess.run(
        [PY, "-m", "alembic", *args],
        cwd=str(BACKEND_DIR), env=env,
        capture_output=True, text=True, timeout=120,
    )


def _tables(db_path: Path) -> set[str]:
    con = sqlite3.connect(str(db_path))
    try:
        return {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        con.close()


def test_migration_upgrade_and_downgrade(tmp_path):
    db = tmp_path / "mig.db"
    r = _alembic(db, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    tables = _tables(db)
    assert {"users", "sessions", "auth_events", "email_tokens",
            "alembic_version", "admins", "admin_sessions",
            "admin_events"} <= tables

    r2 = _alembic(db, "downgrade", "base")
    assert r2.returncode == 0, r2.stderr
    tables2 = _tables(db)
    assert "users" not in tables2

    r3 = _alembic(db, "upgrade", "head")
    assert r3.returncode == 0, r3.stderr
    assert "users" in _tables(db)


def test_migration_current_reports_head(tmp_path):
    db = tmp_path / "mig2.db"
    assert _alembic(db, "upgrade", "head").returncode == 0
    r = _alembic(db, "current")
    assert r.returncode == 0
    assert "0009_collaboration" in r.stdout
