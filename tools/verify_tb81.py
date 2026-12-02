"""Taskbar 8.1 verification helpers — NOT production code.

Win32 helpers for the verification gate: find the acrylic taskbar
toplevel of the running MarwanaOS.exe, create controlled test windows
behind it, click taskbar buttons, capture screenshots.
"""
import ctypes
import ctypes.wintypes as wt

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GA_ROOT = 2
HWND_TOP = 0
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def enum_windows():
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            r = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            out.append((hwnd, pid.value, r.left, r.top,
                        r.right - r.left, r.bottom - r.top))
        return True

    user32.EnumWindows(cb, 0)
    return out


def find_taskbar(pid: int):
    """The acrylic taskbar: wide (~1500px), short (~70px), bottom edge."""
    cands = []
    for hwnd, wpid, x, y, w, h in enum_windows():
        if wpid != pid:
            continue
        if 1200 < w < 1700 and 50 < h < 110 and y > 900:
            cands.append((hwnd, x, y, w, h))
    return cands


def find_desktop_root(pid: int):
    """Largest visible window of the process = desktop root."""
    best = None
    for hwnd, wpid, x, y, w, h in enum_windows():
        if wpid == pid and w * h > 500000:
            if best is None or w * h > best[4] * best[5]:
                best = (hwnd, x, y, w, h)
    return best


def set_foreground(hwnd):
    try:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def raise_window(hwnd):
    user32.SetWindowPos(hwnd, HWND_TOP, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def lower_window(hwnd):
    user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0,  # HWND_BOTTOM
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def click(x, y):
    user32.SetCursorPos(x, y)
    import time
    time.sleep(0.05)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
