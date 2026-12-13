"""Shared owner-auth environment for release-manager CLI subprocess tests.

Release Management is owner-only: every service-bound CLI command now
requires a live local-owner session (``_owner_token`` in
tools/release_manager.py). Subprocess tests cannot share the parent's
in-memory ``owner_auth_service._active_sessions``, so each child must
authenticate itself. This helper provisions a throwaway owner inside an
isolated ``MARWANAOS_DATA_DIR`` profile once per test session and exposes
the handle/passphrase env vars the CLI reads.

No production profile, credential or network access is involved.
"""

import atexit
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

_HANDLE = "marwana"
_PASSPHRASE = "MasterSecret123#"

_TMP = None
_ENV = None

_PROVISION_CODE = (
    "from core.owner_auth import owner_auth_service as s;"
    "t = s.generate_provisioning_token();"
    "ok, msg = s.provision_owner('marwana', 'MasterSecret123#',"
    " provisioning_token=t);"
    "assert ok, msg;"
    "print('provisioned')"
)


def owner_env() -> dict:
    """Return env vars (incl. MARWANAOS_DATA_DIR) for CLI subprocesses."""
    global _TMP, _ENV
    if _ENV is None:
        _TMP = tempfile.TemporaryDirectory(prefix="mos-cli-owner-")
        data_dir = Path(_TMP.name)
        env = {**os.environ, "MARWANAOS_DATA_DIR": str(data_dir)}
        r = subprocess.run(
            [sys.executable, "-c", _PROVISION_CODE],
            env=env, capture_output=True, text=True,
            cwd=str(PROJECT_ROOT), timeout=60)
        if r.returncode != 0 or "provisioned" not in r.stdout:
            raise RuntimeError(
                f"test owner provisioning failed: {r.stdout} {r.stderr}")
        _ENV = {
            **env,
            "MARWANAOS_OWNER_HANDLE": _HANDLE,
            "MARWANAOS_OWNER_PASSPHRASE": _PASSPHRASE,
        }
        atexit.register(_TMP.cleanup)
    return _ENV
