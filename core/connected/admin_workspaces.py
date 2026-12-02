"""Admin workspaces service for the Owner Console (Phase H).

Aggregate statistics, workspace metadata search and suspend/restore.
No workspace content is ever exposed — the API has no such endpoint.
Worker-thread only.
"""

from __future__ import annotations

from core.connected.admin_accounts import AdminAccountService, AdminResult


class AdminWorkspaceService(AdminAccountService):
    def overview(self) -> AdminResult:
        return self._call(self._client.workspace_overview)

    def list(self, *, q: str | None = None,
             status: str | None = None,
             page: int = 1) -> AdminResult:
        return self._call(self._client.workspaces_list, q=q,
                          status=status, page=page)

    def suspend(self, workspace_id: str,
                reason: str = "") -> AdminResult:
        return self._call(self._client.workspace_suspend,
                          workspace_id, reason)

    def restore(self, workspace_id: str) -> AdminResult:
        return self._call(self._client.workspace_restore_admin,
                          workspace_id)


admin_workspaces = AdminWorkspaceService()
