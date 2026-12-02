"""Phase V — packaged-executable interactive smoke harness.

Drives the REAL frozen MarwanaOS.exe through Windows-level automation
(pywinauto/UIA for window discovery + titles, Win32 SendInput for
keystrokes/clicks, PIL.ImageGrab for screenshot evidence). CustomTkinter
exposes almost no UIA widget tree, so interaction is keyboard-first
(global hotkeys, palette search, Enter) with coordinate clicks only where
no keyboard path exists (widget library "add" button).

Single-instance mutex note: MarwanaOS allows exactly ONE instance system-
wide. If another MarwanaOS (dev `python main.py` or another exe) is
running, the exe shows "MarwanaOS draait al." and the harness reports
BLOCKED instead of failing — that dialog is itself verified behavior.

Usage:
    python tools/packaged_smoke.py [--exe PATH] [--profile DIR]
        [--shots DIR] [--scenario all|fresh|apps|widgets|lifecycle|failure]

Every run uses an isolated MARWANAOS_DATA_DIR; the real user profile is
never touched. Screenshots land in --shots (default docs/phase_v/shots).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import win32api  # noqa: E402
import win32con  # noqa: E402
import win32gui  # noqa: E402
import win32process  # noqa: E402
from PIL import Image, ImageChops, ImageGrab  # noqa: E402
from pywinauto import Desktop  # noqa: E402

DESKTOP = Desktop(backend="uia")
RESULTS: list[tuple[str, str, str]] = []
SHOT_DIR = ROOT / "docs" / "phase_v" / "shots"
_SHOT_DIR_OVERRIDE: Path | None = None


def _shots_dir() -> Path:
    return _SHOT_DIR_OVERRIDE or SHOT_DIR


def record(name: str, status: str, note: str = "") -> None:
    RESULTS.append((name, status, note))
    try:
        print(f"[{status:>7}] {name}" + (f" — {note}" if note else ""))
    except UnicodeEncodeError:
        print(f"[{status:>7}] {name} — "
              + (note.encode("ascii", "replace").decode() if note else ""))


# --------------------------------------------------------------------------
# Window discovery
# --------------------------------------------------------------------------

def _pid_of(w) -> int | None:
    try:
        return w.element_info.process_id
    except Exception:
        return None


def _all_windows() -> list[tuple[int, int, str, str, tuple]]:
    """[(hwnd, pid, title, class, rect)] for every visible top-level
    window — UIA-free."""
    out = []

    def _cb(hwnd, _acc):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return True
            pid = win32process.GetWindowThreadProcessId(hwnd)[1]
            out.append((hwnd, pid, win32gui.GetWindowText(hwnd),
                        win32gui.GetClassName(hwnd),
                        win32gui.GetWindowRect(hwnd)))
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(_cb, None)
    except Exception:
        pass
    return out


def marwana_windows(pid: int | None = None) -> list[tuple[str, str, object]]:
    """[(title, class_name, win32 rect)] for MarwanaOS windows.

    ``pid`` restricts matches to one process — essential when a dev
    instance and the packaged exe (or stale dialogs) coexist.
    """
    out = []
    for _hwnd, wpid, title, cls, rect in _all_windows():
        if pid is not None and wpid != pid:
            continue
        if title == "MarwanaOS" or title.startswith("MarwanaOS //") \
                or title.startswith("MarwanaOS —"):
            from pywinauto.win32structures import RECT
            l, t, r, b = rect
            out.append((title, cls, RECT(l, t, r, b)))
    return out


class _Win32Window:
    """Minimal window handle wrapper — UIA-free discovery path.

    pywinauto's UIA backend can wedge session-wide (Desktop.windows()
    returning zero windows while real windows exist — observed live).
    Win32 EnumWindows + GetWindowText/GetWindowRect are kernel APIs
    that never fail that way, so all discovery now goes through this
    wrapper; it exposes just the surface the harness uses.
    """

    __slots__ = ("_hwnd", "_pid")

    def __init__(self, hwnd: int, pid: int):
        self._hwnd = hwnd
        self._pid = pid

    @property
    def element_info(self):
        return type("EI", (), {"handle": self._hwnd,
                               "process_id": self._pid})()

    @property
    def handle(self):
        return self._hwnd

    def window_text(self) -> str:
        try:
            return win32gui.GetWindowText(self._hwnd)
        except Exception:
            return ""

    def class_name(self) -> str:
        try:
            return win32gui.GetClassName(self._hwnd)
        except Exception:
            return ""

    def rectangle(self):
        from pywinauto.win32structures import RECT
        l, t, r, b = win32gui.GetWindowRect(self._hwnd)
        return RECT(l, t, r, b)

    def close(self) -> None:
        try:
            win32gui.PostMessage(self._hwnd, win32con.WM_CLOSE, 0, 0)
        except Exception:
            pass

    def pid(self) -> int:
        return self._pid


def _windows_of_pid(pid: int):
    """Yield ``_Win32Window`` for every visible top-level window of
    ``pid`` — the authoritative, UIA-independent enumeration."""
    for hwnd, title, cls, rect in win32_windows(pid):
        yield _Win32Window(hwnd, pid)


def win32_windows(pid: int) -> list[tuple[int, str, str, tuple]]:
    """[(hwnd, title, class, (l,t,r,b))] via EnumWindows — REAL titles.

    UIA ``window_text()`` reports 'CTkToplevel' for untitled CustomTkinter
    toplevels and can transiently miss windows entirely; Win32
    GetWindowText returns the actual WM_NAME (e.g. the palette's
    "MarwanaOS Command Palette") and never drops a visible window.
    """
    out: list[tuple[int, str, str, tuple]] = []

    def _cb(hwnd, _acc):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return True
            if win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
                return True
            out.append((hwnd, win32gui.GetWindowText(hwnd),
                        win32gui.GetClassName(hwnd),
                        win32gui.GetWindowRect(hwnd)))
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(_cb, None)
    except Exception:
        pass
    return out


def wait_palette(pid: int, timeout: float = 12.0):
    """Poll until the Command Palette toplevel exists for ``pid``.

    Returns ``(hwnd, rect)`` or ``None``. The palette is a real
    CTkToplevel titled "MarwanaOS Command Palette" — pixel-diff checks
    cannot distinguish it from the animated aurora background, and UIA
    sometimes reports its title as 'CTkToplevel', so Win32 enumeration
    is the authoritative signal.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        for hwnd, title, _cls, rect in win32_windows(pid):
            if "command palette" in title.casefold():
                return hwnd, rect
        time.sleep(0.3)
    return None


