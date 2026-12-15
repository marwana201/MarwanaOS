import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import customtkinter as ctk
import psutil

from core.i18n import tr
from core.window_manager import register_window
from ui.design import BG, BG_DEEPEST, BORDER, FAINT, font, MUTED, PANEL, PANEL_ACTIVE, PANEL_ACTIVE_HOVER, PANEL_HOVER, SUCCESS, TEXT

from core.display_guard import config_api as dg_config
from core.display_guard import detector as dg_detector
from core.display_guard import recovery_manager as dg_recovery
from core.display_guard import runtime as dg_runtime
from core.display_guard import snapshot as dg_snapshot
from core.display_guard.models import (
    Availability,
    DetectionConfidence,
    DeviceClass,
)


APP_NAME = "MarwanaOS Display Guard"

from core.config import APP_DATA_DIR

# User config lives under the central data dir so MARWANAOS_DATA_DIR
# isolation applies. The legacy home-dir file is still read as a
# fallback but never deleted or overwritten.
CONFIG_PATH = APP_DATA_DIR / "display_guard.json"
LEGACY_CONFIG_PATH = Path.home() / "MarwanaOS_DisplayGuard.json"


# ============================================================
# WINDOWS API
# ============================================================

user32 = ctypes.windll.user32

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

SW_MINIMIZE = 6

SM_CMONITORS = 80
MONITOR_DEFAULTTONEAREST = 2


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", ctypes.c_ulong),
    ]


class POINT(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_long),
        ("y", ctypes.c_long),
    ]


# ============================================================
# WINDOWS CALLBACKS
# ============================================================

EnumWindowsProc = ctypes.WINFUNCTYPE(
    ctypes.c_bool,
    ctypes.c_void_p,
    ctypes.c_void_p
)


MonitorEnumProc = ctypes.WINFUNCTYPE(
    ctypes.c_bool,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(RECT),
    ctypes.c_void_p
)


# ============================================================
# DISPLAY ENUMERATION
# ============================================================

def get_monitors():
    """
    Geeft alle actieve Windows-monitors terug.
    """

    monitors = []

    @MonitorEnumProc
    def callback(hmonitor, hdc, rect_ptr, lparam):

        rect = rect_ptr.contents

        monitors.append({
            "handle": hmonitor,
            "left": rect.left,
            "top": rect.top,
            "right": rect.right,
            "bottom": rect.bottom,
            "width": rect.right - rect.left,
            "height": rect.bottom - rect.top
        })

        return True

    user32.EnumDisplayMonitors(
        0,
        0,
        callback,
        0
    )

    return monitors


def get_display_devices():
    """
    Leest de display-adapters/monitors uit Windows.
    Dit is een aanvullende detectie naast EnumDisplayMonitors().
    """

    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                """
                Get-CimInstance Win32_DesktopMonitor |
                Select-Object Name, DeviceID, MonitorType, ScreenHeight, ScreenWidth |
                ConvertTo-Json
                """
            ],
            capture_output=True,
            text=True,
            timeout=5
        )

        if not result.stdout.strip():
            return []

        data = json.loads(result.stdout)

        if isinstance(data, dict):
            data = [data]

        return data

    except Exception:
        return []

# ============================================================
# DISPLAY FUNCTIONS
# ============================================================

def monitor_count():

    return len(get_monitors())


def primary_monitor():

    point = POINT(0, 0)

    return user32.MonitorFromPoint(
        ctypes.byref(point),
        MONITOR_DEFAULTTONEAREST
    )


def get_window_rect(hwnd):

    rect = RECT()

    if user32.GetWindowRect(
        hwnd,
        ctypes.byref(rect)
    ):

        return (
            rect.left,
            rect.top,
            rect.right,
            rect.bottom
        )

    return None


def get_window_text(hwnd):

    length = user32.GetWindowTextLengthW(
        hwnd
    )

    if length <= 0:
        return ""

    buffer = ctypes.create_unicode_buffer(
        length + 1
    )

    user32.GetWindowTextW(
        hwnd,
        buffer,
        length + 1
    )

    return buffer.value


def enum_windows():

    windows = []

    @EnumWindowsProc
    def callback(hwnd, lparam):

        if user32.IsWindowVisible(hwnd):

            title = get_window_text(hwnd)

            if title:

                windows.append(
                    (hwnd, title)
                )

        return True

    user32.EnumWindows(
        callback,
        0
    )

    return windows


def get_window_pid(hwnd):

    pid = ctypes.c_ulong()

    user32.GetWindowThreadProcessId(
        hwnd,
        ctypes.byref(pid)
    )

    return pid.value


def _pid_process_name(pid):

    if not pid:
        return ""

    try:

        return psutil.Process(pid).name()

    except Exception:

        return ""


def get_process_name(hwnd):

    return _pid_process_name(
        get_window_pid(hwnd)
    )


def _is_own_process(pid):
    """True when ``pid`` belongs to MarwanaOS itself or a child we spawned.

    Covers same-process windows (already excluded via ``exclude_pids``)
    AND subprocess helpers that open their own visible windows — e.g.
    the whiteboard pywebview host (``apps.whiteboard_window``) runs as a
    separate PID but is part of MarwanaOS. Matching is by parent PID or
    executable path/sibling-exe so a blocked-app name can never
    minimize our own tooling. Checked only for *matched* windows, so
    the psutil cost stays negligible.
    """
    if not pid or pid == os.getpid():
        return True
    try:
        proc = psutil.Process(pid)
        if proc.ppid() == os.getpid():
            return True
        exe = proc.exe()
        me = os.path.abspath(sys.executable)
        if exe and os.path.normcase(os.path.abspath(exe)) \
                == os.path.normcase(me):
            return True
        # Frozen builds: sibling exes in the install dir are ours
        # (e.g. MarwanaOS-Whiteboard.exe next to MarwanaOS.exe).
        if getattr(sys, "frozen", False) and exe:
            return (os.path.dirname(os.path.normcase(
                        os.path.abspath(exe)))
                    == os.path.dirname(os.path.normcase(me)))
    except Exception:
        return False
    return False


def is_external_window(
    hwnd,
    primary
):

    rect = get_window_rect(hwnd)

    if not rect:
        return False

    center_x = (
        rect[0] + rect[2]
    ) // 2

    center_y = (
        rect[1] + rect[3]
    ) // 2

    point = POINT(
        center_x,
        center_y
    )

    monitor = user32.MonitorFromPoint(
        ctypes.byref(point),
        MONITOR_DEFAULTTONEAREST
    )

    return monitor != primary


# ============================================================
# POWER PROTECTION
# ============================================================
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

