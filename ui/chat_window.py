"""MarwanaOS Chat window (Phase G).

Three-pane messaging UI: conversation sidebar, active conversation
(bounded message rendering with "load earlier" pagination), and an
optional group-info panel. All network I/O runs on worker threads via
``core.connected.chat``; results return through ``window.after(0, ...)``.
Realtime updates arrive over the service's SSE listener and are
marshalled onto the Tk thread. The REST API remains the source of
truth — SSE events trigger targeted refreshes, never blind inserts.
"""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime
from typing import Any

import customtkinter as ctk
from tkinter import messagebox, simpledialog

from core.connected.chat import chat_service
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import clear_window_content, register_window
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING
from ui.dialogs import open_dialog
from ui.menu_skin import menu_item

logger = get_logger("ChatWindow")


def _post(window, fn, *args) -> None:
    """Marshal a callback onto the Tk thread; no-op if the window is
    already destroyed (worker threads can outlive their window)."""
    try:
        window.after(0, fn, *args)
    except Exception:
        pass

BG = "#0B131E"
CARD_BG = "#111E2E"
PANEL_BG = "#0D1724"
BORDER_COLOR = "#1B2E46"
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
OK_COLOR = SUCCESS
WARN_COLOR = WARNING
BAD_COLOR = DANGER
ACCENT = PANEL_ACTIVE
ACCENT_HOVER = "#234668"
BUBBLE_ME = "#1E3A52"
BUBBLE_OTHER = "#16222F"
MAX_RENDERED = 120          # bounded message widgets per conversation
TYPING_TTL = 6.0

REACTIONS = ["👍", "❤️", "😂"]


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(
            str(iso).replace("Z", "+00:00")).strftime("%H:%M")
    except Exception:
        return ""