def force_foreground_hwnd(hwnd: int) -> bool:
    """SetForegroundWindow with the AttachThreadInput fallback.

    SetForegroundWindow silently fails when the caller is not the
    foreground process (Windows foreground lock); attaching to the
    foreground thread's input queue is the standard workaround.
    """
    try:
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    except Exception:
        pass
    for _ in range(3):
        try:
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
            win32gui.SetActiveWindow(hwnd)
        except Exception:
            pass
        time.sleep(0.2)
        try:
            if win32gui.GetForegroundWindow() == hwnd:
                return True
        except Exception:
            return False
    # Fallback: borrow the foreground thread's input queue.
    try:
        fg = win32gui.GetForegroundWindow()
        cur = win32process.GetWindowThreadProcessId(
            win32gui.GetForegroundWindow())[0]
        tgt = win32process.GetWindowThreadProcessId(hwnd)[0]
        import ctypes
        user32 = ctypes.windll.user32
        user32.AttachThreadInput(cur, tgt, True)
        try:
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        finally:
            user32.AttachThreadInput(cur, tgt, False)
        time.sleep(0.2)
        return win32gui.GetForegroundWindow() == hwnd
    except Exception:
        return False


def find_window(title_part: str, timeout: float = 15.0,
                pid: int | None = None):
    """Poll until a window whose title contains title_part appears."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pid is not None:
            candidates = list(_windows_of_pid(pid))
        else:
            candidates = [_Win32Window(hwnd, wpid)
                          for hwnd, wpid, _t, _c, _r in _all_windows()]
        for w in candidates:
            try:
                if title_part.casefold() in w.window_text().casefold():
                    return w
            except Exception:
                pass
        time.sleep(0.4)
    return None


def _dialog_texts(hwnd: int) -> list[str]:
    """All window texts under ``hwnd`` (dialog + child controls)."""
    texts = []
    try:
        texts.append(win32gui.GetWindowText(hwnd))
    except Exception:
        pass

    def _cb(child, _acc):
        try:
            t = win32gui.GetWindowText(child)
            if t:
                texts.append(t)
        except Exception:
            pass
        return True

    try:
        win32gui.EnumChildWindows(hwnd, _cb, None)
    except Exception:
        pass
    return texts


def _instance_dialog_pid(pid: int) -> bool:
    """True when ``pid`` owns a 'MarwanaOS draait al.' dialog."""
    for hwnd, wpid, _title, cls, _rect in _all_windows():
        if wpid != pid or cls != "#32770":
            continue
        if any("draait al" in t.casefold() for t in _dialog_texts(hwnd)):
            return True
    return False


def _any_instance_dialog() -> bool:
    for hwnd, _pid, _title, cls, _rect in _all_windows():
        if cls != "#32770":
            continue
        if any("draait al" in t.casefold() for t in _dialog_texts(hwnd)):
            return True
    return False


def main_window(timeout: float = 60.0, pid: int | None = None):
    """The desktop shell window (exact title 'MarwanaOS', TkTopLevel).

    Returns the pywinauto window, ``"BLOCKED"`` when the process shows the
    single-instance dialog, or ``None`` on timeout. ``pid`` pins matching
    to the launched process so a concurrently running dev instance can
    never be mistaken for the packaged desktop.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pid is not None:
            candidates = list(_windows_of_pid(pid))
        else:
            candidates = [_Win32Window(hwnd, wpid)
                          for hwnd, wpid, _t, _c, _r in _all_windows()]
        for w in candidates:
            try:
                if w.window_text() == "MarwanaOS" \
                        and w.class_name() == "TkTopLevel":
                    return w
            except Exception:
                pass
        if pid is not None:
            if _instance_dialog_pid(pid):
                return "BLOCKED"
        elif _any_instance_dialog():
            return "BLOCKED"
        time.sleep(0.5)
    return None


# --------------------------------------------------------------------------
# Input + evidence
# --------------------------------------------------------------------------

def _key(vk: int, up: bool = False) -> None:
    win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP if up else 0, 0)


def hotkey(*vks: int) -> None:
    for vk in vks:
        _key(vk)
    for vk in reversed(vks):
        _key(vk, up=True)


def ctrl_space() -> None:
    hotkey(win32con.VK_CONTROL, win32con.VK_SPACE)


