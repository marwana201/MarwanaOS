"""Admin share-overview service for the Owner Console (Phase E).

Metadata counts only — the API deliberately exposes no document
content or share tokens to administrators. Worker-thread only.
"""

from __future__ import annotations

from core.connected.admin_accounts import AdminAccountService, AdminResult
from core.connected.admin_client import AdminClient


class AdminShareService(AdminAccountService):
    def overview(self) -> AdminResult:
        return self._call(self._client.share_overview)


admin_share = AdminShareService()