SetThreadExecutionState = kernel32.SetThreadExecutionState
SetThreadExecutionState.argtypes = [ctypes.c_uint]
SetThreadExecutionState.restype = ctypes.c_uint


def set_sleep_protection(enabled):

    if enabled:

        result = SetThreadExecutionState(
            ES_CONTINUOUS
            | ES_SYSTEM_REQUIRED
            | ES_DISPLAY_REQUIRED
        )

    else:

        result = SetThreadExecutionState(
            ES_CONTINUOUS
        )

    return result != 0


# ============================================================
# PRIVACY
# ============================================================

def privacy_scan(
    blocked_apps,
    primary,
    exclude_pids=None
):

    if not blocked_apps:
        return

    # MarwanaOS-eigen vensters (deze app draait in-process) mogen
    # nooit worden geminimaliseerd — ook niet als een blocked-app-naam
    # toevallig in de venstertitel voorkomt.
    excluded = exclude_pids
    if excluded is None:
        excluded = {os.getpid()}

    for hwnd, title in enum_windows():

        pid = get_window_pid(hwnd)

        if pid in excluded:
            continue

        process = _pid_process_name(pid).lower()

        title_lower = title.lower()

        matched = False

        for app in blocked_apps:

            app_name = app.lower().strip()

            if not app_name:
                continue

            if (
                app_name in process
                or app_name in title_lower
            ):

                matched = True
                break

        if matched:

            # Never minimize MarwanaOS tooling — including subprocess
            # windows (whiteboard host) that live in other PIDs.
            if _is_own_process(pid):
                continue

            if is_external_window(
                hwnd,
                primary
            ):

                user32.ShowWindow(
                    hwnd,
                    SW_MINIMIZE
                )


# ============================================================
# CONFIG
# ============================================================

DEFAULT_CONFIG = {

    "privacy_enabled": True,

    "power_guard_enabled": True,

    "auto_extend": False,

    "blocked_apps": [
        "WhatsApp",
        "Teams",
        "Discord",
        "Outlook",
        "Telegram",
        "Signal"
    ]
}


def load_config():

    path = CONFIG_PATH if CONFIG_PATH.exists() else LEGACY_CONFIG_PATH
    if not path.exists():

        return DEFAULT_CONFIG.copy()

    try:

        data = json.loads(
            path.read_text(
                encoding="utf-8"
            )
        )

        config = DEFAULT_CONFIG.copy()

        config.update(data)

        return config

    except Exception:

        return DEFAULT_CONFIG.copy()


def save_config(config):

    from core.storage import atomic_write

    atomic_write(
        CONFIG_PATH,
        json.dumps(
            config,
            indent=4,
            ensure_ascii=False
        ),
    )


# ============================================================
# DISPLAY GUARD WINDOW
# ============================================================

