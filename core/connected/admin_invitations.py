"""Admin invitation service for the Owner Console (Phase F).

Overview counts, filtered listing, detail with audit events and
revocation of pending platform invitations. Worker-thread only.
"""

from __future__ import annotations

from core.connected.admin_accounts import AdminAccountService, AdminResult
from core.connected.admin_client import AdminClient


class AdminInvitationService(AdminAccountService):
    def overview(self) -> AdminResult:
        return self._call(self._client.invitation_overview)

    def listing(self, *, invitation_type=None, status=None, q=None,
                page=1, page_size=50) -> AdminResult:
        return self._call(
            self._client.invitation_list,
            invitation_type=invitation_type, status=status, q=q,
            page=page, page_size=page_size)

    def detail(self, invitation_id: str) -> AdminResult:
        return self._call(self._client.invitation_detail,
                          invitation_id)

    def revoke(self, invitation_id: str,
               reason: str | None = None) -> AdminResult:
        return self._call(self._client.invitation_revoke,
                          invitation_id, reason=reason)


admin_invitations = AdminInvitationService()
