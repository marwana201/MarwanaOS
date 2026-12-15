"""Read-only Windows display detection for Display Guard.

Two complementary layers:

1. GDI layer — ``EnumDisplayMonitors`` + ``GetMonitorInfoW``
   (``MONITORINFOEX``) + ``GetDpiForMonitor``. This is the authoritative
   answer to "which monitors are on screen right now" and always works,
   including on indirect/virtual sessions.

2. CCD layer — ``GetDisplayConfigBufferSizes`` + ``QueryDisplayConfig``
   (``QDC_ONLY_ACTIVE_PATHS`` only; ``QDC_DATABASE_CURRENT`` is a
   separate query mode and is intentionally not used here) plus
   ``DisplayConfigGetDeviceInfo`` for source/target names and EDID
   identity. This enriches monitors with stable hardware identity,
   connector technology and refresh rate — *when the driver/session
   supports it*. Any failure degrades gracefully to the GDI layer.

This module NEVER calls ``SetDisplayConfig``,
``ChangeDisplaySettingsEx`` or ``DisplaySwitch.exe``.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
from typing import Any

from core.display_guard.models import (
    Availability,
    DetectionConfidence,
    DeviceClass,
    DisplayModeInfo,
    DisplayTopology,
    MonitorIdentity,
    MonitorInfo,
    TopologyKind,
)

try:
    from core.logger import get_logger
    _log = get_logger("display_guard.detector")
except Exception:  # pragma: no cover - logger is optional in tests
    import logging
    _log = logging.getLogger("display_guard.detector")

user32 = ctypes.windll.user32
try:
    shcore = ctypes.windll.shcore
except (AttributeError, OSError):
    shcore = None

# ---------------------------------------------------------------------------
# Win32 constants
# ---------------------------------------------------------------------------

MONITORINFOF_PRIMARY = 0x00000001
MDT_EFFECTIVE_DPI = 0

QDC_ONLY_ACTIVE_PATHS = 0x00000002
QDC_DATABASE_CURRENT = 0x00000004  # separate query mode — not used in 1.1

ERROR_SUCCESS = 0
ERROR_INSUFFICIENT_BUFFER = 122
MAX_QDC_RETRIES = 3

# DISPLAYCONFIG_PATH_* status/flags (subset actually interpreted)
PATH_ACTIVE = 0x00000001
PATH_SUPPORT_VIRTUAL_MODE = 0x00000008

# DISPLAYCONFIG_DEVICE_INFO_TYPE
GET_SOURCE_NAME = 1
GET_TARGET_NAME = 2

# DISPLAYCONFIG_TOPOLOGY_ID (for future DATABASE_CURRENT queries)
TOPOLOGY_INTERNAL = 0x00000001
TOPOLOGY_CLONE = 0x00000002
TOPOLOGY_EXTEND = 0x00000004
TOPOLOGY_EXTERNAL = 0x00000008

# DISPLAYCONFIG_VIDEO_OUTPUT_TECHNOLOGY
_OUTPUT_TECHNOLOGY = {
    0xFFFFFFFF: "other",
    0x00000000: "hd15",
    0x00000001: "svideo",
    0x00000002: "composite",
    0x00000003: "component",
    0x00000004: "dvi",
    0x00000005: "hdmi",
    0x00000006: "lvds",
    0x00000008: "d_jpn",
    0x00000009: "sdi",
    0x00000010: "displayport_external",
    0x00000011: "displayport_embedded",
    0x00000012: "udi_external",
    0x00000013: "udi_embedded",
    0x00000014: "sdtvdongle",
    0x00000015: "miracast",
    0x00000016: "indirect_wired",
    0x00000017: "indirect_virtual",
    0x80000000: "internal",
}

# Keywords suggesting (never proving) a projector / interactive board.
_PROJECTOR_HINTS = (
    "projector", "beamer", "digibord", "digiboard", "smart board",
    "smartboard", "promethean", "clever touch", "epson", "benq",
    "viewsonic", "interactive display", "touchboard",
)


class DisplayDetectionError(RuntimeError):
    """Raised when a detection layer fails in a non-recoverable way."""


# ---------------------------------------------------------------------------
# Win32 structure definitions
# ---------------------------------------------------------------------------

class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class _MONITORINFOEX(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD),
                ("rcMonitor", _RECT),
                ("rcWork", _RECT),
                ("dwFlags", wintypes.DWORD),
                ("szDevice", wintypes.WCHAR * 32)]


class _RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", wintypes.DWORD), ("Denominator", wintypes.DWORD)]


class _PATH_SOURCE_INFO(ctypes.Structure):
    # LUID + id + union{sourceMode|desktopImage} (24 bytes) + statusFlags
    _fields_ = [("adapterId", _LUID), ("id", wintypes.DWORD),
                ("_union", ctypes.c_byte * 24),
                ("statusFlags", wintypes.DWORD)]


class _PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [("adapterId", _LUID), ("id", wintypes.DWORD),
                ("modeInfoIdx", wintypes.DWORD),
                ("outputTechnology", wintypes.DWORD),
                ("rotation", wintypes.DWORD),
                ("scaling", wintypes.DWORD),
                ("refreshRate", _RATIONAL),
                ("scanLineOrdering", wintypes.DWORD),
                ("targetAvailable", wintypes.BOOL),
                ("statusFlags", wintypes.DWORD)]


class _PATH_INFO(ctypes.Structure):
    _fields_ = [("sourceInfo", _PATH_SOURCE_INFO),
                ("targetInfo", _PATH_TARGET_INFO),
                ("flags", wintypes.DWORD)]


class _MODE_INFO(ctypes.Structure):
    """Opaque buffer — we never interpret mode entries.

    Sized generously so QueryDisplayConfig can write real entries
    without overflowing; only the path array is consumed.
    sizeof(_MODE_INFO) == 272 on Win64; the real
    DISPLAYCONFIG_MODE_INFO is ~72–96 bytes across Windows versions,
    so this stays safely larger. Only the path array is consumed —
    mode entries are never read back.
    """
    _fields_ = [("infoType", wintypes.DWORD), ("id", wintypes.DWORD),
                ("adapterId", _LUID), ("_union", ctypes.c_byte * 256)]


class _DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("size", wintypes.DWORD),
                ("adapterId", _LUID), ("id", wintypes.DWORD)]


class _SOURCE_DEVICE_NAME(ctypes.Structure):
    _fields_ = [("header", _DEVICE_INFO_HEADER),
                ("viewGdiDeviceName", wintypes.WCHAR * 32)]


class _TARGET_DEVICE_NAME(ctypes.Structure):
    _fields_ = [("header", _DEVICE_INFO_HEADER),
                ("flags", wintypes.DWORD),
                ("outputTechnology", wintypes.DWORD),
                ("edidManufactureId", wintypes.WORD),
                ("edidProductCodeId", wintypes.WORD),
                ("edidSerialNumber", wintypes.DWORD),
                ("monitorFriendlyDeviceName", wintypes.WCHAR * 64),
                ("monitorDevicePath", wintypes.WCHAR * 128)]


MonitorEnumProc = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
    ctypes.POINTER(_RECT), wintypes.LPARAM)


# ---------------------------------------------------------------------------
# GDI layer
# ---------------------------------------------------------------------------

def _enum_gdi_monitors() -> list[dict[str, Any]]:
    """Enumerate active monitors via EnumDisplayMonitors+GetMonitorInfoW."""
    monitors: list[dict[str, Any]] = []

    @MonitorEnumProc
    def _callback(hmonitor, _hdc, rect_ptr, _lparam):
        # The callback rect is authoritative: a monitor must never be
        # dropped just because GetMonitorInfoW fails (e.g. mid hot-plug).
        rect = rect_ptr.contents
        info = _MONITORINFOEX()
        info.cbSize = ctypes.sizeof(info)
        ok = user32.GetMonitorInfoW(hmonitor, ctypes.byref(info))
        if ok:
            r, w = info.rcMonitor, info.rcWork
            monitors.append({
                "hmonitor": hmonitor,
                "device": info.szDevice,
                "primary": bool(info.dwFlags & MONITORINFOF_PRIMARY),
                "left": r.left, "top": r.top,
                "right": r.right, "bottom": r.bottom,
                "width": r.right - r.left, "height": r.bottom - r.top,
                "work_left": w.left, "work_top": w.top,
                "work_right": w.right, "work_bottom": w.bottom,
                "work_width": w.right - w.left,
                "work_height": w.bottom - w.top,
            })
        else:
            _log.warning(
                "GetMonitorInfoW failed for monitor %r — "
                "keeping callback rect", hmonitor)
            monitors.append({
                "hmonitor": hmonitor,
                "device": None,
                "primary": False,  # resolved after enumeration
                "left": rect.left, "top": rect.top,
                "right": rect.right, "bottom": rect.bottom,
                "width": rect.right - rect.left,
                "height": rect.bottom - rect.top,
                "work_left": None, "work_top": None,
                "work_right": None, "work_bottom": None,
                "work_width": None, "work_height": None,
            })
        return True

    if not user32.EnumDisplayMonitors(None, None, _callback, 0):
        raise DisplayDetectionError("EnumDisplayMonitors failed")

    # Primary fallback: GetMonitorInfoW may have failed for the primary
    # monitor during a topology transition. Resolve via MonitorFromPoint
    # on the desktop origin — same semantics as the legacy code.
    if monitors and not any(m["primary"] for m in monitors):
        try:
            point = wintypes.POINT(0, 0)
            primary_h = user32.MonitorFromPoint(
                ctypes.byref(point), 2)  # MONITOR_DEFAULTTONEAREST
            for m in monitors:
                if m["hmonitor"] == primary_h:
                    m["primary"] = True
                    break
        except (OSError, ctypes.ArgumentError):
            pass
    return monitors


def _get_monitor_dpi(hmonitor: int) -> int | None:
    """Effective DPI for a monitor; None when unavailable."""
    if shcore is None:
        return None
    x = wintypes.UINT(0)
    y = wintypes.UINT(0)
    try:
        hr = shcore.GetDpiForMonitor(
            wintypes.HANDLE(hmonitor), MDT_EFFECTIVE_DPI,
            ctypes.byref(x), ctypes.byref(y))
        if hr == 0 and x.value:
            return int(x.value)
    except (OSError, ctypes.ArgumentError):
        pass
    return None


# ---------------------------------------------------------------------------
# CCD layer
# ---------------------------------------------------------------------------

def _query_active_paths() -> list[dict[str, Any]]:
    """QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS) with bounded retries.

    Returns a list of plain dicts — ctypes structs never escape this
    function so callers and tests stay decoupled from Win32 layout.
    """
    num_paths = wintypes.UINT(0)
    num_modes = wintypes.UINT(0)

    last_error = ERROR_SUCCESS
    for _attempt in range(MAX_QDC_RETRIES):
        rc = user32.GetDisplayConfigBufferSizes(
            QDC_ONLY_ACTIVE_PATHS,
            ctypes.byref(num_paths), ctypes.byref(num_modes))
        if rc != ERROR_SUCCESS:
            raise DisplayDetectionError(
                f"GetDisplayConfigBufferSizes failed: {rc}")

        paths = (_PATH_INFO * num_paths.value)()
        modes = (_MODE_INFO * num_modes.value)() if num_modes.value else None

        # QDC_ONLY_ACTIVE_PATHS requires currentTopologyId == NULL.
        rc = user32.QueryDisplayConfig(
            QDC_ONLY_ACTIVE_PATHS,
            ctypes.byref(num_paths), paths,
            ctypes.byref(num_modes), modes, None)
        if rc == ERROR_SUCCESS:
            return [_path_to_dict(p) for p in paths]
        last_error = rc
        if rc != ERROR_INSUFFICIENT_BUFFER:
            break  # non-retryable
        # buffer too small — loop and re-query sizes (bounded)

    raise DisplayDetectionError(
        f"QueryDisplayConfig failed after {MAX_QDC_RETRIES} attempts "
        f"(last error {last_error})")


def _path_to_dict(path: _PATH_INFO) -> dict[str, Any]:
    src = path.sourceInfo
    tgt = path.targetInfo
    return {
        "path_flags": path.flags,
        "source_id": src.id,
        "source_status_flags": src.statusFlags,
        "target_id": tgt.id,
        "target_mode_info_idx": tgt.modeInfoIdx,
        "output_technology": tgt.outputTechnology,
        "rotation": tgt.rotation,
        "scaling": tgt.scaling,
        "refresh_rate": (tgt.refreshRate.Numerator,
                         tgt.refreshRate.Denominator),
        "target_available": bool(tgt.targetAvailable),
        "target_status_flags": tgt.statusFlags,
        "source_adapter_low": src.adapterId.LowPart,
        "source_adapter_high": src.adapterId.HighPart,
        "target_adapter_low": tgt.adapterId.LowPart,
        "target_adapter_high": tgt.adapterId.HighPart,
    }


def _adapter_luid(low: int, high: int) -> _LUID:
    luid = _LUID()
    luid.LowPart = low
    luid.HighPart = high
    return luid


def _get_source_gdi_name(path: dict[str, Any]) -> str | None:
    """CCD source id → GDI device name (\\\\.\\DISPLAYn)."""
    info = _SOURCE_DEVICE_NAME()
    info.header.type = GET_SOURCE_NAME
    info.header.size = ctypes.sizeof(_SOURCE_DEVICE_NAME)
    info.header.adapterId = _adapter_luid(
        path["source_adapter_low"], path["source_adapter_high"])
    info.header.id = path["source_id"]
    if user32.DisplayConfigGetDeviceInfo(ctypes.byref(info)) != ERROR_SUCCESS:
        return None
    name = info.viewGdiDeviceName
    return name if name else None


def _get_target_name(path: dict[str, Any]) -> dict[str, Any] | None:
    """CCD target id → EDID identity + friendly name (may be absent)."""
    info = _TARGET_DEVICE_NAME()
    info.header.type = GET_TARGET_NAME
    info.header.size = ctypes.sizeof(_TARGET_DEVICE_NAME)
    info.header.adapterId = _adapter_luid(
        path["target_adapter_low"], path["target_adapter_high"])
    info.header.id = path["target_id"]
    if user32.DisplayConfigGetDeviceInfo(ctypes.byref(info)) != ERROR_SUCCESS:
        return None
    return {
        "flags": info.flags,
        "output_technology": info.outputTechnology,
        "edid_manufacturer": info.edidManufactureId,
        "edid_product_code": info.edidProductCodeId,
        "edid_serial": info.edidSerialNumber,
        "friendly_name": info.monitorFriendlyDeviceName or None,
        "device_path": info.monitorDevicePath or None,
    }


# ---------------------------------------------------------------------------
# Classification & identity
# ---------------------------------------------------------------------------

def _decode_edid_manufacturer(code: int) -> str | None:
    """EDID manufacturer ID is a packed 3-letter PNP code."""
    if not code or code > 0xFFFF:
        return None
    c1 = ((code >> 10) & 0x1F) + 0x40
    c2 = ((code >> 5) & 0x1F) + 0x40
    c3 = (code & 0x1F) + 0x40
    return chr(c1) + chr(c2) + chr(c3)


def _classify_monitor(*, technology: str | None, friendly: str | None,
                      internal_hint: bool) -> tuple[DeviceClass, DetectionConfidence]:
    """Best-effort display classification — never claims certainty."""
    if internal_hint or technology == "internal" or technology in (
            "lvds", "displayport_embedded", "udi_embedded"):
        return DeviceClass.INTERNAL, DetectionConfidence.HIGH

    text = (friendly or "").lower()
    if any(hint in text for hint in _PROJECTOR_HINTS):
        # Name-based guess only — a projector can identify as a monitor.
        return DeviceClass.PROJECTOR, DetectionConfidence.MEDIUM
    if any(hint in text for hint in ("touch", "interactive")):
        return DeviceClass.INTERACTIVE_DISPLAY, DetectionConfidence.MEDIUM

    if technology in ("hdmi", "displayport_external", "dvi", "hd15",
                      "displayport_embedded"):
        return DeviceClass.EXTERNAL, DetectionConfidence.MEDIUM
    if technology in ("indirect_wired", "indirect_virtual", "miracast"):
        return DeviceClass.EXTERNAL, DetectionConfidence.LOW
    if technology == "internal":
        return DeviceClass.INTERNAL, DetectionConfidence.HIGH
    return DeviceClass.UNKNOWN, DetectionConfidence.LOW


def _build_identity(*, gdi_device: str | None, path: dict[str, Any] | None,
                    target: dict[str, Any] | None,
                    fallback_index: int) -> MonitorIdentity:
    """Confidence-based monitor identity (spec §3.2)."""
    edid_mfg = edid_prod = None
    edid_serial = None
    if target:
        edid_mfg = _decode_edid_manufacturer(target.get("edid_manufacturer") or 0)
        prod = target.get("edid_product_code")
        edid_prod = f"{prod:04X}" if prod else None
        serial = target.get("edid_serial")
        edid_serial = serial if serial else None

    hardware_key = None
    confidence = DetectionConfidence.UNKNOWN
    if edid_mfg and edid_prod:
        hardware_key = f"edid:{edid_mfg}:{edid_prod}:{edid_serial or 0}"
        confidence = (DetectionConfidence.HIGH if edid_serial
                      else DetectionConfidence.MEDIUM)
    elif target and target.get("device_path"):
        hardware_key = f"ccd:{target['device_path']}"
        confidence = DetectionConfidence.MEDIUM
    elif gdi_device:
        hardware_key = None  # DISPLAYn is session-scoped — not hardware id
        confidence = DetectionConfidence.LOW

    return MonitorIdentity(
        hardware_key=hardware_key,
        edid_manufacturer=edid_mfg,
        edid_product_code=edid_prod,
        edid_serial=edid_serial,
        monitor_name=(target or {}).get("friendly_name"),
        device_path=gdi_device or (target or {}).get("device_path"),
        display_index=fallback_index,
        source_id=(path or {}).get("source_id"),
        target_id=(path or {}).get("target_id"),
        output_technology=_OUTPUT_TECHNOLOGY.get(
            (target or {}).get("output_technology",
                               (path or {}).get("output_technology", -1)),
            "other" if (target or path) else None),
        confidence=confidence,
    )


def _refresh_hz(path: dict[str, Any] | None) -> float | None:
    if not path:
        return None
    num, den = path.get("refresh_rate", (0, 0))
    if den and num:
        return round(num / den, 3)
    return None  # 0/0 or missing → unavailable, never invented


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect() -> DisplayTopology:
    """Detect the current display topology (read-only).

    Never raises for partial failures — errors are collected into
    ``DisplayTopology.errors`` and the GDI layer still produces a
    usable result. Raises DisplayDetectionError only when even the
    GDI enumeration fails.
    """
    errors: list[str] = []
    gdi = _enum_gdi_monitors()

    # Map CCD paths onto GDI monitors via the source GDI device name.
    ccd_by_device: dict[str, dict[str, Any]] = {}
    try:
        paths = _query_active_paths()
    except DisplayDetectionError as exc:
        _log.warning("CCD query unavailable, GDI-only detection: %s", exc)
        errors.append(f"ccd: {exc}")
        paths = []

    for path in paths:
        try:
            gdi_name = _get_source_gdi_name(path)
        except Exception as exc:  # per-path failure must not abort detection
            _log.debug("source name lookup failed: %s", exc)
            gdi_name = None
        if gdi_name:
            ccd_by_device[gdi_name] = path

    monitors: list[MonitorInfo] = []
    monitor_paths: list[dict[str, Any] | None] = []
    for index, g in enumerate(gdi):
        device = g["device"]
        path = ccd_by_device.get(device)
        monitor_paths.append(path)
        target = None
        if path is not None:
            try:
                target = _get_target_name(path)
            except Exception as exc:
                _log.debug("target name lookup failed for %s: %s", device, exc)
                errors.append(f"target:{device}: {exc}")

        technology = (target or {}).get("output_technology",
                                       (path or {}).get("output_technology"))
        tech_name = _OUTPUT_TECHNOLOGY.get(technology) if technology is not None else None
        friendly = (target or {}).get("friendly_name")

        identity = _build_identity(
            gdi_device=device, path=path, target=target,
            fallback_index=index + 1)
        classification, class_conf = _classify_monitor(
            technology=tech_name, friendly=friendly,
            internal_hint=(tech_name in ("internal", "lvds",
                                         "displayport_embedded",
                                         "udi_embedded")))

        # Read each Win32 value ONCE per detection round — the
        # availability map and the MonitorInfo fields share them.
        dpi = _get_monitor_dpi(g["hmonitor"])
        refresh_hz = _refresh_hz(path)

        availability = {
            "dpi": Availability.VALUE.value if dpi else Availability.NOT_AVAILABLE.value,
            "refresh_rate": Availability.VALUE.value if refresh_hz else Availability.NOT_AVAILABLE.value,
            "edid": Availability.VALUE.value if target and (target.get("edid_product_code") or target.get("friendly_name")) else Availability.NOT_AVAILABLE.value,
            "ccd_path": Availability.VALUE.value if path else Availability.NOT_SUPPORTED.value,
        }

        monitors.append(MonitorInfo(
            name=friendly or device or f"Display {index + 1}",
            device_path=device,
            is_primary=g["primary"],
            left=g["left"], top=g["top"],
            width=g["width"], height=g["height"],
            work_left=g["work_left"], work_top=g["work_top"],
            work_width=g["work_width"], work_height=g["work_height"],
            dpi=dpi,
            mode=DisplayModeInfo(
                width=g["width"] if g["width"] else None,
                height=g["height"] if g["height"] else None,
                refresh_hz=refresh_hz,
            ),
            rotation=(path or {}).get("rotation"),
            scaling=(path or {}).get("scaling"),
            classification=classification,
            classification_confidence=class_conf,
            identity=identity,
            availability=availability,
        ))

    # Topology kind from *evidence* — never from the monitor count
    # alone. A single monitor is not automatically "internal" (a
    # lone beamer is external), and clone vs extend is only provable
    # when every GDI monitor maps to a CCD path.
    active_paths = [p for p in paths if p.get("target_available")]
    active_targets = {p["target_id"] for p in active_paths}
    active_sources = {
        (p["source_adapter_low"], p["source_adapter_high"],
         p["source_id"]) for p in active_paths}
    all_mapped = bool(monitors) and all(
        p is not None for p in monitor_paths)

    topology_kind = TopologyKind.UNKNOWN
    if len(monitors) > 1:
        if (paths and all_mapped and len(active_targets) == 1
                and len(active_sources) > 1):
            # Multiple sources feeding ONE target = clone mode.
            topology_kind = TopologyKind.CLONE
        elif len(active_targets) > 1:
            topology_kind = TopologyKind.EXTEND
        # Partial CCD mapping cannot prove clone vs extend → UNKNOWN.
    elif len(monitors) == 1:
        m = monitors[0]
        if m.classification == DeviceClass.INTERNAL:
            topology_kind = TopologyKind.INTERNAL
        elif m.classification in (DeviceClass.EXTERNAL,
                                  DeviceClass.PROJECTOR,
                                  DeviceClass.INTERACTIVE_DISPLAY):
            topology_kind = TopologyKind.EXTERNAL
        else:
            # Unclassified: fall back to the raw connector technology.
            p = monitor_paths[0] if monitor_paths else None
            tech = _OUTPUT_TECHNOLOGY.get(
                (p or {}).get("output_technology", -1))
            if tech in ("internal", "lvds", "displayport_embedded",
                        "udi_embedded"):
                topology_kind = TopologyKind.INTERNAL
            elif tech in ("hdmi", "displayport_external", "dvi",
                          "hd15", "indirect_wired",
                          "indirect_virtual", "miracast"):
                topology_kind = TopologyKind.EXTERNAL

    return DisplayTopology(
        monitors=tuple(monitors),
        topology_kind=topology_kind,
        detected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        detection_source="ccd+gdi" if paths else "gdi",
        errors=tuple(errors),
        stats={
            "gdi_monitor_count": len(gdi),
            "ccd_path_count": len(paths),
            "ccd_target_count": len(active_targets),
            "ccd_mapped_count": sum(
                1 for m in monitors if m.availability.get("ccd_path")
                == Availability.VALUE.value),
        },
    )


def monitor_count() -> int:
    """Cheap count used by the legacy monitor loop (unchanged semantics)."""
    return len(_enum_gdi_monitors())


def primary_monitor() -> int:
    """HMONITOR of the primary display (0 when undetermined)."""
    for monitor in _enum_gdi_monitors():
        if monitor["primary"]:
            return monitor["hmonitor"]
    return 0