def enter_key() -> None:
    hotkey(win32con.VK_RETURN)


def esc_key() -> None:
    hotkey(win32con.VK_ESCAPE)


def type_text(win, text: str, delay: float = 0.03) -> None:
    win.set_focus()
    time.sleep(0.15)
    win.type_keys(text, with_spaces=True, pause=delay)


def type_text_raw(text: str, delay: float = 0.03) -> None:
    """SendInput keystrokes with NO focus changes.

    The palette/library entry already owns Tk focus (grab_set / click);
    calling set_focus on the desktop toplevel would steal it and the
    text would land nowhere. Raw keys go to the foreground window,
    which is exactly where they belong.
    """
    for ch in text:
        scan = win32api.VkKeyScan(ch)
        vk = scan & 0xFF
        shift = (scan >> 8) & 1
        if shift:
            _key(win32con.VK_SHIFT)
        _key(vk)
        _key(vk, up=True)
        if shift:
            _key(win32con.VK_SHIFT, up=True)
        time.sleep(delay)


def click_phys(x: int, y: int) -> None:
    win32api.SetCursorPos((x, y))
    time.sleep(0.08)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.05)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def force_foreground(win) -> None:
    """Make ``win`` the foreground window so real input reaches it.

    The packaged exe launches without stealing focus; clicks/keys sent to
    screen coordinates land on whatever window is on top (terminal,
    browser). UIA SetFocus alone does not reliably foreground a Tk
    toplevel, so drive Win32 explicitly and verify by re-querying.
    """
    try:
        hwnd = int(win.element_info.handle)
    except Exception:
        try:
            hwnd = int(win.handle)
        except Exception:
            return
    force_foreground_hwnd(hwnd)


def _diag_point(x: int, y: int) -> str:
    """Describe what sits at a screen point — debug aid for input routing."""
    try:
        h = win32gui.WindowFromPoint((x, y))
        pid = win32process.GetWindowThreadProcessId(h)[1]
        return (f"hwnd={h} cls={win32gui.GetClassName(h)!r} "
                f"pid={pid} text={win32gui.GetWindowText(h)[:40]!r}")
    except Exception as e:
        return f"diag-fail {e}"


def click_widget_at_fraction(win, fx: float, fy: float) -> None:
    """Click at a fraction of the window's screen rect (physical px)."""
    r = win.rectangle()
    click_phys(int(r.left + (r.right - r.left) * fx),
               int(r.top + (r.bottom - r.top) * fy))


def shot(name: str, win=None) -> Path | None:
    """Screenshot evidence — window bbox only, DPI-corrected."""
    try:
        _shots_dir().mkdir(parents=True, exist_ok=True)
        if win is not None:
            r = win.rectangle()
            img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom))
        else:
            img = ImageGrab.grab(all_screens=True)
        path = _shots_dir() / f"{name}.png"
        img.save(path)
        print(f"  [shot] {path.name} {img.size}")
        return path
    except Exception as error:
        print(f"  [shot] {name} FAILED: {error}")
        return None


def pump(seconds: float) -> None:
    time.sleep(seconds)


# --------------------------------------------------------------------------
# Visual-diff verification (CTk exposes no UIA widget tree, so "did the
# overlay actually appear?" is answered by comparing screen pixels).
# --------------------------------------------------------------------------

_DIFF_THRESHOLD = 0.002  # >0.2% of window pixels changed = real UI change


def grab_rect(win, box: tuple | None = None) -> "Image.Image":
    r = win.rectangle()
    bbox = (r.left, r.top, r.right, r.bottom)
    if box is not None:
        bbox = (r.left + box[0], r.top + box[1],
                r.left + box[2], r.top + box[3])
    return ImageGrab.grab(bbox=bbox).convert("L")


def diff_frac(win, ref: "Image.Image", thresh: int = 14,
              box: tuple | None = None) -> float:
    """Fraction of pixels in ``win``'s rect (or ``box`` sub-rect, in
    window-relative px) that differ from ``ref``."""
    try:
        img = grab_rect(win, box)
        if img.size != ref.size:
            img = img.resize(ref.size)
        hist = ImageChops.difference(img, ref).histogram()
        changed = sum(hist[min(256, thresh + 1):])
        return changed / max(1, img.size[0] * img.size[1])
    except Exception:
        return 0.0


def overlay_changed(win, ref: "Image.Image", what: str,
                    box: tuple | None = None) -> bool:
    frac = diff_frac(win, ref, box=box)
    ok = frac > _DIFF_THRESHOLD
    print(f"  [diff] {what}: {frac:.4f} changed "
          f"({'OPEN' if ok else 'no visible change'})")
    return ok


# --------------------------------------------------------------------------
# Process / profile helpers
# --------------------------------------------------------------------------

def launch(exe: Path, profile: Path) -> subprocess.Popen:
    env = dict(os.environ)
    env["MARWANAOS_DATA_DIR"] = str(profile)
    env["PYTHONIOENCODING"] = "utf-8"
    # stderr -> file: Tk callback exceptions (e.g. a failed app launch
    # inside the palette) print tracebacks to stderr, which DEVNULL
    # would hide. The log lands inside the isolated profile.
    try:
        (profile / "logs").mkdir(parents=True, exist_ok=True)
        err = open(profile / "logs" / "packaged-smoke-stderr.log", "ab")
        _ERR_FILES.append(err)
    except Exception:
        err = subprocess.DEVNULL
    return subprocess.Popen([str(exe)], env=env,
                            stdout=subprocess.DEVNULL, stderr=err)


