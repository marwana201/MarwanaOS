"""Admin notification service for the Owner Console (Phase D).

Facade over AdminClient notification endpoints with the same
token-refresh plumbing as AdminAccountService. Worker-thread only.
"""

from __future__ import annotations

import threading
from typing import Any

from core.connected.admin_accounts import AdminAccountService, AdminResult
from core.connected.admin_client import AdminClient


class AdminNotificationService(AdminAccountService):
    """Reuses the account service's auth/refresh plumbing; adds the
    notification-management operations."""

    def __init__(self, client: AdminClient | None = None,
                 auth=None) -> None:
        super().__init__(client=client, auth=auth)
        self._lock = threading.RLock()

    # --------------------------------------------------------- drafts
    def create_draft(self, *, title: str, body: str, category: str,
                     priority: str = "normal",
                     targeting_mode: str = "all",
                     target_user_ids: list[str] | None = None,
                     expires_at: str | None = None,
                     scheduled_at: str | None = None) -> AdminResult:
        return self._call(
            self._client.notification_create_draft,
            title=title, body=body, category=category,
            priority=priority, targeting_mode=targeting_mode,
            target_user_ids=target_user_ids, expires_at=expires_at,
            scheduled_at=scheduled_at)

    def list_drafts(self, *, page: int = 1,
                    page_size: int = 50) -> AdminResult:
        return self._call(self._client.notification_list_drafts,
                          page=page, page_size=page_size)

    def update_draft(self, notification_id: str,
                     **fields) -> AdminResult:
        return self._call(self._client.notification_update_draft,
                          notification_id, **fields)

    def delete_draft(self, notification_id: str) -> AdminResult:
        return self._call(self._client.notification_delete_draft,
                          notification_id)

    # ------------------------------------------------------ publish flow
    def preview(self, notification_id: str) -> AdminResult:
        return self._call(self._client.notification_preview,
                          notification_id)

    def publish(self, notification_id: str) -> AdminResult:
        return self._call(self._client.notification_publish,
                          notification_id)

    def retract(self, notification_id: str,
                reason: str | None = None) -> AdminResult:
        return self._call(self._client.notification_retract,
                          notification_id, reason)

    # ---------------------------------------------------------- history
    def history(self, *, status: str | None = None, page: int = 1,
                page_size: int = 50) -> AdminResult:
        return self._call(self._client.notification_history,
                          status=status, page=page, page_size=page_size)

    def get(self, notification_id: str) -> AdminResult:
        return self._call(self._client.notification_get,
                          notification_id)

    def notification_stats(self, notification_id: str) -> AdminResult:
        return self._call(self._client.notification_stats,
                          notification_id)


admin_notifications = AdminNotificationService()
