"""MarwanaOS Share service for the desktop app (Phase E).

Wraps the /share endpoints on top of AccountClient + the persisted
account session. All calls are synchronous and must run on worker
threads — never the GUI thread. The server is authoritative for
permissions; this module only transports requests.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable

from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import session_manager
from core.connected.auth import account_auth


@dataclass
class ShareResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class ShareService:
    """Facade used by the Share window and Whiteboard share actions."""

    def __init__(self, client: AccountClient | None = None,
                 auth=None, sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager
        self._lock = threading.RLock()

    # ---------------------------------------------------------- plumbing
    def _session(self):
        return self._sessions.get()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self):
        session = self._session()
        if not session.is_authenticated:
            return None, ShareResult(False, "no_session",
                                     "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, ShareResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, ShareResult(False, "no_session",
                                     "Account session unavailable.")
        return token, None

    def _call(self, fn: Callable, *args, **kwargs) -> ShareResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return ShareResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return ShareResult(False, "offline", e.message,
                                   offline=True)
            except AuthError as e:
                self._sessions.clear()
                return ShareResult(False, e.code, e.message)
            except ConnectedError as e:
                return ShareResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return ShareResult(False, "no_session",
                                   "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return ShareResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return ShareResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return ShareResult(False, "offline", e.message,
                               offline=True)
        except ConnectedError as e:
            return ShareResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        """True when signed in — sharing requires an account session."""
        return self._session().is_authenticated

    def documents(self) -> ShareResult:
        return self._call(self._client.share_documents)

    def shared_with_me(self) -> ShareResult:
        return self._call(self._client.share_documents_shared_with_me)

    def document_content(self, doc_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_document_content(t, doc_id))

    def document_versions(self, doc_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_document_versions(t, doc_id))

    def document_events(self, doc_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_document_events(t, doc_id))

    def list_shares(self, doc_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_list_shares(t, doc_id))

    def list_links(self, doc_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_list_links(t, doc_id))

    # ------------------------------------------------------------ writes
    def publish_file(self, path: str, display_name: str | None = None
                     ) -> ShareResult:
        """Read a local .mwb file and upload it as a shared document."""
        try:
            with open(path, "rb") as fh:
                content = fh.read()
        except OSError as e:
            return ShareResult(False, "read_error", str(e))
        import os
        filename = os.path.basename(path) or "document.mwb"
        return self._call(
            lambda t: self._client.share_document_create(
                t, filename=filename, content_bytes=content,
                display_name=display_name))

    def archive_document(self, doc_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_document_archive(t, doc_id))

    def save_content(self, doc_id: str, content_bytes: bytes,
                     base_version: int) -> ShareResult:
        return self._call(
            lambda t: self._client.share_document_save(
                t, doc_id, content_bytes=content_bytes,
                base_version=base_version))

    def create_share(self, doc_id: str, recipient: str,
                     permission: str = "viewer") -> ShareResult:
        return self._call(
            lambda t: self._client.share_create_share(
                t, doc_id, recipient=recipient,
                permission=permission))

    def update_share(self, doc_id: str, share_id: str,
                     permission: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_update_share(
                t, doc_id, share_id, permission))

    def revoke_share(self, doc_id: str, share_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_revoke_share(
                t, doc_id, share_id))

    def create_link(self, doc_id: str, permission: str = "viewer",
                    password: str | None = None,
                    expires_at: str | None = None) -> ShareResult:
        return self._call(
            lambda t: self._client.share_create_link(
                t, doc_id, permission=permission, password=password,
                expires_at=expires_at))

    def update_link(self, doc_id: str, link_id: str, *,
                    permission: str | None = None,
                    expires_at: str | None = None,
                    set_expires: bool = False,
                    password: str | None = None,
                    clear_password: bool = False) -> ShareResult:
        return self._call(
            lambda t: self._client.share_update_link(
                t, doc_id, link_id, permission=permission,
                expires_at=expires_at, set_expires=set_expires,
                password=password, clear_password=clear_password))

    def revoke_link(self, doc_id: str, link_id: str) -> ShareResult:
        return self._call(
            lambda t: self._client.share_revoke_link(t, doc_id, link_id))

    # ------------------------------------------- WP-SHARE-02 publicatieflow
    def share_config(self) -> ShareResult:
        """WP-SHARE-07: {public_base_url} voor de 'early link'."""
        return self._call(self._client.share_config)

    def publish_document(self, content_bytes: bytes,
                         display_name: str | None,
                         publish_mode: str,
                         client_token: str | None = None,
                         link_token: str | None = None) -> ShareResult:
        """Maak een shared document + eerste link in één logische stap.

        Retourneert data={document, link:{...}, url, token}. De token is
        alleen bij aanmaak zichtbaar — de aanroeper moet hem direct
        opslaan (de server kan hem later niet meer teruggeven).

        WP-SHARE-07: ``client_token``/``link_token`` maken de aanroep
        idempotent — retries na onzekere fouten (Render cold start)
        leveren dezelfde publicatie op in plaats van duplicaten.
        """
        import base64
        if publish_mode not in ("snapshot", "live"):
            return ShareResult(False, "bad_mode",
                               "Onbekende publicatiemodus.")
        name = (display_name or "").strip() or "Gedeelde les"

        def _go(token):
            doc = self._client.share_document_create(
                token, filename="les.mwb", content_bytes=content_bytes,
                display_name=name, publish_mode=publish_mode,
                client_token=client_token)
            doc_id = doc.get("id")
            if not doc_id:
                raise ConnectedError("server", "document-id ontbreekt")
            link = self._client.share_create_link(
                token, doc_id, permission="viewer", token=link_token)
            return {"document": doc, "link": link.get("link") or {},
                    "url": link.get("url") or "",
                    "token": link.get("token") or ""}

        return self._call(_go)

    def list_publications(self) -> ShareResult:
        """Alle eigen whiteboard-documenten met hun links (publish-flow).

        Retourneert data=[{document, links:[...]}] — alleen docs met een
        publish_mode (snapshot/live); gewone share-docs blijven ongewijzigd
        zichtbaar via documents().
        """
        def _go(token):
            docs = self._client.share_documents(token)
            out = []
            for d in docs if isinstance(docs, list) else []:
                if not isinstance(d, dict):
                    continue
                if d.get("doc_type") not in (None, "", "whiteboard"):
                    continue
                if d.get("publish_mode") not in ("snapshot", "live"):
                    continue
                if d.get("status") == "archived":
                    continue
                try:
                    links = self._client.share_list_links(
                        token, str(d.get("id")))
                except ConnectedError:
                    links = []
                out.append({"document": d, "links": links or []})
            return out

        return self._call(_go)


# Module-level singleton for app use.
share_service = ShareService()
