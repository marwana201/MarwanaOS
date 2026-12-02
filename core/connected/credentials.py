"""OS-level credential protection abstraction.

Windows: DPAPI (CryptProtectData) via ctypes — tokens are encrypted with
a key derived from the user's Windows logon credentials. No external
dependency, no plaintext on disk.

Other platforms: the store refuses persistent writes and keeps secrets
in memory only (``MemoryCredentialStore``). A future platform backend
(Keychain/Secret Service/libsecret) plugs into the same interface.
"""

from __future__ import annotations

import base64
import os
import sys
from typing import Protocol


class CredentialStore(Protocol):
    """Persist a small JSON-able secret blob for the current user."""

    def load(self) -> bytes | None: ...
    def save(self, data: bytes) -> bool: ...
    def clear(self) -> bool: ...


class MemoryCredentialStore:
    """In-memory only — nothing touches disk. Safe fallback everywhere."""

    def __init__(self) -> None:
        self._data: bytes | None = None

    def load(self) -> bytes | None:
        return self._data

    def save(self, data: bytes) -> bool:
        self._data = data
        return True

    def clear(self) -> bool:
        self._data = None
        return True


# ----------------------------------------------------------------------
# Windows DPAPI backend
# ----------------------------------------------------------------------

if sys.platform == "win32":
    import ctypes
    import ctypes.wintypes as wt

    _CRYPTPROTECT_UI_FORBIDDEN = 0x01
    _CRYPTPROTECT_LOCAL_MACHINE = 0x04  # NOT used — keep per-user scope

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32

    def _blob(data: bytes) -> "_DATA_BLOB":
        buf = ctypes.create_string_buffer(data, len(data))
        blob = _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob._buf = buf  # keep reference alive
        return blob

    def _dpapi_protect(data: bytes) -> bytes | None:
        try:
            inp = _blob(data)
            out = _DATA_BLOB()
            if not _crypt32.CryptProtectData(
                    ctypes.byref(inp), None, None, None, None,
                    _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
                return None
            try:
                return ctypes.string_at(out.pbData, out.cbData)
            finally:
                _kernel32.LocalFree(out.pbData)
        except Exception:
            return None

    def _dpapi_unprotect(data: bytes) -> bytes | None:
        try:
            inp = _blob(data)
            out = _DATA_BLOB()
            if not _crypt32.CryptUnprotectData(
                    ctypes.byref(inp), None, None, None, None, 0,
                    ctypes.byref(out)):
                return None
            try:
                return ctypes.string_at(out.pbData, out.cbData)
            finally:
                _kernel32.LocalFree(out.pbData)
        except Exception:
            return None


class DpapiFileStore:
    """DPAPI-encrypted blob persisted to a per-user file."""

    def __init__(self, path) -> None:
        # Callers pass str (os.path.join) or Path — normalize once so the
        # Path-only methods below never silently fail.
        from pathlib import Path
        self._path = Path(path)

    def load(self) -> bytes | None:
        try:
            raw = self._path.read_bytes()
            return _dpapi_unprotect(raw)
        except Exception:
            return None

    def save(self, data: bytes) -> bool:
        try:
            enc = _dpapi_protect(data)
            if enc is None:
                return False
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(self._path.suffix + ".tmp")
            tmp.write_bytes(enc)
            os.replace(tmp, self._path)
            return True
        except Exception:
            return False

    def clear(self) -> bool:
        try:
            self._path.unlink(missing_ok=True)
            return True
        except Exception:
            return False


def _isolated_data_dir() -> str | None:
    """MARWANAOS_DATA_DIR override — same contract as core.config.

    Test/sandboxed runs get their own credential files so an isolated
    profile can never read or modify the real user's session blobs.
    """
    override = os.environ.get("MARWANAOS_DATA_DIR")
    return override or None


def default_credential_path():
    """Per-user path for the encrypted session blob."""
    isolated = _isolated_data_dir()
    if isolated:
        return os.path.join(isolated, "connected_session.bin")
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MarwanaOS", "connected_session.bin")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser(
        "~/.local/share")
    return os.path.join(base, "marwanaos", "connected_session.bin")


def default_admin_credential_path():
    """Per-user path for the DPAPI-protected ADMIN session blob.

    Deliberately a different file from the normal account session so the
    two identities can never share persisted credentials.
    """
    isolated = _isolated_data_dir()
    if isolated:
        return os.path.join(isolated, "admin_session.bin")
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MarwanaOS", "admin_session.bin")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser(
        "~/.local/share")
    return os.path.join(base, "marwanaos", "admin_session.bin")


def create_credential_store(path=None) -> CredentialStore:
    """Platform-appropriate store. Falls back to memory-only."""
    if sys.platform == "win32":
        try:
            return DpapiFileStore(path or default_credential_path())
        except Exception:
            pass
    return MemoryCredentialStore()
