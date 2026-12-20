"""MS-06b: distribution-channel detection for the MarwanaOS runtime.

Distinguishes GitHub-channel installs (unpackaged Inno/exe installs) from
Microsoft Store installs (packaged MSIX) so the GitHub updater never runs
inside a Store package — Store updates are owned by the Store.

Channels:
    "github"  — unpackaged install produced by the GitHub/Inno channel.
    "store"   — packaged MSIX whose family name matches the configured
                expected Store package family.
    "unknown" — packaged with an unexpected family, or contradictory
                signals. Fails safe: no GitHub updater is permitted.

The expected Store package family (``<Name>_<PublisherHash>``) cannot be
known until the publisher identity is registered in Partner Center, so it
is supplied via ``MARWANAOS_STORE_PACKAGE_FAMILY`` or
``store.package_family`` in ``release-config.json``. Until then every
packaged install resolves to ``unknown`` and the updater stays blocked —
fail-closed by design.
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path

CHANNEL_GITHUB = "github"
CHANNEL_STORE = "store"
CHANNEL_UNKNOWN = "unknown"
CHANNELS = (CHANNEL_GITHUB, CHANNEL_STORE, CHANNEL_UNKNOWN)

ENV_CHANNEL = "MARWANAOS_CHANNEL"
MARKER_NAME = "channel.marker"
# P3b: last-running channel marker — written by the primary instance at
# startup so a second launch can identify the active channel. Advisory
# only: read_channel_marker() sanitizes and never trusts content.
CHANNEL_MARKER_NAME = ".channel"


def _package_family_name() -> tuple[bool, str]:
    """Return (is_packaged, family_name). Unpackaged -> (False, "")."""
    if os.name != "nt":
        return False, ""
    try:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        fn = kernel32.GetCurrentPackageFamilyName
        fn.argtypes = [ctypes.POINTER(ctypes.c_uint), ctypes.c_wchar_p]
        fn.restype = ctypes.c_long
        length = ctypes.c_uint(0)
        # ERROR_INSUFFICIENT_BUFFER (122) means packaged; name is returned.
        rc = fn(ctypes.byref(length), None)
        if rc == 122 and length.value:
            buf = ctypes.create_unicode_buffer(length.value)
            rc2 = fn(ctypes.byref(length), buf)
            if rc2 == 0:
                return True, buf.value
        return False, ""
    except Exception:
        return False, ""


def _marker_channel() -> str:
    try:
        data_dir = Path(os.environ.get("MARWANAOS_DATA_DIR", "")) if os.environ.get(
            "MARWANAOS_DATA_DIR") else None
        if data_dir is None:
            local = os.environ.get("LOCALAPPDATA", "")
            if not local:
                return ""
            data_dir = Path(local) / "MarwanaOS"
        marker = data_dir / MARKER_NAME
        if marker.is_file():
            return marker.read_text(encoding="utf-8", errors="replace").strip().lower()
    except Exception:
        pass
    return ""


def _expected_store_family() -> str:
    fam = os.environ.get("MARWANAOS_STORE_PACKAGE_FAMILY", "").strip()
    if fam:
        return fam
    try:
        import json

        cfg_path = Path(__file__).resolve().parent.parent / "release-config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        return str((cfg.get("store") or {}).get("package_family", "") or "").strip()
    except Exception:
        return ""


def _expected_package_name() -> str:
    name = os.environ.get("MARWANAOS_STORE_PACKAGE_NAME", "").strip()
    if name:
        return name
    try:
        import json

        cfg_path = Path(__file__).resolve().parent.parent / "release-config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        return str((cfg.get("store") or {}).get("package_name", "MarwanaOS")
                   or "MarwanaOS")
    except Exception:
        return "MarwanaOS"


def _is_marwanaos_package(family: str) -> bool:
    """True when the process package family belongs to MarwanaOS itself.

    Family format is ``<Name>_<PublisherHash>``; package names cannot
    contain underscores, so the name part precedes the last underscore.
    A packaged process whose family belongs to a DIFFERENT app (e.g. a
    Store-installed Python interpreter hosting a source checkout) is not
    a MarwanaOS Store install and must not trigger the packaged rules.
    """
    if not family:
        return False
    name_part = family.rsplit("_", 1)[0]
    return name_part.lower() == _expected_package_name().lower()

def detect_distribution_channel() -> str:
    """Fail-safe channel detection.

    * Packaged + family == expected Store family -> ``"store"``.
    * Packaged + anything else -> ``"unknown"`` (updater blocked).
    * Unpackaged -> ``"github"`` unless a signal explicitly claims Store,
      which is contradictory and resolves to ``"unknown"``.
    """
    env = os.environ.get(ENV_CHANNEL, "").strip().lower()
    packaged, family = _package_family_name()
    if packaged and _is_marwanaos_package(family):
        expected = _expected_store_family()
        if expected and family == expected:
            return CHANNEL_STORE
        return CHANNEL_UNKNOWN
    if env == CHANNEL_STORE:
        return CHANNEL_UNKNOWN
    if env in (CHANNEL_GITHUB, CHANNEL_UNKNOWN):
        return env if env == CHANNEL_GITHUB else CHANNEL_UNKNOWN
    marker = _marker_channel()
    if marker == CHANNEL_STORE:
        return CHANNEL_UNKNOWN
    if marker == CHANNEL_GITHUB:
        return CHANNEL_GITHUB
    # Unpackaged installs are only produced by the GitHub/Inno channel.
    return CHANNEL_GITHUB


def updater_permitted(channel: str | None = None) -> bool:
    """True only for the GitHub channel. Store and unknown are denied."""
    ch = channel if channel is not None else detect_distribution_channel()
    return ch == CHANNEL_GITHUB


def _channel_marker_path():
    try:
        from core.config import data_root
        return data_root() / CHANNEL_MARKER_NAME
    except Exception:
        return None


def write_channel_marker(channel: str | None = None) -> bool:
    """Record the running instance's detected channel for second-launch UX.

    Advisory metadata only — never used for updater or security decisions.
    Returns True when the marker was written.
    """
    ch = channel if channel is not None else detect_distribution_channel()
    if ch not in CHANNELS:
        return False
    path = _channel_marker_path()
    if path is None:
        return False
    try:
        from core.storage import atomic_write
        return bool(atomic_write(path, ch + "\n", encoding="utf-8"))
    except Exception:
        return False


def read_channel_marker() -> str:
    """Sanitized channel marker: 'github'|'store'|'unknown' or ''."""
    path = _channel_marker_path()
    if path is None or not path.is_file():
        return ""
    try:
        value = path.read_text(encoding="utf-8", errors="replace").strip().lower()
    except Exception:
        return ""
    return value if value in CHANNELS else ""
