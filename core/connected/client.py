"""Typed wrappers around the /api/v1 auth endpoints.

All methods are synchronous and raise ConnectedError subclasses —
callers must invoke them from worker threads, never the GUI thread.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.connected.config import ConnectedConfig, get_config
from core.connected.errors import ConnectedError
from core.connected.http import HttpClient


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "bearer"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TokenPair":
        if not isinstance(data, dict):
            raise ConnectedError(
                "bad_response", "Login response was not a JSON object.")
        return cls(
            access_token=str(data.get("access_token", "")),
            refresh_token=str(data.get("refresh_token", "")),
            expires_in=int(data.get("expires_in", 0)),
            token_type=str(data.get("token_type", "bearer")),
        )


class AccountClient:
    """Thin typed client. No retries, no background loops — the caller
    decides when to call (local-first: check status first)."""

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
    def register(self, email: str, password: str, display_name: str,
                 username: str, age: int) -> TokenPair:
        data = self.http.post("/auth/register", body={
            "email": email, "password": password,
            "username": username, "display_name": display_name,
            "age": age})
        return TokenPair.from_dict(data)

    def login(self, email: str, password: str) -> TokenPair:
        data = self.http.post("/auth/login", body={
            "email": email, "password": password})
        return TokenPair.from_dict(data)

    def refresh(self, refresh_token: str) -> TokenPair:
        data = self.http.post("/auth/refresh", body={
            "refresh_token": refresh_token})
        return TokenPair.from_dict(data)

    # ------------------------------------------- auth (authenticated)
    def logout(self, access_token: str) -> None:
        self.http.post("/auth/logout", token=access_token)

    def logout_all(self, access_token: str) -> None:
        self.http.post("/auth/logout-all", token=access_token)

    def me(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(
            self.http.get("/auth/me", token=access_token))

    def change_password(self, access_token: str, current_password: str,
                        new_password: str) -> None:
        self.http.post("/auth/password", token=access_token, body={
            "current_password": current_password,
            "new_password": new_password})

    # ------------------------------------------- account profile (C.1)
    def get_profile(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(
            self.http.get("/auth/profile", token=access_token))

    def update_profile(self, access_token: str, *,
                       username: str | None = None,
                       display_name: str | None = None,
                       age: int | None = None,
                       organization: str | None = None,
                       discoverable: bool | None = None
                       ) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if username is not None:
            body["username"] = username
        if display_name is not None:
            body["display_name"] = display_name
        if age is not None:
            body["age"] = age
        if organization is not None:
            body["organization"] = organization
        if discoverable is not None:
            body["discoverable"] = discoverable
        return self._expect_dict(
            self.http.post("/auth/profile", token=access_token, body=body))

    def directory_colleagues(self, access_token: str,
                             q: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if q:
            params["q"] = q
        return self._expect_dict(self.http.get(
            "/directory/colleagues", token=access_token,
            params=params))

    def username_availability(self, username: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/auth/username-availability", params={"username": username}))

    def email_change_request(self, access_token: str,
                             new_email: str) -> None:
        self.http.post("/auth/email/change-request", token=access_token,
                       body={"new_email": new_email})

    def email_change_confirm(self, token: str) -> None:
        self.http.post("/auth/email/change-confirm",
                       body={"token": token})

    def list_sessions(self, access_token: str) -> list[dict[str, Any]]:
        data = self.http.get("/auth/sessions", token=access_token)
        if not isinstance(data, list):
            raise ConnectedError(
                "bad_response", "Sessions response was not a JSON array.")
        return [s for s in data if isinstance(s, dict)]

    def revoke_session(self, access_token: str, session_id: str) -> None:
        self.http.delete(f"/auth/sessions/{session_id}", token=access_token)

    # ------------------------------------------------ email flows (dev)
    def request_email_verification(self, email: str) -> None:
        self.http.post("/auth/verify-email/request", body={"email": email})

    def confirm_email_verification(self, token: str) -> None:
        self.http.post("/auth/verify-email/confirm", body={"token": token})

    def request_password_reset(self, email: str) -> None:
        self.http.post("/auth/password-reset/request", body={"email": email})

    def confirm_password_reset(self, token: str,
                               new_password: str) -> None:
        self.http.post("/auth/password-reset/confirm", body={
            "token": token, "new_password": new_password})

    # ------------------------------------------- notifications (Phase D)
    def notifications_inbox(self, access_token: str, *,
                            unread_only: bool = False,
                            archived: bool = False,
                            category: str | None = None,
                            status_filter: str | None = None,
                            search: str | None = None,
                            page: int = 1,
                            page_size: int = 50) -> list[dict[str, Any]]:
        data = self.http.get("/notifications", token=access_token, params={
            "unread_only": unread_only or None,
            "archived": archived or None,
            "category": category, "status_filter": status_filter,
            "search": search, "page": page, "page_size": page_size})
        if not isinstance(data, list):
            raise ConnectedError(
                "bad_response", "Inbox response was not a JSON array.")
        return [n for n in data if isinstance(n, dict)]

    def notifications_unread_count(self, access_token: str) -> int:
        data = self._expect_dict(
            self.http.get("/notifications/unread-count",
                          token=access_token))
        try:
            return int(data.get("count", 0))
        except (TypeError, ValueError):
            return 0

    def notification_detail(self, access_token: str,
                            notification_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/notifications/{notification_id}", token=access_token))

    def notification_mark_read(self, access_token: str,
                               notification_id: str) -> None:
        self.http.post(f"/notifications/{notification_id}/read",
                       token=access_token)

    def notification_mark_unread(self, access_token: str,
                                 notification_id: str) -> None:
        self.http.post(f"/notifications/{notification_id}/unread",
                       token=access_token)

    def notification_archive(self, access_token: str,
                             notification_id: str) -> None:
        self.http.post(f"/notifications/{notification_id}/archive",
                       token=access_token)

    def notifications_archive_all_read(self, access_token: str) -> int:
        data = self._expect_dict(self.http.post(
            "/notifications/archive-all-read", token=access_token))
        try:
            return int(data.get("archived", 0))
        except (TypeError, ValueError):
            return 0

    def notification_preferences(self, access_token: str
                                 ) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/notifications/preferences", token=access_token))

    def notification_preferences_update(
            self, access_token: str, enabled: dict[str, bool]
    ) -> dict[str, Any]:
        return self._expect_dict(self.http.request(
            "PATCH", "/notifications/preferences", token=access_token,
            body={"enabled": enabled}))

    # ---------------------------------------------------------- status
    # ------------------------------------------------------- share (Phase E)
    def share_documents(self, access_token: str) -> list[dict[str, Any]]:
        data = self.http.get("/share/documents", token=access_token)
        return data if isinstance(data, list) else []

    def share_documents_shared_with_me(
            self, access_token: str) -> list[dict[str, Any]]:
        data = self.http.get("/share/documents/shared-with-me",
                             token=access_token)
        return data if isinstance(data, list) else []

    def share_config(self, access_token: str) -> dict[str, Any]:
        """WP-SHARE-07: publieke basis-URL voor de 'early link'."""
        return self._expect_dict(self.http.get("/share/config",
                                               token=access_token))

    def share_document_create(self, access_token: str, *,
                              filename: str, content_bytes: bytes,
                              display_name: str | None = None,
                              doc_type: str = "whiteboard",
                              publish_mode: str | None = None,
                              client_token: str | None = None
                              ) -> dict[str, Any]:
        import base64
        body = {
            "doc_type": doc_type, "filename": filename,
            "display_name": display_name or "",
            "content_base64": base64.b64encode(content_bytes).decode()}
        if publish_mode in ("snapshot", "live"):
            body["publish_mode"] = publish_mode
        if client_token:
            body["client_token"] = client_token
        return self._expect_dict(self.http.post("/share/documents",
            token=access_token, body=body))

    def share_document_archive(self, access_token: str,
                               doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/share/documents/{doc_id}/archive", token=access_token))

    def share_document_content(self, access_token: str,
                               doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/share/documents/{doc_id}/content", token=access_token))

    def share_document_save(self, access_token: str, doc_id: str, *,
                            content_bytes: bytes,
                            base_version: int) -> dict[str, Any]:
        import base64
        return self._expect_dict(self.http.put(
            f"/share/documents/{doc_id}/content", token=access_token,
            body={"content_base64": base64.b64encode(content_bytes).decode(),
                  "base_version": base_version}))

    def share_document_versions(self, access_token: str,
                                doc_id: str) -> list[dict[str, Any]]:
        data = self.http.get(f"/share/documents/{doc_id}/versions",
                             token=access_token)
        return data if isinstance(data, list) else []

    def share_document_events(self, access_token: str,
                              doc_id: str) -> list[dict[str, Any]]:
        data = self.http.get(f"/share/documents/{doc_id}/events",
                             token=access_token)
        return data if isinstance(data, list) else []

    def share_list_shares(self, access_token: str,
                          doc_id: str) -> list[dict[str, Any]]:
        data = self.http.get(f"/share/documents/{doc_id}/shares",
                             token=access_token)
        return data if isinstance(data, list) else []

    def share_create_share(self, access_token: str, doc_id: str, *,
                           recipient: str,
                           permission: str = "viewer") -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/share/documents/{doc_id}/shares", token=access_token,
            body={"recipient": recipient, "permission": permission}))

    def share_update_share(self, access_token: str, doc_id: str,
                           share_id: str, permission: str
                           ) -> dict[str, Any]:
        return self._expect_dict(self.http.patch(
            f"/share/documents/{doc_id}/shares/{share_id}",
            token=access_token, body={"permission": permission}))

    def share_revoke_share(self, access_token: str, doc_id: str,
                           share_id: str) -> None:
        self.http.delete(
            f"/share/documents/{doc_id}/shares/{share_id}",
            token=access_token)

    def share_list_links(self, access_token: str,
                         doc_id: str) -> list[dict[str, Any]]:
        data = self.http.get(f"/share/documents/{doc_id}/links",
                             token=access_token)
        return data if isinstance(data, list) else []

    def share_create_link(self, access_token: str, doc_id: str, *,
                          permission: str = "viewer",
                          password: str | None = None,
                          expires_at: str | None = None,
                          token: str | None = None
                          ) -> dict[str, Any]:
        body: dict[str, Any] = {"permission": permission}
        if password:
            body["password"] = password
        if expires_at:
            body["expires_at"] = expires_at
        if token:
            body["token"] = token
        return self._expect_dict(self.http.post(
            f"/share/documents/{doc_id}/links", token=access_token,
            body=body))

    def share_update_link(self, access_token: str, doc_id: str,
                          link_id: str, *, permission: str | None = None,
                          expires_at: str | None = None,
                          set_expires: bool = False,
                          password: str | None = None,
                          clear_password: bool = False) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if permission is not None:
            body["permission"] = permission
        if expires_at is not None or set_expires:
            body["expires_at"] = expires_at
            body["set_expires"] = set_expires
        if password:
            body["password"] = password
        if clear_password:
            body["clear_password"] = True
        return self._expect_dict(self.http.patch(
            f"/share/documents/{doc_id}/links/{link_id}",
            token=access_token, body=body))

    def share_revoke_link(self, access_token: str, doc_id: str,
                          link_id: str) -> None:
        self.http.delete(
            f"/share/documents/{doc_id}/links/{link_id}",
            token=access_token)

    # ------------------------------------------------- invitations (Phase F)
    def invitations_received(self, access_token: str, *,
                             page: int = 1, page_size: int = 50,
                             include_closed: bool = False
                             ) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/invitations/received", token=access_token,
            params={"page": page, "page_size": page_size,
                    "include_closed": include_closed}))

    def invitations_sent(self, access_token: str, *,
                         page: int = 1, page_size: int = 50
                         ) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/invitations/sent", token=access_token,
            params={"page": page, "page_size": page_size}))

    def invitation_create(self, access_token: str, *,
                          invitation_type: str, recipient_email: str,
                          recipient: str | None = None,
                          target_type: str | None = None,
                          target_id: str | None = None,
                          permission: str | None = None,
                          expires_at: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {
            "invitation_type": invitation_type,
            "recipient_email": recipient_email}
        for k, v in (("recipient", recipient),
                     ("target_type", target_type),
                     ("target_id", target_id),
                     ("permission", permission),
                     ("expires_at", expires_at)):
            if v is not None:
                body[k] = v
        return self._expect_dict(self.http.post(
            "/invitations", token=access_token, body=body))

    def invitation_detail(self, access_token: str,
                          invitation_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/invitations/{invitation_id}", token=access_token))

    def invitation_accept(self, access_token: str,
                          invitation_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/invitations/{invitation_id}/accept", token=access_token))

    def invitation_decline(self, access_token: str,
                           invitation_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/invitations/{invitation_id}/decline",
            token=access_token))

    def invitation_revoke(self, access_token: str,
                          invitation_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/invitations/{invitation_id}/revoke", token=access_token))

    # ------------------------------------------------------------- chat
    def chat_conversations(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/chat/conversations", token=access_token))

    def chat_conversation(self, access_token: str,
                          conv_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/chat/conversations/{conv_id}", token=access_token))

    def chat_create_direct(self, access_token: str,
                           user: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            "/chat/conversations/direct", token=access_token,
            body={"user": user}))

    def chat_create_group(self, access_token: str, title: str,
                          member_ids: list[str]) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            "/chat/conversations/group", token=access_token,
            body={"title": title, "member_ids": member_ids}))

    def chat_patch_conversation(self, access_token: str, conv_id: str,
                                title: str) -> dict[str, Any]:
        return self._expect_dict(self.http.patch(
            f"/chat/conversations/{conv_id}", token=access_token,
            body={"title": title}))

    def chat_prefs(self, access_token: str, conv_id: str, *,
                   pinned=None, archived=None, muted=None,
                   notify_pref=None) -> dict[str, Any]:
        body = {k: v for k, v in {
            "pinned": pinned, "archived": archived, "muted": muted,
            "notify_pref": notify_pref}.items() if v is not None}
        return self._expect_dict(self.http.patch(
            f"/chat/conversations/{conv_id}/prefs",
            token=access_token, body=body))

    def chat_read(self, access_token: str, conv_id: str,
                  up_to_seq: int | None = None) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/read", token=access_token,
            body={"up_to_seq": up_to_seq}))

    def chat_mark_unread(self, access_token: str,
                         conv_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/unread",
            token=access_token))

    def chat_leave(self, access_token: str, conv_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/leave",
            token=access_token))

    def chat_close(self, access_token: str, conv_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/close",
            token=access_token))

    def chat_members(self, access_token: str,
                     conv_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/chat/conversations/{conv_id}/members",
            token=access_token))

    def chat_member_add(self, access_token: str, conv_id: str,
                        user_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/members",
            token=access_token, body={"user_id": user_id}))

    def chat_member_remove(self, access_token: str, conv_id: str,
                           user_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/chat/conversations/{conv_id}/members/{user_id}",
            token=access_token))

    def chat_member_role(self, access_token: str, conv_id: str,
                         user_id: str, role: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/members/{user_id}/role",
            token=access_token, body={"role": role}))

    def chat_transfer(self, access_token: str, conv_id: str,
                      user_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/transfer",
            token=access_token, body={"user_id": user_id}))

    def chat_messages(self, access_token: str, conv_id: str, *,
                      before: int | None = None,
                      limit: int = 50) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if before is not None:
            params["before"] = before
        return self._expect_dict(self.http.get(
            f"/chat/conversations/{conv_id}/messages",
            token=access_token, params=params))

    def chat_send(self, access_token: str, conv_id: str, content: str,
                  client_key: str | None = None,
                  reply_to_id: str | None = None,
                  ai_response: bool = False,
                  ai_model: str | None = None,
                  share_ref: dict | None = None) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/messages",
            token=access_token,
            body={"content": content, "client_key": client_key,
                  "reply_to_id": reply_to_id,
                  "ai_response": ai_response, "ai_model": ai_model,
                  "share_ref": share_ref}))

    def chat_edit(self, access_token: str, conv_id: str,
                  message_id: str, content: str) -> dict[str, Any]:
        return self._expect_dict(self.http.patch(
            f"/chat/conversations/{conv_id}/messages/{message_id}",
            token=access_token, body={"content": content}))

    def chat_delete(self, access_token: str, conv_id: str,
                    message_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/chat/conversations/{conv_id}/messages/{message_id}",
            token=access_token))

    def chat_react_add(self, access_token: str, message_id: str,
                       emoji: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/messages/{message_id}/reactions",
            token=access_token, body={"emoji": emoji}))

    def chat_react_remove(self, access_token: str, message_id: str,
                          emoji: str) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/chat/messages/{message_id}/reactions",
            token=access_token, params={"emoji": emoji}))

    def chat_search(self, access_token: str, q: str, *,
                    conversation_id: str | None = None
                    ) -> dict[str, Any]:
        params: dict[str, Any] = {"q": q}
        if conversation_id:
            params["conversation_id"] = conversation_id
        return self._expect_dict(self.http.get(
            "/chat/search", token=access_token, params=params))

    def chat_presence(self, access_token: str,
                      conv_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/chat/conversations/{conv_id}/presence",
            token=access_token))

    def chat_typing(self, access_token: str,
                    conv_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/chat/conversations/{conv_id}/typing",
            token=access_token))

    def chat_settings(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/chat/settings", token=access_token))

    def chat_settings_update(self, access_token: str, *,
                             show_presence: bool
                             ) -> dict[str, Any]:
        return self._expect_dict(self.http.patch(
            "/chat/settings", token=access_token,
            body={"show_presence": show_presence}))

    def chat_blocks(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/chat/blocks", token=access_token))

    def chat_block(self, access_token: str,
                   user_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            "/chat/blocks", token=access_token,
            body={"user_id": user_id}))

    def chat_unblock(self, access_token: str,
                     user_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/chat/blocks/{user_id}", token=access_token))

    def chat_report(self, access_token: str, *, target_type: str,
                    target_id: str, reason: str,
                    details: str | None = None) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            "/chat/reports", token=access_token,
            body={"target_type": target_type, "target_id": target_id,
                  "reason": reason, "details": details}))

    def chat_reports_mine(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/chat/reports/mine", token=access_token))

    # -------------------------------------------------------- workspaces
    def workspaces_list(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/workspaces", token=access_token))

    def workspace_create(self, access_token: str, *, name: str,
                         description: str | None = None,
                         visibility: str = "invite_only"
                         ) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            "/workspaces", token=access_token,
            body={"name": name, "description": description,
                  "visibility": visibility}))

    def workspace_get(self, access_token: str,
                      workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/workspaces/{workspace_id}", token=access_token))

    def workspace_update(self, access_token: str, workspace_id: str,
                         **fields) -> dict[str, Any]:
        return self._expect_dict(self.http.patch(
            f"/workspaces/{workspace_id}", token=access_token,
            body={k: v for k, v in fields.items() if v is not None}))

    def workspace_archive(self, access_token: str,
                          workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/archive",
            token=access_token))

    def workspace_restore(self, access_token: str,
                          workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/restore",
            token=access_token))

    def workspace_transfer(self, access_token: str, workspace_id: str,
                           user: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/transfer",
            token=access_token, body={"user": user}))

    def workspace_delete(self, access_token: str,
                         workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/workspaces/{workspace_id}", token=access_token))

    def workspace_chat(self, access_token: str,
                       workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/chat",
            token=access_token))

    def workspace_members(self, access_token: str,
                          workspace_id: str,
                          status: str | None = None
                          ) -> dict[str, Any]:
        params = {"status": status} if status else None
        return self._expect_dict(self.http.get(
            f"/workspaces/{workspace_id}/members",
            token=access_token, params=params))

    def workspace_member_role(self, access_token: str,
                              workspace_id: str, user_ref: str,
                              role: str) -> dict[str, Any]:
        return self._expect_dict(self.http.patch(
            f"/workspaces/{workspace_id}/members/{user_ref}/role",
            token=access_token, body={"role": role}))

    def workspace_member_remove(self, access_token: str,
                                workspace_id: str,
                                user_ref: str) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/workspaces/{workspace_id}/members/{user_ref}",
            token=access_token))

    def workspace_leave(self, access_token: str,
                        workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/leave",
            token=access_token))

    def workspace_invite(self, access_token: str, workspace_id: str,
                         email: str, role: str = "member"
                         ) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/invitations",
            token=access_token,
            body={"email": email, "role": role}))

    def workspace_invitations(self, access_token: str,
                              workspace_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/workspaces/{workspace_id}/invitations",
            token=access_token))

    def workspace_invite_revoke(self, access_token: str,
                                workspace_id: str,
                                invitation_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/workspaces/{workspace_id}/invitations/"
            f"{invitation_id}", token=access_token))

    def workspace_projects(self, access_token: str, workspace_id: str,
                           include_archived: bool = False
                           ) -> dict[str, Any]:
        params = {"include_archived": "true"} if include_archived \
            else None
        return self._expect_dict(self.http.get(
            f"/workspaces/{workspace_id}/projects",
            token=access_token, params=params))

    def workspace_project_create(self, access_token: str,
                                 workspace_id: str, *, name: str,
                                 description: str | None = None
                                 ) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/projects",
            token=access_token,
            body={"name": name, "description": description}))

    def workspace_project_update(self, access_token: str,
                                 workspace_id: str, project_id: str,
                                 **fields) -> dict[str, Any]:
        return self._expect_dict(self.http.patch(
            f"/workspaces/{workspace_id}/projects/{project_id}",
            token=access_token,
            body={k: v for k, v in fields.items() if v is not None}))

    def workspace_project_archive(self, access_token: str,
                                  workspace_id: str, project_id: str,
                                  complete: bool = False
                                  ) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/projects/{project_id}"
            f"/archive?complete={'true' if complete else 'false'}",
            token=access_token))

    def workspace_project_restore(self, access_token: str,
                                  workspace_id: str,
                                  project_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/projects/{project_id}"
            "/restore", token=access_token))

    def workspace_resources(self, access_token: str, workspace_id: str,
                            project_id: str | None = None
                            ) -> dict[str, Any]:
        params = {"project_id": project_id} if project_id else None
        return self._expect_dict(self.http.get(
            f"/workspaces/{workspace_id}/resources",
            token=access_token, params=params))

    def workspace_resource_link(self, access_token: str,
                                workspace_id: str, *,
                                resource_type: str,
                                resource_id: str,
                                project_id: str | None = None
                                ) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/workspaces/{workspace_id}/resources",
            token=access_token,
            body={"resource_type": resource_type,
                  "resource_id": resource_id,
                  "project_id": project_id}))

    def workspace_resource_unlink(self, access_token: str,
                                  workspace_id: str,
                                  resource_ref_id: str
                                  ) -> dict[str, Any]:
        return self._expect_dict(self.http.delete(
            f"/workspaces/{workspace_id}/resources/{resource_ref_id}",
            token=access_token))

    def workspace_activity(self, access_token: str, workspace_id: str,
                           before_id: int | None = None,
                           limit: int = 50) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if before_id:
            params["before_id"] = before_id
        return self._expect_dict(self.http.get(
            f"/workspaces/{workspace_id}/activity",
            token=access_token, params=params))

    def health(self) -> dict[str, Any]:
        return self._expect_dict(
            self.http.get("/health", timeout=self.config.health_timeout))

    def ready(self) -> dict[str, Any]:
        return self._expect_dict(
            self.http.get("/ready", timeout=self.config.health_timeout))

    # ------------------------------------------------------ collaboration
    def collab_documents(self, access_token: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            "/collaboration/documents", token=access_token))

    def collab_document_create(self, access_token: str, *,
                               resource_type: str,
                               resource_id: str | None = None,
                               workspace_id: str | None = None,
                               project_id: str | None = None,
                               title: str | None = None,
                               note_blocks: list | None = None
                               ) -> dict[str, Any]:
        body: dict[str, Any] = {"resource_type": resource_type}
        if resource_id is not None:
            body["resource_id"] = resource_id
        if workspace_id is not None:
            body["workspace_id"] = workspace_id
        if project_id is not None:
            body["project_id"] = project_id
        if title is not None:
            body["title"] = title
        if note_blocks is not None:
            body["note_blocks"] = note_blocks
        return self._expect_dict(self.http.post(
            "/collaboration/documents", token=access_token, body=body))

    def collab_document(self, access_token: str,
                        doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/collaboration/documents/{doc_id}", token=access_token))

    def collab_state(self, access_token: str,
                     doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/collaboration/documents/{doc_id}/state",
            token=access_token))

    def collab_operations(self, access_token: str, doc_id: str, *,
                          after_seq: int = 0) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/collaboration/documents/{doc_id}/operations",
            token=access_token,
            params={"after_seq": after_seq}))

    def collab_ops_submit(self, access_token: str, doc_id: str, *,
                          ops: list[dict],
                          base_revision: int | None = None
                          ) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/operations",
            token=access_token,
            body={"ops": ops, "base_revision": base_revision}))

    def collab_session_join(self, access_token: str, doc_id: str, *,
                            state: str = "viewing") -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/sessions",
            token=access_token, body={"state": state}))

    def collab_session_leave(self, access_token: str, doc_id: str,
                             session_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/sessions/"
            f"{session_id}/leave", token=access_token))

    def collab_heartbeat(self, access_token: str, doc_id: str,
                         session_id: str, *,
                         state: str | None = None) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/sessions/"
            f"{session_id}/heartbeat", token=access_token,
            body={"state": state}))

    def collab_participants(self, access_token: str,
                            doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/collaboration/documents/{doc_id}/participants",
            token=access_token))

    def collab_version_create(self, access_token: str, doc_id: str, *,
                              label: str | None = None
                              ) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/versions",
            token=access_token, body={"label": label}))

    def collab_versions(self, access_token: str,
                        doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.get(
            f"/collaboration/documents/{doc_id}/versions",
            token=access_token))

    def collab_version_restore(self, access_token: str, doc_id: str,
                               version_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/versions/"
            f"{version_id}/restore", token=access_token))

    def collab_archive(self, access_token: str,
                       doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/archive",
            token=access_token))

    def collab_restore(self, access_token: str,
                       doc_id: str) -> dict[str, Any]:
        return self._expect_dict(self.http.post(
            f"/collaboration/documents/{doc_id}/restore",
            token=access_token))