def _fmt_day(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(
            str(iso).replace("Z", "+00:00")).strftime("%d %b %Y")
    except Exception:
        return ""


def open_chat_window(app: Any):
    from ui.beta_gate import ensure_beta_ack
    if not ensure_beta_ack("chat", parent=app):
        return None
    window = ctk.CTkToplevel(app)
    window.title(T("chat.window.title"))
    window.geometry("1100x700")
    window.minsize(760, 520)
    window.configure(fg_color=BG)
    register_window(window, "CHAT")
    _Controller(window, app=app)
    return window


class _Controller:
    def __init__(self, window: ctk.CTkToplevel,
                 app: Any = None) -> None:
        self.window = window
        self.app = app
        self.conversations: list[dict[str, Any]] = []
        self.active_id: str | None = None
        self.active_detail: dict[str, Any] | None = None
        self.messages: dict[str, dict[str, Any]] = {}   # id -> msg
        self.message_order: list[str] = []
        self.has_more = False
        self.next_cursor: str | None = None
        self.rendered: list[str] = []                  # widget msg ids
        self.reply_to: dict[str, Any] | None = None
        self.typing_users: dict[str, float] = {}
        self.presence: dict[str, dict[str, Any]] = {}
        self.offline = False
        self._seen_offline = False
        self._closed = False
        self._send_pending: dict = {}  # C2-2/V2-B: (cid,text)→client_key per actie
        self._stream_token: str | None = None
        # Set before _render(): the signed-out gate path never reaches the
        # composer builder, but _on_close -> _cancel_ai must still work.
        self._ai_cancel: threading.Event | None = None
        self._typing_last_sent = 0.0
        window.protocol("WM_DELETE_WINDOW", self._on_close)
        # Programmatic destroy() bypasses the WM_DELETE protocol, but Tk
        # `after` callbacks are interpreter-level and still fire — mark
        # the controller closed on any destroy path so queued callbacks
        # can't touch dead widgets.
        window.bind("<Destroy>", self._on_widget_destroy)
        self._render()
        self._start()

    # ------------------------------------------------------------ lifecycle
    def _on_close(self) -> None:
        self._teardown_stream()
        self._cancel_ai()
        self.window.destroy()

    def _teardown_stream(self) -> None:
        """Release this window's realtime subscription (idempotent).

        Runs on EVERY destroy path — the shared stream only stops when
        the last subscribed window goes away, so closing one Chat window
        never starves another.
        """
        token = self._stream_token
        self._stream_token = None
        if token is not None:
            try:
                chat_service.unsubscribe(token)
            except Exception:
                pass

    def _on_widget_destroy(self, event) -> None:
        if getattr(event, "widget", None) is self.window:
            self._closed = True
            self._teardown_stream()
            self._cancel_ai()

    def _start(self) -> None:
        # Persistent gate: covers the signed-out state now and re-appears
        # automatically if the session ends while the window stays open.
        from ui import auth_gate
        app = self.app or self.window.master
        self._gate = auth_gate.install_gate(
            self.window, app,
            message_key="chat.gate.body",
            return_app="Chat",
            on_authed=self._start)
        if not chat_service.is_available():
            self._set_status(T("chat.status.signed_out"))
            return
        self._gate = None
        if self._stream_token is None:
            self._stream_token = chat_service.subscribe(
                on_event=self._on_event,
                on_status=lambda s: _post(
                    self.window, self._on_stream_status, s))
        self.refresh_conversations()
        # Polling fallback while the window is open.
        self._poll()

    def _poll(self) -> None:
        if self._closed:
            return
        self.refresh_conversations(silent=True)
        self.window.after(chat_service.POLL_FALLBACK_SECONDS * 1000,
                          self._poll)

    def _on_stream_status(self, s: str) -> None:
        labels = {"online": T("chat.status.online"),
                  "connecting": T("chat.status.connecting"),
                  "reconnecting": T("chat.status.reconnecting"),
                  "offline": T("chat.status.offline"),
                  "signed_out": T("chat.status.signed_out")}
        if s == "online":
            self._seen_offline = False
        elif s in ("offline", "signed_out"):
            self._seen_offline = True
        # While the backend is known-unreachable, retry attempts keep
        # showing the stable offline state instead of flapping back to
        # "connecting…" for seconds per attempt.
        if self._seen_offline and s in ("connecting", "reconnecting"):
            s = "offline"
        self.offline = s in ("offline", "signed_out")
        self._set_status(labels.get(s, s))

    def _set_status(self, text: str) -> None:
        try:
            self.status_label.configure(text=text)
        except Exception:
            pass

    # ------------------------------------------------------------ plumbing
    def _bg(self, fn, done):
        def work():
            try:
                res = fn()
            except Exception as e:  # never kill the worker silently
                res = None
                err = e
            else:
                err = None
            _post(self.window, done, res, err)
        threading.Thread(target=work, daemon=True).start()

    def _err(self, res, fallback: str) -> str:
        if res is not None and getattr(res, "ok", False):
            return ""
        if res is not None:
            return f"{getattr(res, 'code', '?')}: {getattr(res, 'message', '')}"
        return fallback

    def _status_for_result(self, res, fallback: str) -> str:
        """Map a failed ChatResult onto a stable status label.

        Offline/backend failures and auth failures get their dedicated
        status text instead of a raw ``code: message`` string; all other
        errors keep the detailed ``_err`` text.
        """
        if res is not None:
            code = getattr(res, "code", "") or ""
            if getattr(res, "offline", False) or code in (
                    "offline", "backend_error"):
                return T("chat.status.offline")
            if code == "no_session":
                return T("chat.status.signed_out")
        return self._err(res, fallback)

    # ------------------------------------------------------------ layout
    def _render(self) -> None:
        clear_window_content(self.window)
        root = ctk.CTkFrame(self.window, fg_color="transparent")
        root.pack(fill="both", expand=True)

        header = ctk.CTkFrame(root, fg_color="transparent", height=44)
        header.pack(fill="x", padx=16, pady=(10, 4))
        header.pack_propagate(False)
        ctk.CTkLabel(header, text=T("chat.window.title"),
                     font=("Segoe UI", 16, "bold"),
                     text_color=TEXT_COLOR).pack(side="left")
        self.status_label = ctk.CTkLabel(
            header, text=T("chat.status.connecting"),
            font=("Segoe UI", 10), text_color=MUTED_COLOR)
        self.status_label.pack(side="right", padx=(0, 10))
        ctk.CTkButton(
            header, text=T("chat.new"), width=90, height=28,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self._new_conversation_dialog
        ).pack(side="right", padx=(0, 6))
        ctk.CTkButton(
            header, text=T("chat.refresh"), width=80, height=28,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self.refresh_conversations
        ).pack(side="right")

        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        # ---- sidebar ----
        side = ctk.CTkFrame(body, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR,
                            width=300)
        side.pack(side="left", fill="y", padx=(0, 10))
        side.pack_propagate(False)

        search_row = ctk.CTkFrame(side, fg_color="transparent")
        search_row.pack(fill="x", padx=10, pady=(10, 4))
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._render_list())
        self.search_entry = ctk.CTkEntry(
            search_row, textvariable=self.search_var, width=210,
            placeholder_text=T("chat.search.placeholder"),
            fg_color=PANEL_BG, border_color=BORDER_COLOR,
            text_color=TEXT_COLOR, font=("Segoe UI", 10))
        self.search_entry.pack(side="left")
        from core import text_limits
        text_limits.guard_paste(self.search_entry, "search")
        ctk.CTkButton(search_row, text=T("chat.search.msgs"), width=70,
                      height=26, corner_radius=5, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                      font=("Segoe UI", 9),
                      command=self._search_messages
                      ).pack(side="left", padx=(6, 0))

        self.conv_scroll = ctk.CTkScrollableFrame(
            side, fg_color="transparent")
        self.conv_scroll.pack(fill="both", expand=True, padx=6, pady=6)

        # ---- conversation pane ----
        self.chat_pane = ctk.CTkFrame(body, fg_color=CARD_BG,
                                      corner_radius=10,
                                      border_width=1,
                                      border_color=BORDER_COLOR)
        self.chat_pane.pack(side="left", fill="both", expand=True)
        self._render_empty_pane()

        # ---- info panel (groups) ----
        self.info_panel = ctk.CTkFrame(
            body, fg_color=CARD_BG, corner_radius=10,
            border_width=1, border_color=BORDER_COLOR, width=240)

    # ------------------------------------------------------------ sidebar
    def _render_list(self) -> None:
        if self._closed:
            return
        scroll = getattr(self, "conv_scroll", None)
        if scroll is None:
            return
        try:
            if not scroll.winfo_exists():
                return
        except Exception:
            return
        for child in scroll.winfo_children():
            child.destroy()
        q = (self.search_var.get() if hasattr(self, "search_var")
             else "").strip().casefold()
        shown = 0
        for c in self.conversations:
            title = self._conv_title(c)
            if q and q not in title.casefold() and \
                    q not in (c.get("other_user", {}) or {}
                              ).get("username", "").casefold():
                continue
            shown += 1
            self._conv_row(scroll, c, title)
        if not shown:
            ctk.CTkLabel(scroll, text=T("chat.none"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=8)

    def _conv_title(self, c: dict[str, Any]) -> str:
        if c.get("type") == "group":
            return c.get("title") or T("chat.group.fallback")
        other = c.get("other_user") or {}
        return other.get("display_name") or other.get("username") \
            or T("chat.unknown_user")

    def _conv_row(self, parent, c: dict[str, Any], title: str) -> None:
        row = ctk.CTkFrame(parent, fg_color=PANEL_BG, corner_radius=8,
                           border_width=1,
                           border_color=(ACCENT if c["id"]
                                         == self.active_id
                                         else BORDER_COLOR))
        row.pack(fill="x", pady=2, padx=2)
        line1 = ctk.CTkFrame(row, fg_color="transparent")
        line1.pack(fill="x", padx=8, pady=(6, 0))
        ctk.CTkLabel(line1, text=title, font=("Segoe UI", 11, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(side="left")
        badges = []
        if c.get("pinned"):
            badges.append("📌")
        if c.get("muted"):
            badges.append("🔇")
        if badges:
            ctk.CTkLabel(line1, text=" ".join(badges),
                         font=("Segoe UI", 9),
                         text_color=MUTED_COLOR).pack(side="left",
                                                      padx=(6, 0))
        if c.get("unread"):
            ctk.CTkLabel(
                line1, text=str(c["unread"]),
                font=("Segoe UI", 9, "bold"), text_color="#0B131E",
                fg_color=OK_COLOR, corner_radius=8,
                width=22, height=18).pack(side="right")
        preview = ""
        lm = c.get("last_message")
        if lm:
            who = ""
            if c.get("type") == "group":
                who = (lm.get("sender_id") or "")[:4] + "… "
            preview = f"{who}{lm.get('preview', '')}"
        ctk.CTkLabel(row, text=preview or _fmt_day(
            c.get("last_message_at") or c.get("created_at")),
            font=("Segoe UI", 9), text_color=MUTED_COLOR,
            anchor="w", wraplength=260, justify="left"
            ).pack(fill="x", padx=8, pady=(0, 6))
        row.bind("<Button-1>",
                 lambda _e, cid=c["id"]: self.open_conversation(cid))
        for child in row.winfo_children():
            child.bind("<Button-1>",
                       lambda _e, cid=c["id"]: self.open_conversation(cid))
        # context actions via right-click
        row.bind("<Button-3>", lambda _e, cc=c: self._conv_menu(cc))

    def _conv_menu(self, c: dict[str, Any]) -> None:
        menu = open_dialog(self.window, title="", modal=False,
                           escape_closes=True, resizable=True)
        menu.geometry(f"+{self.window.winfo_pointerx()}"
                      f"+{self.window.winfo_pointery()}")
        menu.configure(fg_color=CARD_BG)
        cid = c["id"]
        actions = [
            (T("chat.act.pin"), lambda: self._toggle_pref(
                cid, "pinned", not c.get("pinned"))),
            (T("chat.act.mute"), lambda: self._toggle_pref(
                cid, "muted", not c.get("muted"))),
            (T("chat.act.archive"), lambda: self._toggle_pref(
                cid, "archived", not c.get("archived"))),
            (T("chat.act.unread"), lambda: self._mark_unread(cid)),
            (T("chat.act.info"), lambda: self._toggle_info(cid)),
        ]
        if c.get("type") == "group":
            actions.append((T("chat.act.leave"),
                            lambda: self._leave_group(cid)))
        for label, cmd in actions:
            menu_item(menu, label,
                      command=lambda f=cmd, m=menu: (m.destroy(), f()))
        menu.after(50, lambda: menu.focus_force())

    # ------------------------------------------------------------ data load
    def refresh_conversations(self, silent: bool = False) -> None:
        if not chat_service.is_available():
            return

        def done(res, err):
            if self._closed:
                return
            if res is not None and res.ok:
                data = res.data or {}
                items = data.get("items", [])
                # preserve expanded state
                self.conversations = items
                self._render_list()
                self._refresh_active_header()
                if self._seen_offline:
                    # REST reachable again — clear the sticky offline
                    # state immediately instead of waiting for the SSE
                    # stream's next reconnect cycle.
                    self._seen_offline = False
                    self.offline = False
                    self._set_status(T("chat.status.online"))
            elif not silent:
                self._set_status(self._status_for_result(
                    res, T("chat.err.load")))

        self._bg(chat_service.conversations, done)

    def _on_event(self, evt: dict[str, Any]) -> None:
        if self._closed:
            return
        _post(self.window, self._handle_event, evt)

    def _handle_event(self, evt: dict[str, Any]) -> None:
        t = evt.get("type")
        cid = evt.get("conversation_id")
        if t == "connected":
            self._set_status(T("chat.status.online"))
            self.offline = False
            self.refresh_conversations(silent=True)
            return
        if t == "message.created":
            self.refresh_conversations(silent=True)
            if cid == self.active_id:
                msg = evt.get("message") or {}
                mid = msg.get("id")
                if mid and mid not in self.messages:
                    self._append_message(msg, scroll=True)
                    self._mark_read_active()
            else:
                # refresh unread badges only
                pass
        elif t in ("message.edited", "message.deleted",
                   "reaction.updated"):
            if cid == self.active_id:
                self.open_conversation(cid, keep_position=True)
        elif t in ("read.updated", "member.updated",
                   "conversation.updated"):
            self.refresh_conversations(silent=True)
            if cid == self.active_id and t != "read.updated":
                self.open_conversation(cid, keep_position=True)
        elif t == "typing":
            uid = evt.get("user_id")
            if uid and cid == self.active_id:
                self.typing_users[uid] = time.time() + TYPING_TTL
                self._update_typing_label()
        elif t == "presence":
            pass

    # ------------------------------------------------------------ conversation
    def open_conversation(self, conv_id: str,
                          keep_position: bool = False) -> None:
        self.active_id = conv_id
        self.reply_to = None
        self.messages.clear()
        self.message_order.clear()
        self.rendered.clear()
        self.next_cursor = None
        self.has_more = True
        self._render_list()
        self._render_chat_skeleton()
        self._load_detail_and_history()

    def _render_empty_pane(self) -> None:
        for child in self.chat_pane.winfo_children():
            child.destroy()
        ctk.CTkLabel(self.chat_pane, text=T("chat.select"),
                     font=("Segoe UI", 13), text_color=MUTED_COLOR
                     ).pack(expand=True)

    def _render_chat_skeleton(self) -> None:
        for child in self.chat_pane.winfo_children():
            child.destroy()
        self.msg_scroll = ctk.CTkScrollableFrame(
            self.chat_pane, fg_color="transparent")
        self.msg_scroll.pack(fill="both", expand=True, padx=8, pady=8)
        self.msg_inner = ctk.CTkFrame(self.msg_scroll, fg_color="transparent")
        self.msg_inner.pack(fill="x")

        self.conv_header = ctk.CTkFrame(self.chat_pane, fg_color=PANEL_BG,
                                        height=46, corner_radius=0)
        self.conv_header.pack(fill="x", side="bottom")
        self.conv_header.pack_propagate(False)

        composer = ctk.CTkFrame(self.chat_pane, fg_color=PANEL_BG,
                                height=64, corner_radius=0)
        composer.pack(fill="x", side="bottom")
        composer.pack_propagate(False)
        self.reply_bar = ctk.CTkFrame(composer, fg_color="#0A1420")
        self.reply_label = ctk.CTkLabel(
            self.reply_bar, text="", font=("Segoe UI", 9),
            text_color=MUTED_COLOR, anchor="w")
        self.reply_label.pack(fill="x", padx=10, pady=(4, 0))
        self.reply_bar.pack(fill="x")
        self.reply_bar.pack_forget()

        row = ctk.CTkFrame(composer, fg_color="transparent")
        row.pack(fill="both", expand=True, padx=8, pady=6)
        self.composer = ctk.CTkTextbox(
            row, height=40, fg_color="#0A1420",
            border_color=BORDER_COLOR, text_color=TEXT_COLOR,
            font=("Segoe UI", 11), wrap="word")
        self.composer.pack(side="left", fill="both", expand=True,
                           padx=(0, 8))
        self.composer.bind("<Return>", self._on_enter)
        self.composer.bind("<KeyRelease>", self._on_typing_key)
        # Generous paste protection — oversized clipboard content is
        # rejected before insertion; existing draft is preserved.
        from core import text_limits
        text_limits.guard_paste(self.composer, "chat_message")
        self.send_btn = ctk.CTkButton(
            row, text=T("chat.send"), width=80, height=40,
            corner_radius=8, fg_color=ACCENT_HOVER,
            hover_color="#2A5578", text_color=TEXT_COLOR,
            font=("Segoe UI", 11, "bold"),
            command=self._send_current)
        self.send_btn.pack(side="right")
        self.ai_btn = ctk.CTkButton(
            row, text=T("chat.ai.ask"), width=110, height=40,
            corner_radius=8, fg_color="transparent",
            hover_color=BORDER_COLOR, text_color=TEXT_COLOR,
            font=("Segoe UI", 10),
            command=self._insert_ai_mention)
        self.ai_btn.pack(side="right", padx=(0, 6))
        self.ai_cancel_btn = ctk.CTkButton(
            row, text=T("chat.ai.cancel"), width=70, height=40,
            corner_radius=8, fg_color="#3A1E24",
            hover_color="#4A242E", text_color=DANGER,
            font=("Segoe UI", 10), command=self._cancel_ai)
        self.ai_status_lbl = ctk.CTkLabel(
            composer, text="", font=("Segoe UI", 9),
            text_color="#58D6E8")
        self._ai_cancel: threading.Event | None = None
        self.char_label = ctk.CTkLabel(
            composer, text="", font=("Segoe UI", 8),
            text_color=MUTED_COLOR)
        self.char_label.pack(anchor="e", padx=10)

        # load-earlier button overlays top of message area
        self.earlier_btn = ctk.CTkButton(
            self.msg_inner, text=T("chat.load_earlier"), width=140,
            height=26, corner_radius=6, fg_color=ACCENT,
            hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
            font=("Segoe UI", 9), command=self._load_earlier)
        self.earlier_btn.pack(pady=4)

    def _load_detail_and_history(self) -> None:
        cid = self.active_id
        if not cid:
            return

        def detail_done(res, err):
            if self._closed or self.active_id != cid:
                return
            if res is not None and res.ok:
                self.active_detail = (res.data or {}).get(
                    "conversation")
                self._render_header()
                if (self.active_detail or {}).get("type") == "group":
                    self._show_info_panel()
                else:
                    self._hide_info_panel()
                    self._load_presence(cid)
            self._load_history_page()

        self._bg(lambda: chat_service.conversation(cid), detail_done)

    def _load_history_page(self) -> None:
        cid = self.active_id
        if not cid:
            return
        before = self.next_cursor
        limit = 50 if before is None else 50

        def done(res, err):
            if self._closed or self.active_id != cid:
                return
            if res is not None and res.ok:
                data = res.data or {}
                items = data.get("items", [])
                self.has_more = bool(data.get("has_more"))
                if items:
                    self.next_cursor = str(items[0]["seq"])
                for m in reversed(items):   # API returns ascending
                    self._store_message(m)
                # Re-render the bounded window — simplest correct
                # ordering for prepended history.
                self._render_messages(initial=True)
                if before is None and items:
                    self._mark_read_active()
            else:
                self._set_status(self._status_for_result(
                    res, T("chat.err.load")))

        self._bg(lambda: chat_service.messages(
            cid, before=int(before) if before else None,
            limit=limit), done)

    def _load_earlier(self) -> None:
        if not self.has_more or not self.next_cursor:
            return
        self._load_history_page()

    def _store_message(self, m: dict[str, Any]) -> None:
        mid = m.get("id")
        if not mid or mid in self.messages:
            return
        self.messages[mid] = m
        self.message_order.append(mid)
        # keep bounded
        while len(self.message_order) > 2000:
            old = self.message_order.pop(0)
            self.messages.pop(old, None)

    def _render_messages(self, initial: bool = False) -> None:
        inner = getattr(self, "msg_inner", None)
        if inner is None:
            return
        if initial:
            for child in inner.winfo_children():
                child.destroy()
            self.rendered.clear()
            # render newest window
            ids = self.message_order[-MAX_RENDERED:]
            self.rendered = list(ids)
            for mid in ids:
                self._bubble(inner, self.messages[mid])
            self.earlier_btn.pack_forget()
            if not self.has_more:
                self.earlier_btn.pack_forget()
            else:
                self.earlier_btn.pack(pady=4)
            self._scroll_bottom()

    def _scroll_bottom(self) -> None:
        try:
            self.msg_scroll.update_idletasks()
            self.msg_scroll._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _scroll_keep(self) -> None:
        try:
            self.msg_scroll.update_idletasks()
        except Exception:
            pass

    def _append_message(self, m: dict[str, Any], scroll: bool = False) -> None:
        self._store_message(m)
        inner = getattr(self, "msg_inner", None)
        if inner is None or m.get("id") in self.rendered:
            return
        if len(self.rendered) >= MAX_RENDERED:
            # drop oldest rendered widget
            oldest = self.rendered.pop(0)
            self.messages.pop(oldest, None)
            try:
                for ch in inner.winfo_children():
                    if getattr(ch, "_msg_id", None) == oldest:
                        ch.destroy()
                        break
            except Exception:
                pass
        self._bubble(inner, m)
        self.rendered.append(m["id"])
        if scroll:
            self._scroll_bottom()

    # ------------------------------------------------------------ bubbles
    def _bubble(self, parent, m: dict[str, Any], top: bool = False) -> None:
        sender = m.get("sender") or {}
        me = bool(sender.get("id")) and sender.get("id") == self._my_id()
        is_system = m.get("type") == "system" or m.get("deleted")
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap._msg_id = m.get("id")
        if top:
            wrap.pack(fill="x", pady=2)
        else:
            wrap.pack(fill="x", pady=2)
        inner = ctk.CTkFrame(
            wrap, fg_color=(BUBBLE_ME if me and not is_system
                            else ("#1A2430" if is_system else BUBBLE_OTHER)),
            corner_radius=10, border_width=1,
            border_color=BORDER_COLOR)
        inner.pack(anchor="e" if me else "w", padx=(60 if me else 8,
                                                    8 if me else 60))
        sender_name = ""
        if (self.active_detail or {}).get("type") == "group" and \
                not me and not is_system:
            s = m.get("sender") or {}
            sender_name = s.get("display_name") or s.get("username") or ""
        if sender_name:
            ctk.CTkLabel(inner, text=sender_name,
                         font=("Segoe UI", 8, "bold"),
                         text_color=MUTED_COLOR).pack(
                             anchor="w", padx=10, pady=(6, 0))
        if m.get("ai"):
            model = m.get("ai_model") or ""
            ctk.CTkLabel(
                inner,
                text=T("chat.ai.badge", model=model),
                font=("Segoe UI", 8, "bold"),
                text_color="#58D6E8").pack(anchor="w", padx=10,
                                           pady=(4, 0))
        reply = m.get("reply_to")
        if reply:
            rtxt = (T("chat.reply.deleted") if reply.get("deleted")
                    else (reply.get("content") or "")[:80])
            ctk.CTkLabel(
                inner,
                text=f"↩ {(reply.get('sender') or {}).get('display_name') or ''}: {rtxt}",
                font=("Segoe UI", 8, "italic"),
                text_color=MUTED_COLOR, anchor="w",
                wraplength=380, justify="left").pack(
                    fill="x", padx=10, pady=(4, 0))
        if m.get("deleted"):
            ctk.CTkLabel(inner, text=T("chat.msg.deleted"),
                         font=("Segoe UI", 10, "italic"),
                         text_color=MUTED_COLOR).pack(
                             anchor="w", padx=10, pady=8)
        else:
            ctk.CTkLabel(inner, text=m.get("content", ""),
                         font=("Segoe UI", 11), text_color=TEXT_COLOR,
                         anchor="w", wraplength=380, justify="left",
                         ).pack(fill="x", padx=10, pady=(4 if not sender_name else 2, 4))
        meta = ctk.CTkFrame(inner, fg_color="transparent")
        meta.pack(fill="x", padx=8, pady=(0, 4))
        ts = _fmt_time(m.get("created_at"))
        if m.get("edited"):
            ts += " · " + T("chat.msg.edited")
        ctk.CTkLabel(meta, text=ts, font=("Segoe UI", 8),
                     text_color=MUTED_COLOR).pack(side="left")
        if m.get("read_by_peer"):
            ctk.CTkLabel(meta, text="✓✓",
                         font=("Segoe UI", 8),
                         text_color=OK_COLOR).pack(side="left",
                                                   padx=(4, 0))
        elif m.get("read_count") is not None:
            ctk.CTkLabel(
                meta, text=f"✓{m.get('read_count')}",
                font=("Segoe UI", 8), text_color=MUTED_COLOR
            ).pack(side="left", padx=(4, 0))
        # reactions
        for r in m.get("reactions") or []:
            mine = any(u.get("user_id") == self._my_id()
                       for u in r.get("users", []))
            btn = ctk.CTkButton(
                meta, text=f"{r['emoji']} {r['count']}", width=52,
                height=20, corner_radius=10,
                fg_color=(ACCENT_HOVER if mine else "#0A1420"),
                hover_color="#2A5578", text_color=TEXT_COLOR,
                font=("Segoe UI", 9),
                command=lambda mid=m["id"], e=r["emoji"],
                rm=mine: self._toggle_reaction(mid, e, rm))
            btn.pack(side="left", padx=(6, 0), pady=2)
        # hover-less action row for own messages: reply/edit/delete
        if not is_system:
            acts = ctk.CTkFrame(inner, fg_color="transparent")
            acts.pack(fill="x", padx=8, pady=(0, 4))
            ctk.CTkButton(
                acts, text=T("chat.act.reply"), width=52, height=18,
                corner_radius=8, fg_color="transparent",
                hover_color=BORDER_COLOR, text_color=MUTED_COLOR,
                font=("Segoe UI", 8),
                command=lambda mm=m: self._set_reply(mm)
            ).pack(side="left")
            for emoji in REACTIONS:
                ctk.CTkButton(
                    acts, text=emoji, width=30, height=18,
                    corner_radius=8, fg_color="transparent",
                    hover_color=BORDER_COLOR, text_color=TEXT_COLOR,
                    font=("Segoe UI", 9),
                    command=lambda mid=m["id"], e=emoji:
                    self._toggle_reaction(mid, e, False)
                ).pack(side="left", padx=(2, 0))
            if m.get("sender", {}).get("id") == self._my_id() and \
                    not m.get("deleted"):
                ctk.CTkButton(
                    acts, text=T("chat.act.edit"), width=44, height=18,
                    corner_radius=8, fg_color="transparent",
                    hover_color=BORDER_COLOR, text_color=MUTED_COLOR,
                    font=("Segoe UI", 8),
                    command=lambda mm=m: self._edit_message(mm)
                ).pack(side="left", padx=(8, 0))
                ctk.CTkButton(
                    acts, text=T("chat.act.delete"), width=52, height=18,
                    corner_radius=8, fg_color="transparent",
                    hover_color="#3A1D22", text_color="#FF9B9B",
                    font=("Segoe UI", 8),
                    command=lambda mm=m: self._delete_message(mm)
                ).pack(side="left", padx=(4, 0))

    def _my_id(self) -> str | None:
        try:
            user = chat_service._session().user or {}
            return user.get("id") or user.get("user_id")
        except Exception:
            return None

    # ------------------------------------------------------------ header
    def _refresh_active_header(self) -> None:
        """Sync the active-conversation header with fresh list data.

        ``refresh_conversations`` only carries list-level fields, but
        they include everything the header renders (type, title,
        other_user, member_count). Merge them into ``active_detail``
        and rebuild the header only when one of those fields changed,
        so renames/member changes reach an open conversation without
        an extra detail request.
        """
        cid = self.active_id
        if not cid or self._closed:
            return
        conv = next((c for c in self.conversations
                     if c.get("id") == cid), None)
        if conv is None:
            return
        detail = self.active_detail or {}
        changed = False
        for key in ("type", "title", "other_user", "member_count",
                    "my_role"):
            if conv.get(key) != detail.get(key):
                detail[key] = conv.get(key)
                changed = True
        if not changed:
            return
        self.active_detail = detail
        self._render_header()
        self._update_header_sub()

    def _render_header(self) -> None:
        hdr = getattr(self, "conv_header", None)
        if hdr is None:
            return
        for child in hdr.winfo_children():
            child.destroy()
        d = self.active_detail or {}
        title = d.get("title") or T("chat.group.fallback")
        if d.get("type") == "direct":
            other = d.get("other_user") or {}
            title = other.get("display_name") or \
                other.get("username") or T("chat.unknown_user")
        ctk.CTkLabel(hdr, text=title, font=("Segoe UI", 12, "bold"),
                     text_color=TEXT_COLOR).pack(side="left", padx=12)
        self.header_sub = ctk.CTkLabel(
            hdr, text="", font=("Segoe UI", 9), text_color=MUTED_COLOR)
        self.header_sub.pack(side="left", padx=(8, 0))
        if d.get("type") == "group":
            ctk.CTkLabel(
                hdr, text=T("chat.members.count",
                            count=d.get("member_count", 0)),
                font=("Segoe UI", 9), text_color=MUTED_COLOR
            ).pack(side="left", padx=(10, 0))
        if self.active_id:
            ctk.CTkButton(
                hdr, text=T("connected.open_in"), width=118, height=24,
                corner_radius=6, fg_color="transparent",
                text_color=TEXT_COLOR, border_width=1,
                border_color=BORDER_COLOR, font=("Segoe UI", 9),
                command=self._open_in_connected
            ).pack(side="right", padx=(0, 10))
        ctk.CTkButton(
            hdr, text=T("chat.info.toggle"), width=70, height=24,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 9),
            command=self._toggle_info
        ).pack(side="right", padx=10)
        if d.get("type") == "direct":
            other = d.get("other_user") or {}
            self._load_presence(self.active_id)

    def _load_presence(self, conv_id: str) -> None:
        def done(res, err):
            if self._closed or self.active_id != conv_id:
                return
            if res is not None and res.ok:
                self.presence = (res.data or {}).get("presence", {})
                self._update_header_sub()

        self._bg(lambda: chat_service.presence(conv_id), done)

    def _update_header_sub(self) -> None:
        sub = getattr(self, "header_sub", None)
        if sub is None:
            return
        parts = []
        if self.typing_users:
            names = [self._user_name(uid) for uid in
                     list(self.typing_users)[:3]]
            parts.append(T("chat.typing", who=", ".join(names)))
        for uid, p in self.presence.items():
            if p.get("online"):
                parts.append(T("chat.presence.online"))
                break
        sub.configure(text=" · ".join(parts))

    def _user_name(self, uid: str) -> str:
        d = self.active_detail or {}
        for m in d.get("members", []):
            if m.get("user_id") == uid:
                return m.get("display_name") or m.get("username") or uid[:6]
        return uid[:6]

    def _update_typing_label(self) -> None:
        now = time.time()
        self.typing_users = {u: exp for u, exp in self.typing_users.items()
                             if exp > now}
        self._update_header_sub()
        if self.typing_users:
            self.window.after(1500, self._update_typing_label)

    def _open_in_connected(self) -> None:
        """WP-Connected-13.3: open this conversation inside Connected.

        Uses the typed navigation contract — Connected re-fetches the
        conversation through chat_service and re-checks membership, so
        a deleted or inaccessible chat surfaces there as an honest
        status, never as a bypass. Reuses a live Connected window.
        """
        cid = self.active_id
        if not cid:
            return
        from core.connected import navigation as connected_nav
        app = self.app or self.window.master
        dest = connected_nav.parse_destination("conversation",
                                               str(cid))
        if dest is None:
            self._set_status(T("connected.nav_unavailable"))
            return
        connected_nav.activate_connected(app, dest)

    # ------------------------------------------------------------ info panel
    def _toggle_info(self, conv_id: str | None = None) -> None:
        panel = getattr(self, "info_panel", None)
        if panel is None:
            return
        if panel.winfo_ismapped():
            self._hide_info_panel()
        else:
            self._show_info_panel()

    def _show_info_panel(self) -> None:
        panel = self.info_panel
        for child in panel.winfo_children():
            child.destroy()
        d = self.active_detail or {}
        ctk.CTkLabel(panel, text=T("chat.info.title"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w", padx=12,
                                                 pady=(12, 6))
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=6, pady=6)
        my_id = self._my_id()
        my_role = d.get("my_role")
        for m in d.get("members", []):
            row = ctk.CTkFrame(scroll, fg_color=PANEL_BG,
                               corner_radius=6, border_width=1,
                               border_color=BORDER_COLOR)
            row.pack(fill="x", pady=2)
            name = m.get("display_name") or m.get("username") or "?"
            ctk.CTkLabel(row, text=f"{name} · {m.get('role')}",
                         font=("Segoe UI", 10),
                         text_color=TEXT_COLOR, anchor="w"
                         ).pack(fill="x", padx=8, pady=4)
            uid = m.get("user_id")
            if my_role in ("owner", "admin") and uid != my_id and \
                    m.get("role") != "owner":
                btns = ctk.CTkFrame(row, fg_color="transparent")
                btns.pack(fill="x", padx=6, pady=(0, 4))
                if my_role == "owner" and m.get("role") == "admin":
                    ctk.CTkButton(
                        btns, text=T("chat.role.member"), width=70,
                        height=20, corner_radius=5, fg_color=ACCENT,
                        hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                        font=("Segoe UI", 8),
                        command=lambda u=uid: self._set_role(u,
                                                               "member")
                    ).pack(side="left", padx=2)
                if m.get("role") == "member" and my_role == "owner":
                    ctk.CTkButton(
                        btns, text=T("chat.role.admin"), width=70,
                        height=20, corner_radius=5, fg_color=ACCENT,
                        hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                        font=("Segoe UI", 8),
                        command=lambda u=uid: self._set_role(u,
                                                               "admin")
                    ).pack(side="left", padx=2)
                if my_role == "owner" or m.get("role") == "member":
                    ctk.CTkButton(
                        btns, text=T("chat.member.remove"), width=70,
                        height=20, corner_radius=5, fg_color="#3A1D22",
                        hover_color="#4A2430", text_color="#FF9B9B",
                        font=("Segoe UI", 8),
                        command=lambda u=uid: self._remove_member(u)
                    ).pack(side="left", padx=2)
        # actions
        acts = ctk.CTkFrame(panel, fg_color="transparent")
        acts.pack(fill="x", padx=10, pady=8)
        cid = self.active_id
        if my_role in ("owner", "admin"):
            ctk.CTkButton(
                acts, text=T("chat.member.add"), width=110, height=26,
                corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 9),
                command=self._add_member_dialog
            ).pack(fill="x", pady=2)
        if my_role == "owner":
            ctk.CTkButton(
                acts, text=T("chat.group.rename"), width=110, height=26,
                corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 9),
                command=self._rename_dialog
            ).pack(fill="x", pady=2)
            ctk.CTkButton(
                acts, text=T("chat.group.transfer"), width=110,
                height=26, corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 9),
                command=self._transfer_dialog
            ).pack(fill="x", pady=2)
            ctk.CTkButton(
                acts, text=T("chat.group.close"), width=110, height=26,
                corner_radius=6, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 9),
                command=lambda: self._confirm_action(
                    T("chat.group.close.q"),
                    lambda: self._bg(chat_service.close, cid))
            ).pack(fill="x", pady=2)
        ctk.CTkButton(
            acts, text=T("chat.group.leave"), width=110, height=26,
            corner_radius=6, fg_color="#3A1D22", hover_color="#4A2430",
            text_color="#FF9B9B", font=("Segoe UI", 9),
            command=lambda: self._confirm_action(
                T("chat.group.leave.q"),
                lambda: self._leave_group(cid))
        ).pack(fill="x", pady=2)
        if d.get("type") == "direct":
            other = d.get("other_user") or {}
            ctk.CTkButton(
                acts, text=T("chat.block.user"), width=110, height=26,
                corner_radius=6, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 9),
                command=lambda: self._block_user(other.get("id"),
                                                 other.get("username"))
            ).pack(fill="x", pady=2)
        panel.pack(side="right", fill="y", padx=(0, 0))

    def _hide_info_panel(self) -> None:
        try:
            self.info_panel.pack_forget()
        except Exception:
            pass

    # ------------------------------------------------------------ actions
    def _send_current(self) -> None:
        cid = self.active_id
        text = self.composer.get("1.0", "end").strip()
        if not cid or not text:
            return
        from core import text_limits
        check = text_limits.validate_text(text, "chat_message")
        if not check.ok:
            messagebox.showwarning(T("chat.err.title"), check.message)
            return
        # Explicit MarwanAI invocation — local generation, then the
        # answer is posted as a normal (AI-flagged) chat message.
        from core.connected import chat_ai
        is_ai, prompt = chat_ai.strip_mention(text)
        if is_ai:
            self.composer.delete("1.0", "end")
            self._clear_reply()
            self._ask_ai(cid, prompt)
            return
        reply_id = (self.reply_to or {}).get("id")
        self.composer.delete("1.0", "end")
        self._clear_reply()

        def done(res, err):
            if self._closed:
                return
            if res is not None and res.ok:
                # Succes → alleen DEZE actie afronden; een late response
                # van A mag de pending-status van een andere actie B
                # nooit wissen (V2-B). Een volgende identieke tekst is
                # een NIEUWE actie (nieuwe sleutel).
                self._send_pending.pop((cid, text), None)
                # SSE will deliver to other members; append own echo.
                msg = (res.data or {}).get("message")
                if msg:
                    self._append_message(msg, scroll=True)
                    self._mark_read_active()
            else:
                # Onzekere uitkomst (timeout/offline/backend-fout):
                # bewaar de sleutel zodat een resend van exact dezelfde
                # inhoud in exact deze conversatie de backend-dedup
                # activeert i.p.v. te dupliceren (C2-2). Per-actie
                # mapping: een falende B overschrijft nooit pending-A (V2-B).
                pend = self._send_pending
                if len(pend) >= 64:  # bounded: oudste entriesoprui
                    pend.pop(next(iter(pend)))
                pend[(cid, text)] = key
                messagebox.showerror(T("chat.err.title"),
                                     self._err(res, T("chat.err.send")))

        key = self._send_key_for(cid, text)
        self._bg(lambda: chat_service.send(
            cid, text, reply_to_id=reply_id, client_key=key), done)

    def _send_key_for(self, cid: str, text: str) -> str:
        """Één client_key per logische verzendactie (C2-2).

        Hergebruikt de sleutel van een eerdere MISLUKTE actie met
        identieke (conversatie, inhoud); een geslaagde of gewijzigde
        actie krijgt een nieuwe sleutel — de backend dedupliceert op
        (conversation_id, sender_user_id, client_key). De pending-map
        is per (cid, text), dus parallelle acties stigeren elkaar niet.
        """
        pend = getattr(self, "_send_pending", None)
        if isinstance(pend, dict):
            key = pend.get((cid, text))
            if key:
                return key
        return uuid.uuid4().hex

    # ------------------------------------------------------- MarwanAI
    def _insert_ai_mention(self) -> None:
        try:
            self.composer.insert("end", "@MarwanAI ")
            self.composer.focus_set()
        except Exception:
            pass

    def _cancel_ai(self) -> None:
        if self._ai_cancel is not None:
            self._ai_cancel.set()

    def _ai_busy_ui(self, on: bool, status: str = "") -> None:
        try:
            if on:
                self.ai_cancel_btn.pack(side="right", padx=(0, 6))
            else:
                self.ai_cancel_btn.pack_forget()
            self.ai_status_lbl.configure(text=status)
            self.ai_status_lbl.pack(anchor="e", padx=10)
        except Exception:
            pass

    def _ask_ai(self, cid: str, prompt: str) -> None:
        """Generate a MarwanAI answer locally, then post it flagged."""
        from core.connected import chat_ai
        if self._ai_cancel is not None and \
                not self._ai_cancel.is_set():
            # One AI request at a time per window.
            self._set_status(T("chat.ai.busy"))
            return
        cancel = threading.Event()
        self._ai_cancel = cancel
        self._ai_busy_ui(True, T("chat.ai.thinking"))

        def work():
            try:
                ok, message, model = chat_ai.ai_status()
                if not ok:
                    _post(self.window, self._ai_failed,
                          T("chat.ai.unavailable", reason=message))
                    return
                # Context: only messages of THIS conversation, which the
                # backend already authorized for this user.
                ctx_res = chat_service.messages(cid, limit=30)
                history_msgs = []
                if ctx_res.ok and isinstance(ctx_res.data, dict):
                    history_msgs = ctx_res.data.get("items", [])
                history = chat_ai.chat_history_from_messages(
                    history_msgs, self._my_id())
                answer = chat_ai.generate_full(
                    prompt, history, model=model,
                    cancel_event=cancel)
                if cancel.is_set():
                    _post(self.window, self._ai_done, cancelled=True)
                    return
                if not answer:
                    _post(self.window, self._ai_failed, T("chat.ai.empty"))
                    return
                res = chat_service.send(
                    cid, answer, ai_response=True, ai_model=model)
                def _posted(r):
                    if self._closed or self.active_id != cid:
                        return
                    if r is not None and r.ok:
                        msg = (r.data or {}).get("message")
                        if msg:
                            self._append_message(msg, scroll=True)
                    else:
                        self._set_status(
                            self._err(r, T("chat.err.send")))
                _post(self.window, lambda: _posted(res))
                _post(self.window, self._ai_done, cancelled=False)
            except Exception:
                _post(self.window, self._ai_failed, T("chat.ai.failed"))

        self._bg(work, lambda *_: None)

    def _ai_done(self, cancelled: bool = False) -> None:
        if self._closed:
            return
        self._ai_cancel = None
        self._ai_busy_ui(False)
        if cancelled:
            self._set_status(T("chat.ai.cancelled"))

    def _ai_failed(self, message: str) -> None:
        if self._closed:
            return
        self._ai_cancel = None
        self._ai_busy_ui(False)
        self._set_status(message)

    def _on_enter(self, event) -> str:
        if event.state & 0x1:  # Shift held -> newline
            return "break"
        self._send_current()
        return "break"

    def _on_typing_key(self, _event=None) -> None:
        cid = self.active_id
        if not cid:
            return
        now = time.time()
        if now - self._typing_last_sent > 2.5:
            self._typing_last_sent = now
            self._bg(lambda: chat_service.typing(cid),
                     lambda *_: None)
        # char counter — only meaningful near the 50k limit
        try:
            from core import text_limits
            n = len(self.composer.get("1.0", "end-1c"))
            limit = text_limits.limit_for("chat_message")
            if n > limit - 5000:
                self.char_label.configure(
                    text=T("chat.chars", count=n),
                    text_color=(WARNING if n > limit - 1000
                                else MUTED_COLOR))
            else:
                self.char_label.configure(text="")
        except Exception:
            pass

    def _set_reply(self, m: dict[str, Any]) -> None:
        self.reply_to = m
        self.reply_bar.pack(fill="x")
        s = m.get("sender") or {}
        self.reply_label.configure(
            text=T("chat.reply.to",
                   who=s.get("display_name") or s.get("username")
                   or "?",
                   text=(m.get("content") or "")[:60]))

    def _clear_reply(self) -> None:
        self.reply_to = None
        self.reply_bar.pack_forget()

    def _edit_message(self, m: dict[str, Any]) -> None:
        cid = self.active_id
        new = simpledialog.askstring(
            T("chat.edit.title"), T("chat.edit.msg"),
            initialvalue=m.get("content", ""), parent=self.window)
        if not new or not new.strip():
            return

        def done(res, err):
            if res is not None and res.ok:
                self.open_conversation(cid, keep_position=True)

        self._bg(lambda: chat_service.edit(
            cid, m["id"], new.strip()), done)

    def _delete_message(self, m: dict[str, Any]) -> None:
        cid = self.active_id
        if not messagebox.askyesno(T("chat.delete.q"),
                                   T("chat.delete.msg")):
            return

        def done(res, err):
            if res is not None and res.ok:
                self.open_conversation(cid, keep_position=True)

        self._bg(lambda: chat_service.delete(cid, m["id"]), done)

    def _toggle_reaction(self, mid: str, emoji: str,
                         already_mine: bool) -> None:
        def done(res, err):
            if res is not None and res.ok:
                # refresh reactions for this message via history reload
                cid = self.active_id
                if cid:
                    self.open_conversation(cid, keep_position=True)

        self._bg(lambda: chat_service.react(
            mid, emoji, remove=already_mine), done)

    def _mark_read_active(self) -> None:
        cid = self.active_id
        if not cid:
            return
        latest = self.message_order[-1] if self.message_order else None
        seq = None
        if latest:
            seq = (self.messages.get(latest) or {}).get("seq")
        self._bg(lambda: chat_service.mark_read(cid, seq),
                 lambda *_: self.refresh_conversations(silent=True))

    def _mark_unread(self, cid: str) -> None:
        self._bg(lambda: chat_service.mark_unread(cid),
                 lambda *_: self.refresh_conversations(silent=True))

    def _toggle_pref(self, cid: str, key: str, value: bool) -> None:
        self._bg(lambda: chat_service.prefs(cid, **{key: value}),
                 lambda *_: self.refresh_conversations(silent=True))

    def _leave_group(self, cid: str) -> None:
        def done(res, err):
            if res is not None and res.ok:
                if self.active_id == cid:
                    self.active_id = None
                    self._render_empty_pane()
                    self._hide_info_panel()
                self.refresh_conversations()
            else:
                messagebox.showerror(T("chat.err.title"),
                                     self._err(res, T("chat.err.leave")))
        self._bg(lambda: chat_service.leave(cid), done)

    # ------------------------------------------------------------ dialogs
    def _new_conversation_dialog(self) -> None:
        dlg = open_dialog(self.window, title=T("chat.new.title"),
                          geometry="380x300", modal=True,
                          escape_closes=True, resizable=True)
        dlg.configure(fg_color=BG)
        ctk.CTkLabel(dlg, text=T("chat.new.dm"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w", padx=16,
                                                 pady=(14, 4))
        dm_var = ctk.StringVar()
        ctk.CTkEntry(dlg, textvariable=dm_var, width=340,
                     placeholder_text=T("chat.new.dm.hint"),
                     fg_color=PANEL_BG, border_color=BORDER_COLOR,
                     text_color=TEXT_COLOR).pack(padx=16, pady=4)
        ctk.CTkLabel(dlg, text=T("chat.new.group"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w", padx=16,
                                                 pady=(12, 4))
        gt_var = ctk.StringVar()
        ctk.CTkEntry(dlg, textvariable=gt_var, width=340,
                     placeholder_text=T("chat.new.group.title"),
                     fg_color=PANEL_BG, border_color=BORDER_COLOR,
                     text_color=TEXT_COLOR).pack(padx=16, pady=4)
        gm_var = ctk.StringVar()
        ctk.CTkEntry(dlg, textvariable=gm_var, width=340,
                     placeholder_text=T("chat.new.group.members"),
                     fg_color=PANEL_BG, border_color=BORDER_COLOR,
                     text_color=TEXT_COLOR).pack(padx=16, pady=4)

        def create_dm():
            ref = dm_var.get().strip()
            if not ref:
                return
            dlg.destroy()

            def done(res, err):
                if res is not None and res.ok:
                    conv = (res.data or {}).get("conversation", {})
                    self.refresh_conversations()
                    if conv.get("id"):
                        self.open_conversation(conv["id"])
                else:
                    messagebox.showerror(T("chat.err.title"),
                                         self._err(res,
                                                   T("chat.err.create")))
            self._bg(lambda: chat_service.create_direct(ref), done)

        def create_group():
            title = gt_var.get().strip()
            members = [m.strip() for m in
                       gm_var.get().replace(";", ",").split(",")
                       if m.strip()]
            if not title or not members:
                return
            dlg.destroy()

            def done(res, err):
                if res is not None and res.ok:
                    conv = (res.data or {}).get("conversation", {})
                    self.refresh_conversations()
                    if conv.get("id"):
                        self.open_conversation(conv["id"])
                else:
                    messagebox.showerror(T("chat.err.title"),
                                         self._err(res,
                                                   T("chat.err.create")))
            self._bg(lambda: chat_service.create_group(title, members),
                     done)

        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=14)
        ctk.CTkButton(btns, text=T("chat.new.dm.btn"), width=150,
                      height=30, corner_radius=6, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                      font=("Segoe UI", 10),
                      command=create_dm).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text=T("chat.new.group.btn"), width=150,
                      height=30, corner_radius=6, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                      font=("Segoe UI", 10),
                      command=create_group).pack(side="left")

    def _search_messages(self) -> None:
        q = self.search_var.get().strip()
        if len(q) < 2:
            return

        def done(res, err):
            if self._closed:
                return
            if res is not None and res.ok:
                items = (res.data or {}).get("items", [])
                if not items:
                    messagebox.showinfo(T("chat.search.title"),
                                        T("chat.search.none"))
                    return
                dlg = open_dialog(self.window, title=T("chat.search.title"),
                                  geometry="520x380", modal=False,
                                  escape_closes=True, resizable=True)
                dlg.configure(fg_color=BG)
                scroll = ctk.CTkScrollableFrame(dlg, fg_color="transparent")
                scroll.pack(fill="both", expand=True, padx=10, pady=10)
                for it in items[:50]:
                    row = ctk.CTkFrame(scroll, fg_color=CARD_BG,
                                       corner_radius=6,
                                       border_width=1,
                                       border_color=BORDER_COLOR)
                    row.pack(fill="x", pady=2)
                    ctk.CTkLabel(
                        row, text=it.get("snippet", ""),
                        font=("Segoe UI", 10), text_color=TEXT_COLOR,
                        anchor="w", wraplength=460, justify="left"
                    ).pack(fill="x", padx=10, pady=(6, 0))
                    ctk.CTkLabel(
                        row,
                        text=f"{it.get('conversation_title') or it.get('conversation_type')} · "
                             f"{(it.get('sender') or {}).get('display_name') or ''} · "
                             f"{_fmt_day(it.get('created_at'))}",
                        font=("Segoe UI", 8), text_color=MUTED_COLOR,
                        anchor="w").pack(fill="x", padx=10,
                                         pady=(0, 6))
                    row.bind("<Button-1>", lambda _e, cid=it[
                        "conversation_id"]: (dlg.destroy(),
                                             self.open_conversation(cid)))
            else:
                messagebox.showerror(T("chat.err.title"),
                                     self._err(res, T("chat.err.search")))

        self._bg(lambda: chat_service.search(q), done)

    def _add_member_dialog(self) -> None:
        cid = self.active_id
        ref = simpledialog.askstring(
            T("chat.member.add"), T("chat.member.add.hint"),
            parent=self.window)
        if not ref or not ref.strip():
            return

        def done(res, err):
            if res is not None and res.ok:
                self.open_conversation(cid, keep_position=True)
            else:
                messagebox.showerror(T("chat.err.title"),
                                     self._err(res, T("chat.err.member")))

        self._bg(lambda: chat_service.member_add(cid, ref.strip()), done)

    def _remove_member(self, uid: str) -> None:
        cid = self.active_id
        self._bg(lambda: chat_service.member_remove(cid, uid),
                 lambda *_: self.open_conversation(
                     cid, keep_position=True))

    def _set_role(self, uid: str, role: str) -> None:
        cid = self.active_id
        self._bg(lambda: chat_service.member_role(cid, uid, role),
                 lambda *_: self.open_conversation(
                     cid, keep_position=True))

    def _rename_dialog(self) -> None:
        cid = self.active_id
        d = self.active_detail or {}
        title = simpledialog.askstring(
            T("chat.group.rename"), T("chat.group.rename.hint"),
            initialvalue=d.get("title", ""), parent=self.window)
        if not title or not title.strip():
            return
        self._bg(lambda: chat_service.rename(cid, title.strip()),
                 lambda *_: self.open_conversation(
                     cid, keep_position=True))

    def _transfer_dialog(self) -> None:
        cid = self.active_id
        ref = simpledialog.askstring(
            T("chat.group.transfer"), T("chat.group.transfer.hint"),
            parent=self.window)
        if not ref or not ref.strip():
            return
        self._bg(lambda: chat_service.transfer(cid, ref.strip()),
                 lambda *_: self.open_conversation(
                     cid, keep_position=True))

    def _block_user(self, uid: str | None, username: str | None) -> None:
        if not uid:
            return
        if not messagebox.askyesno(T("chat.block.q"),
                                   T("chat.block.msg",
                                     who=username or uid[:8])):
            return

        def done(res, err):
            if res is not None and res.ok:
                messagebox.showinfo(T("chat.block.done"),
                                    T("chat.block.done.msg"))

        self._bg(lambda: chat_service.block(uid), done)

    def _confirm_action(self, msg: str, fn) -> None:
        if messagebox.askyesno(T("chat.confirm"), msg):
            fn()
