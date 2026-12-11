"""Windows toast notifications for Connected (WP-Connected-11B).

Uses the ``winrt-Windows.UI.Notifications`` projection when installed.
Toast display is best-effort: any import/API failure returns False and
the in-app notification center remains the authoritative surface.

Limitations (documented, not hidden):
- Unpackaged apps cannot register a COM activation handler, so toast
  *clicks* do not deep-link back into MarwanaOS. Deep links work from
  the in-app Notification Center instead.
- Requires Windows 10/11; other platforms get False.
"""

from __future__ import annotations

import html
import sys
import threading
from typing import Any

_AUMID = "MarwanaOS.Connected"
_lock = threading.Lock()
_toast_cls = None
_xml_cls = None
_manager = None
_probe_done = False


def _load() -> bool:
    """Lazy, one-time import of the winrt toast stack."""
    global _toast_cls, _xml_cls, _manager, _probe_done
    if _probe_done:
        return _toast_cls is not None
    _probe_done = True
    if sys.platform != "win32":
        return False
    try:
        from winrt.windows.ui.notifications import (  # noqa: F401
            ToastNotification, ToastNotificationManager)
        from winrt.windows.data.xml.dom import XmlDocument  # noqa: F401
        _toast_cls = ToastNotification
        _xml_cls = XmlDocument
        _manager = ToastNotificationManager
        return True
    except Exception:
        _toast_cls = _xml_cls = _manager = None
        return False


def available() -> bool:
    return _load()


def _escape(text: str) -> str:
    return html.escape(str(text), quote=False)[:200]


def show(title: str, body: str = "") -> bool:
    """Show a toast; returns True when the OS accepted it.

    Never raises — failures degrade silently to in-app notifications.
    """
    if not _load():
        return False
    try:
        with _lock:
            xml = _xml_cls()
            xml.load_xml(
                '<toast><visual><binding template="ToastGeneric">'
                f"<text>{_escape(title)}</text>"
                f"<text>{_escape(body)}</text>"
                "</binding></visual></toast>")
            note = _toast_cls(xml)
            _manager.create_toast_notifier(_AUMID).show(note)
        return True
    except Exception:
        return False