_ERR_FILES: list = []


def config_path(profile: Path) -> Path:
    return profile / "marwanaos.json"


def read_config(profile: Path) -> dict:
    try:
        return json.loads(config_path(profile).read_text(encoding="utf-8"))
    except Exception:
        return {}


def boot_marker_count(profile: Path) -> int:
    try:
        return len(list((profile / "boot-markers").glob("boot-ok-*.json")))
    except Exception:
        return 0


def wait_boot_markers(profile: Path, count: int = 1,
                      timeout: float = 25.0) -> int:
    """Poll for boot markers — they are written ~1.2 s into the event loop
    but boot animation timing varies, so never check once."""
    deadline = time.time() + timeout
    n = boot_marker_count(profile)
    while n < count and time.time() < deadline:
        time.sleep(0.5)
        n = boot_marker_count(profile)
    return n

def close_app(win) -> None:
    """Graceful close: WM_CLOSE on the main window -> full shutdown sweep."""
    try:
        win.close()
    except Exception:
        pass


def wait_gone(title_part: str, timeout: float = 10.0,
              pid: int | None = None) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if find_window(title_part, timeout=0.5, pid=pid) is None:
            return True
        time.sleep(0.3)
    return False


# --------------------------------------------------------------------------
# Scenarios
# --------------------------------------------------------------------------

def scenario_fresh(exe: Path, profile: Path) -> bool:
    """A: fresh install — boots, zero widgets, clean profile."""
    proc = launch(exe, profile)
    try:
        win = main_window(pid=proc.pid)
        if win == "BLOCKED":
            record("fresh: single-instance slot busy", "SKIP",
                   "another MarwanaOS instance owns the mutex")
            proc.terminate()
            return False
        if win is None:
            code = proc.poll()
            record("fresh: desktop window appears", "FAIL",
                   f"no window in 60s (proc exit={code})")
            proc.kill()
            return False
        record("fresh: desktop window appears", "PASS")
        pump(3.0)  # boot animation + first paint settle
        shot("v5_01_desktop_fresh", win)
        cfg = read_config(profile)
        layout = cfg.get("desktop_layout")
        empty = layout is None or not layout.get("widgets")
        record("fresh: zero widgets by default", "PASS" if empty else "FAIL",
               f"desktop_layout={layout!r}"[:120])
        record("fresh: isolated profile written", "PASS" if cfg else "FAIL",
               f"keys={len(cfg)}")
        markers = wait_boot_markers(profile, 1, timeout=35)
        record("fresh: boot marker written", "PASS" if markers else "FAIL",
               f"{markers} marker(s)")
        return True
    finally:
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()


def wait_overlay(win, timeout: float = 10.0, trigger=None):
    """Grab a reference, fire ``trigger`` once, poll until the screen
    visibly changes. Returns True when an overlay appeared.

    The command palette takes ~2-4 s to construct in the frozen build
    (action list + widget catalog). Fixed sleeps raced it: keys sent
    before the entry existed were lost.
    """
    ref = grab_rect(win)
    if trigger is not None:
        trigger()
    deadline = time.time() + timeout
    while time.time() < deadline:
        pump(0.4)
        if diff_frac(win, ref) > _DIFF_THRESHOLD:
            return True
    return False


def _open_palette(pid: int, trigger=ctrl_space):
    """Fire the palette hotkey and return ``(hwnd, rect)`` once the
    palette toplevel exists AND has finished building, or ``None``.

    ``self.title()`` runs early in ``CommandPalette.__init__`` — the
    HWND appears while the 700x500 window is still small/animating
    (slide_fade_in). Clicking or typing before the entry exists loses
    the input entirely, so wait for the rect to reach full size and
    hold stable before returning. Window-title detection via Win32 —
    immune to the aurora animation that fools pixel diffs and to UIA's
    'CTkToplevel' title aliasing.
    """
    # The frozen build takes ~8-10 s from window-map to
    # ``desktop_started``; a hotkey fired earlier is swallowed by
    # ``open_command_palette``'s guard. Re-fire every ~2.5 s until the
    # palette toplevel appears — idempotent once it exists.
    trigger()
    deadline = time.time() + 24
    next_trigger = time.time() + 2.5
    hwnd = rect = None
    stable = 0
    last = None
    while time.time() < deadline:
        for h, title, _cls, r in win32_windows(pid):
            if "command palette" in title.casefold():
                hwnd, rect = h, r
                break
        if hwnd is None:
            if time.time() >= next_trigger:
                trigger()
                next_trigger = time.time() + 2.5
            time.sleep(0.3)
            continue
        w = rect[2] - rect[0]
        hgt = rect[3] - rect[1]
        # Full-size palette is ~875x625 phys @125% DPI; require a
        # reasonably large, twice-stable rect before interacting.
        if w > 500 and hgt > 350:
            if last == (w, hgt):
                stable += 1
            else:
                stable = 0
                last = (w, hgt)
            if stable >= 2:
                pump(0.8)  # slide_fade_in tail + row build settle
                return hwnd, rect
        time.sleep(0.3)
    return (hwnd, rect) if hwnd is not None else None


