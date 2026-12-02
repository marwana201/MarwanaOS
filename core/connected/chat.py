"""Chat service facade for the desktop app (Phase G).

Wraps the /chat endpoints on AccountClient + the persisted account
session, plus a background SSE listener with bounded exponential
backoff and a polling fallback. All calls are synchronous — invoke on
worker threads, never the GUI thread. SSE events are delivered to the
registered ``on_event`` callback; the UI marshals them onto the Tk
thread itself.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import session_manager
from core.connected.auth import account_auth


@dataclass
class ChatResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class ChatService:
    """Facade used by the Chat window."""

    POLL_FALLBACK_SECONDS = 30

    def __init__(self, client: AccountClient | None = None,
                 auth=None, sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager
        self._lock = threading.RLock()
        self._stream_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.on_event: Callable[[dict[str, Any]], None] | None = None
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
            return None, ChatResult(False, "no_session", "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, ChatResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, ChatResult(False, "no_session",
                                    "Account session unavailable.")
        return token, None

    def _call(self, fn: Callable, *args, **kwargs) -> ChatResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return ChatResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return ChatResult(False, "offline", e.message,
                                  offline=True)
            except AuthError as e:
                self._sessions.clear()
                return ChatResult(False, e.code, e.message)
            except ConnectedError as e:
                return ChatResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return ChatResult(False, "no_session",
                                  "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return ChatResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return ChatResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return ChatResult(False, "offline", e.message, offline=True)
        except ConnectedError as e:
            return ChatResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        return self._session().is_authenticated

    def conversations(self) -> ChatResult:
        return self._call(self._client.chat_conversations)

    def conversation(self, conv_id: str) -> ChatResult:
        return self._call(self._client.chat_conversation, conv_id)

    def members(self, conv_id: str) -> ChatResult:
        return self._call(self._client.chat_members, conv_id)

    def messages(self, conv_id: str, *, before: int | None = None,
                 limit: int = 50) -> ChatResult:
        return self._call(self._client.chat_messages, conv_id,
                          before=before, limit=limit)

    def search(self, q: str, conversation_id: str | None = None
               ) -> ChatResult:
        return self._call(self._client.chat_search, q,
                          conversation_id=conversation_id)

    def presence(self, conv_id: str) -> ChatResult:
        return self._call(self._client.chat_presence, conv_id)

    def blocks(self) -> ChatResult:
        return self._call(self._client.chat_blocks)

    def reports_mine(self) -> ChatResult:
        return self._call(self._client.chat_reports_mine)

    def settings(self) -> ChatResult:
        return self._call(self._client.chat_settings)

    # ------------------------------------------------------------ writes
    def create_direct(self, user: str) -> ChatResult:
        return self._call(self._client.chat_create_direct, user)

    def create_group(self, title: str,
                     member_ids: list[str]) -> ChatResult:
        return self._call(self._client.chat_create_group, title,
                          member_ids)

    def rename(self, conv_id: str, title: str) -> ChatResult:
        return self._call(self._client.chat_patch_conversation,
                          conv_id, title)

    def prefs(self, conv_id: str, **kw) -> ChatResult:
        return self._call(self._client.chat_prefs, conv_id, **kw)

    def mark_read(self, conv_id: str,
                  up_to_seq: int | None = None) -> ChatResult:
        return self._call(self._client.chat_read, conv_id, up_to_seq)

    def mark_unread(self, conv_id: str) -> ChatResult:
        return self._call(self._client.chat_mark_unread, conv_id)

    def leave(self, conv_id: str) -> ChatResult:
        return self._call(self._client.chat_leave, conv_id)

    def close(self, conv_id: str) -> ChatResult:
        return self._call(self._client.chat_close, conv_id)

    def member_add(self, conv_id: str, user_id: str) -> ChatResult:
        return self._call(self._client.chat_member_add, conv_id,
                          user_id)

    def member_remove(self, conv_id: str, user_id: str) -> ChatResult:
        return self._call(self._client.chat_member_remove, conv_id,
                          user_id)

    def member_role(self, conv_id: str, user_id: str,
                    role: str) -> ChatResult:
        return self._call(self._client.chat_member_role, conv_id,
                          user_id, role)

    def transfer(self, conv_id: str, user_id: str) -> ChatResult:
        return self._call(self._client.chat_transfer, conv_id,
                          user_id)

    def send(self, conv_id: str, content: str,
             reply_to_id: str | None = None,
             ai_response: bool = False,
             ai_model: str | None = None) -> ChatResult:
        return self._call(self._client.chat_send, conv_id, content,
                          client_key=uuid.uuid4().hex,
                          reply_to_id=reply_to_id,
                          ai_response=ai_response, ai_model=ai_model)

    def edit(self, conv_id: str, message_id: str,
             content: str) -> ChatResult:
        return self._call(self._client.chat_edit, conv_id, message_id,
                          content)

    def delete(self, conv_id: str, message_id: str) -> ChatResult:
        return self._call(self._client.chat_delete, conv_id, message_id)

    def react(self, message_id: str, emoji: str,
              remove: bool = False) -> ChatResult:
        if remove:
            return self._call(self._client.chat_react_remove,
                              message_id, emoji)
        return self._call(self._client.chat_react_add, message_id,
                          emoji)

    def typing(self, conv_id: str) -> ChatResult:
        return self._call(self._client.chat_typing, conv_id)

    def block(self, user_id: str) -> ChatResult:
        return self._call(self._client.chat_block, user_id)

    def unblock(self, user_id: str) -> ChatResult:
        return self._call(self._client.chat_unblock, user_id)

    def report(self, *, target_type: str, target_id: str,
               reason: str, details: str | None = None) -> ChatResult:
        return self._call(self._client.chat_report,
                          target_type=target_type, target_id=target_id,
                          reason=reason, details=details)

    def update_settings(self, show_presence: bool) -> ChatResult:
        return self._call(self._client.chat_settings_update,
                          show_presence=show_presence)

    # ------------------------------------------------------- realtime SSE
    def start_stream(self) -> None:
        """Start the SSE listener thread (idempotent)."""
        with self._lock:
            if self._stream_thread and self._stream_thread.is_alive():
                return
            self._stop.clear()
            self._stream_thread = threading.Thread(
                target=self._stream_loop, daemon=True,
                name="chat-sse")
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
                        "/chat/events", token=token, timeout=45):
                    if self._stop.is_set():
                        return
                    backoff = 1.0
                    self._set_status("online")
                    cb = self.on_event
                    if cb:
                        try:
                            cb(evt)
                        except Exception:
                            pass
                # Clean EOF — server closed; reconnect.
                self._set_status("reconnecting")
            except AuthError:
                # Access token rejected mid-stream — refresh once.
                session = self._session()
                try:
                    tokens = self._client.refresh(session.refresh_token)
                    self._auth._accept_tokens(tokens)
                except Exception:
                    self._set_status("signed_out")
                    self._stop.wait(15)
                    continue
            except (OfflineError, TimeoutError, OSError,
                    ConnectedError) as e:
                self._set_status("offline" if isinstance(
                    e, OfflineError) else "reconnecting")
            if self._stop.is_set():
                return
            self._stop.wait(backoff)
            backoff = min(backoff * 2, 30.0)


# Module-level singleton for app use.
chat_service = ChatService()
