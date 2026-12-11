"""Notification Center service for the desktop app (Phase D).

Wraps the /notifications endpoints on top of AccountClient + the
persisted account session. All calls are synchronous and must run on
worker threads — never the GUI thread. The server-side inbox is the
source of truth; the desktop caches nothing authoritative.
"""

from __future__ import annotations

import threading
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable

from core.connected import toast
from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import session_manager
from core.connected.auth import account_auth


@dataclass
class NotificationResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class NotificationService:
    """Facade used by the Notification Center window and taskbar badge."""

    POLL_INTERVAL_SECONDS = 60  # fallback cadence; SSE is preferred

    # Toast policy (WP-Connected-11B): restrained — only categories a
    # teacher must not miss, plus any high/critical priority. Everything
    # else stays in the in-app activity center.
    TOAST_CATEGORIES = frozenset({"message", "security", "account"})
    TOAST_PRIORITIES = frozenset({"high", "critical"})
    _TOAST_DEDUP_MAX = 500

    def __init__(self, client: AccountClient | None = None,
                 auth=None, sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager
        self._lock = threading.RLock()
        self._last_unread: int | None = None
        # token -> (on_event, on_status); mirrors ChatService.subscribe.
        self._listeners: dict[str, tuple] = {}
        self._stream_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._stream_gen = 0
        self._sse_connected = False
        self._toasted: deque = deque(maxlen=self._TOAST_DEDUP_MAX)

    # ---------------------------------------------------------- realtime
    def subscribe(self, on_event: Callable[[dict[str, Any]], None]
                  | None = None,
                  on_status: Callable[[str], None] | None = None
                  ) -> str:
        """Register a realtime consumer; starts the shared stream.

        Returns an opaque token for ``unsubscribe``. SSE events are
        content-free pings — consumers refetch the inbox, which stays
        the source of truth, so reconnects cannot duplicate data.
        """
        token = uuid.uuid4().hex
        with self._lock:
            self._listeners[token] = (on_event, on_status)
        self.start_stream()
        return token

    def unsubscribe(self, token: str | None) -> None:
        """Remove a consumer; stops the stream when none remain."""
        if not token:
            return
        with self._lock:
            self._listeners.pop(token, None)
            if not self._listeners:
                self._stream_gen += 1
                self._stop.set()
                self._sse_connected = False

    def listener_count(self) -> int:
        with self._lock:
            return len(self._listeners)

    def realtime_active(self) -> bool:
        """True while the SSE stream is demonstrably live (heartbeat or
        event received). Drives the polling fallback in consumers."""
        with self._lock:
            return self._sse_connected

    def start_stream(self) -> None:
        """Start the SSE listener thread (idempotent)."""
        with self._lock:
            t = self._stream_thread
            if t is not None and t.is_alive() and not self._stop.is_set():
                return
            self._stream_gen += 1
            gen = self._stream_gen
            self._stop.clear()
            self._stream_thread = threading.Thread(
                target=self._stream_loop, args=(gen,), daemon=True,
                name="notif-sse")
            self._stream_thread.start()

    def stop_stream(self) -> None:
        """Stop the stream and invalidate any in-flight dispatch."""
        with self._lock:
            self._stream_gen += 1
            self._stop.set()
            self._sse_connected = False

    def _emit_event(self, evt: dict[str, Any], gen: int) -> None:
        if gen != self._stream_gen:
            return
        with self._lock:
            listeners = list(self._listeners.values())
        for on_event, _on_status in listeners:
            if on_event is None:
                continue
            try:
                on_event(evt)
            except Exception:
                pass

    def _set_status(self, s: str, gen: int | None = None) -> None:
        if gen is not None and gen != self._stream_gen:
            return
        with self._lock:
            listeners = list(self._listeners.values())
        for _on_event, on_status in listeners:
            if on_status is None:
                continue
            try:
                on_status(s)
            except Exception:
                pass

    def _maybe_toast(self, evt: dict[str, Any], gen: int) -> None:
        """Show an OS toast for qualifying notifications (best-effort).

        Fetches the notification detail through the normal authenticated
        path — the SSE ping itself carries no content. Skips already-read
        items and duplicates; never raises.
        """
        try:
            if gen != self._stream_gen or self._stop.is_set():
                return
            nid = evt.get("notification_id")
            if not nid or nid in self._toasted:
                return
            self._toasted.append(nid)
            res = self._call(
                lambda t: self._client.notification_detail(t, nid))
            if not res.ok or not isinstance(res.data, dict):
                return
            data = res.data
            if data.get("read") or data.get("archived"):
                return
            if (data.get("category") not in self.TOAST_CATEGORIES
                    and data.get("priority") not in self.TOAST_PRIORITIES):
                return
            toast.show(data.get("title") or "MarwanaOS",
                       data.get("body") or "")
        except Exception:
            pass

    def _set_sse(self, value: bool, gen: int | None = None) -> None:
        with self._lock:
            if value and gen is not None and (
                    gen != self._stream_gen or self._stop.is_set()):
                return
            self._sse_connected = value

    def _stream_loop(self, gen: int) -> None:
        backoff = 1.0
        while not self._stop.is_set() and gen == self._stream_gen:
            token, err = self._token_or_refresh()
            if err or not token:
                self._set_sse(False)
                self._set_status("offline" if (err and err.offline)
                                 else "signed_out", gen)
                self._stop.wait(15)
                continue
            try:
                self._set_status("connecting", gen)
                for evt in self._client.http.stream_sse(
                        "/notifications/stream", token=token,
                        timeout=45, include_heartbeat=True):
                    if self._stop.is_set() or gen != self._stream_gen:
                        return
                    backoff = 1.0
                    self._set_sse(True, gen)
                    if evt.get("type") == "_heartbeat":
                        continue
                    if evt.get("type") == "notification":
                        self._emit_event(evt, gen)
                        self._maybe_toast(evt, gen)
                # Clean EOF — server closed; reconnect.
                self._set_sse(False)
                self._set_status("reconnecting", gen)
            except AuthError:
                # Access token rejected mid-stream — refresh once.
                session = self._session()
                try:
                    tokens = self._client.refresh(session.refresh_token)
                    self._auth._accept_tokens(tokens)
                except Exception:
                    self._set_sse(False)
                    self._set_status("signed_out", gen)
                    self._stop.wait(15)
                    continue
            except (OfflineError, TimeoutError, OSError,
                    ConnectedError) as e:
                self._set_sse(False)
                self._set_status("offline" if isinstance(
                    e, OfflineError) else "reconnecting", gen)
            if self._stop.is_set() or gen != self._stream_gen:
                return
            self._stop.wait(backoff)
            backoff = min(backoff * 2, 30.0)

    # ---------------------------------------------------------- plumbing
    def _session(self):
        return self._sessions.get()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self):
        session = self._session()
        if not session.is_authenticated:
            return None, NotificationResult(False, "no_session",
                                            "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, NotificationResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, NotificationResult(False, "no_session",
                                            "Account session unavailable.")
        return token, None

    def _call(self, fn, *args, **kwargs) -> NotificationResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return NotificationResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return NotificationResult(False, "offline", e.message,
                                          offline=True)
            except AuthError as e:
                self._sessions.clear()
                return NotificationResult(False, e.code, e.message)
            except ConnectedError as e:
                return NotificationResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return NotificationResult(False, "no_session",
                                          "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return NotificationResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return NotificationResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return NotificationResult(False, "offline", e.message,
                                      offline=True)
        except ConnectedError as e:
            return NotificationResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        """True when signed in — the inbox requires an account session."""
        return self._session().is_authenticated

    def inbox(self, *, unread_only=False, archived=False, category=None,
              status_filter=None, search=None, page=1,
              page_size=50) -> NotificationResult:
        return self._call(
            lambda t: self._client.notifications_inbox(
                t, unread_only=unread_only, archived=archived,
                category=category, status_filter=status_filter,
                search=search, page=page, page_size=page_size))

    def unread_count(self) -> NotificationResult:
        return self._call(self._client.notifications_unread_count)

    def detail(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_detail(t, notification_id))

    def preferences(self) -> NotificationResult:
        return self._call(self._client.notification_preferences)

    # ------------------------------------------------------------ writes
    def mark_read(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_mark_read(
                t, notification_id))

    def mark_unread(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_mark_unread(
                t, notification_id))

    def archive(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_archive(
                t, notification_id))

    def archive_all_read(self) -> NotificationResult:
        return self._call(self._client.notifications_archive_all_read)

    def update_preferences(self, enabled: dict[str, bool]
                           ) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_preferences_update(
                t, enabled))

    # --------------------------------------------------- badge support
    def poll_unread(self) -> int | None:
        """Fetch unread count for badge display; None when unavailable."""
        res = self.unread_count()
        if res.ok and isinstance(res.data, int):
            self._last_unread = res.data
            return res.data
        return self._last_unread


# Module-level singleton for app use.
notification_center = NotificationService()
