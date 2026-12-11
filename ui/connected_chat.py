"""Connected conversation surface (WP-Connected-13.1).

Owns the entire Conversations tab of the Connected shell: the
conversation list, the message pane (bounded history with cursor
pagination), the composer (reply, reactions, edit/delete, share-ref
doc cards), typing/presence indicators and the group info panel.

Every network call goes through ``core.connected.chat`` via the host
controller's ``_bg`` worker — no raw HTTP, no duplicated business
logic. The standalone ``ui/chat_window.py`` remains the reference
implementation; this module reuses the same ChatService contracts.

Deferred by owner decision D2: blocks, reports, chat settings and the
AI mention are intentionally NOT implemented here.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

import customtkinter as ctk
from tkinter import messagebox, simpledialog

from core.connected.chat import chat_service
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import clear_window_content
from ui.connected_common import (
    ACCENT, ACCENT_HOVER, BG, BORDER, CARD, CONV_FILTERS, MAX_RENDERED,
    MUTED, OWN_BUBBLE, PAGE_SIZE, PANEL, REACTIONS, T, TYPING_TTL, TEXT,
    WARNING, _conv_display_title, _conv_unread, _filter_conversations,
    _fmt_time, _is_own_message, _items_list, _member_permissions,
    _members_list, _message_actions, _message_sender_id,
    _parse_member_refs, _post, _reaction_is_mine, _sender_name,
    _typing_prune)
from ui.design import DANGER

logger = get_logger("ConnectedChat")


class ConversationPane:
    """Conversations-tab UI + interaction state for one shell window.

    ``host`` is the ``ui.connected_window._Controller`` — the pane uses
    its ``_bg``/``_set_status``/``_err``/``_closed`` plumbing and its
    ``_active_conv``/``_convs`` data so badges and deep links keep
    working. All Tk widgets live under ``host.content``.
    """

    def __init__(self, host: Any) -> None:
        self.h = host
        # ---- message store (bounded, insertion-ordered) ----
        self.messages: dict[str, dict] = {}
        self.message_order: list[str] = []
        self.rendered: list[str] = []
        self.next_cursor: str | None = None
        self.has_more = True
        self.conv_id: str | None = None
        self.active_detail: dict | None = None
        self.reply_to: dict | None = None
        self.typing_users: dict[str, float] = {}
        self.presence: dict = {}
        self._typing_last_sent = 0.0
        self._send_pending: dict = {}
        self._load_seq = 0
        self._members_cache: list | None = None
        # ---- widgets (rebuilt per tab visit) ----
        self.conv_list = None
        self.chat_pane = None
        self.msg_scroll = None
        self.msg_inner = None
        self.header_title = None
        self.header_sub = None
        self._header_base = ""
        self.composer = None
        self.msg_input = None
        self.reply_bar = None
        self.reply_label = None
        self.info_panel = None
        self.conv_search_var = None
        self.conv_search_entry = None
        self._conv_filter = "all"
        self._filter_buttons: dict[str, Any] = {}
        self._built = False

    # ============================================================ build
    def build(self) -> None:
        """(Re)build the whole Conversations tab inside host.content."""
        h = self.h
        body = ctk.CTkFrame(h.content, fg_color="transparent")
        body.pack(fill="both", expand=True)

        side = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=12,
                            width=250)
        side.pack(side="left", fill="y", padx=(0, 12))
        side.pack_propagate(False)
        ctk.CTkLabel(side, text=T("connected.chats_header"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=12,
                                          pady=(12, 6))
        ctk.CTkButton(side, text=T("connected.new_short"), width=90,
                      height=26, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER,
                      command=h._new_conversation_dialog
                      ).pack(anchor="w", padx=12, pady=(0, 8))
        # Colleague discovery (org-scoped, privacy-filtered server-side)
        disc = ctk.CTkFrame(side, fg_color="transparent")
        disc.pack(fill="x", padx=8, pady=(0, 4))
        h.colleague_entry = ctk.CTkEntry(
            disc, placeholder_text=T("connected.search_colleague"),
            fg_color=CARD, border_color=BORDER, height=28,
            font=("Segoe UI", 10))
        h.colleague_entry.pack(fill="x")
        h.colleague_entry.bind("<Return>",
                               lambda e: h._search_colleagues())
        h.colleague_results = ctk.CTkFrame(side, fg_color="transparent")
        h.colleague_results.pack(fill="x", padx=4)

        # Conversation search + type filters (WP-Connected-13.4).
        # Client-side over the full loaded list — no server endpoint.
        self.conv_search_var = ctk.StringVar()
        self.conv_search_var.trace_add(
            "write", lambda *_: self.render_list())
        srow = ctk.CTkFrame(side, fg_color="transparent")
        srow.pack(fill="x", padx=8, pady=(2, 4))
        self.conv_search_entry = ctk.CTkEntry(
            srow, textvariable=self.conv_search_var,
            placeholder_text=T("chat.search.placeholder"),
            fg_color=CARD, border_color=BORDER, height=28,
            font=("Segoe UI", 10))
        self.conv_search_entry.pack(side="left", fill="x",
                                    expand=True)
        self.conv_search_entry.bind(
            "<Escape>", lambda e: self._clear_conv_search())
        from core import text_limits
        text_limits.guard_paste(self.conv_search_entry, "search")
        ctk.CTkButton(
            srow, text="✕", width=26, height=26,
            fg_color="transparent", hover_color=CARD,
            text_color=MUTED, font=("Segoe UI", 10),
            command=self._clear_conv_search
            ).pack(side="left", padx=(4, 0))

        frow = ctk.CTkFrame(side, fg_color="transparent")
        frow.pack(fill="x", padx=8, pady=(0, 4))
        self._conv_filter = "all"
        self._filter_buttons: dict[str, Any] = {}
        for key in CONV_FILTERS:
            b = ctk.CTkButton(
                frow, text=T(f"connected.conv_filter_{key}"),
                height=22, fg_color=ACCENT if key == "all" else
                "transparent",
                text_color="#FFFFFF" if key == "all" else MUTED,
                hover_color=CARD, font=("Segoe UI", 9),
                command=lambda k=key: self._set_conv_filter(k))
            b.pack(side="left", padx=(0, 4))
            self._filter_buttons[key] = b

        self.conv_list = ctk.CTkScrollableFrame(side,
                                                fg_color="transparent")
        self.conv_list.pack(fill="both", expand=True, padx=6)
        self.render_list()

        self.chat_pane = ctk.CTkFrame(body, fg_color=PANEL,
                                      corner_radius=12)
        self.chat_pane.pack(side="left", fill="both", expand=True)

        self.info_panel = ctk.CTkFrame(body, fg_color=PANEL,
                                       corner_radius=12, width=250)
        self.info_panel.pack_propagate(False)
        self._built = True
        if self.conv_id:
            self._render_chat_shell()
            if self.active_detail:
                self._render_header()
            self._render_messages(initial=True)
        else:
            self._render_chat_empty()

    # ======================================================== conv list
    def render_list(self) -> None:
        if self.conv_list is None or self.h._closed:
            return
        try:
            if not self.conv_list.winfo_exists():
                return
        except Exception:
            return
        clear_window_content(self.conv_list)
        query = self.conv_search_var.get() \
            if getattr(self, "conv_search_var", None) is not None else ""
        convs = _filter_conversations(
            self.h._convs, query,
            getattr(self, "_conv_filter", "all"))
        for c in convs:
            cid = c.get("id")
            title = _conv_display_title(c)
            unread = _conv_unread(c)
            active = self.h._active_conv and \
                self.h._active_conv.get("id") == cid
            label = f"● {title}" if active else title
            if unread:
                label += f"  •{unread}"
            ctk.CTkButton(
                self.conv_list, text=label, anchor="w", height=32,
                fg_color=ACCENT if active else "transparent",
                text_color="#FFFFFF" if active else TEXT,
                hover_color=CARD,
                command=lambda i=cid: self.h._open_conv(i)
                ).pack(fill="x", pady=1)
        if not self.h._convs:
            ctk.CTkLabel(self.conv_list,
                         text=T("connected.no_chats_yet"),
                         text_color=MUTED, font=("Segoe UI", 10),
                         wraplength=210, justify="left"
                         ).pack(anchor="w", pady=8)
        elif not convs:
            ctk.CTkLabel(self.conv_list,
                         text=T("connected.conv_no_results"),
                         text_color=MUTED, font=("Segoe UI", 10),
                         wraplength=210, justify="left"
                         ).pack(anchor="w", pady=8)

    # --------------------------------------------------- search/filter --
    def _clear_conv_search(self) -> None:
        if getattr(self, "conv_search_var", None) is not None:
            self.conv_search_var.set("")

    def _set_conv_filter(self, key: str) -> None:
        if key not in CONV_FILTERS:
            return
        self._conv_filter = key
        for k, b in getattr(self, "_filter_buttons", {}).items():
            on = k == key
            try:
                b.configure(fg_color=ACCENT if on else "transparent",
                            text_color="#FFFFFF" if on else MUTED)
            except Exception:
                pass
        self.render_list()

    # ======================================================= open chat
    def open_conversation(self, conv_id: str) -> None:
        """Fetch detail + first history page; render the chat shell."""
        self._load_seq += 1
        seq = self._load_seq
        self.conv_id = conv_id
        self.h._active_conv = {"id": conv_id}
        self.messages.clear()
        self.message_order.clear()
        self.rendered.clear()
        self.next_cursor = None
        self.has_more = True
        self.reply_to = None
        self.typing_users.clear()
        self.presence.clear()
        self.active_detail = None
        self._members_cache = None
        self.render_list()
        self._render_chat_shell()

        def detail_done(res):
            if self.h._closed or seq != self._load_seq or \
                    self.conv_id != conv_id:
                return
            if getattr(res, "ok", False):
                data = res.data or {}
                conv = data.get("conversation", data) \
                    if isinstance(data, dict) else data
                if isinstance(conv, dict):
                    self.active_detail = conv
                    self.h._active_conv = conv
                    self._render_header()
                    if conv.get("type") == "direct":
                        self._load_presence(conv_id)
            self._load_history_page(seq)

        self.h._bg(lambda: chat_service.conversation(conv_id),
                   detail_done)

    def _load_history_page(self, seq: int | None = None) -> None:
        cid = self.conv_id
        if not cid or self.h._closed:
            return
        seq = self._load_seq if seq is None else seq
        before = self.next_cursor

        def done(res):
            if self.h._closed or seq != self._load_seq or \
                    self.conv_id != cid:
                return
            if getattr(res, "ok", False):
                data = res.data or {}
                items = _items_list(data)
                # Backend contract: items ascending by seq; next_cursor
                # is the oldest seq of THIS page (None when exhausted).
                if isinstance(data, dict):
                    self.has_more = bool(data.get("has_more"))
                    if "next_cursor" in data:
                        # Backend sends explicit null when exhausted.
                        cur = data.get("next_cursor")
                        self.next_cursor = str(cur) if cur else None
                    else:
                        self.next_cursor = str(items[0].get("seq")) \
                            if items and isinstance(items[0], dict) \
                            and items[0].get("seq") is not None \
                            else None
                else:
                    self.has_more = False
                    self.next_cursor = None
                for m in items:  # ascending — _ordered_ids sorts anyway
                    if isinstance(m, dict):
                        self._store_message(m)
                self._render_messages(initial=True)
                if before is None:
                    self._mark_read_active()
                else:
                    # "Load earlier" prepends history — restore the
                    # viewport instead of jumping to the newest msg.
                    rs = getattr(self, "_scroll_restore", None)
                    self._scroll_restore = None
                    if rs:
                        try:
                            self.msg_scroll._parent_canvas.yview(*rs)
                        except Exception:
                            pass
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.chat_load_failed")))

        self.h._bg(lambda: chat_service.messages(
            cid, before=int(before) if before else None,
            limit=PAGE_SIZE), done)

    def reload_active(self) -> None:
        """Refetch the latest page after mutations (edit/delete/
        reaction/member changes) — mirrors chat_window's reload."""
        cid = self.conv_id
        if not cid:
            return
        self._load_seq += 1
        seq = self._load_seq
        self.next_cursor = None
        self.has_more = True
        self._load_history_page(seq)

    def _ordered_ids(self) -> list[str]:
        """Message ids sorted by backend seq — authoritative ordering
        regardless of whether history pages or SSE events arrived."""
        return sorted(
            self.message_order,
            key=lambda mid: (self.messages.get(mid) or {}).get("seq")
            or 0)

    def _store_message(self, m: dict) -> None:
        mid = m.get("id")
        if not mid or mid in self.messages:
            return
        self.messages[mid] = m
        self.message_order.append(mid)
        while len(self.message_order) > 2000:
            old = self.message_order.pop(0)
            self.messages.pop(old, None)

    # ========================================================== render
    def _render_chat_empty(self) -> None:
        if self.chat_pane is None:
            return
        clear_window_content(self.chat_pane)
        ctk.CTkLabel(self.chat_pane, text=T("connected.choose_chat"),
                     font=("Segoe UI", 13), text_color=MUTED
                     ).pack(expand=True)
        if self.info_panel is not None:
            self.info_panel.pack_forget()

    def _render_chat_shell(self) -> None:
        """Header + scroll + composer (+ reply bar), rebuilt per open."""
        pane = self.chat_pane
        if pane is None:
            return
        clear_window_content(pane)

        head = ctk.CTkFrame(pane, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(12, 2))
        titles = ctk.CTkFrame(head, fg_color="transparent")
        titles.pack(side="left", fill="x", expand=True)
        conv = self.h._active_conv or {}
        self.header_title = ctk.CTkLabel(
            titles, text=_conv_display_title(conv),
            font=("Segoe UI", 14, "bold"), text_color=TEXT, anchor="w")
        self.header_title.pack(anchor="w")
        self.header_sub = ctk.CTkLabel(
            titles, text="", font=("Segoe UI", 10),
            text_color=MUTED, anchor="w")
        self.header_sub.pack(anchor="w")
        self._header_base = ""
        ctk.CTkButton(head, text=T("connected.chat_info_toggle"),
                      width=70, height=26, fg_color="transparent",
                      text_color=TEXT, border_width=1, border_color=BORDER,
                      font=("Segoe UI", 10),
                      command=self._toggle_info
                      ).pack(side="right")

        self.msg_scroll = ctk.CTkScrollableFrame(
            pane, fg_color="transparent")
        self.msg_scroll.pack(fill="both", expand=True, padx=10)
        self.msg_inner = ctk.CTkFrame(self.msg_scroll,
                                      fg_color="transparent")
        self.msg_inner.pack(fill="x")

        composer = ctk.CTkFrame(pane, fg_color="transparent")
        composer.pack(fill="x", padx=12, pady=(0, 12))
        self.reply_bar = ctk.CTkFrame(composer, fg_color=CARD,
                                      corner_radius=8)
        self.reply_label = ctk.CTkLabel(
            self.reply_bar, text="", font=("Segoe UI", 9),
            text_color=MUTED, anchor="w")
        self.reply_label.pack(fill="x", padx=10, pady=(4, 0))
        row = ctk.CTkFrame(composer, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        self.msg_input = ctk.CTkTextbox(
            row, height=64, fg_color=CARD, border_color=BORDER,
            border_width=1, font=("Segoe UI", 11), wrap="word")
        self.msg_input.pack(side="left", fill="both", expand=True,
                            padx=(0, 8))
        self.msg_input.bind("<Return>", self._on_enter)
        self.msg_input.bind("<KeyRelease>", self._on_typing_key)
        from core import text_limits
        text_limits.guard_paste(self.msg_input, "chat_message")
        # Fresh composer: a reply picked before a tab rebuild must not
        # silently attach to the next send.
        self.reply_to = None
        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="right", fill="y")
        ctk.CTkButton(btns, text="📎", width=40, height=40,
                      fg_color=CARD, hover_color="transparent",
                      text_color=TEXT, font=("Segoe UI", 14),
                      command=self.h._share_doc_dialog
                      ).pack(pady=(0, 6))
        ctk.CTkButton(btns, text=T("connected.send"), width=90,
                      height=40, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER,
                      command=self._send_current
                      ).pack()
        self._update_header_sub()

    def _render_messages(self, initial: bool = False) -> None:
        inner = self.msg_inner
        if inner is None or self.h._closed:
            return
        if initial:
            clear_window_content(inner)
            if self.has_more:
                ctk.CTkButton(
                    inner, text=T("connected.chat_load_earlier"),
                    width=140, height=26, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, font=("Segoe UI", 10),
                    command=self._load_earlier).pack(pady=4)
            ids = self._ordered_ids()[-MAX_RENDERED:]
            self.rendered = list(ids)
            for mid in ids:
                self._bubble(inner, self.messages[mid])
            self._scroll_bottom()
            return
        # incremental: append only new tail messages, seq-ordered
        for mid in self._ordered_ids()[-MAX_RENDERED:]:
            if mid not in self.rendered and mid in self.messages:
                self._bubble(inner, self.messages[mid])
                self.rendered.append(mid)
        while len(self.rendered) > MAX_RENDERED:
            self.rendered.pop(0)

    def _scroll_bottom(self) -> None:
        try:
            self.msg_scroll.update_idletasks()
            self.msg_scroll._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _load_earlier(self) -> None:
        if not self.has_more or not self.next_cursor:
            return
        try:
            self._scroll_restore = \
                self.msg_scroll._parent_canvas.yview()
        except Exception:
            self._scroll_restore = None
        self._load_history_page()

    def append_message(self, m: dict) -> None:
        """Public: store + render + scroll for one new message
        (send echo, share-ref echo, SSE message.created)."""
        self._store_message(m)
        self._render_messages()
        self._scroll_bottom()

    # ------------------------------------------------------------ bubbles
    def _bubble(self, parent, m: dict) -> None:
        my_id = self.h._my_id()
        own = _is_own_message(m, my_id)
        system = m.get("type") == "system" or bool(m.get("deleted"))
        bubble = ctk.CTkFrame(parent, fg_color=OWN_BUBBLE if own
                              else CARD, corner_radius=10)
        bubble.pack(fill="x", pady=3, padx=(0, 60) if own else (60, 0))

        head = ctk.CTkFrame(bubble, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=(8, 0))
        sender = T("connected.you") if own else _sender_name(m)
        ctk.CTkLabel(head, text=sender,
                     font=("Segoe UI", 10, "bold"),
                     text_color="#9DB9FF" if own else ACCENT
                     ).pack(side="left")
        ctk.CTkLabel(head, text=_fmt_time(m.get("created_at")),
                     font=("Segoe UI", 9),
                     text_color=MUTED).pack(side="right")

        # reply quote
        reply = m.get("reply_to")
        if isinstance(reply, dict) and reply:
            rtxt = (T("connected.msg_deleted") if reply.get("deleted")
                    else str(reply.get("content") or "")[:80])
            who = (reply.get("sender") or {})
            who = who.get("display_name") or who.get("username") or "?"
            ctk.CTkLabel(
                bubble, text=T("connected.chat_reply_to",
                               who=who, text=rtxt),
                font=("Segoe UI", 9, "italic"), text_color=MUTED,
                anchor="w", wraplength=620, justify="left"
                ).pack(fill="x", padx=10, pady=(4, 0))

        share_ref = m.get("share_ref")
        if isinstance(share_ref, dict) and share_ref.get("doc_id"):
            self.h._render_doc_card(bubble, share_ref)
        elif m.get("deleted"):
            ctk.CTkLabel(bubble, text=T("connected.msg_deleted"),
                         font=("Segoe UI", 10, "italic"),
                         text_color=MUTED, anchor="w",
                         wraplength=620, justify="left"
                         ).pack(fill="x", padx=10, pady=(2, 8))
        else:
            text = m.get("content") or ""
            if m.get("edited"):
                text += f"  · {T('connected.msg_edited')}"
            ctk.CTkLabel(bubble, text=text,
                         font=("Segoe UI", 11), text_color=TEXT,
                         anchor="w", wraplength=620, justify="left"
                         ).pack(fill="x", padx=10, pady=(2, 8))

        # meta row: receipts + reaction chips
        meta = ctk.CTkFrame(bubble, fg_color="transparent")
        meta.pack(fill="x", padx=8, pady=(0, 4))
        if m.get("read_by_peer"):
            ctk.CTkLabel(meta, text="✓✓", font=("Segoe UI", 8),
                         text_color="#7BE0A3").pack(side="left")
        elif m.get("read_count") is not None:
            ctk.CTkLabel(meta, text=f"✓{m.get('read_count')}",
                         font=("Segoe UI", 8),
                         text_color=MUTED).pack(side="left")
        for r in m.get("reactions") or []:
            if not isinstance(r, dict):
                continue
            emoji = r.get("emoji")
            if not emoji:
                continue
            mine = _reaction_is_mine(r, my_id)
            ctk.CTkButton(
                meta, text=f"{emoji} {r.get('count', 0)}", width=52,
                height=20, corner_radius=10,
                fg_color=ACCENT if mine else CARD,
                hover_color=ACCENT_HOVER, text_color=TEXT,
                font=("Segoe UI", 9),
                command=lambda mid=m.get("id"), e=emoji,
                rm=mine: self._toggle_reaction(mid, e, rm)
                ).pack(side="left", padx=(6, 0), pady=2)

        # action row
        acts = _message_actions(m, my_id)
        if acts["reply"] or acts["react"] or acts["edit"] \
                or acts["delete"]:
            row = ctk.CTkFrame(bubble, fg_color="transparent")
            row.pack(fill="x", padx=8, pady=(0, 4))
            if acts["reply"]:
                ctk.CTkButton(
                    row, text=T("connected.act_reply"), width=56,
                    height=18, corner_radius=8, fg_color="transparent",
                    hover_color=BORDER, text_color=MUTED,
                    font=("Segoe UI", 8),
                    command=lambda mm=m: self._set_reply(mm)
                    ).pack(side="left")
            if acts["react"]:
                for emoji in REACTIONS:
                    ctk.CTkButton(
                        row, text=emoji, width=30, height=18,
                        corner_radius=8, fg_color="transparent",
                        hover_color=BORDER, text_color=TEXT,
                        font=("Segoe UI", 9),
                        command=lambda mid=m.get("id"), e=emoji:
                        self._toggle_reaction(mid, e, False)
                        ).pack(side="left", padx=(2, 0))
            if acts["edit"]:
                ctk.CTkButton(
                    row, text=T("connected.act_edit"), width=56,
                    height=18, corner_radius=8, fg_color="transparent",
                    hover_color=BORDER, text_color=MUTED,
                    font=("Segoe UI", 8),
                    command=lambda mm=m: self._edit_message(mm)
                    ).pack(side="left", padx=(8, 0))
            if acts["delete"]:
                ctk.CTkButton(
                    row, text=T("connected.act_delete"), width=64,
                    height=18, corner_radius=8, fg_color="transparent",
                    hover_color="#3A1D22", text_color="#FF9B9B",
                    font=("Segoe UI", 8),
                    command=lambda mm=m: self._delete_message(mm)
                    ).pack(side="left", padx=(4, 0))

    # -------------------------------------------------------- composer
    def _on_enter(self, event) -> str:
        if event.state & 0x1:  # Shift -> newline
            return "break"
        self._send_current()
        return "break"

    def _on_typing_key(self, _event=None) -> None:
        cid = self.conv_id
        if not cid or self.h._closed:
            return
        now = time.time()
        if now - self._typing_last_sent > 2.5:
            self._typing_last_sent = now
            self.h._bg(lambda: chat_service.typing(cid),
                       lambda *_: None)

    def _send_key_for(self, cid: str, text: str) -> str:
        """One client_key per logical send action (C2-2): reuse the key
        of a failed identical (conversation, content) action so a
        post-timeout resend hits backend idempotency instead of
        duplicating."""
        key = self._send_pending.get((cid, text))
        if key:
            return key
        return uuid.uuid4().hex

    def _send_current(self) -> None:
        cid = self.conv_id
        text = ""
        try:
            text = self.msg_input.get("1.0", "end-1c").strip()
        except Exception:
            return
        if not cid or not text:
            return
        from core import text_limits
        check = text_limits.validate_text(text, "chat_message")
        if not check.ok:
            self.h._set_status(check.message or
                               T("connected.chat_send_failed"))
            return
        reply_id = (self.reply_to or {}).get("id")
        try:
            self.msg_input.delete("1.0", "end")
        except Exception:
            pass
        self._clear_reply()
        key = self._send_key_for(cid, text)

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self._send_pending.pop((cid, text), None)
                msg = (res.data or {}).get("message")
                if msg:
                    self.append_message(msg)
                    self._mark_read_active()
            else:
                pend = self._send_pending
                if len(pend) >= 64:
                    pend.pop(next(iter(pend)))
                pend[(cid, text)] = key
                self.h._set_status(self.h._err(
                    res, T("connected.chat_send_failed")))

        self.h._bg(lambda: chat_service.send(
            cid, text, reply_to_id=reply_id, client_key=key), done)

    def _set_reply(self, m: dict) -> None:
        self.reply_to = m
        try:
            self.reply_bar.pack(fill="x", pady=(4, 0))
            who = _sender_name(m)
            self.reply_label.configure(
                text=T("connected.chat_reply_to",
                       who=who,
                       text=str(m.get("content") or "")[:60]))
        except Exception:
            pass

    def _clear_reply(self) -> None:
        self.reply_to = None
        try:
            self.reply_bar.pack_forget()
        except Exception:
            pass

    # --------------------------------------------------------- actions
    def _edit_message(self, m: dict) -> None:
        cid = self.conv_id
        if not cid or not m.get("id"):
            return
        new = simpledialog.askstring(
            T("connected.chat_edit_title"), T("connected.chat_edit_body"),
            initialvalue=m.get("content", ""), parent=self.h.window)
        if not new or not new.strip():
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self.reload_active()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.edit(
            cid, m["id"], new.strip()), done)

    def _delete_message(self, m: dict) -> None:
        cid = self.conv_id
        if not cid or not m.get("id"):
            return
        if not messagebox.askyesno(
                T("connected.chat_delete_title"),
                T("connected.chat_delete_body")):
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self.reload_active()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.delete(cid, m["id"]), done)

    def _toggle_reaction(self, mid: str, emoji: str,
                         already_mine: bool) -> None:
        if not mid:
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self.reload_active()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.react(
            mid, emoji, remove=already_mine), done)

    def _mark_read_active(self) -> None:
        cid = self.conv_id
        if not cid or self.h._closed:
            return
        latest = self.message_order[-1] if self.message_order else None
        seq = (self.messages.get(latest) or {}).get("seq") \
            if latest else None

        def done(_res):
            if not self.h._closed:
                self.h._refresh_badges()

        self.h._bg(lambda: chat_service.mark_read(cid, seq), done)

    # ------------------------------------------------- typing/presence
    def _update_header_sub(self) -> None:
        sub = self.header_sub
        if sub is None or self.h._closed:
            return
        parts = []
        if self.typing_users:
            names = [self._user_name(uid)
                     for uid in list(self.typing_users)[:3]]
            parts.append(T("connected.chat_typing",
                           who=", ".join(names)))
        for _uid, p in (self.presence or {}).items():
            if isinstance(p, dict) and p.get("online"):
                parts.append(T("connected.chat_online"))
                break
        base = getattr(self, "_header_base", "") or ""
        text = " · ".join(([base] if base else []) + parts)
        try:
            sub.configure(text=text)
        except Exception:
            pass

    def _user_name(self, uid: str) -> str:
        d = self.active_detail or {}
        for m in d.get("members") or []:
            if isinstance(m, dict) and \
                    str(m.get("user_id") or m.get("id")) == str(uid):
                return str(m.get("display_name")
                           or m.get("username") or uid[:6])
        other = d.get("other_user") or {}
        if isinstance(other, dict) and other:
            return str(other.get("display_name")
                       or other.get("username") or uid[:6])
        return uid[:6]

    def _update_typing_label(self) -> None:
        if self.h._closed:
            return
        self.typing_users = _typing_prune(
            self.typing_users, time.time())
        self._update_header_sub()
        if self.typing_users:
            try:
                self.h.window.after(1500, self._update_typing_label)
            except Exception:
                pass

    def _load_presence(self, conv_id: str) -> None:
        def done(res):
            if self.h._closed or self.conv_id != conv_id:
                return
            if getattr(res, "ok", False):
                data = res.data or {}
                self.presence = data.get("presence", {}) \
                    if isinstance(data, dict) else {}
                self._update_header_sub()
        self.h._bg(lambda: chat_service.presence(conv_id), done)

    # -------------------------------------------------------- SSE events
    def handle_event(self, evt: dict) -> bool:
        """Route one chat SSE event. Returns True when the event warrants
        a conversation-list/badge refresh (typing/presence don't)."""
        if self.h._closed:
            return False
        t = evt.get("type")
        cid = evt.get("conversation_id") or \
            (evt.get("message") or {}).get("conversation_id")
        active = self.conv_id
        if t == "typing":
            uid = evt.get("user_id")
            if uid and cid == active:
                self.typing_users[str(uid)] = \
                    time.time() + TYPING_TTL
                self._update_typing_label()
            return False
        if t == "presence":
            return False
        if t == "message.created":
            if cid == active:
                msg = evt.get("message") or {}
                mid = msg.get("id")
                if mid and mid not in self.messages:
                    self.append_message(msg)
                    self._mark_read_active()
            return True
        if t in ("message.edited", "message.deleted",
                 "reaction.updated"):
            if cid == active:
                self.reload_active()
            return True
        if t in ("read.updated",):
            return cid != active  # own conv: badges refresh anyway
        if t in ("member.updated", "conversation.updated"):
            if cid == active:
                self.open_conversation(cid)
            return True
        return True

    # -------------------------------------------------------- info panel
    def _toggle_info(self) -> None:
        panel = self.info_panel
        if panel is None:
            return
        if panel.winfo_ismapped():
            self._hide_info_panel()
        else:
            self._show_info_panel()

    def _hide_info_panel(self) -> None:
        try:
            self.info_panel.pack_forget()
        except Exception:
            pass

    def _conv_members(self) -> list:
        """Members of the active conversation: prefer the detail
        payload, fall back to the members endpoint for groups."""
        d = self.active_detail or {}
        members = d.get("members")
        if isinstance(members, list) and members:
            return members
        cid = self.conv_id
        if not cid or d.get("type") == "direct":
            return members if isinstance(members, list) else []
        if self._members_cache is not None:
            return self._members_cache

        def done(res):
            if self.h._closed or self.conv_id != cid:
                return
            if getattr(res, "ok", False):
                self._members_cache = _members_list(res.data)
                self._show_info_panel()
        self.h._bg(lambda: chat_service.members(cid), done)
        return []

    def _show_info_panel(self) -> None:
        panel = self.info_panel
        if panel is None:
            return
        for child in panel.winfo_children():
            child.destroy()
        d = self.active_detail or {}
        ctk.CTkLabel(panel, text=T("connected.chat_info_title"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=12,
                                          pady=(12, 6))
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=6, pady=6)
        my_id = self.h._my_id()
        my_role = d.get("my_role")
        is_group = d.get("type") == "group"
        for m in self._conv_members():
            if not isinstance(m, dict):
                continue
            row = ctk.CTkFrame(scroll, fg_color=CARD,
                               corner_radius=6, border_width=1,
                               border_color=BORDER)
            row.pack(fill="x", pady=2)
            name = m.get("display_name") or m.get("username") or "?"
            ctk.CTkLabel(row, text=f"{name} · {m.get('role', '')}",
                         font=("Segoe UI", 10), text_color=TEXT,
                         anchor="w").pack(fill="x", padx=8, pady=4)
            perms = _member_permissions(my_role, m, my_id)
            if any(perms.values()):
                btns = ctk.CTkFrame(row, fg_color="transparent")
                btns.pack(fill="x", padx=6, pady=(0, 4))
                uid = m.get("user_id") or m.get("id")
                if perms["demote"]:
                    ctk.CTkButton(
                        btns, text=T("connected.role_member"),
                        width=70, height=20, corner_radius=5,
                        fg_color=ACCENT, hover_color=ACCENT_HOVER,
                        font=("Segoe UI", 8),
                        command=lambda u=uid: self._set_role(u,
                                                               "member")
                        ).pack(side="left", padx=2)
                if perms["promote"]:
                    ctk.CTkButton(
                        btns, text=T("connected.role_admin"),
                        width=70, height=20, corner_radius=5,
                        fg_color=ACCENT, hover_color=ACCENT_HOVER,
                        font=("Segoe UI", 8),
                        command=lambda u=uid: self._set_role(u,
                                                               "admin")
                        ).pack(side="left", padx=2)
                if perms["remove"]:
                    ctk.CTkButton(
                        btns, text=T("connected.member_remove"),
                        width=70, height=20, corner_radius=5,
                        fg_color="#3A1D22", hover_color="#4A2430",
                        text_color="#FF9B9B", font=("Segoe UI", 8),
                        command=lambda u=uid: self._remove_member(u)
                        ).pack(side="left", padx=2)
        # actions
        acts = ctk.CTkFrame(panel, fg_color="transparent")
        acts.pack(fill="x", padx=10, pady=8)
        cid = self.conv_id
        if is_group and my_role in ("owner", "admin"):
            ctk.CTkButton(
                acts, text=T("connected.member_add"), width=150,
                height=26, corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, font=("Segoe UI", 9),
                command=self._add_member_dialog
                ).pack(fill="x", pady=2)
        if is_group and my_role == "owner":
            ctk.CTkButton(
                acts, text=T("connected.group_rename"), width=150,
                height=26, corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, font=("Segoe UI", 9),
                command=self._rename_dialog
                ).pack(fill="x", pady=2)
        if cid and is_group:
            ctk.CTkButton(
                acts, text=T("connected.leave_chat"), width=150,
                height=26, corner_radius=6, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 9),
                command=lambda: self._leave_group(cid)
                ).pack(fill="x", pady=2)
        panel.pack(side="right", fill="y")

    # ------------------------------------------------- member management
    def _reload_detail(self) -> None:
        cid = self.conv_id
        if not cid:
            return
        seq = self._load_seq

        def done(res):
            if self.h._closed or seq != self._load_seq \
                    or self.conv_id != cid:
                return
            if getattr(res, "ok", False):
                data = res.data or {}
                conv = data.get("conversation", data) \
                    if isinstance(data, dict) else data
                if isinstance(conv, dict):
                    self.active_detail = conv
                    self.h._active_conv = conv
                    self._render_header()
                    self._members_cache = None
                    self._show_info_panel()
        self.h._bg(lambda: chat_service.conversation(cid), done)

    def _add_member_dialog(self) -> None:
        cid = self.conv_id
        if not cid:
            return
        ref = simpledialog.askstring(
            T("connected.member_add"), T("connected.member_add_hint"),
            parent=self.h.window)
        if not ref or not ref.strip():
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self._reload_detail()
                self.reload_active()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.member_add(cid, ref.strip()),
                   done)

    def _remove_member(self, uid: str) -> None:
        cid = self.conv_id
        if not cid or not uid:
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self._reload_detail()
                self.reload_active()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.member_remove(cid, uid), done)

    def _set_role(self, uid: str, role: str) -> None:
        cid = self.conv_id
        if not cid or not uid:
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self._reload_detail()
                self.reload_active()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.member_role(cid, uid, role),
                   done)

    def _rename_dialog(self) -> None:
        cid = self.conv_id
        if not cid:
            return
        d = self.active_detail or {}
        title = simpledialog.askstring(
            T("connected.group_rename"), T("connected.rename_hint"),
            initialvalue=d.get("title", ""), parent=self.h.window)
        if not title or not title.strip():
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self._reload_detail()
                self.h._refresh_badges()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.rename(cid, title.strip()),
                   done)

    def _leave_group(self, cid: str) -> None:
        if not messagebox.askyesno(
                T("connected.leave_chat"),
                T("connected.leave_confirm")):
            return

        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self.conv_id = None
                self.h._active_conv = None
                self.messages.clear()
                self.message_order.clear()
                self.rendered.clear()
                self._render_chat_empty()
                self.render_list()
                self.h._refresh_badges()
            else:
                self.h._set_status(self.h._err(
                    res, T("connected.action_failed")))

        self.h._bg(lambda: chat_service.leave(cid), done)

    # ---------------------------------------------------------- header
    def _render_header(self) -> None:
        conv = self.h._active_conv or self.active_detail or {}
        title = _conv_display_title(conv)
        if self.header_title is not None:
            try:
                self.header_title.configure(text=title)
            except Exception:
                pass
        detail = self.active_detail or {}
        sub_parts = []
        if detail.get("type") == "group":
            n = detail.get("member_count")
            if n:
                sub_parts.append(T("connected.chat_members_count",
                                   count=n))
        if self.header_sub is not None:
            try:
                self._header_base = " · ".join(sub_parts)
                self.header_sub.configure(text=self._header_base)
            except Exception:
                pass
        self._update_header_sub()
