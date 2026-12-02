"""Typed client for the /api/v1/admin/* endpoints (Phase C).

Separate from AccountClient: admin tokens are a different JWT type and
never touch normal account endpoints. All methods are synchronous and
raise ConnectedError subclasses — call from worker threads only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.connected.client import TokenPair
from core.connected.config import ConnectedConfig, get_config
from core.connected.errors import ConnectedError
from core.connected.http import HttpClient


@dataclass
class AdminTokenPair(TokenPair):
    admin_id: str = ""
    display_name: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AdminTokenPair":
        base = TokenPair.from_dict(data)
        return cls(
            access_token=base.access_token,
            refresh_token=base.refresh_token,
            expires_in=base.expires_in,
            token_type=base.token_type,
            admin_id=str(data.get("admin_id", "")),
            display_name=str(data.get("display_name", "")),
        )


@dataclass
class AdminMe:
    id: str
    admin_id: str
    display_name: str
    email: str
    status: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AdminMe":
        if not isinstance(data, dict):
            raise ConnectedError("bad_response",
                                 "Admin profile response was invalid.")
        return cls(
            id=str(data.get("id", "")),
            admin_id=str(data.get("admin_id", "")),
            display_name=str(data.get("display_name") or ""),
            email=str(data.get("email", "")),
            status=str(data.get("status", "")),
        )


class AdminClient:
    """Thin typed wrapper over the admin API. No retries."""

    def __init__(self, config: ConnectedConfig | None = None,
                 http: HttpClient | None = None) -> None:
        self.config = config or get_config()
        self.http = http or HttpClient(self.config)

    @staticmethod
    def _expect_dict(data: dict[str, Any] | list[Any]) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise ConnectedError(
                "bad_response", "Expected a JSON object response.")
        return data

    # ------------------------------------------------ auth (public)
    def login(self, email: str, password: str) -> AdminTokenPair:
        data = self.http.post("/admin/auth/login", body={
            "email": email, "password": password})
        return AdminTokenPair.from_dict(data)

    def refresh(self, refresh_token: str) -> AdminTokenPair:
        data = self.http.post("/admin/auth/refresh", body={
            "refresh_token": refresh_token})
        return AdminTokenPair.from_dict(data)

    # ------------------------------------------- auth (authenticated)
    def logout(self, access_token: str) -> None:
        self.http.post("/admin/auth/logout", token=access_token)

    def logout_all(self, access_token: str) -> int:
        data = self._expect_dict(
            self.http.post("/admin/auth/logout-all", token=access_token))
        return int(data.get("revoked", 0))

    def me(self, access_token: str) -> AdminMe:
        return AdminMe.from_dict(
            self._expect_dict(
                self.http.get("/admin/auth/me", token=access_token)))

    def list_admin_sessions(self, access_token: str) -> list[dict[str, Any]]:
        data = self.http.get("/admin/auth/sessions", token=access_token)
        if not isinstance(data, list):
            raise ConnectedError("bad_response",
                                 "Admin sessions response was not a list.")
        return [s for s in data if isinstance(s, dict)]

    def change_password(self, access_token: str, current_password: str,
                        new_password: str) -> None:
        self.http.post("/admin/auth/change-password", token=access_token,
                       body={"current_password": current_password,
                             "new_password": new_password})

    # --------------------------------------------------------- stats
    def stats(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(
            self.http.get("/admin/stats", token=access_token))

    # ------------------------------------------------------- accounts
    def list_accounts(self, access_token: str, *, q: str | None = None,
                      status: str | None = None,
                      email_verified: bool | None = None,
                      sort: str = "created_at", order: str = "desc",
                      limit: int = 50, offset: int = 0,
                      created_after: str | None = None,
                      created_before: str | None = None,
                      last_login_after: str | None = None,
                      last_login_before: str | None = None
                      ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "sort": sort, "order": order, "limit": limit, "offset": offset}
        if q:
            params["q"] = q
        if status:
            params["status"] = status
        if email_verified is not None:
            params["email_verified"] = str(email_verified).lower()
        for key, val in (("created_after", created_after),
                         ("created_before", created_before),
                         ("last_login_after", last_login_after),
                         ("last_login_before", last_login_before)):
            if val:
                params[key] = val
        data = self.http.get("/admin/accounts", token=access_token,
                             params=params)
        if not isinstance(data, dict) or not isinstance(
                data.get("items"), list):
            raise ConnectedError("bad_response",
                                 "Accounts response was malformed.")
        return data

    def account_detail(self, access_token: str, user_id: str
                       ) -> dict[str, Any]:
        return self._expect_dict(
            self.http.get(f"/admin/accounts/{user_id}",
                          token=access_token))

    def suspend_account(self, access_token: str, user_id: str,
                        reason: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/accounts/{user_id}/suspend", token=access_token,
            body={"reason": reason}))

    def reactivate_account(self, access_token: str, user_id: str,
                           reason: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"confirm": True}
        if reason:
            body["reason"] = reason
        return self._expect_dict(self.http.post(
            f"/admin/accounts/{user_id}/reactivate", token=access_token,
            body=body))

    def delete_account(self, access_token: str, user_id: str,
                       reason: str, confirm: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/accounts/{user_id}/delete", token=access_token,
            body={"reason": reason, "confirm": confirm}))

    def update_profile(self, access_token: str, user_id: str, *,
                       username: str | None = None,
                       display_name: str | None = None,
                       age: int | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if username is not None:
            body["username"] = username
        if display_name is not None:
            body["display_name"] = display_name
        if age is not None:
            body["age"] = age
        return self._expect_dict(self.http.post(
            f"/admin/accounts/{user_id}/profile", token=access_token,
            body=body))

    def revoke_sessions(self, access_token: str, user_id: str,
                        session_id: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if session_id:
            body["session_id"] = session_id
        return self._expect_dict(self.http.post(
            f"/admin/accounts/{user_id}/revoke-sessions",
            token=access_token, body=body))

    # ---------------------------------------------------- notifications
    def notification_create_draft(self, access_token: str, *,
                                  title: str, body: str, category: str,
                                  priority: str = "normal",
                                  targeting_mode: str = "all",
                                  target_user_ids=None,
                                  expires_at=None,
                                  scheduled_at=None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "title": title, "body": body, "category": category,
            "priority": priority, "targeting_mode": targeting_mode}
        if target_user_ids is not None:
            payload["target_user_ids"] = target_user_ids
        if expires_at:
            payload["expires_at"] = expires_at
        if scheduled_at:
            payload["scheduled_at"] = scheduled_at
        return self._expect_dict(self.http.post(
            "/admin/notifications/drafts", token=access_token,
            body=payload))

    def notification_list_drafts(self, access_token: str, *,
                                 page: int = 1,
                                 page_size: int = 50) -> list[dict[str, Any]]:
        data = self.http.get("/admin/notifications/drafts",
                             token=access_token,
                             params={"page": page, "page_size": page_size})
        if not isinstance(data, list):
            raise ConnectedError("bad_response",
                                 "Drafts response was malformed.")
        return [d for d in data if isinstance(d, dict)]

    def notification_history(self, access_token: str, *,
                             status: str | None = None, page: int = 1,
                             page_size: int = 50) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if status:
            params["status_filter"] = status
        data = self.http.get("/admin/notifications", token=access_token,
                             params=params)
        if not isinstance(data, list):
            raise ConnectedError("bad_response",
                                 "History response was malformed.")
        return [n for n in data if isinstance(n, dict)]

    def notification_get(self, access_token: str,
                         notification_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/admin/notifications/{notification_id}",
            token=access_token))

    def notification_update_draft(self, access_token: str,
                                  notification_id: str, **fields
                                  ) -> dict[str, Any]:
        return self._expect_dict(self.http.request(
            "PATCH", f"/admin/notifications/drafts/{notification_id}",
            token=access_token,
            body={k: v for k, v in fields.items() if v is not None}))

    def notification_delete_draft(self, access_token: str,
                                  notification_id: str) -> None:
        self.http.request("DELETE",
                          f"/admin/notifications/drafts/{notification_id}",
                          token=access_token)

    def notification_preview(self, access_token: str,
                             notification_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/notifications/{notification_id}/preview",
            token=access_token))

    def notification_publish(self, access_token: str,
                             notification_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/notifications/{notification_id}/publish",
            token=access_token, body={"confirm": True}))

    def notification_retract(self, access_token: str,
                             notification_id: str,
                             reason: str | None = None) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/notifications/{notification_id}/retract",
            token=access_token, body={"reason": reason}))

    def notification_stats(self, access_token: str,
                           notification_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/admin/notifications/{notification_id}/stats",
            token=access_token))

    # -------------------------------------------------------- invitations
    def invitation_overview(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/admin/invitations/overview", token=access_token))

    def invitation_list(self, access_token: str, *,
                        invitation_type: str | None = None,
                        status: str | None = None,
                        q: str | None = None, page: int = 1,
                        page_size: int = 50) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if invitation_type:
            params["invitation_type"] = invitation_type
        if status:
            params["status"] = status
        if q:
            params["q"] = q
        return self._expect_dict(self.http.get(
            "/admin/invitations", token=access_token, params=params))

    def invitation_detail(self, access_token: str,
                          invitation_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/admin/invitations/{invitation_id}",
            token=access_token))

    def invitation_revoke(self, access_token: str,
                          invitation_id: str,
                          reason: str | None = None) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/invitations/{invitation_id}/revoke",
            token=access_token, body={"reason": reason}))

    # ------------------------------------------------------------ chat
    def chat_overview(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/admin/chat/overview", token=access_token))

    def chat_reports(self, access_token: str, *,
                     status: str | None = None,
                     page: int = 1) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page}
        if status:
            params["status"] = status
        return self._expect_dict(self.http.get(
            "/admin/chat/reports", token=access_token,
            params=params))

    def chat_resolve(self, access_token: str, report_id: str,
                     status: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/chat/reports/{report_id}/resolve",
            token=access_token, body={"status": status}))

    def chat_health(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/admin/chat/health", token=access_token))

    # -------------------------------------------------------- workspaces
    def workspace_overview(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/admin/workspaces/overview", token=access_token))

    def workspaces_list(self, access_token: str, *,
                        q: str | None = None,
                        status: str | None = None,
                        page: int = 1) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page}
        if q:
            params["q"] = q
        if status:
            params["status"] = status
        return self._expect_dict(self.http.get(
            "/admin/workspaces", token=access_token, params=params))

    def workspace_suspend(self, access_token: str, workspace_id: str,
                          reason: str = "") -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/workspaces/{workspace_id}/suspend",
            token=access_token, body={"reason": reason}))

    def workspace_restore_admin(self, access_token: str,
                                workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/admin/workspaces/{workspace_id}/restore",
            token=access_token))

    # ------------------------------------------------------------ share
    def share_overview(self, access_token: str) -> dict[str, Any]:
        """Aggregate share metadata — never document content."""
        return self._expect_dict(self.http.get(
            "/admin/share/overview", token=access_token))

    # ---------------------------------------------------------- audit
    def audit_events(self, access_token: str, *, action: str | None = None,
                     target_id: str | None = None, limit: int = 100,
                     offset: int = 0) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if action:
            params["action"] = action
        if target_id:
            params["target_id"] = target_id
        data = self.http.get("/admin/audit", token=access_token,
                             params=params)
        if not isinstance(data, dict) or not isinstance(
                data.get("items"), list):
            raise ConnectedError("bad_response",
                                 "Audit response was malformed.")
        return data