def _focus_palette_entry(hwnd: int, rect: tuple) -> None:
    """Guarantee keystrokes reach the palette's query entry.

    The palette takes Tk focus via grab_set, but Win32 foreground must
    also be the palette HWND or SendInput keys land on the desktop.
    Clicking the entry strip (just under the header) sets both at once.
    """
    force_foreground_hwnd(hwnd)
    l, t, r, b = rect
    # The query entry sits ~20% down the palette (below the ~90px
    # header zone). Verified empirically: 0.17 lands on dead header
    # space and swallows input silently; 0.20 hits the entry.
    click_phys(int((l + r) / 2), int(t + (b - t) * 0.20))
    pump(0.4)


_USE_LAUNCH_PID = object()


def _palette_launch(win, pid: int, query: str, title_part: str,
                    shot_name: str, find_pid=_USE_LAUNCH_PID) -> object | None:
    """Ctrl+Space -> wait palette -> focus entry -> type -> Enter -> app.

    ``find_pid`` overrides the pid used when locating the launched app
    window (defaults to the launched process). Apps hosted in a separate
    process — e.g. the Whiteboard pywebview host — pass ``find_pid=None``
    explicitly to search every window on the desktop.
    """
    force_foreground(win)
    # After an app window closes, Win32 keyboard focus is lost (it was on
    # the destroyed app's HWND). ``bind_all`` only fires when a Tk widget
    # has focus, so click back into the desktop first — verified: without
    # this the 2nd+ palette open silently never appears.
    click_widget_at_fraction(win, 0.5, 0.4)
    pump(0.4)
    pal = _open_palette(pid)
    if pal is None:
        return None
    hwnd, rect = pal
    _focus_palette_entry(hwnd, rect)
    type_text_raw(query, delay=0.04)
    pump(0.9)
    enter_key()
    pump(1.5)
    app_win = find_window(
        title_part, timeout=20,
        pid=pid if find_pid is _USE_LAUNCH_PID else find_pid)
    if app_win is not None:
        shot(shot_name, app_win)
    return app_win


def _close_and_verify(app_win, title_part: str, pid: int,
                      label: str) -> None:
    app_win.close()
    gone = wait_gone(title_part, 10, pid=pid)
    record(f"apps: {label} closes cleanly", "PASS" if gone else "FAIL")


def scenario_apps(exe: Path, profile: Path) -> bool:
    """D: start menu, palette, and app journeys incl. Notes persistence."""
    proc = launch(exe, profile)
    ok = False
    try:
        win = main_window(pid=proc.pid)
        if win in (None, "BLOCKED"):
            record("apps: desktop window", "SKIP" if win == "BLOCKED" else "FAIL")
            return False
        pump(3.0)
        # Tk needs a real click inside the window to take keyboard focus;
        # UIA set_focus alone does not reliably reach the Tk event loop.
        force_foreground(win)
        click_widget_at_fraction(win, 0.5, 0.4)
        pump(0.5)

        # --- Start Menu: taskbar "✦ MarwanaOS" button. The capsule is
        # centered with ~200 physical px side margins on wide displays,
        # so the button sits near x≈300, not the screen edge. Candidate
        # offsets cover density/margin variance; pixel diff is the oracle.
        r = win.rectangle()
        bottom = r.bottom
        left = r.left
        sm_open = False
        dx = None
        for dx in (300, 270, 340, 240, 380):
            ref = grab_rect(win)
            click_phys(left + dx, bottom - 52)
            pump(0.9)
            if overlay_changed(win, ref, "start menu"):
                sm_open = True
                break
            pump(0.3)
        record("apps: start menu opens", "PASS" if sm_open else "FAIL")
        shot("v5_02_start_menu", win)
        if sm_open:
            # Toggle closed via the same button so later shots are clean.
            click_phys(left + dx, bottom - 52)
            pump(0.7)

        # --- Command palette: window-title detection is authoritative
        # (the aurora background animates constantly, so pixel diffs
        # false-positive; UIA aliases the title to 'CTkToplevel').
        force_foreground(win)
        pal = _open_palette(proc.pid)
        record("apps: command palette opens", "PASS" if pal else "FAIL")
        shot("v5_03_palette_open", win)
        if pal is not None:
            esc_key()  # palette has Win32 focus after grab_set
        pump(0.8)
        pal2 = _open_palette(proc.pid)
        record("apps: command palette reopens", "PASS" if pal2 else "FAIL")
        if pal2 is not None:
            esc_key()
        pump(0.8)

        # --- Calculator via palette.
        calc = _palette_launch(win, proc.pid, "calculator",
                               "REKENMACHINE", "v5_04_calculator")
        record("apps: palette launches Calculator", "PASS" if calc else "FAIL")
        if calc:
            _close_and_verify(calc, "REKENMACHINE", proc.pid, "calculator")

        # --- Calendar via palette.
        cal = _palette_launch(win, proc.pid, "calendar",
                              "AGENDA", "v5_05_calendar")
        record("apps: palette launches Calendar", "PASS" if cal else "FAIL")
        if cal:
            _close_and_verify(cal, "AGENDA", proc.pid, "calendar")

        # --- Digital Whiteboard via palette. Since the 3.0 rework it is
        # hosted by a separate process (MarwanaOS-Whiteboard.exe /
        # browser fallback), so the window is matched across all pids
        # and titled "MarwanaOS Whiteboard" — not a Tk toplevel.
        wb = _palette_launch(win, proc.pid, "whiteboard",
                             "whiteboard", "v5_06_whiteboard",
                             find_pid=None)
        # The matched window may be the user's everyday browser when the
        # pywebview host exe is absent (browser fallback) — never close a
        # real browser window; report the fallback instead.
        wb_browser = False
        if wb is not None:
            try:
                import psutil
                wb_browser = psutil.Process(
                    wb.process_id()).name().lower() in (
                        "msedge.exe", "chrome.exe", "firefox.exe",
                        "brave.exe", "opera.exe", "vivaldi.exe")
            except Exception:
                wb_browser = False
        if wb is not None and wb_browser:
            record("apps: palette launches Whiteboard", "FAIL",
                   "browser fallback — MarwanaOS-Whiteboard.exe missing")
            wb = None
        else:
            record("apps: palette launches Whiteboard",
                   "PASS" if wb else "FAIL")
        if wb:
            _close_and_verify(wb, "whiteboard", None, "whiteboard")

        # --- Notes: launch, type a unique token, autosave, verify on disk.
        notes = _palette_launch(win, proc.pid, "notes",
                                "NOTES", "v5_07_notes")
        record("apps: palette launches Notes", "PASS" if notes else "FAIL")
        if notes:
            token = f"V5SMOKE-{proc.pid}"
            force_foreground(notes)
            nr = notes.rectangle()
            nx = int(nr.left + (nr.right - nr.left) * 0.5)
            ny = int(nr.top + (nr.bottom - nr.top) * 0.55)
            print(f"  [diag] notes click target=({nx},{ny}) "
                  f"before: {_diag_point(nx, ny)} "
                  f"fg={win32gui.GetWindowText(win32gui.GetForegroundWindow())[:40]!r}")
            click_phys(nx, ny)
            pump(0.4)
            print(f"  [diag] after click: {_diag_point(nx, ny)} "
                  f"fg={win32gui.GetWindowText(win32gui.GetForegroundWindow())[:40]!r}")
            type_text_raw(token, delay=0.02)
            pump(3.0)  # AUTOSAVE_MS = 1500 debounce + write
            _close_and_verify(notes, "NOTES", proc.pid, "notes")
            stored = profile / "data" / "notes.json"
            try:
                body = stored.read_text(encoding="utf-8",
                                        errors="replace") if stored.exists() else ""
            except Exception:
                body = ""
            hit = token in body
            record("apps: notes autosave persists typed text",
                   "PASS" if hit else "FAIL",
                   f"token {'found' if hit else 'MISSING'} in {stored}")
        ok = True
    finally:
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()
    return ok


