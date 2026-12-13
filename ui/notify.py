"""Shared transient-notification API (WP-DS-01).

One entry point for app-level "something happened" notifications:

* :func:`transient` — in-app notification through the existing
  ``core.notification_service`` pipeline: toast card (``ui.toast``),
  notification history/center, user settings (enabled, per-app
  filters, quiet hours, priority floors), event bus. Presentation and
  business logic stay where they already live — this module only
  removes the need for apps to know the service's full signature.
* :func:`os_toast` — OS-level toast (Windows) via
  ``core.connected.toast``; the Connected channel, kept separate and
  best-effort. Not a second inbox: OS toasts carry no state.

Payloads are unchanged; Connected notification flows do not use this
module.
"""

from __future__ import annotations

from typing import Any


def transient(title: str, body: str = "", *,
              source_app: str = "System",
              priority: str = "normal",
              category: str = "application",
              action_event: str | None = None,
              action_data: dict[str, Any] | None = None,
              persistent: bool = True) -> Any:
    """Post an in-app transient notification.

    Returns the created ``Notification`` (or ``None`` when the service
    is unavailable). Never raises — notification failure must not break
    the calling feature.
    """
    try:
        from core.notification_service import notification_service
        return notification_service.notify(
            title, body,
            source_app=source_app,
            priority=priority,
            category=category,
            action_event=action_event,
            action_data=action_data,
            persistent=persistent)
    except Exception:
        return None


def os_toast(title: str, body: str = "") -> bool:
    """Show an OS-level toast (Windows). Best-effort; False when the
    platform/API is unavailable. Clicks do not deep-link (documented
    limitation of the underlying channel)."""
    try:
        from core.connected import toast
        return bool(toast.show(title, body))
    except Exception:
        return False
