"""Adaptive performance profile — hardware-aware LIGHT/BALANCED/HIGH.

Foundation for FASE 2 (PERFORMANCE_OPTIMIZATION_PHASE_2). Detects
generic hardware capability — never a specific CPU/GPU model — and
exposes a profile that UI code can consult to scale animation budgets,
polling intervals and heavy effects.

Profiles:
  LIGHT    — few cores / little RAM / battery saver: minimal background
             work, reduced animation steps, cheapest effects.
  BALANCED — normal laptop: full desktop experience.
  HIGH     — plenty of cores + RAM + plugged in: roomier budgets.

Detection is deliberately coarse and cached: os.cpu_count(), total RAM
(via psutil when available, else GlobalMemoryStatusEx), battery state.
A manual override is honoured via config ``performance.profile``
("auto" | "light" | "balanced" | "high") so users/tests can force it.
"""
from __future__ import annotations

import os
import threading
from typing import Literal

Profile = Literal["light", "balanced", "high"]

_lock = threading.Lock()
_cache: dict | None = None


def _total_ram_gb() -> float:
    try:
        import psutil
        return psutil.virtual_memory().total / (1024 ** 3)
    except Exception:
        pass
    try:
        import ctypes

        class _MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        ms = _MS()
        ms.dwLength = ctypes.sizeof(_MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        return ms.ullTotalPhys / (1024 ** 3)
    except Exception:
        return 8.0  # conservative assumption, not a measurement


def _on_battery() -> bool:
    try:
        import psutil
        bat = psutil.sensors_battery()
        return bool(bat is not None and not bat.power_plugged)
    except Exception:
        return False


def _detect() -> Profile:
    cores = os.cpu_count() or 4
    ram_gb = _total_ram_gb()
    on_battery = _on_battery()
    # Multidimensional: RAM and cores must AGREE before a profile is
    # chosen — many cores with little RAM (or vice versa) is balanced,
    # never an unsuitable extreme.
    if ram_gb < 6.0 or (cores <= 4 and ram_gb < 12.0) \
            or (on_battery and ram_gb < 8.0):
        return "light"
    if on_battery:
        # Battery saver: never spend the HIGH budget unplugged.
        return "balanced"
    if cores >= 8 and ram_gb >= 12.0:
        return "high"
    return "balanced"


def profile() -> Profile:
    """Current effective profile (cached; config override wins)."""
    global _cache
    with _lock:
        if _cache is None:
            _cache = _detect()
    try:
        from core.config import load_config
        override = str(load_config().get("performance", {}).get("profile", "auto")).lower()
        if override in ("light", "balanced", "high"):
            return override  # type: ignore[return-value]
    except Exception:
        pass
    return _cache


def refresh() -> Profile:
    """Re-detect (e.g. after resume from sleep / hardware change)."""
    global _cache
    with _lock:
        _cache = _detect()
    return _cache


def animation_budget() -> float:
    """Multiplier for animation step counts / frame budgets.

    LIGHT renders fewer steps per tween (same duration, choppier but
    cheaper); HIGH keeps the full step count. Returns 1.0, 0.7, 1.0.
    """
    return {"light": 0.7, "balanced": 1.0, "high": 1.0}[profile()]