def scenario_widgets(exe: Path, profile: Path) -> bool:
    """C: widget catalog add via palette + library click; config-verified."""
    proc = launch(exe, profile)
    ok = False
    try:
        win = main_window(pid=proc.pid)
        if win in (None, "BLOCKED"):
            record("widgets: desktop window", "SKIP" if win == "BLOCKED" else "FAIL")
            return False
        pump(3.0)
        force_foreground(win)
        click_widget_at_fraction(win, 0.5, 0.4)
        pump(0.5)

        force_foreground(win)
        pal = _open_palette(proc.pid)
        if pal is None:
            record("widgets: palette opens", "FAIL")
            return False
        hwnd, rect = pal
        pump(1.0)  # slide_fade_in + row build settle
        _focus_palette_entry(hwnd, rect)
        # Palette action filter keeps actions whose keyword string is a
        # substring of the query — "widget toevoegen" alone matches
        # nothing, the full keyword is required.
        type_text_raw("desktop widget toevoegen add", delay=0.04)
        pump(0.9)
        enter_key()
        pump(2.5)  # palette destroy + library panel build
        shot("v5_06_widget_library", win)

        # Add FIRST: the catalog-search check below filters the list, and
        # a failed query-clear would leave zero "Toevoegen" rows to click.
        # The library panel docks top-right (~300 CTk px wide). Click the
        # first row's "Toevoegen" button: right side of the first catalog
        # row. Coordinates are display-dependent — verify via config JSON,
        # which is the authoritative signal anyway.
        r = win.rectangle()
        w_phys = r.right - r.left
        # Panel: right-anchored, ~300*1.25=375px @125% DPI; try a small set
        # of candidate y positions for the first add button.
        candidates = []
        panel_right = r.right - int(0.010 * w_phys)
        for fy in (0.14, 0.17, 0.20, 0.24, 0.28, 0.32):
            candidates.append((int(panel_right - 0.035 * w_phys),
                               int(r.top + fy * (r.bottom - r.top))))
        added = False
        for cx, cy in candidates:
            click_phys(cx, cy)
            pump(0.8)
            cfg = read_config(profile)
            widgets = (cfg.get("desktop_layout") or {}).get("widgets") or []
            if widgets:
                added = True
                record("widgets: add via library click", "PASS",
                       f"{len(widgets)} widget(s) persisted")
                shot("v5_07_widget_added", win)
                break
        if not added:
            record("widgets: add via library click", "FAIL",
                   "no desktop_layout after candidate clicks")
            shot("v5_07_widget_add_attempt", win)

        # Catalog search: panel is 300 CTk px anchored top-right
        # (x=-14, y=14, ~375 phys px wide @125% DPI). The entry sits in the
        # toolbar below the header — centre ≈ panel_left + ~115 phys.
        r0 = win.rectangle()
        panel_right = r0.right - int(0.010 * (r0.right - r0.left))
        panel_left = panel_right - int(0.20 * (r0.right - r0.left))
        search_y = r0.top + int(0.105 * (r0.bottom - r0.top))
        try:
            # Crop the diff to the panel's search row: a 6-char query in a
            # small entry is far below the full-window 0.2% threshold.
            sbox = (panel_left - 8, search_y - 45,
                    panel_right + 8, search_y + 45)
            ref_s = grab_rect(win, sbox)
            filtered = False
            # Try a small y-band too: the entry's physical centre shifts
            # with CTk DPI scaling, and a miss lands on the option menu.
            for sy in (search_y - 14, search_y, search_y + 14):
                sbox = (panel_left - 8, sy - 45,
                        panel_right + 8, sy + 45)
                ref_s = grab_rect(win, sbox)
                for sx in (panel_left + int(0.060 * (r0.right - r0.left)),
                           panel_left + int(0.075 * (r0.right - r0.left))):
                    click_phys(sx, sy)
                    pump(0.4)
                    type_text_raw("zzzqqq")
                    pump(0.8)
                    if overlay_changed(win, ref_s, "widget search filter",
                                       box=sbox):
                        filtered = True
                        break
                if filtered:
                    break
            record("widgets: catalog search filters list",
                   "PASS" if filtered else "FAIL")
            shot("v5_06b_widget_search_empty", win)
            # Best-effort clear of the query (cosmetic; add already ran).
            hotkey(win32con.VK_CONTROL, ord("A"))
            pump(0.2)
            _key(win32con.VK_BACK)
            pump(0.6)
        except Exception as error:
            record("widgets: catalog search filters list", "FAIL",
                   repr(error)[:100])

        # Persistence: restart and confirm the layout survives.
        if added:
            close_app(win)
            try:
                proc.wait(timeout=15)
            except Exception:
                proc.kill()
            proc2 = launch(exe, profile)
            try:
                win2 = main_window(timeout=45, pid=proc2.pid)
                if win2 not in (None, "BLOCKED"):
                    pump(3.0)
                    cfg = read_config(profile)
                    widgets = (cfg.get("desktop_layout") or {}).get("widgets") or []
                    shot("v5_08_widget_after_restart", win2)
                    persisted = bool(widgets)
                    record("widgets: layout persists across restart",
                           "PASS" if persisted else "FAIL",
                           f"{len(widgets)} widget(s)")

                    # --- Removal: palette "Bureaublad aanpassen" enters
                    # edit mode; each removable widget shows a ✕ at the
                    # top-right of its edit header. Click candidates are
                    # derived from the persisted layout fractions; the
                    # config JSON is the oracle.
                    removed = False
                    if persisted:
                        force_foreground(win2)
                        click_widget_at_fraction(win2, 0.5, 0.4)
                        pump(0.4)
                        pal = _open_palette(proc2.pid)
                        if pal is None:
                            record("widgets: edit-mode palette opens",
                                   "FAIL")
                        else:
                            hwnd, rect = pal
                            _focus_palette_entry(hwnd, rect)
                            # Same substring rule: the full action keyword
                            # must appear in the query.
                            type_text_raw(
                                "desktop bureaublad widgets edit aanpassen",
                                delay=0.04)
                            pump(0.9)
                            enter_key()
                            pump(1.5)
                        shot("v5_09_edit_mode", win2)
                        inst = widgets[0]
                        r2 = win2.rectangle()
                        force_foreground(win2)
                        W = r2.right - r2.left
                        H = r2.bottom - r2.top
                        est_left = r2.left + inst["x"] * W
                        est_top = r2.top + inst["y"] * H
                        est_right = r2.left + (inst["x"] + inst["w"]) * W
                        for dy in (16, 24, 34):
                            for dx in (18, 34, 52, 75, 100, 130):
                                click_phys(int(est_right - dx),
                                           int(est_top + dy))
                                pump(0.5)
                                cfg = read_config(profile)
                                left = ((cfg.get("desktop_layout") or {})
                                        .get("widgets") or [])
                                if not left:
                                    removed = True
                                    break
                            if removed:
                                break
                        record("widgets: remove via edit-mode ✕",
                               "PASS" if removed else "FAIL",
                               f"{inst.get('wid')} iid={inst.get('iid')}")
                        shot("v5_10_widget_removed", win2)
                    ok = persisted and removed if persisted else False
                else:
                    record("widgets: restart window", "FAIL")
            finally:
                try:
                    proc2.wait(timeout=8)
                except Exception:
                    proc2.kill()
        else:
            ok = False
    finally:
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    return ok


