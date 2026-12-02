"""API-key storage for cloud providers (G3.2).

Keys live ONLY inside a DPAPI-encrypted blob (Windows CryptProtectData,
per-user scope) written by ``core.connected.credentials.DpapiFileStore``.
They are never stored in config.json, source code or logs, and are never
returned in full — only a masked status.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from core.connected.credentials import (
    CredentialStore, DpapiFileStore, MemoryCredentialStore,
    _isolated_data_dir,
)


def gemini_key_path() -> str:
    """Per-user file for the encrypted Gemini key blob."""
    isolated = _isolated_data_dir()
    if isolated:
        return os.path.join(isolated, "gemini_api_key.bin")
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MarwanaOS", "gemini_api_key.bin")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser(
        "~/.local/share")
    return os.path.join(base, "marwanaos", "gemini_api_key.bin")


def _store(path=None) -> CredentialStore:
    try:
        return DpapiFileStore(path or gemini_key_path())
    except Exception:
        return MemoryCredentialStore()


def _decode(raw: bytes | None) -> str | None:
    if not raw:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
        key = data.get("key")
        return key.strip() if isinstance(key, str) and key.strip() else None
    except Exception:
        return None


def load_api_key(path=None) -> str | None:
    """Return the stored key or None. Never raises, never logs."""
    try:
        return _decode(_store(path).load())
    except Exception:
        return None


def save_api_key(key: str, path=None) -> bool:
    """Encrypt+persist the key. Returns False on failure."""
    key = (key or "").strip()
    if not key:
        return False
    try:
        blob = json.dumps({"key": key}).encode("utf-8")
        return bool(_store(path).save(blob))
    except Exception:
        return False


def clear_api_key(path=None) -> bool:
    try:
        return bool(_store(path).clear())
    except Exception:
        return False


def key_status(path=None) -> str:
    """'connected' | 'missing' | 'unavailable' — never reveals the key."""
    try:
        raw = _store(path).load()
    except Exception:
        return "unavailable"
    return "connected" if _decode(raw) else "missing"


def masked_hint(path=None) -> str:
    """Last-4 hint for the settings UI, e.g. '••••wxyz'."""
    key = load_api_key(path)
    if not key or len(key) < 8:
        return ""
    return "••••" + key[-4:]


__all__ = [
    "gemini_key_path", "load_api_key", "save_api_key", "clear_api_key",
    "key_status", "masked_hint",
]
