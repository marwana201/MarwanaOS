import ctypes
import json
import os
import queue
import subprocess
import time
from pathlib import Path

import customtkinter as ctk
import psutil

from core.window_manager import register_window
from ui.design import BG, BG_DEEPEST, BORDER, FAINT, MUTED, PANEL, PANEL_ACTIVE, PANEL_HOVER, SUCCESS, TEXT, font

from core.display_guard import config_api as dg_config
from core.display_guard import detector as dg_detector
from core.display_guard import recovery_manager as dg_recovery
from core.display_guard import snapshot as dg_snapshot
from core.display_guard import watcher as dg_watcher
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


def get_process_name(hwnd):

    pid = ctypes.c_ulong()

    user32.GetWindowThreadProcessId(
        hwnd,
        ctypes.byref(pid)
    )

    if not pid.value:
        return ""

    try:

        return psutil.Process(
            pid.value
        ).name()

    except Exception:

        return ""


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
    primary
):

    if not blocked_apps:
        return

    for hwnd, title in enum_windows():

        process = get_process_name(
            hwnd
        ).lower()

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
        self._engine_queue = queue.Queue()
        self._engine_refreshing = False
        self._meta_tick = 0
        self._detail_window = None
        self._selected_monitor_key = None

        engine_cfg = dg_config.load_engine_config()

        # The engine can be switched off entirely in settings; the
        # panel still renders whatever the last detection produced.
        if engine_cfg.get("enabled", True) and engine_cfg.get(
            "watcher_enabled",
            True
        ):

            try:

                self._watcher = (
                    dg_watcher.DisplayWatcher(
                        interval=float(
                            engine_cfg.get(
                                "watcher_interval",
                                2.5
                            )
                        ),
                        settle_seconds=float(
                            engine_cfg.get(
                                "debounce_seconds",
                                0.8
                            )
                        ),
                        persist_snapshots=bool(
                            engine_cfg.get(
                                "persist_snapshots",
                                True
                            )
                        ),
                        on_change=lambda topo: self._engine_queue.put(
                            ("topology", topo)
                        )
                    )
                )

                self._watcher.start()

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
            text="Detecting..."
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
        DeviceClass.INTERNAL: "Intern",
        DeviceClass.EXTERNAL: "Extern",
        DeviceClass.PROJECTOR: "Projector?",
        DeviceClass.INTERACTIVE_DISPLAY: "Interactief bord?",
        DeviceClass.UNKNOWN: "Onbekend",
    }

    _CONF_LABELS = {
        DetectionConfidence.HIGH: "hoog",
        DetectionConfidence.MEDIUM: "gemiddeld",
        DetectionConfidence.LOW: "laag",
        DetectionConfidence.UNKNOWN: "onbekend",
    }

    def _render_engine(self):

        topology = self._engine_topology

        # Clear previous monitor rows.

        for child in self.engine_list.winfo_children():

            child.destroy()

        if topology is None:

            ctk.CTkLabel(
                self.engine_list,
                text="Detectie wordt uitgevoerd...",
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
                badges.append("PRIMAIR")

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
                text="Details bekijken →",
                font=font("micro"),
                text_color=FAINT,
                anchor="w"
            ).pack(anchor="w", pady=(1, 0))


    # ========================================================
    # ENGINE META: watcher + recovery status (Fase 1.2A)
    # ========================================================

    _AVAIL_LABELS = {
        Availability.VALUE: "Beschikbaar",
        Availability.NOT_AVAILABLE: "Niet beschikbaar",
        Availability.NOT_SUPPORTED: "Niet ondersteund",
        Availability.DETECTION_ERROR: "Detectiefout",
    }

    _RECOVERY_LABELS = {
        "idle": "Herstel: inactief",
        "armed": "Herstel: voorbereid (snapshot vastgelegd)",
        "applying": "Herstel: bezig",
        "verifying": "Herstel: verifiëren",
        "committed": "Herstel: voltooid",
        "failed": "Herstel: mislukt",
        "restore_pending": "Herstel: herstel nodig na herstart",
        "needs_manual": "Herstel: handmatig vereist",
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
            age_txt = f"{age:.0f}s geleden" if age is not None else "net"
            state = "fout" if watcher.failing else "actief"
            parts.append(f"Watcher: {state} ({age_txt})")
        elif watcher is not None:
            parts.append("Watcher: gestopt")
        else:
            parts.append("Watcher: uit")

        try:
            desc = dg_recovery.describe()
            rec = self._RECOVERY_LABELS.get(
                desc.get("state", "idle"),
                f"Herstel: {desc.get('state', '?')}"
            )
            if desc.get("snapshot_usable"):
                rec += " · snapshot bruikbaar"
            if desc.get("needs_attention"):
                rec += " · LET OP"
            parts.append(rec)
        except Exception:
            parts.append("Herstel: onbekend")

        latest = dg_snapshot.latest_summary()
        if latest and latest.get("created_at"):
            parts.append(
                f"Laatste snapshot: {latest['created_at']}")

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
            win.title(f"Monitor — {monitor.name}")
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
            badges.append("PRIMAIR")
        badges.append(self._CLASS_LABELS.get(
            monitor.classification, monitor.classification.value))
        badges.append(f"ID-vertrouwen: {self._CONF_LABELS.get(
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
            return ("Beschikbaar" if value_present
                    else "Niet beschikbaar")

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
        _section("ALGEMEEN")
        _row("Monitornaam", monitor.name, "Beschikbaar")
        _row("Weergavenaam", ident.monitor_name,
             _status("monitor_name", bool(ident.monitor_name)))
        _row("Apparaat", monitor.device_path,
             _status("device_path", bool(monitor.device_path)))
        _row("Primaire monitor",
             "Ja" if monitor.is_primary else "Nee", "Beschikbaar")
        _row("Classificatie",
             self._CLASS_LABELS.get(monitor.classification,
                                    monitor.classification.value),
             "Beschikbaar")
        _row("Classificatie-vertrouwen",
             self._CONF_LABELS.get(
                 monitor.classification_confidence,
                 monitor.classification_confidence.value),
             "Beschikbaar")

        # --- Geometrie ------------------------------------------------
        _section("GEOMETRIE")
        _row("Positie", f"({monitor.left}, {monitor.top})",
             "Beschikbaar")
        _row("Afmetingen", f"{monitor.width} × {monitor.height}",
             "Beschikbaar")
        _row("Work area",
             (f"({monitor.work_left}, {monitor.work_top}) "
              f"{monitor.work_width} × {monitor.work_height}"
              if monitor.work_width and monitor.work_height
              else None),
             _status("work_area",
                     bool(monitor.work_width and monitor.work_height)))
        _row("Oriëntatie", monitor.orientation, "Beschikbaar")

        # --- Hardware -------------------------------------------------
        _section("HARDWARE")
        _row("Fabrikant", ident.edid_manufacturer,
             _status("edid_manufacturer",
                     bool(ident.edid_manufacturer)))
        _row("Productcode", ident.edid_product_code,
             _status("edid_product_code",
                     bool(ident.edid_product_code)))
        _row("Serienummer",
             str(ident.edid_serial) if ident.edid_serial else None,
             _status("edid_serial", bool(ident.edid_serial)))
        _row("Hardware-key", ident.hardware_key,
             _status("hardware_key", bool(ident.hardware_key)))
        _row("Output technology", ident.output_technology,
             _status("output_technology",
                     bool(ident.output_technology)))
        _row("Identiteit-vertrouwen",
             self._CONF_LABELS.get(ident.confidence,
                                   ident.confidence.value),
             "Beschikbaar")

        # --- Technisch ------------------------------------------------
        _section("TECHNISCH")
        mode = monitor.mode
        _row("Resolutie",
             (f"{mode.width} × {mode.height}"
              if mode.width and mode.height else None),
             _status("resolution",
                     bool(mode.width and mode.height)))
        _row("Verversingssnelheid",
             f"{mode.refresh_hz:.2f} Hz"
             if mode.refresh_hz else None,
             _status("refresh_hz", bool(mode.refresh_hz)))
        _row("DPI", str(monitor.dpi) if monitor.dpi else None,
             _status("dpi", bool(monitor.dpi)))
        _row("Rotatie", str(monitor.rotation)
             if monitor.rotation is not None else None,
             _status("rotation", monitor.rotation is not None))
        _row("Scaling", str(monitor.scaling)
             if monitor.scaling is not None else None,
             _status("scaling", monitor.scaling is not None))
        _row("Source-id",
             str(ident.source_id) if ident.source_id is not None
             else None,
             _status("source_id", ident.source_id is not None))
        _row("Target-id",
             str(ident.target_id) if ident.target_id is not None
             else None,
             _status("target_id", ident.target_id is not None))

        topo = self._engine_topology
        if topo is not None:
            _section("DETECTIE")
            _row("Detectiebron", topo.detection_source, "Beschikbaar")
            _row("Topologie", topo.topology_kind.value, "Beschikbaar")
            stats = topo.stats or {}
            _row("GDI-monitoren",
                 str(stats.get("gdi_monitor_count", topo.count)),
                 "Beschikbaar")
            _row("CCD-paden",
                 str(stats.get("ccd_path_count", "?")),
                 "Beschikbaar")
            _row("CCD-gemappt",
                 str(stats.get("ccd_mapped_count", "?")),
                 "Beschikbaar")
            _row("Detectietijd", topo.detected_at or "—",
                 "Beschikbaar")
            if topo.errors:
                _row("Waarschuwingen", f"{len(topo.errors)}", "Let op")

        ctk.CTkButton(
            body, text="Sluiten", width=100, height=30,
            fg_color=PANEL_ACTIVE, hover_color="#28536F",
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
            self.write_log(f"Engine-instellingen ongeldig: {error}")
            return

        if not dg_config.save_engine_config(cfg):
            self.write_log("Kon engine-instellingen niet opslaan.")
            return

        self._apply_engine_settings(cfg)
        self.write_log("Engine-instellingen opgeslagen.")

    def _apply_engine_settings(self, cfg):
        """Apply engine config to the live watcher — no duplicates."""
        enabled = bool(cfg.get("enabled", True))
        want_watcher = enabled and bool(
            cfg.get("watcher_enabled", True))

        if want_watcher and self._watcher is None:
            try:
                self._watcher = dg_watcher.DisplayWatcher(
                    interval=float(cfg.get("watcher_interval", 2.5)),
                    settle_seconds=float(
                        cfg.get("debounce_seconds", 0.8)),
                    persist_snapshots=bool(
                        cfg.get("persist_snapshots", True)),
                    on_change=lambda topo: self._engine_queue.put(
                        ("topology", topo)))
                self._watcher.start()
            except Exception as error:
                self.write_log(
                    f"Display engine watcher failed: {error}")
        elif want_watcher and self._watcher is not None:
            self._watcher.reconfigure(
                interval=cfg.get("watcher_interval"),
                settle_seconds=cfg.get("debounce_seconds"),
                persist_snapshots=cfg.get("persist_snapshots"))
            if not self._watcher.running:
                self._watcher.start()
        elif not want_watcher and self._watcher is not None:
            try:
                self._watcher.stop()
            except Exception:
                pass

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

            text="🛡  Display Guard",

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

            text="Automatische presentatie- en privacybescherming",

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

            text="DISPLAY STATUS",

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
            text="Detecting..."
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
            text="SCHERMEN",
            font=font("micro", "bold", mono=True),
            text_color=MUTED
        ).pack(side="left")

        self.engine_status = ctk.CTkLabel(
            engine_head,
            text="Detecting...",
            font=font("small"),
            text_color=MUTED
        )

        self.engine_status.pack(side="left", padx=14)

        ctk.CTkButton(
            engine_head,
            text="Vernieuwen",
            width=90,
            height=26,
            fg_color=PANEL_ACTIVE,
            hover_color="#28536F",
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

            text="Sleep Protection when external display is connected",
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

            text="Privacy Guard for selected applications",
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

            text="Automatically switch Windows to 'Extend' mode",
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

            text="Display Engine (alleen detectie, read-only):",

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

            text="Display Engine inschakelen",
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

            text="Automatische detectie (achtergrondmonitor)",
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
            "Detectie-interval (s)", "watcher_interval", 0
        )

        self.engine_debounce_var = _engine_entry(
            "Detectie-vertraging (s)", "debounce_seconds", 1
        )

        self.engine_history_var = _engine_entry(
            "Snapshotgeschiedenis", "snapshot_history_limit", 2
        )


        # APPS

        ctk.CTkLabel(

            panel,

            text=(
                "Apps protected by Privacy Guard\n"
                "(one app/process per line):"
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

            text="SAVE SETTINGS",

            command=self.save_from_ui,

            height=40,
            fg_color=PANEL_ACTIVE,
            hover_color="#28536F",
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
            text="🔍  SCAN DISPLAYS",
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

            self.update_ui()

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
                # PRIVACY
                # ------------------------------------------------

                if (
                    self.external_connected
                    and self.cfg[
                        "privacy_enabled"
                    ]
                ):

                    privacy_scan(

                        self.cfg[
                            "blocked_apps"
                        ],

                        self.primary
                    )


                self.update_ui()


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


    # ========================================================
    # UPDATE UI
    # ========================================================

    def update_ui(self):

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

    def on_close(self):

        self.running = False

        if self._detail_window is not None:

            try:

                if self._detail_window.winfo_exists():

                    self._detail_window.destroy()

            except Exception:

                pass

        if self._watcher is not None:

            try:

                self._watcher.stop()

            except Exception:

                pass

        set_sleep_protection(False)

        save_config(self.cfg)

        self.destroy()


# ============================================================
# PUBLIC APP ENTRY POINT
# ============================================================

def open_display_guard(app):
    return DisplayGuard(app)