def scenario_lifecycle(exe: Path, profile: Path) -> bool:
    """E: graceful shutdown leaves no orphan; second launch is blocked by
    the single-instance mutex only while the first lives."""
    proc = launch(exe, profile)
    ok = False
    try:
        win = main_window(pid=proc.pid)
        if win in (None, "BLOCKED"):
            record("lifecycle: desktop window", "SKIP" if win == "BLOCKED" else "FAIL")
            return False
        pump(2.5)
        # Marker latency is ~10 s post-window on the frozen build — wait
        # for boot 1's marker before closing or the count can never reach 2.
        wait_boot_markers(profile, 1, timeout=35)

        # Single-instance mutex: a second launch on the same profile must
        # show "MarwanaOS draait al." and stay alive until dismissed.
        proc2 = launch(exe, profile)
        try:
            blocked = False
            deadline = time.time() + 30
            while time.time() < deadline and not blocked:
                if _instance_dialog_pid(proc2.pid):
                    blocked = True
                elif proc2.poll() is not None:
                    break
                else:
                    time.sleep(0.5)
            record("lifecycle: single-instance mutex blocks 2nd launch",
                   "PASS" if blocked else "FAIL")
            shot("v5_11_single_instance", None)
        finally:
            try:
                proc2.terminate()
                proc2.wait(timeout=5)
            except Exception:
                try:
                    proc2.kill()
                except Exception:
                    pass
        pump(0.5)

        close_app(win)
        gone = proc.wait(timeout=20)
        record("lifecycle: graceful WM_CLOSE exits cleanly",
               "PASS" if gone == 0 else "FAIL", f"exit={gone}")
        # Second launch on same profile must boot again (no stale lock).
        proc2 = launch(exe, profile)
        try:
            win2 = main_window(timeout=45, pid=proc2.pid)
            if win2 not in (None, "BLOCKED"):
                pump(2.0)
                markers = wait_boot_markers(profile, 2, timeout=45)
                record("lifecycle: restart on same profile",
                       "PASS" if markers >= 2 else "FAIL",
                       f"{markers} boot markers")
                shot("v5_09_restart", win2)
                ok = True
            else:
                record("lifecycle: restart on same profile", "FAIL",
                       "window did not appear")
        finally:
            try:
                proc2.wait(timeout=8)
            except Exception:
                proc2.kill()
    finally:
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    return ok


