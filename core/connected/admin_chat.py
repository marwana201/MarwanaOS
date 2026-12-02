"""Admin chat oversight service for the Owner Console (Phase G).

Aggregate statistics, abuse-report review and resolution. No message
content is ever exposed — the API has no such endpoint.
Worker-thread only.
"""

from __future__ import annotations

from core.connected.admin_accounts import AdminAccountService, AdminResult
from core.connected.admin_client import AdminClient


class AdminChatService(AdminAccountService):
    def overview(self) -> AdminResult:
        return self._call(self._client.chat_overview)

    def reports(self, *, status: str | None = None,
                page: int = 1) -> AdminResult:
        return self._call(self._client.chat_reports, status=status,
                          page=page)

    def resolve(self, report_id: str, status: str) -> AdminResult:
        return self._call(self._client.chat_resolve, report_id, status)

    def health(self) -> AdminResult:
        return self._call(self._client.chat_health)


admin_chat = AdminChatService()