class DisplayGuard(ctk.CTkToplevel):

    def __init__(self, master):

        super().__init__(master)

        self.master = master

        self.cfg = load_config()

        self.running = True

        self.external_connected = (
            monitor_count() > 1
        )

        self.primary = primary_monitor()

        self.last_count = monitor_count()

        # ----------------------------------------------------
        # WINDOW
        # ----------------------------------------------------

        self.title(
            APP_NAME
        )

        self.geometry(
            "720x570"
        )

        self.minsize(
            650,
            500
        )

        self.configure(
            fg_color=BG
        )

        register_window(
            self,
            "DISPLAY GUARD"
        )

        # Set the close handler AFTER register_window: registration
        # installs its own WM_DELETE_WINDOW (close_managed_window), so
        # an earlier protocol() call would be silently overridden and
        # on_close (sleep-protection release, config save, monitor
        # stop) would never run.
        self.protocol(
            "WM_DELETE_WINDOW",
            self.on_close
        )

        # Cleanup must also run when the window dies WITHOUT on_close
        # (close_managed_window / close-all / direct destroy). <Destroy>
        # fires for descendants too — only the toplevel's own event
        # counts (same guard window_manager uses).
        self._cleanup_done = False

        def _on_own_destroy(event):
            ew = getattr(event, "widget", None)
            if getattr(ew, "_w", None) == getattr(self, "_w", None):
                self._cleanup()

        self.bind("<Destroy>", _on_own_destroy, add="+")

        # ----------------------------------------------------
        # UI
        # ----------------------------------------------------

        self.build_ui()

        self.update_ui()

        # ----------------------------------------------------
        # START MONITOR
        # ----------------------------------------------------

        self.after(
            1000,
            self.monitor_loop
        )

        # ----------------------------------------------------
        # READ-ONLY DISPLAY ENGINE (Fase 1.1)
        # ----------------------------------------------------

        self._engine_topology = None
        self._engine_last_change = None
        self._watcher = None
        self._watcher_held = False
        self._engine_queue = queue.Queue()
        self._engine_refreshing = False
        self._meta_tick = 0
        self._detail_window = None
        self._selected_monitor_key = None

        # Privacy scan runs on a dedicated daemon thread — window and
        # process enumeration must never block the Tk main loop.
        self._privacy_stop = threading.Event()
        self._privacy_thread = threading.Thread(
            target=self._privacy_loop,
            name="display-guard-privacy", daemon=True)
        self._privacy_thread.start()

        engine_cfg = dg_config.load_engine_config()

        # The engine can be switched off entirely in settings; the
        # panel still renders whatever the last detection produced.
        if engine_cfg.get("enabled", True) and engine_cfg.get(
            "watcher_enabled",
            True
        ):

            try:

                # Fase 2/beta.6: shared process-wide watcher — the
                # Lesson Controller may hold the same instance while
                # a lesson runs; detection can never run twice.
                self._watcher = dg_runtime.acquire(
                    on_change=self._on_engine_topology
                )
                self._watcher_held = True

            except Exception as error:

                self.write_log(
                    f"Display engine watcher failed: {error}"
                )

        # Populate the monitor overview immediately (off the UI thread)
        # and keep polling the engine queue for watcher/manual results.
        self.refresh_engine()
        self.after(400, self._poll_engine_queue)


    # ========================================================
    # DISPLAY ENGINE (read-only)
    # ========================================================

    def _on_engine_topology(self, topology):
        """Watcher-thread callback → engine queue (Tk marshals)."""
        try:
            self._engine_queue.put(("topology", topology))
        except Exception:
            pass

    def _poll_engine_queue(self):

        # Runs on the Tk thread — drains engine results produced by
        # background threads (watcher / manual refresh). Tk is not
        # thread-safe, so worker threads only put() onto the queue.

        if not self.running:
            return

        try:

            while True:

                kind, payload = self._engine_queue.get_nowait()

                if kind == "topology":

                    self._apply_engine_topology(payload)

                elif kind == "error":

                    self._engine_detect_failed(payload)

                elif kind == "refresh_done":

                    self._engine_refreshing = False

        except queue.Empty:

            pass

        except Exception:

            pass

        # Recovery/watcher meta refreshes ~every 5 s (12 × 400 ms) —
        # reading recovery.json every poll would be wasteful I/O.

        self._meta_tick += 1

        if self._meta_tick >= 12:

            self._meta_tick = 0
            self._render_engine_meta()

        self.after(400, self._poll_engine_queue)


    def _apply_engine_topology(self, topology):

        if not self.running:
            return

        self._engine_topology = topology

        self._engine_last_change = (
            topology.detected_at
        )

        self._render_engine()


    def refresh_engine(self):

        # Manual refresh — detection runs off the UI thread. A second
        # click while a detection is in flight is ignored so the
        # "Vernieuwen" button can never stack duplicate workers.

        if self._engine_refreshing:
            return

        self._engine_refreshing = True

        self.engine_status.configure(
            text=tr("dg.detecting")
        )

        def worker():

            try:

                topology = (
                    dg_detector.detect()
                )

                self._engine_queue.put(
                    ("topology", topology)
                )

            except Exception as error:

                self._engine_queue.put(
                    ("error", str(error))
                )

            finally:

                self._engine_queue.put(
                    ("refresh_done", None)
                )

        import threading

        threading.Thread(
            target=worker,
            daemon=True,
            name="display-guard-manual-detect"
        ).start()


    def _engine_detect_failed(self, error):

        self.engine_status.configure(
            text=f"Detectiefout: {error}",
            text_color="#E08A8A"
        )

        self.write_log(
            f"Display engine detection failed: {error}"
        )


    _CLASS_LABELS = {
        DeviceClass.INTERNAL: tr("dg.class.internal"),
        DeviceClass.EXTERNAL: tr("dg.class.external"),
        DeviceClass.PROJECTOR: tr("dg.class.projector"),
        DeviceClass.INTERACTIVE_DISPLAY: tr("dg.class.interactive"),
        DeviceClass.UNKNOWN: tr("dg.class.unknown"),
    }

    _CONF_LABELS = {
        DetectionConfidence.HIGH: tr("dg.conf.high"),
        DetectionConfidence.MEDIUM: tr("dg.conf.medium"),
        DetectionConfidence.LOW: tr("dg.conf.low"),
        DetectionConfidence.UNKNOWN: tr("dg.conf.unknown"),
    }

    def _render_engine(self):

        topology = self._engine_topology

        # Clear previous monitor rows.

        for child in self.engine_list.winfo_children():

            child.destroy()

        if topology is None:

            ctk.CTkLabel(
                self.engine_list,
                text=tr("dg.detecting"),
                font=font("small"),
                text_color=MUTED
            ).pack(anchor="w", padx=8, pady=4)

            return

        # ----------------------------------------------------
        # STATUS LINE
        # ----------------------------------------------------

        primary = topology.primary

        primary_name = (
            primary.name if primary else "geen"
        )

        status_text = (
            f"{topology.count} scherm"
            f"{'en' if topology.count != 1 else ''}"
            f" · primair: {primary_name}"
            f" · {topology.topology_kind.value}"
        )

        stats = topology.stats or {}

        gdi_count = stats.get(
            "gdi_monitor_count",
            topology.count
        )

        ccd_mapped = stats.get(
            "ccd_mapped_count",
            0
        )

        # Partial detection must be stated honestly: a monitor that
        # GDI sees is never reported as "missing" just because CCD
        # enrichment failed.
        if topology.detection_source == "gdi" or (
            gdi_count and ccd_mapped < gdi_count
        ):

            status_text += (
                " · hardwaregegevens gedeeltelijk"
            )

        if topology.errors:

            status_text += (
                f" · {len(topology.errors)} detectiewaarschuwing(en)"
            )

        self.engine_status.configure(
            text=status_text,
            text_color=TEXT
        )

        self._render_engine_meta()

        # ----------------------------------------------------
        # MONITOR ROWS
        # ----------------------------------------------------

        for monitor in topology.monitors:

            monitor_key = (
                monitor.identity.hardware_key
                or monitor.device_path
                or monitor.name
            )

            row = ctk.CTkFrame(
                self.engine_list,
                fg_color=(
                    PANEL_ACTIVE
                    if monitor_key == self._selected_monitor_key
                    else BG_DEEPEST
                ),
                corner_radius=10,
                border_width=1,
                border_color=BORDER
            )

            row.pack(
                fill="x",
                padx=4,
                pady=3
            )

            # Rows are selectable — clicking opens the detail view.
            self._bind_clickable(row, monitor_key)

            badges = []

            if monitor.is_primary:
                badges.append(tr("dg.primary"))

            badges.append(
                self._CLASS_LABELS.get(
                    monitor.classification,
                    monitor.classification.value
                )
            )

            badge_text = "  ".join(badges)

            left_col = ctk.CTkFrame(
                row,
                fg_color="transparent"
            )

            left_col.pack(
                side="left",
                fill="x",
                expand=True,
                padx=12,
                pady=8
            )

            ctk.CTkLabel(
                left_col,
                text=monitor.name,
                font=font("small", "bold"),
                text_color=TEXT,
                anchor="w"
            ).pack(anchor="w")

            detail_parts = [
                badge_text,
                f"{monitor.width}×{monitor.height}",
            ]

            if monitor.mode.refresh_hz:

                detail_parts.append(
                    f"{monitor.mode.refresh_hz:.0f} Hz"
                )

            if monitor.dpi:

                detail_parts.append(
                    f"{monitor.dpi} DPI"
                )

            detail_parts.append(
                f"ID: {self._CONF_LABELS.get(
                    monitor.identity.confidence,
                    monitor.identity.confidence.value
                )}"
            )

            ctk.CTkLabel(
                left_col,
                text=" · ".join(detail_parts),
                font=font("micro"),
                text_color=MUTED,
                anchor="w"
            ).pack(anchor="w")

            ctk.CTkLabel(
                left_col,
                text=tr("dg.details"),
                font=font("micro"),
                text_color=FAINT,
                anchor="w"
            ).pack(anchor="w", pady=(1, 0))


    # ========================================================
    # ENGINE META: watcher + recovery status (Fase 1.2A)
    # ========================================================

    _AVAIL_LABELS = {
        Availability.VALUE: tr("dg.available"),
        Availability.NOT_AVAILABLE: tr("dg.unavailable"),
        Availability.NOT_SUPPORTED: tr("dg.unsupported"),
        Availability.DETECTION_ERROR: tr("dg.detect_error"),
    }

    _RECOVERY_LABELS = {
        "idle": tr("dg.rec.idle"),
        "armed": tr("dg.rec.armed"),
        "applying": tr("dg.rec.applying"),
        "verifying": tr("dg.rec.verifying"),
        "committed": tr("dg.rec.committed"),
        "failed": tr("dg.rec.failed"),
        "restore_pending": tr("dg.rec.restore_pending"),
        "needs_manual": tr("dg.rec.needs_manual"),
    }

    def _render_engine_meta(self):
        """Watcher + recovery + last-detection status line."""
        meta = getattr(self, "engine_meta", None)
        if meta is None or not self.winfo_exists():
            return

        parts = []

        watcher = self._watcher
        if watcher is not None and watcher.running:
            age = time.monotonic() - watcher.last_detect_ok_at \
                if watcher.last_detect_ok_at else None
            age_txt = f"{age:.0f}s {tr('dg.ago')}" if age is not None else tr("dg.just_now")
            state = tr("dg.state.error") if watcher.failing else tr("dg.state.active")
            parts.append(f"Watcher: {state} ({age_txt})")
        elif watcher is not None:
            parts.append(tr("dg.watcher.stopped"))
        else:
            parts.append(tr("dg.watcher.off"))

        try:
            desc = dg_recovery.describe()
            rec = self._RECOVERY_LABELS.get(
                desc.get("state", "idle"),
                f"{tr('dg.rec.prefix')}{desc.get('state', '?')}"
            )
            if desc.get("snapshot_usable"):
                rec += tr("dg.snapshot_ok")
            if desc.get("needs_attention"):
                rec += tr("dg.attention")
            parts.append(rec)
        except Exception:
            parts.append(tr("dg.rec.unknown"))

        latest = dg_snapshot.latest_summary()
        if latest and latest.get("created_at"):
            parts.append(
                f"{tr('dg.last_snapshot')}{latest['created_at']}")

        meta.configure(text="  ·  ".join(parts), text_color=MUTED)

    def _bind_clickable(self, widget, monitor_key):
        """Make a monitor row + children open the detail view."""
        def _open(_event=None):
            self._selected_monitor_key = monitor_key
            self._open_monitor_detail(monitor_key)
        widget.bind("<Button-1>", _open)
        for child in widget.winfo_children():
            child.bind("<Button-1>", _open)

    def _find_monitor(self, monitor_key):
        topo = self._engine_topology
        if topo is None:
            return None
        for m in topo.monitors:
            key = (m.identity.hardware_key or m.device_path
                   or m.name)
            if key == monitor_key:
                return m
        return None

    # ========================================================
    # MONITOR DETAIL VIEW (Fase 1.2A.1)
    # ========================================================

    def _open_monitor_detail(self, monitor_key):
        monitor = self._find_monitor(monitor_key)
        if monitor is None:
            return

        # Reuse a single detail window; refresh its content instead of
        # stacking windows when the user clicks different monitors.
        win = self._detail_window
        if win is not None and win.winfo_exists():
            for child in win.winfo_children():
                child.destroy()
        else:
            win = ctk.CTkToplevel(self)
            win.title(f"{tr('dg.monitor')} — {monitor.name}")
            win.geometry("430x560")
            win.minsize(400, 480)
            win.configure(fg_color=BG)
            win.transient(self)
            self._detail_window = win

        body = ctk.CTkScrollableFrame(
            win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            body, text=monitor.name,
            font=font("title", "bold"), text_color=TEXT,
            anchor="w").pack(anchor="w", pady=(0, 2))

        badges = []
        if monitor.is_primary:
            badges.append(tr("dg.primary"))
        badges.append(self._CLASS_LABELS.get(
            monitor.classification, monitor.classification.value))
        badges.append(f"{tr('dg.confidence')} {self._CONF_LABELS.get(
            monitor.identity.confidence,
            monitor.identity.confidence.value)}")
        ctk.CTkLabel(
            body, text="  ·  ".join(badges),
            font=font("small"), text_color=MUTED,
            anchor="w").pack(anchor="w", pady=(0, 10))

        ident = monitor.identity
        avail = monitor.availability or {}

        def _status(field_key, value_present):
            raw = avail.get(field_key)
            if raw:
                try:
                    return self._AVAIL_LABELS.get(
                        Availability(raw), str(raw))
                except ValueError:
                    return str(raw)
            return (tr("dg.available") if value_present
                    else tr("dg.unavailable"))

        def _section(title):
            ctk.CTkLabel(
                body, text=title,
                font=font("micro", "bold", mono=True),
                text_color=MUTED, anchor="w",
            ).pack(anchor="w", pady=(12, 2))

        def _row(label, value, status):
            frame = ctk.CTkFrame(body, fg_color="transparent")
            frame.pack(fill="x", pady=1)
            ctk.CTkLabel(
                frame, text=label, font=font("small"),
                text_color=MUTED, anchor="w",
                width=150, wraplength=150, justify="left",
            ).pack(side="left")
            ctk.CTkLabel(
                frame, text=value or "—", font=font("small"),
                text_color=TEXT, anchor="w",
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(
                frame, text=status, font=font("micro"),
                text_color=FAINT, anchor="e",
            ).pack(side="right")

        # --- Algemeen -------------------------------------------------
        _section(tr("dg.sec.general"))
        _row(tr("dg.r.monitor_name"), monitor.name, tr("dg.available"))
        _row(tr("dg.r.display_name"), ident.monitor_name,
             _status("monitor_name", bool(ident.monitor_name)))
        _row(tr("dg.r.device"), monitor.device_path,
             _status("device_path", bool(monitor.device_path)))
        _row(tr("dg.r.primary"),
             tr("dg.yes") if monitor.is_primary else tr("dg.no"), tr("dg.available"))
        _row(tr("dg.r.classification"),
             self._CLASS_LABELS.get(monitor.classification,
                                    monitor.classification.value), tr("dg.available"))
        _row(tr("dg.r.class_conf"),
             self._CONF_LABELS.get(
                 monitor.classification_confidence,
                 monitor.classification_confidence.value), tr("dg.available"))

        # --- Geometrie ------------------------------------------------
        _section(tr("dg.sec.geometry"))
        _row(tr("dg.r.position"), f"({monitor.left}, {monitor.top})", tr("dg.available"))
        _row(tr("dg.r.size"), f"{monitor.width} × {monitor.height}", tr("dg.available"))
        _row(tr("dg.r.work_area"),
             (f"({monitor.work_left}, {monitor.work_top}) "
              f"{monitor.work_width} × {monitor.work_height}"
              if monitor.work_width and monitor.work_height
              else None),
             _status("work_area",
                     bool(monitor.work_width and monitor.work_height)))
        _row(tr("dg.r.orientation"), monitor.orientation, tr("dg.available"))

        # --- Hardware -------------------------------------------------
        _section(tr("dg.sec.hardware"))
        _row(tr("dg.r.manufacturer"), ident.edid_manufacturer,
             _status("edid_manufacturer",
                     bool(ident.edid_manufacturer)))
        _row(tr("dg.r.product_code"), ident.edid_product_code,
             _status("edid_product_code",
                     bool(ident.edid_product_code)))
        _row(tr("dg.r.serial"),
             str(ident.edid_serial) if ident.edid_serial else None,
             _status("edid_serial", bool(ident.edid_serial)))
        _row(tr("dg.r.hw_key"), ident.hardware_key,
             _status("hardware_key", bool(ident.hardware_key)))
        _row(tr("dg.r.output_tech"), ident.output_technology,
             _status("output_technology",
                     bool(ident.output_technology)))
        _row(tr("dg.r.identity_conf"),
             self._CONF_LABELS.get(ident.confidence,
                                   ident.confidence.value), tr("dg.available"))

        # --- Technisch ------------------------------------------------
        _section(tr("dg.sec.technical"))
        mode = monitor.mode
        _row(tr("dg.r.resolution"),
             (f"{mode.width} × {mode.height}"
              if mode.width and mode.height else None),
             _status("resolution",
                     bool(mode.width and mode.height)))
        _row(tr("dg.r.refresh"),
             f"{mode.refresh_hz:.2f} Hz"
             if mode.refresh_hz else None,
             _status("refresh_hz", bool(mode.refresh_hz)))
        _row(tr("dg.r.dpi"), str(monitor.dpi) if monitor.dpi else None,
             _status("dpi", bool(monitor.dpi)))
        _row(tr("dg.r.rotation"), str(monitor.rotation)
             if monitor.rotation is not None else None,
             _status("rotation", monitor.rotation is not None))
        _row(tr("dg.r.scaling"), str(monitor.scaling)
             if monitor.scaling is not None else None,
             _status("scaling", monitor.scaling is not None))
        _row(tr("dg.r.source_id"),
             str(ident.source_id) if ident.source_id is not None
             else None,
             _status("source_id", ident.source_id is not None))
        _row(tr("dg.r.target_id"),
             str(ident.target_id) if ident.target_id is not None
             else None,
             _status("target_id", ident.target_id is not None))

        topo = self._engine_topology
        if topo is not None:
            _section(tr("dg.sec.detection"))
            _row(tr("dg.r.detect_src"), topo.detection_source, tr("dg.available"))
            _row(tr("dg.r.topology"), topo.topology_kind.value, tr("dg.available"))
            stats = topo.stats or {}
            _row(tr("dg.r.gdi"),
                 str(stats.get("gdi_monitor_count", topo.count)), tr("dg.available"))
            _row(tr("dg.r.ccd_paths"),
                 str(stats.get("ccd_path_count", "?")), tr("dg.available"))
            _row(tr("dg.r.ccd_mapped"),
                 str(stats.get("ccd_mapped_count", "?")), tr("dg.available"))
            _row(tr("dg.r.detect_time"), topo.detected_at or "—", tr("dg.available"))
            if topo.errors:
                _row(tr("dg.r.warnings"), f"{len(topo.errors)}", tr("dg.warn"))

        ctk.CTkButton(
            body, text=tr("dg.close"), width=100, height=30,
            fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER,
            font=font("small", "bold"),
            command=lambda: win.destroy(),
        ).pack(anchor="e", pady=(14, 4))

    # ========================================================
    # ENGINE SETTINGS (Fase 1.2A.4)
    # ========================================================

    def _save_engine_settings(self):
        """Persist + apply engine settings from the control panel."""
        try:
            cfg = dg_config.sanitize_engine_config({
                "enabled": bool(self.engine_switch.get()),
                "watcher_enabled": bool(self.engine_watcher_switch.get()),
                "watcher_interval": self.engine_interval_var.get(),
                "debounce_seconds": self.engine_debounce_var.get(),
                "snapshot_history_limit":
                    self.engine_history_var.get(),
            })
        except Exception as error:
            self.write_log(f"{tr('dg.cfg_invalid')}: {error}")
            return

        if not dg_config.save_engine_config(cfg):
            self.write_log(tr("dg.cfg_save_fail"))
            return

        self._apply_engine_settings(cfg)
        self.write_log(tr("dg.cfg_save_ok"))

    def _apply_engine_settings(self, cfg):
        """Apply engine config to the live watcher — no duplicates."""
        enabled = bool(cfg.get("enabled", True))
        want_watcher = enabled and bool(
            cfg.get("watcher_enabled", True))

        if want_watcher and not self._watcher_held:
            try:
                self._watcher = dg_runtime.acquire(
                    on_change=self._on_engine_topology)
                self._watcher_held = True
            except Exception as error:
                self.write_log(
                    f"Display engine watcher failed: {error}")
        elif want_watcher and self._watcher_held:
            # Shared watcher — reconfigure applies to the single
            # process-wide instance (lesson holds see the same
            # config, which is the intent of one config file).
            if self._watcher is not None:
                self._watcher.reconfigure(
                    interval=cfg.get("watcher_interval"),
                    settle_seconds=cfg.get("debounce_seconds"),
                    persist_snapshots=cfg.get("persist_snapshots"))
                if not self._watcher.running:
                    self._watcher.start()
        elif not want_watcher and self._watcher_held:
            try:
                dg_runtime.release(
                    on_change=self._on_engine_topology)
            except Exception:
                pass
            self._watcher_held = False
            self._watcher = dg_runtime.shared_watcher()

        self._render_engine_meta()

    # ========================================================
    # UI
    # ========================================================

    def build_ui(self):

        # The window chrome (border strips + titlebar) is pack-managed
        # inside the toplevel by window_manager, so content must not
        # grid directly on ``self`` — Tk forbids mixing pack and grid
        # slaves under one master. Route the layout through a body
        # frame instead.
        body = ctk.CTkFrame(
            self,
            fg_color="transparent"
        )

        body.pack(
            fill="both",
            expand=True
        )

        body.grid_columnconfigure(
            0,
            weight=1
        )

        body.grid_rowconfigure(
            4,
            weight=1
        )

        title = ctk.CTkLabel(

            body,

            text=tr("dg.title"),

            font=font("display", "bold"),
            text_color=TEXT
        )

        title.grid(
            row=0,
            column=0,
            padx=25,
            pady=(25, 5),
            sticky="w"
        )


        subtitle = ctk.CTkLabel(

            body,

            text=tr("dg.subtitle"),

            font=font("body"),

            text_color=MUTED
        )

        subtitle.grid(
            row=1,
            column=0,
            padx=27,
            pady=(0, 20),
            sticky="w"
        )


        # ----------------------------------------------------
        # STATUS
        # ----------------------------------------------------

        self.status = ctk.CTkFrame(
            body,
            corner_radius=16,
            fg_color=PANEL,
            border_width=1,
            border_color=BORDER
        )

        self.status.grid(
            row=2,
            column=0,
            padx=25,
            pady=5,
            sticky="ew"
        )

        self.status.grid_columnconfigure(
            1,
            weight=1
        )


        ctk.CTkLabel(

            self.status,

            text=tr("dg.display_status"),

            font=font("micro", "bold", mono=True),
            text_color=MUTED

        ).grid(
            row=0,
            column=0,
            padx=18,
            pady=(15, 4),
            sticky="w"
        )


        self.display_label = ctk.CTkLabel(
            self.status,
            text=tr("dg.detecting")
        )

        self.display_label.grid(
            row=1,
            column=0,
            padx=18,
            pady=(0, 15),
            sticky="w"
        )


        self.mode_label = ctk.CTkLabel(
            self.status,
            text=""
        )

        self.mode_label.grid(
            row=1,
            column=1,
            padx=18,
            pady=(0, 15),
            sticky="e"
        )


        # ----------------------------------------------------
        # MONITOR OVERVIEW (read-only display engine, Fase 1.1)
        # ----------------------------------------------------

        self.engine_panel = ctk.CTkFrame(
            body,
            corner_radius=16,
            fg_color=PANEL,
            border_width=1,
            border_color=BORDER
        )

        self.engine_panel.grid(
            row=3,
            column=0,
            padx=25,
            pady=5,
            sticky="ew"
        )

        engine_head = ctk.CTkFrame(
            self.engine_panel,
            fg_color="transparent"
        )

        engine_head.pack(
            fill="x",
            padx=16,
            pady=(12, 4)
        )

        ctk.CTkLabel(
            engine_head,
            text=tr("dg.screens"),
            font=font("micro", "bold", mono=True),
            text_color=MUTED
        ).pack(side="left")

        self.engine_status = ctk.CTkLabel(
            engine_head,
            text=tr("dg.detecting"),
            font=font("small"),
            text_color=MUTED
        )

        self.engine_status.pack(side="left", padx=14)

        ctk.CTkButton(
            engine_head,
            text=tr("dg.refresh"),
            width=90,
            height=26,
            fg_color=PANEL_ACTIVE,
            hover_color=PANEL_ACTIVE_HOVER,
            font=font("micro", "bold"),
            command=self.refresh_engine
        ).pack(side="right")

        self.engine_meta = ctk.CTkLabel(
            self.engine_panel,
            text="",
            font=font("micro"),
            text_color=MUTED,
            anchor="w"
        )

        self.engine_meta.pack(
            fill="x",
            padx=16,
            pady=(0, 4)
        )

        self.engine_list = ctk.CTkFrame(
            self.engine_panel,
            fg_color="transparent"
        )

        self.engine_list.pack(
            fill="x",
            padx=10,
            pady=(0, 12)
        )

        # ----------------------------------------------------
        # CONTROL PANEL
        # ----------------------------------------------------

        panel = ctk.CTkScrollableFrame(

            body,

            fg_color="transparent",
            label_text="CONTROL PANEL",
            label_font=font("micro", "bold", mono=True),
            label_text_color=MUTED
        )

        panel.grid(
            row=4,
            column=0,
            padx=25,
            pady=20,
            sticky="nsew"
        )


        # POWER

        self.power_switch = ctk.CTkSwitch(

            panel,

            text=tr("dg.power_sleep"),
            font=font("small"),

            command=self.save_from_ui
        )

        self.power_switch.pack(
            anchor="w",
            padx=15,
            pady=12
        )

        if self.cfg["power_guard_enabled"]:
            self.power_switch.select()


        # PRIVACY

        self.privacy_switch = ctk.CTkSwitch(

            panel,

            text=tr("dg.privacy_apps"),
            font=font("small"),

            command=self.save_from_ui
        )

        self.privacy_switch.pack(
            anchor="w",
            padx=15,
            pady=12
        )

        if self.cfg["privacy_enabled"]:
            self.privacy_switch.select()


        # EXTEND

        self.extend_switch = ctk.CTkSwitch(

            panel,

            text=tr("dg.auto_extend"),
            font=font("small"),

            command=self.save_from_ui
        )

        self.extend_switch.pack(
            anchor="w",
            padx=15,
            pady=12
        )

        if self.cfg["auto_extend"]:
            self.extend_switch.select()


        # ----------------------------------------------------
        # DISPLAY ENGINE (read-only, Fase 1.2A.4)
        # ----------------------------------------------------

        ctk.CTkLabel(

            panel,

            text=tr("dg.engine_label"),

            font=font("small", "bold"),

            text_color=TEXT,

            anchor="w"

        ).pack(
            anchor="w",
            padx=15,
            pady=(18, 4)
        )

        engine_cfg = dg_config.load_engine_config()

        self.engine_switch = ctk.CTkSwitch(

            panel,

            text=tr("dg.engine_enable"),
            font=font("small"),

            command=self.save_from_ui
        )

        self.engine_switch.pack(
            anchor="w",
            padx=15,
            pady=6
        )

        if engine_cfg.get("enabled", True):
            self.engine_switch.select()


        self.engine_watcher_switch = ctk.CTkSwitch(

            panel,

            text=tr("dg.engine_watcher"),
            font=font("small"),

            command=self.save_from_ui
        )

        self.engine_watcher_switch.pack(
            anchor="w",
            padx=15,
            pady=6
        )

        if engine_cfg.get("watcher_enabled", True):
            self.engine_watcher_switch.select()


        engine_grid = ctk.CTkFrame(
            panel,
            fg_color="transparent"
        )

        engine_grid.pack(
            fill="x",
            padx=15,
            pady=(4, 8)
        )

        def _engine_entry(label, key, row):

            ctk.CTkLabel(
                engine_grid,
                text=label,
                font=font("micro"),
                text_color=MUTED,
                anchor="w"
            ).grid(row=row, column=0, sticky="w", pady=2)

            var = ctk.StringVar(
                value=str(engine_cfg.get(key, ""))
            )

            entry = ctk.CTkEntry(
                engine_grid,
                textvariable=var,
                width=90,
                height=26,
                font=font("micro", mono=True),
                fg_color=BG_DEEPEST,
                border_color=BORDER
            )

            entry.grid(row=row, column=1, sticky="w", padx=(10, 0), pady=2)

            return var

        self.engine_interval_var = _engine_entry(
            tr("dg.interval"), "watcher_interval", 0
        )

        self.engine_debounce_var = _engine_entry(
            tr("dg.debounce"), "debounce_seconds", 1
        )

        self.engine_history_var = _engine_entry(
            tr("dg.history_limit"), "snapshot_history_limit", 2
        )


        # APPS

        ctk.CTkLabel(

            panel,

            text=(
                tr("dg.apps_protected")
            ),

            justify="left"

        ).pack(
            anchor="w",
            padx=15,
            pady=(20, 5)
        )


        self.apps_box = ctk.CTkTextbox(
            panel,
            height=130,
            font=font("small", mono=True),
            fg_color=BG_DEEPEST,
            border_width=1,
            border_color=BORDER
        )

        self.apps_box.pack(
            fill="x",
            padx=15,
            pady=(0, 15)
        )

        self.apps_box.insert(
            "1.0",
            "\n".join(
                self.cfg["blocked_apps"]
            )
        )
        from core import text_limits
        text_limits.guard_paste(self.apps_box, "long_document")


        # SAVE

        save_button = ctk.CTkButton(

            panel,

            text=tr("dg.save"),

            command=self.save_from_ui,

            height=40,
            fg_color=PANEL_ACTIVE,
            hover_color=PANEL_ACTIVE_HOVER,
            font=font("small", "bold")
        )

        save_button.pack(
            anchor="w",
            padx=15,
            pady=10
        )

        # ----------------------------------------------------
        # DEBUG DISPLAY SCANNER
        # ----------------------------------------------------

        debug_button = ctk.CTkButton(
            panel,
            text=tr("dg.scan"),
            command=self.debug_displays,
            height=40,
            fg_color=PANEL,
            hover_color=PANEL_HOVER,
            border_width=1,
            border_color=BORDER,
            font=font("small", "bold")
        )

        debug_button.pack(
            anchor="w",
            padx=15,
            pady=10
        )

        # LOG

        self.log = ctk.CTkTextbox(

            body,

            height=95,

            state="disabled",
            font=font("small", mono=True),
            fg_color=BG_DEEPEST,
            border_width=1,
            border_color=BORDER
        )

        self.log.grid(
            row=5,
            column=0,
            padx=25,
            pady=(0, 20),
            sticky="ew"
        )


        self.write_log(
            "Display Guard initialized."
        )


    # ========================================================
    # LOG
    # ========================================================

    def write_log(self, text):

        try:

            self.log.configure(
                state="normal"
            )

            timestamp = time.strftime(
                "%H:%M:%S"
            )

            self.log.insert(
                "end",
                f"[{timestamp}] {text}\n"
            )

            self.log.see(
                "end"
            )

            self.log.configure(
                state="disabled"
            )

        except Exception:

            pass


    # ========================================================
    # SAVE
    # ========================================================

    def save_from_ui(self):

        apps = [

            x.strip()

            for x in self.apps_box.get("1.0", "end").splitlines()
   	    if x.strip()
        ]

        self.cfg[
            "power_guard_enabled"
        ] = bool(
            self.power_switch.get()
        )

        self.cfg[
            "privacy_enabled"
        ] = bool(
            self.privacy_switch.get()
        )

        self.cfg[
            "auto_extend"
        ] = bool(
            self.extend_switch.get()
        )

        self.cfg[
            "blocked_apps"
        ] = apps

        save_config(
            self.cfg
        )

        self._save_engine_settings()

        self.write_log(
            "Settings saved."
        )

    # ========================================================
    # DEBUG DISPLAY SCANNER
    # ========================================================

    def debug_displays(self):

        # ============================================
        # WINDOWS MONITORS
        # ============================================

        monitors = get_monitors()

        self.write_log(
            f"Windows reports {len(monitors)} active display(s)."
        )

        for i, monitor in enumerate(monitors, 1):

            self.write_log(
                f"DISPLAY {i}: "
                f"{monitor['width']}x{monitor['height']} "
                f"at ({monitor['left']}, {monitor['top']})"
            )

        # ============================================
        # WINDOWS DISPLAY DEVICES
        # ============================================

        devices = get_display_devices()

        self.write_log(
            f"Windows display devices found: {len(devices)}"
        )

        for i, device in enumerate(devices, 1):

            name = device.get(
                "Name",
                "Unknown"
            )

            device_id = device.get(
                "DeviceID",
                "Unknown"
            )

            width = device.get(
                "ScreenWidth",
                "?"
            )

            height = device.get(
                "ScreenHeight",
                "?"
            )

            self.write_log(
                f"DEVICE {i}: "
                f"{name} | "
                f"{width}x{height} | "
                f"{device_id}"
            )

        # ============================================
        # DISPLAY ENGINE DIAGNOSTICS (read-only)
        # ============================================

        try:

            engine_topo = dg_detector.detect()

            stats = engine_topo.stats or {}

            self.write_log(
                "ENGINE: bron="
                f"{engine_topo.detection_source} · "
                f"topologie={engine_topo.topology_kind.value} · "
                f"GDI={stats.get('gdi_monitor_count', '?')} · "
                f"CCD-paden={stats.get('ccd_path_count', '?')} · "
                f"CCD-targets={stats.get('ccd_target_count', '?')} · "
                f"Gemapt={stats.get('ccd_mapped_count', '?')}"
            )

            for monitor in engine_topo.monitors:

                self.write_log(
                    f"  {monitor.name}: "
                    f"{'PRIMAIR' if monitor.is_primary else 'secundair'} · "
                    f"{monitor.classification.value} "
                    f"({self._CONF_LABELS.get(monitor.classification_confidence, '?')}) · "
                    f"ID={self._CONF_LABELS.get(monitor.identity.confidence, '?')} · "
                    f"{monitor.width}x{monitor.height} · "
                    f"{monitor.dpi or '?'} DPI · "
                    f"{monitor.mode.refresh_hz or '?'} Hz"
                )

            for error in engine_topo.errors:

                self.write_log(
                    f"  ENGINE-waarschuwing: {error}"
                )

        except Exception as error:

            self.write_log(
                f"ENGINE-detectie mislukt: {error}"
            )

        # ============================================
        # CONSOLE
        # ============================================

        print(
            "\n========== DISPLAY DEBUG =========="
        )

        print(
            f"Active monitors: {len(monitors)}"
        )

        for i, monitor in enumerate(monitors, 1):

            print(
                f"DISPLAY {i}: "
                f"{monitor['width']}x{monitor['height']} "
                f"at "
                f"({monitor['left']}, "
                f"{monitor['top']})"
            )

        print(
            f"\nDisplay devices: {len(devices)}"
        )

        for i, device in enumerate(devices, 1):

            print(
                f"DEVICE {i}: "
                f"{device.get('Name')} | "
                f"{device.get('ScreenWidth')}x"
                f"{device.get('ScreenHeight')} | "
                f"{device.get('DeviceID')}"
            )

        print(
            "===================================\n"
        )

    # ========================================================
    # PRESENTATION MODE
    # ========================================================

    def set_presentation_mode(
        self,
        active
    ):

        if active == self.external_connected:
            return

        self.external_connected = active

        if active:

            self.write_log(
                "External display detected → "
                "Presentation Mode ACTIVE."
            )

            if self.cfg[
                "power_guard_enabled"
            ]:

                if set_sleep_protection(True):

                    self.write_log(
                        "Sleep protection enabled."
                    )

                else:

                    self.write_log(
                        "Could not enable sleep protection."
                    )


            if self.cfg[
                "auto_extend"
            ]:

                try:

                    subprocess.Popen(

                        [
                            "DisplaySwitch.exe",
                            "/extend"
                        ],

                        stdout=subprocess.DEVNULL,

                        stderr=subprocess.DEVNULL
                    )

                    self.write_log(
                        "Requested Windows Extend mode."
                    )

                except Exception as error:

                    self.write_log(
                        f"Display switch error: {error}"
                    )


        else:

            self.write_log(
                "External display disconnected → "
                "Normal Mode."
            )

            set_sleep_protection(
                False
            )

            self.write_log(
                "Windows power settings restored."
            )


    # ========================================================
    # DISPLAY CHECK
    # ========================================================

    def check_display_change(self):

        if not self.running:
            return

        try:

            count = monitor_count()

            active = count > 1

            self.set_presentation_mode(
                active
            )

            self.update_ui(count)

        except Exception as error:

            self.write_log(
                f"Display detection error: {error}"
            )


    # ========================================================
    # MONITOR LOOP
    # ========================================================

    def monitor_loop(self):

        if not self.running:
            return

        try:

            count = monitor_count()

            # ------------------------------------------------
            # DISPLAY CHANGE
            # ------------------------------------------------

            if count != self.last_count:

                self.last_count = count

                # Primary monitor handle is session-scoped: refresh it
                # after every topology change so privacy_scan always
                # compares against the *current* primary display.
                self.primary = primary_monitor()

                # Geef Windows even tijd om het display
                # volledig te initialiseren.

                self.after(
                    1000,
                    self.check_display_change
                )

            else:

                # ------------------------------------------------
                # PRIVACY — handled by the dedicated worker thread;
                # the Tk loop only keeps the cheap state flags fresh.
                # ------------------------------------------------

                self.update_ui(count)


        except Exception as error:

            self.write_log(
                f"Monitor error: {error}"
            )


        # ----------------------------------------------------
        # NEXT CHECK
        # ----------------------------------------------------

        if self.running:

            self.after(
                1000,
                self.monitor_loop
            )


    def _privacy_loop(self):
        """Background privacy scan — never on the Tk thread.

        EnumWindows + per-window process lookup is too expensive for
        the 1 Hz UI tick; a serialized daemon keeps the same cadence
        without blocking input or rendering. State (external_connected,
        cfg, primary) is read live — all are simple attribute reads.
        """
        while not self._privacy_stop.wait(1.0):
            try:
                if (self.running
                        and self.external_connected
                        and self.cfg.get("privacy_enabled")
                        and self.cfg.get("blocked_apps")):
                    privacy_scan(
                        self.cfg["blocked_apps"],
                        self.primary,
                        exclude_pids={os.getpid()})
            except Exception:
                pass

    # ========================================================
    # UPDATE UI
    # ========================================================

    def update_ui(self, count=None):

        if count is None:
            count = monitor_count()

        if count > 1:

            self.display_label.configure(

                text=f"🟢 {count} displays detected"
            )

            self.mode_label.configure(

                text="🔒 PRESENTATION MODE",

                text_color=SUCCESS
            )

        else:

            self.display_label.configure(

                text="🔵 Laptop display only"
            )

            self.mode_label.configure(

                text="NORMAL WINDOWS MODE",

                text_color=FAINT
            )


    # ========================================================
    # CLOSE
    # ========================================================

    def _cleanup(self):
        """Idempotent teardown — runs on EVERY destroy path.

        ``on_close`` covers the WM close button, but windows can also
        die via ``close_managed_window`` (taskbar close, close-all at
        app shutdown) or a direct ``destroy()``. Binding cleanup to
        ``<Destroy>`` guarantees the watcher hold, privacy thread,
        sleep protection and singleton slot are always released.
        """
        global _instance

        if getattr(self, "_cleanup_done", False):
            return
        self._cleanup_done = True

        self.running = False

        try:
            self._privacy_stop.set()
        except Exception:
            pass

        try:
            if self._privacy_thread.is_alive():
                self._privacy_thread.join(timeout=1.5)
        except Exception:
            pass

        if getattr(self, "_detail_window", None) is not None:

            try:

                if self._detail_window.winfo_exists():

                    self._detail_window.destroy()

            except Exception:

                pass

        if getattr(self, "_watcher_held", False):

            try:

                dg_runtime.release(
                    on_change=self._on_engine_topology
                )

            except Exception:

                pass

            self._watcher_held = False
            self._watcher = None

        try:
            set_sleep_protection(False)
        except Exception:
            pass

        try:
            save_config(self.cfg)
        except Exception:
            pass

        if _instance is self:
            _instance = None

    def on_close(self):
        """WM_DELETE_WINDOW handler — cleanup, then managed close."""
        self._cleanup()

        try:
            from core.window_manager import (
                OPEN_WINDOWS, close_managed_window)
            if self in OPEN_WINDOWS:
                # Managed path: close animation, WindowEvents.CLOSED,
                # focus restore and taskbar update all happen there.
                close_managed_window(self)
                return
        except Exception:
            pass

        try:
            self.destroy()
        except Exception:
            pass


# ============================================================
# PUBLIC APP ENTRY POINT
# ============================================================

_instance = None


def open_display_guard(app):
    """Open the Display Guard window — singleton per process.

    Multiple entry points (Start Menu, Settings, Lesmodus,
    Teacher Workspace) must never produce duplicate windows, watchers
    or privacy threads. A second request raises the existing window.
    """
    global _instance

    inst = _instance
    if inst is not None:
        try:
            if inst.winfo_exists():
                try:
                    inst.deiconify()
                except Exception:
                    pass
                try:
                    inst.lift()
                    inst.focus_force()
                except Exception:
                    pass
                return inst
        except Exception:
            pass
        _instance = None

    inst = DisplayGuard(app)
    _instance = inst
    return inst