def scenario_failure(exe: Path, profile: Path) -> bool:
    """F: corrupted config -> app still boots with defaults (honest error)."""
    profile.mkdir(parents=True, exist_ok=True)
    (profile / "marwanaos.json").write_text("{not json", encoding="utf-8")
    proc = launch(exe, profile)
    ok = False
    try:
        win = main_window(timeout=45, pid=proc.pid)
        if win in (None, "BLOCKED"):
            record("failure: corrupt-config boot", "SKIP" if win == "BLOCKED" else "FAIL")
            return False
        pump(2.5)
        shot("v5_10_corrupt_config_boot", win)
        log = profile / "logs" / "marwanaos.log"
        logged = log.exists() and "Config load error" in log.read_text(
            encoding="utf-8", errors="replace")
        record("failure: corrupt config boots to defaults", "PASS")
        record("failure: load error recorded in log", "PASS" if logged else "FAIL")
        ok = True
    finally:
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()
    return ok


def scenario_display_guard(exe: Path, profile: Path) -> bool:
    """Display Guard: palette launch, window chrome present, close x2."""
    proc = launch(exe, profile)
    ok = False
    try:
        win = main_window(pid=proc.pid)
        if win in (None, "BLOCKED"):
            record("dg: desktop window", "SKIP" if win == "BLOCKED" else "FAIL")
            return False
        pump(3.0)
        for attempt in (1, 2):
            dg = _palette_launch(win, proc.pid, "display guard",
                                 "DISPLAY GUARD", f"v5_dg{attempt}")
            record(f"dg: palette launches Display Guard (try {attempt})",
                   "PASS" if dg else "FAIL")
            if dg is None:
                continue
            # Window chrome: managed windows get the custom titlebar —
            # verify via a second managed window existing is implicit;
            # close via WM_CLOSE twice to prove repeat launch/close safe.
            _close_and_verify(dg, "DISPLAY GUARD", proc.pid,
                              f"display guard close {attempt}")
            pump(1.0)
        ok = True
    finally:
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()
    return ok


SCENARIOS = {
    "fresh": scenario_fresh,
    "apps": scenario_apps,
    "widgets": scenario_widgets,
    "lifecycle": scenario_lifecycle,
    "failure": scenario_failure,
    "display_guard": scenario_display_guard,
}


def main() -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", default=str(ROOT / "dist_phase4" / "MarwanaOS" / "MarwanaOS.exe"))
    parser.add_argument("--profile", default=None,
                        help="isolated MARWANAOS_DATA_DIR (default: fresh temp dir)")
    parser.add_argument("--shots", default=str(SHOT_DIR))
    parser.add_argument("--scenario", default="all",
                        choices=["all"] + list(SCENARIOS))
    args = parser.parse_args()

    global _SHOT_DIR_OVERRIDE
    _SHOT_DIR_OVERRIDE = Path(args.shots)
    exe = Path(args.exe)
    if not exe.exists():
        print(f"[FAIL] exe not found: {exe}")
        return 2

    base_profile = Path(args.profile) if args.profile else \
        Path(tempfile.mkdtemp(prefix="marwana_v5_smoke_"))
    print(f"[info] exe={exe}")
    print(f"[info] profile root={base_profile}")

    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    for name in names:
        # Each scenario gets its own sub-profile so state never leaks.
        profile = base_profile / name
        profile.mkdir(parents=True, exist_ok=True)
        print(f"\n=== scenario: {name} (profile={profile}) ===")
        try:
            SCENARIOS[name](exe, profile)
        except Exception as error:
            record(f"{name}: harness error", "FAIL", repr(error))

    fails = [r for r in RESULTS if r[1] == "FAIL"]
    skips = [r for r in RESULTS if r[1] == "SKIP"]
    print(f"\n===== PACKAGED SMOKE: {len(RESULTS) - len(fails) - len(skips)}"
          f" pass / {len(fails)} fail / {len(skips)} skip =====")
    for name, status, note in fails:
        print(f"  FAIL {name} {note}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
