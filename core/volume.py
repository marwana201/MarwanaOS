"""Windows master-volume access via pycaw (lazy, never raises).

Single seam for Quick Settings / future audio UI. Every function
returns ``None``/``False`` when the endpoint or library is
unavailable so callers degrade silently.
"""
from __future__ import annotations

_endpoint = None


def _volume():
    """Cached IAudioEndpointVolume for the default render endpoint."""
    global _endpoint
    if _endpoint is not None:
        return _endpoint
    try:
        from pycaw.pycaw import AudioUtilities
        device = AudioUtilities.GetSpeakers()
        _endpoint = device.EndpointVolume
        return _endpoint
    except Exception:
        return None


def available() -> bool:
    return _volume() is not None


def get_level() -> float | None:
    """Master volume 0.0–1.0, or None when unavailable."""
    vol = _volume()
    if vol is None:
        return None
    try:
        return float(vol.GetMasterVolumeLevelScalar())
    except Exception:
        return None


def set_level(value: float) -> bool:
    """Set master volume 0.0–1.0 (clamped)."""
    vol = _volume()
    if vol is None:
        return False
    try:
        vol.SetMasterVolumeLevelScalar(
            max(0.0, min(1.0, float(value))), None)
        return True
    except Exception:
        return False


def is_muted() -> bool | None:
    vol = _volume()
    if vol is None:
        return None
    try:
        return bool(vol.GetMute())
    except Exception:
        return None


def set_muted(muted: bool) -> bool:
    vol = _volume()
    if vol is None:
        return False
    try:
        vol.SetMute(1 if muted else 0, None)
        return True
    except Exception:
        return False
