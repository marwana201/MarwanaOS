"""Windows-aware monitor geometry used by the boot shell and main desktop."""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
from ctypes import wintypes


@dataclass(frozen=True)
class MonitorGeometry:
    left: int
    top: int
    width: int
    height: int
    work_width: int
    work_height: int
    dpi: int = 96
    work_left: int | None = None
    work_top: int | None = None

    @property
    def fullscreen_geometry(self):
        return f"{self.width}x{self.height}+{self.left}+{self.top}"

    @property
    def windowed_geometry(self):
        """A sensible initial restored size, centred in the monitor work area."""
        width = max(1000, min(1280, int(self.work_width * 0.88)))
        height = max(650, min(820, int(self.work_height * 0.88)))
        work_left = self.left if self.work_left is None else self.work_left
        work_top = self.top if self.work_top is None else self.work_top
        left = work_left + max(0, (self.work_width - width) // 2)
        top = work_top + max(0, (self.work_height - height) // 2)
        return f"{width}x{height}+{left}+{top}"


class _RECT(ctypes.Structure):
    _fields_ = (("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG))


class _MONITORINFO(ctypes.Structure):
    _fields_ = (("cbSize", wintypes.DWORD), ("rcMonitor", _RECT),
                ("rcWork", _RECT), ("dwFlags", wintypes.DWORD))


def primary_monitor_geometry(root=None):
    """Return physical monitor bounds, with a portable Tk fallback.

    Tk's reported width is DPI-aware for the process.  On Windows we prefer
    MonitorFromWindow/GetMonitorInfo, so a fullscreen shell uses the monitor
    it is actually displayed on instead of a hard-coded virtual resolution.
    """
    try:
        user32 = ctypes.windll.user32
        hwnd = root.winfo_id() if root is not None else 0
        monitor = user32.MonitorFromWindow(hwnd, 2)  # nearest monitor
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            dpi = 96
            try:
                dpi = int(user32.GetDpiForWindow(hwnd)) or 96
            except (AttributeError, OSError):
                pass
            return MonitorGeometry(info.rcMonitor.left, info.rcMonitor.top,
                                   info.rcMonitor.right - info.rcMonitor.left,
                                   info.rcMonitor.bottom - info.rcMonitor.top,
                                   info.rcWork.right - info.rcWork.left,
                                   info.rcWork.bottom - info.rcWork.top, dpi,
                                   info.rcWork.left, info.rcWork.top)
    except (AttributeError, OSError, ctypes.ArgumentError):
        pass
    width = root.winfo_screenwidth() if root else 1920
    height = root.winfo_screenheight() if root else 1080
    return MonitorGeometry(0, 0, width, height, width, height)


def enable_per_monitor_dpi_awareness():
    """Request the best Windows DPI mode before Tk creates its first window."""
    try:
        user32 = ctypes.windll.user32
        # PER_MONITOR_AWARE_V2.  Windows simply returns False when unavailable.
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return True
    except (AttributeError, OSError, ctypes.ArgumentError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return True
    except (AttributeError, OSError, ctypes.ArgumentError):
        return False
