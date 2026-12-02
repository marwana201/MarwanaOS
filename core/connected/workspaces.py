"""Workspaces service facade for the desktop app (Phase H).

Wraps the /workspaces endpoints on AccountClient + the persisted
account session. All calls are synchronous — invoke on worker
threads, never the GUI thread.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import session_manager
from core.connected.auth import account_auth


@dataclass
class WorkspaceResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class WorkspaceService:
    """Facade used by the Workspaces window."""

    def __init__(self, client: AccountClient | None = None,
                 auth=None, sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager

    def _session(self):
        return self._sessions.get()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self):
        session = self._session()
        if not session.is_authenticated:
            return None, WorkspaceResult(False, "no_session",
                                         "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, WorkspaceResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, WorkspaceResult(False, "no_session",
                                         "Account session unavailable.")
        return token, None

    def _call(self, fn: Callable, *args, **kwargs) -> WorkspaceResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return WorkspaceResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return WorkspaceResult(False, "offline", e.message,
                                       offline=True)
            except AuthError as e:
                self._sessions.clear()
                return WorkspaceResult(False, e.code, e.message)
            except ConnectedError as e:
                return WorkspaceResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return WorkspaceResult(False, "no_session",
                                       "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return WorkspaceResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return WorkspaceResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return WorkspaceResult(False, "offline", e.message,
                                   offline=True)
        except ConnectedError as e:
            return WorkspaceResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        return self._session().is_authenticated

    def list(self) -> WorkspaceResult:
        return self._call(self._client.workspaces_list)

    def get(self, workspace_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_get, workspace_id)

    def members(self, workspace_id: str,
                status: str | None = None) -> WorkspaceResult:
        return self._call(self._client.workspace_members,
                          workspace_id, status=status)

    def invitations(self, workspace_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_invitations,
                          workspace_id)

    def projects(self, workspace_id: str,
                 include_archived: bool = False) -> WorkspaceResult:
        return self._call(self._client.workspace_projects,
                          workspace_id, include_archived)

    def resources(self, workspace_id: str,
                  project_id: str | None = None) -> WorkspaceResult:
        return self._call(self._client.workspace_resources,
                          workspace_id, project_id=project_id)

    def activity(self, workspace_id: str,
                 before_id: int | None = None) -> WorkspaceResult:
        return self._call(self._client.workspace_activity,
                          workspace_id, before_id=before_id)

    # ------------------------------------------------------------ writes
    def create(self, name: str, description: str | None = None,
               visibility: str = "invite_only") -> WorkspaceResult:
        return self._call(self._client.workspace_create, name=name,
                          description=description,
                          visibility=visibility)

    def update(self, workspace_id: str, **fields) -> WorkspaceResult:
        return self._call(self._client.workspace_update,
                          workspace_id, **fields)

    def archive(self, workspace_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_archive, workspace_id)

    def restore(self, workspace_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_restore, workspace_id)

    def delete(self, workspace_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_delete, workspace_id)

    def transfer(self, workspace_id: str,
                 user: str) -> WorkspaceResult:
        return self._call(self._client.workspace_transfer,
                          workspace_id, user)

    def leave(self, workspace_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_leave, workspace_id)

    def member_role(self, workspace_id: str, user_ref: str,
                    role: str) -> WorkspaceResult:
        return self._call(self._client.workspace_member_role,
                          workspace_id, user_ref, role)

    def member_remove(self, workspace_id: str,
                      user_ref: str) -> WorkspaceResult:
        return self._call(self._client.workspace_member_remove,
                          workspace_id, user_ref)

    def invite(self, workspace_id: str, email: str,
               role: str = "member") -> WorkspaceResult:
        return self._call(self._client.workspace_invite,
                          workspace_id, email, role)

    def invite_revoke(self, workspace_id: str,
                      invitation_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_invite_revoke,
                          workspace_id, invitation_id)

    def project_create(self, workspace_id: str, name: str,
                       description: str | None = None
                       ) -> WorkspaceResult:
        return self._call(self._client.workspace_project_create,
                          workspace_id, name=name,
                          description=description)

    def project_update(self, workspace_id: str, project_id: str,
                       **fields) -> WorkspaceResult:
        return self._call(self._client.workspace_project_update,
                          workspace_id, project_id, **fields)

    def project_archive(self, workspace_id: str, project_id: str,
                        complete: bool = False) -> WorkspaceResult:
        return self._call(self._client.workspace_project_archive,
                          workspace_id, project_id, complete)

    def project_restore(self, workspace_id: str,
                        project_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_project_restore,
                          workspace_id, project_id)

    def resource_link(self, workspace_id: str, *,
                      resource_type: str, resource_id: str,
                      project_id: str | None = None
                      ) -> WorkspaceResult:
        return self._call(self._client.workspace_resource_link,
                          workspace_id, resource_type=resource_type,
                          resource_id=resource_id,
                          project_id=project_id)

    def resource_unlink(self, workspace_id: str,
                        resource_ref_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_resource_unlink,
                          workspace_id, resource_ref_id)

    def chat_link(self, workspace_id: str) -> WorkspaceResult:
        return self._call(self._client.workspace_chat, workspace_id)


workspace_service = WorkspaceService()
