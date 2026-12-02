"""Collaboration service facade for the desktop app (Phase I).

Wraps the /collaboration endpoints on AccountClient plus a per-document
SSE listener. All calls are synchronous — invoke on worker threads,
never the GUI thread. SSE events are delivered to the registered
``on_event`` callback; the UI marshals them onto the Tk thread itself.
"""

from __future__ import annotations

import threading
from typing import Any, Callable

from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import session_manager
from core.connected.auth import account_auth


class CollabResult:
    __slots__ = ("ok", "code", "message", "data", "offline")

    def __init__(self, ok: bool, code: str = "", message: str = "",
                 data: Any = None, offline: bool = False) -> None:
        self.ok = ok
        self.code = code
        self.message = message
        self.data = data
        self.offline = offline

    @staticmethod
    def success(data: Any = None) -> "CollabResult":
        return CollabResult(True, "ok", "", data=data)


class CollabService:
    """Facade used by collaborative Whiteboard/Notes editors."""

    HEARTBEAT_SECONDS = 20
    PRESENCE_POLL_SECONDS = 15

    def __init__(self, client: AccountClient | None = None,
                 auth=None, sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager
        self._lock = threading.RLock()
        self._stream_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._listeners: dict[str, list[Callable[[dict[str, Any]], None]]]
        self._listeners = {}
        self.on_status: Callable[[str], None] | None = None

    # ---------------------------------------------------------- plumbing
    def _session(self):
        return self._sessions.get()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self):
        session = self._session()
        if not session.is_authenticated:
            return None, CollabResult(False, "no_session", "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, CollabResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, CollabResult(False, "no_session",
                                      "Account session unavailable.")
        return token, None

    def _call(self, fn, *args, **kwargs) -> CollabResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return CollabResult.success(data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return CollabResult(False, "offline", e.message,
                                    offline=True)
            except AuthError as e:
                self._sessions.clear()
                return CollabResult(False, e.code, e.message)
            except ConnectedError as e:
                return CollabResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return CollabResult(False, "no_session",
                                    "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return CollabResult.success(data)
            except ConnectedError as e:
                return CollabResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return CollabResult(False, "offline", e.message, offline=True)
        except ConnectedError as e:
            return CollabResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        return self._session().is_authenticated

    def documents(self) -> CollabResult:
        return self._call(self._client.collab_documents)

    def document(self, doc_id: str) -> CollabResult:
        return self._call(self._client.collab_document, doc_id)

    def state(self, doc_id: str) -> CollabResult:
        return self._call(self._client.collab_state, doc_id)

    def operations(self, doc_id: str, *, after_seq: int = 0
                   ) -> CollabResult:
        return self._call(self._client.collab_operations, doc_id,
                          after_seq=after_seq)

    def participants(self, doc_id: str) -> CollabResult:
        return self._call(self._client.collab_participants, doc_id)

    def versions(self, doc_id: str) -> CollabResult:
        return self._call(self._client.collab_versions, doc_id)

    # ------------------------------------------------------------ writes
    def create_document(self, *, resource_type: str,
                        resource_id: str | None = None,
                        workspace_id: str | None = None,
                        project_id: str | None = None,
                        title: str | None = None,
                        note_blocks: list | None = None) -> CollabResult:
        return self._call(self._client.collab_document_create,
                          resource_type=resource_type,
                          resource_id=resource_id,
                          workspace_id=workspace_id,
                          project_id=project_id,
                          title=title,
                          note_blocks=note_blocks)

    def submit_ops(self, doc_id: str, ops: list[dict], *,
                   base_revision: int | None = None) -> CollabResult:
        return self._call(self._client.collab_ops_submit, doc_id,
                          ops=ops, base_revision=base_revision)

    def join_session(self, doc_id: str,
                     state: str = "viewing") -> CollabResult:
        return self._call(self._client.collab_session_join, doc_id,
                          state=state)

    def leave_session(self, doc_id: str, session_id: str) -> CollabResult:
        return self._call(self._client.collab_session_leave,
                          doc_id, session_id)

    def heartbeat(self, doc_id: str, session_id: str, *,
                  state: str | None = None) -> CollabResult:
        return self._call(self._client.collab_heartbeat,
                          doc_id, session_id, state=state)

    def create_version(self, doc_id: str,
                       label: str | None = None) -> CollabResult:
        return self._call(self._client.collab_version_create, doc_id,
                          label=label)

    def restore_version(self, doc_id: str,
                        version_id: str) -> CollabResult:
        return self._call(self._client.collab_version_restore,
                          doc_id, version_id)

    def archive(self, doc_id: str) -> CollabResult:
        return self._call(self._client.collab_archive, doc_id)

    def restore(self, doc_id: str) -> CollabResult:
        return self._call(self._client.collab_restore, doc_id)

    # ------------------------------------------------- user-level SSE
    def add_listener(self, doc_id: str,
                     cb: Callable[[dict[str, Any]], None]) -> None:
        """Register cb for events whose ``document_id`` matches."""
        with self._lock:
            lst = self._listeners.setdefault(doc_id, [])
            if cb not in lst:
                lst.append(cb)

    def remove_listener(self, doc_id: str,
                        cb: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            lst = self._listeners.get(doc_id)
            if lst and cb in lst:
                lst.remove(cb)
            if lst is not None and not lst:
                self._listeners.pop(doc_id, None)

    def start_stream(self) -> None:
        """Start the single user-level SSE listener (idempotent)."""
        with self._lock:
            if self._stream_thread and self._stream_thread.is_alive():
                return
            self._stop.clear()
            self._stream_thread = threading.Thread(
                target=self._stream_loop, daemon=True,
                name="collab-sse")
            self._stream_thread.start()

    def stop_stream(self) -> None:
        self._stop.set()

    def _set_status(self, s: str) -> None:
        cb = self.on_status
        if cb:
            try:
                cb(s)
            except Exception:
                pass

    def _dispatch(self, evt: dict[str, Any]) -> None:
        doc_id = str(evt.get("document_id") or "")
        with self._lock:
            cbs = list(self._listeners.get(doc_id, ()))
        for cb in cbs:
            try:
                cb(evt)
            except Exception:
                pass

    def _stream_loop(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            token, err = self._token_or_refresh()
            if err or not token:
                self._set_status("offline" if (err and err.offline)
                                 else "signed_out")
                self._stop.wait(15)
                continue
            try:
                self._set_status("connecting")
                for evt in self._client.http.stream_sse(
                        "/collaboration/events",
                        token=token, timeout=45):
                    if self._stop.is_set():
                        return
                    backoff = 1.0
                    self._set_status("online")
                    if isinstance(evt, dict):
                        self._dispatch(evt)
                self._set_status("reconnecting")
            except AuthError:
                session = self._session()
                try:
                    tokens = self._client.refresh(session.refresh_token)
                    self._auth._accept_tokens(tokens)
                except Exception:
                    self._set_status("signed_out")
                    self._stop.wait(15)
                    continue
            except (OfflineError, TimeoutError, OSError,
                    ConnectedError):
                self._set_status("reconnecting")
            if self._stop.is_set():
                return
            self._stop.wait(backoff)
            backoff = min(backoff * 2, 30.0)


# Module-level singleton for app use.
collab_service = CollabService()
