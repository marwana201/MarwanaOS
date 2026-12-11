"""Connected — unified teacher collaboration shell (WP-Connected-1).

One application window with four destinations — Overzicht,
Gesprekken, Teams, Activiteit — orchestrating the EXISTING
Connected services (chat_service, share_service, workspace_service,
notification_center, invitation_center). No business logic is
duplicated: every action goes through the same service facades the
standalone windows use. Standalone windows remain available.

Document sharing uses the existing Share backend: a message carries
``share_ref`` metadata (doc_id/title/doc_type); the Share service
still enforces viewer/editor permissions on every fetch.
"""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Any

import customtkinter as ctk
from tkinter import filedialog, messagebox

from core.connected.chat import chat_service
from core.connected.share import share_service
from core.connected.workspaces import workspace_service
from core.connected.notifications import notification_center
from core.connected.invitations import invitation_center
from core.connected.directory import directory_service
from core.connected.status import connection_status
from core.connected.session import session_manager
from core.connected.auth import account_auth
from core.connected import navigation as connected_nav
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import clear_window_content, register_window
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

logger = get_logger("Connected")

BG = "#0E1420"
PANEL = "#151C2B"
CARD = "#1B2436"
BORDER = "#26314A"
ACCENT = "#4C7DFF"
ACCENT_HOVER = "#5E8FFF"
OWN_BUBBLE = "#22304F"  # subtle accent tint for the user's own messages

TABS = ("overview", "conversations", "teams", "activity")
TAB_LABELS = {
    "overview": "Overzicht",
    "conversations": "Gesprekken",
    "teams": "Teams",
    "activity": "Activiteit",
}


def T(key: str) -> str:
    return tr(key)


def _post(window, fn, *args) -> None:
    try:
        window.after(0, fn, *args)
    except Exception:
        pass


def _fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return dt.strftime("%d-%m %H:%M")
    except Exception:
        return ""


def _items_list(data: Any) -> list:
    """Normalize list endpoints that return ``{"items": [...]}``,
    ``{"conversations": [...]}``, ``{"workspaces": [...]}`` or
    ``{"messages": [...]}`` — or a bare list. Anything else -> []."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "conversations", "workspaces",
                    "messages", "notifications"):
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


def _conv_display_title(c: dict) -> str:
    """Conversation label: explicit title, else the DM counterpart's
    display name/username (direct conversations carry no title)."""
    title = c.get("title") or c.get("name")
    if title:
        return str(title)
    other = c.get("other_user") or {}
    if isinstance(other, dict):
        return str(other.get("display_name")
                   or other.get("username")
                   or tr("connected.chat_fallback"))
    return tr("connected.chat_fallback")


def _message_sender_id(m: dict) -> str | None:
    """Stable sender identity for ownership checks — the authenticated
    account id, never a display name."""
    sender = m.get("sender")
    if isinstance(sender, dict):
        sid = sender.get("id")
        if sid:
            return str(sid)
    sid = m.get("sender_id")
    return str(sid) if sid else None


def _is_own_message(m: dict, my_id: str | None) -> bool:
    """True only when the sender id provably equals the session user id."""
    if not my_id:
        return False
    return _message_sender_id(m) == str(my_id)


def open_connected_window(app: Any,
                          navigate_to: Any = None) -> ctk.CTkToplevel:
    window = ctk.CTkToplevel(app)
    window.title("Connected")
    window.geometry("1180x760")
    window.minscale(900, 600)
    window.minsize(900, 600)
    window.configure(fg_color=BG)
    register_window(window, "CONNECTED")
    _Controller(window, app=app, pending_nav=navigate_to)
    return window


class _Controller:
    def __init__(self, window: ctk.CTkToplevel, app: Any = None,
                 pending_nav: Any = None) -> None:
        self.window = window
        self.app = app
        self.tab = "overview"
        self._closed = False
        self._convs: list[dict] = []
        self._active_conv: dict | None = None
        self._messages: list[dict] = []
        self._docs: list[dict] = []
        self._workspaces: list[dict] = []
        self._active_ws: dict | None = None
        self._stream_token = None
        self._notif_sub = None
        self._activity_inner = None
        self._activity_selected_id = None
        self._pending_nav = pending_nav
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._conv_seq = 0
        self._build()
        self._start()
        window.protocol("WM_DELETE_WINDOW", self._on_close)
        window.bind("<Destroy>", self._on_destroy)
        window._connected_controller = self

    # ---------------------------------------------------------- shell ---
    def _build(self) -> None:
        root = ctk.CTkFrame(self.window, fg_color=BG)
        root.pack(fill="both", expand=True, padx=12, pady=12)

        head = ctk.CTkFrame(root, fg_color="transparent")
        head.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(head, text="Connected",
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT).pack(side="left")
        ctk.CTkLabel(head, text="Samenwerken aan lesmateriaal",
                     font=("Segoe UI", 10), text_color=MUTED,
                     ).pack(side="left", padx=(12, 0))
        self._status = ctk.CTkLabel(head, text="",
                                    font=("Segoe UI", 10),
                                    text_color=MUTED, anchor="e")
        self._status.pack(side="right")
        ctk.CTkButton(head, text="Uitloggen", width=90, height=26,
                      fg_color="transparent", text_color=MUTED,
                      hover_color=CARD, font=("Segoe UI", 10),
                      command=self._logout).pack(side="right",
                                                 padx=(0, 8))
        self._org_label = ctk.CTkButton(head, text="", width=160,
                                        height=24, anchor="w",
                                        fg_color="transparent",
                                        text_color=ACCENT,
                                        hover_color=CARD,
                                        font=("Segoe UI", 10),
                                        command=self._select_org_dialog)
        self._org_label.pack(side="right", padx=(0, 8))
        self._refresh_org_label()

        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True)

        side = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=12,
                            width=170)
        side.pack(side="left", fill="y", padx=(0, 12))
        side.pack_propagate(False)
        for key in TABS:
            btn = ctk.CTkButton(
                side, text=TAB_LABELS[key], height=36, anchor="w",
                fg_color="transparent", text_color=TEXT,
                hover_color=CARD, font=("Segoe UI", 11),
                command=lambda k=key: self._select_tab(k))
            btn.pack(fill="x", padx=8, pady=2)
            self._nav_buttons[key] = btn

        self.content = ctk.CTkFrame(body, fg_color="transparent")
        self.content.pack(side="left", fill="both", expand=True)

    def _select_tab(self, tab: str) -> None:
        if self._closed or tab == self.tab:
            return
        self.tab = tab
        for key, btn in self._nav_buttons.items():
            btn.configure(
                fg_color=ACCENT if key == tab else "transparent",
                text_color="#FFFFFF" if key == tab else TEXT)
        clear_window_content(self.content)
        {"overview": self._render_overview,
         "conversations": self._render_conversations,
         "teams": self._render_teams,
         "activity": self._render_activity}[tab]()

    # -------------------------------------------------------- services ---
    def _start(self) -> None:
        # Auth gate: reuses the shared Connected session (DPAPI-persisted
        # tokens + backend refresh) — same as Chat/Share windows.
        from ui import auth_gate
        app = self.app or self.window.master
        self._gate = auth_gate.install_gate(
            self.window, app, message_key="chat.gate.body",
            return_app="Connected", on_authed=self._start)
        if not chat_service.is_available():
            self._set_status("Offline — verbinding met backend "
                             "niet beschikbaar")
        self._refresh_all()
        self._bg(lambda: connection_status.probe(force=True),
                 self._probe_done)
        try:
            self._stream_token = chat_service.subscribe(
                lambda evt: _post(self.window,
                                  self._on_chat_event, evt))
        except Exception as exc:
            logger.warning("connected: chat stream subscribe failed: %s",
                           exc)
        try:
            self._notif_sub = notification_center.subscribe(
                lambda evt: _post(self.window,
                                  self._on_notif_event, evt))
        except Exception as exc:
            logger.warning("connected: notif stream subscribe failed: %s",
                           exc)
        if self._pending_nav is not None:
            pending, self._pending_nav = self._pending_nav, None
            self._navigate_to(pending)

    def _navigate_to(self, dest: Any) -> None:
        """Deep-link navigation (WP-Connected-11B).

        ``dest`` is a core.connected.navigation.Destination — a hint
        only. Every destination is re-fetched through the authenticated
        service layer, so Share/workspace/conversation permissions are
        re-checked here; a deleted or unauthorized target surfaces as a
        status message, never as a bypass.
        """
        if self._closed:
            return
        kind = getattr(dest, "kind", None)
        ident = getattr(dest, "id", None)
        if not kind or not ident:
            return
        if kind == "conversation":
            self._select_tab("conversations")
            self._open_conv(ident)
        elif kind == "workspace":
            self._select_tab("teams")
            def ws_done(res):
                if self._closed:
                    return
                if not getattr(res, "ok", False):
                    self._set_status(
                        tr("connected.nav_unavailable"))
                    return
                data = res.data or {}
                ws = data.get("workspace", data) \
                    if isinstance(data, dict) else data
                if isinstance(ws, dict):
                    self._show_ws(ws)
                else:
                    self._set_status(
                        tr("connected.nav_unavailable"))
            self._bg(lambda: workspace_service.get(ident), ws_done)
        elif kind == "document":
            self._select_tab("conversations")
            self._open_shared_doc({"doc_id": ident})
        elif kind == "notification":
            self._select_tab("activity")
        elif kind == "colleague":
            self._select_tab("overview")
        else:
            self._set_status(
                tr("connected.nav_unavailable"))

    def _probe_done(self, snap) -> None:
        if self._closed:
            return
        if snap.online:
            self._set_status("")
        elif snap.state.value == "offline":
            detail = snap.detail.split(":", 1)[-1].strip()
            self._set_status(f"Geen verbinding: {detail}")
        else:
            self._set_status("Backend-fout — probeer later opnieuw")

    def _on_chat_event(self, evt: dict) -> None:
        if self._closed:
            return
        if self.tab == "conversations" and self._active_conv:
            cid = (evt.get("conversation_id")
                   or (evt.get("message") or {}).get("conversation_id"))
            if cid == self._active_conv.get("id"):
                self._reload_messages()
        self._refresh_badges()

    def _on_notif_event(self, evt: dict) -> None:
        """Notification SSE ping — refresh activity + badge."""
        if self._closed:
            return
        self._load_activity()

    def _bg(self, fn, done):
        def work():
            try:
                res = fn()
                err = None
            except Exception as exc:  # noqa: BLE001
                res, err = None, exc
            _post(self.window, lambda: self._bg_done(done, res, err))
        threading.Thread(target=work, daemon=True).start()

    def _bg_done(self, done, res, err):
        if self._closed:
            return
        if err is not None:
            self._set_status(f"Fout: {err}")
        else:
            done(res)

    def _set_status(self, text: str) -> None:
        if not self._closed:
            try:
                self._status.configure(text=text)
            except Exception:
                pass

    def _err(self, res, fallback: str) -> str:
        return (getattr(res, "message", "") or fallback) \
            if res is not None and not getattr(res, "ok", True) else ""

    # ------------------------------------------------------ data load ---
    def _refresh_all(self) -> None:
        self._bg(chat_service.conversations,
                 lambda res: self._convs_done(res))
        self._bg(share_service.documents,
                 lambda res: self._docs_done(res))
        self._bg(workspace_service.list,
                 lambda res: self._ws_done(res))
        self._refresh_badges()

    def _convs_done(self, res) -> None:
        if getattr(res, "ok", False):
            self._convs = _items_list(res.data)
        if self.tab == "overview":
            self._render_overview()
        elif self.tab == "conversations":
            self._render_conversation_list()

    def _docs_done(self, res) -> None:
        if getattr(res, "ok", False):
            self._docs = _items_list(res.data)
            if self.tab in ("overview", "activity", "teams"):
                getattr(self, f"_render_{self.tab}")()

    def _ws_done(self, res) -> None:
        if getattr(res, "ok", False):
            self._workspaces = _items_list(res.data)
            if self.tab == "teams":
                self._render_teams()

    def _refresh_badges(self) -> None:
        """Live unread state (WP-Connected-12B): one conversations fetch
        updates BOTH the nav badge and the conversation list's per-item
        unread markers — previously the list badges went stale because
        only the tab counter was refreshed. A sequence guard drops
        stale async responses."""
        self._conv_seq += 1
        seq = self._conv_seq

        def done(res):
            if self._closed or seq != self._conv_seq:
                return
            if not getattr(res, "ok", False):
                return
            convs = _items_list(res.data)
            if convs:
                self._convs = convs
            total = sum(int(c.get("unread") or c.get("unread_count") or 0)
                        for c in self._convs)
            label = TAB_LABELS["conversations"]
            if total:
                label = f"{label}  •{total}"
            try:
                self._nav_buttons["conversations"].configure(text=label)
            except Exception:
                pass
            if self.tab == "conversations" and \
                    hasattr(self, "conv_list"):
                try:
                    self._render_conversation_list()
                except Exception:
                    pass
        try:
            self._bg(chat_service.conversations, done)
        except Exception:
            pass
        # Notification badge on the Activity tab — separate resource,
        # one lightweight count call.
        self._refresh_activity_badge()

    def _refresh_activity_badge(self) -> None:
        def done(res):
            if self._closed or not getattr(res, "ok", False):
                return
            n = res.data if isinstance(res.data, int) else 0
            label = TAB_LABELS["activity"]
            try:
                self._nav_buttons["activity"].configure(
                    text=f"{label}  •{n}" if n else label)
            except Exception:
                pass
        try:
            self._bg(notification_center.unread_count, done)
        except Exception:
            pass

    # ------------------------------------------------------ Overzicht ---
    def _card(self, parent, title: str) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=10,
                            border_width=1, border_color=BORDER)
        card.pack(fill="x", pady=6)
        ctk.CTkLabel(card, text=title, font=("Segoe UI", 12, "bold"),
                     text_color=TEXT, anchor="w").pack(
            anchor="w", padx=14, pady=(10, 4))
        return card

    def _render_overview(self) -> None:
        wrap = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        wrap.pack(fill="both", expand=True)

        # Snelle acties
        quick = ctk.CTkFrame(wrap, fg_color="transparent")
        quick.pack(fill="x", pady=(0, 8))
        ctk.CTkButton(quick, text="＋ Nieuw gesprek",
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      width=150, height=32,
                      command=self._new_conversation_dialog
                      ).pack(side="left")
        ctk.CTkButton(quick, text="✉ Uitnodigingen",
                      fg_color="transparent", text_color=TEXT,
                      border_width=1, border_color=BORDER,
                      width=140, height=32,
                      command=self._open_invitations
                      ).pack(side="left", padx=8)

        # Recente gesprekken
        card = self._card(wrap, "Recente gesprekken")
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=(0, 10))
        shown = 0
        for c in self._convs[:6]:
            title = _conv_display_title(c)
            unread = c.get("unread") or c.get("unread_count") or 0
            label = f"{title}  •{unread}" if unread else title
            ctk.CTkButton(
                inner, text=label, anchor="w", height=30,
                fg_color="transparent", text_color=TEXT,
                hover_color=PANEL_ACTIVE,
                command=lambda cid=c.get("id"): self._open_conv(cid)
                ).pack(fill="x", pady=1)
            shown += 1
        if not shown:
            ctk.CTkLabel(inner, text="Geen gesprekken yet — start een "
                         "nieuw gesprek om te beginnen.",
                         text_color=MUTED, font=("Segoe UI", 10),
                         ).pack(anchor="w", pady=6)

        # Recent gedeelde documenten
        card = self._card(wrap, "Recent gedeeld")
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=(0, 10))
        for d in (self._docs or [])[:6]:
            name = d.get("display_name") or d.get("filename") or "Document"
            ctk.CTkLabel(inner, text=f"📄 {name}",
                         text_color=TEXT, font=("Segoe UI", 10),
                         anchor="w").pack(anchor="w", pady=1)
        if not self._docs:
            ctk.CTkLabel(inner, text="Nog geen gedeelde documenten.",
                         text_color=MUTED, font=("Segoe UI", 10),
                         ).pack(anchor="w", pady=6)

        # Teams
        card = self._card(wrap, "Teams")
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=(0, 10))
        for w in (self._workspaces or [])[:4]:
            name = w.get("name") or "Team"
            ctk.CTkButton(
                inner, text=f"⬡ {name}", anchor="w", height=30,
                fg_color="transparent", text_color=TEXT,
                hover_color=PANEL_ACTIVE,
                command=lambda: self._select_tab("teams")
                ).pack(fill="x", pady=1)
        if not self._workspaces:
            ctk.CTkLabel(inner, text="Nog geen teams.",
                         text_color=MUTED, font=("Segoe UI", 10),
                         ).pack(anchor="w", pady=6)

    # -------------------------------------------------- Gesprekken ------
    def _render_conversations(self) -> None:
        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True)

        side = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=12,
                            width=250)
        side.pack(side="left", fill="y", padx=(0, 12))
        side.pack_propagate(False)
        ctk.CTkLabel(side, text="Gesprekken",
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=12,
                                          pady=(12, 6))
        ctk.CTkButton(side, text="＋ Nieuw", width=90, height=26,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=self._new_conversation_dialog
                      ).pack(anchor="w", padx=12, pady=(0, 8))
        # Collega discovery (org-scoped, privacy-filtered server-side)
        disc = ctk.CTkFrame(side, fg_color="transparent")
        disc.pack(fill="x", padx=8, pady=(0, 4))
        self.colleague_entry = ctk.CTkEntry(
            disc, placeholder_text="🔍 Collega zoeken…",
            fg_color=CARD, border_color=BORDER, height=28,
            font=("Segoe UI", 10))
        self.colleague_entry.pack(fill="x")
        self.colleague_entry.bind("<Return>",
                                  lambda e: self._search_colleagues())
        self.colleague_results = ctk.CTkFrame(side,
                                               fg_color="transparent")
        self.colleague_results.pack(fill="x", padx=4)

        self.conv_list = ctk.CTkScrollableFrame(side,
                                                fg_color="transparent")
        self.conv_list.pack(fill="both", expand=True, padx=6)
        self._render_conversation_list()

        self.chat_pane = ctk.CTkFrame(body, fg_color=PANEL,
                                      corner_radius=12)
        self.chat_pane.pack(side="left", fill="both", expand=True)
        self._render_chat_empty()

    def _render_conversation_list(self) -> None:
        if not hasattr(self, "conv_list"):
            return
        clear_window_content(self.conv_list)
        for c in self._convs:
            cid = c.get("id")
            title = _conv_display_title(c)
            unread = c.get("unread") or c.get("unread_count") or 0
            active = self._active_conv and \
                self._active_conv.get("id") == cid
            label = f"● {title}" if active else title
            if unread:
                label += f"  •{unread}"
            ctk.CTkButton(
                self.conv_list, text=label, anchor="w", height=32,
                fg_color=ACCENT if active else "transparent",
                text_color="#FFFFFF" if active else TEXT,
                hover_color=CARD,
                command=lambda i=cid: self._open_conv(i)
                ).pack(fill="x", pady=1)

    def _conv_title(self, c: dict) -> str:
        return _conv_display_title(c)

    def _open_conv(self, conv_id: str) -> None:
        def done(res):
            if not getattr(res, "ok", False):
                self._set_status(self._err(res, "Gesprek laden mislukt"))
                return
            data = res.data or {}
            conv = data.get("conversation", data)
            self._active_conv = conv
            self._render_conversation_list()
            self._render_chat()
            self._reload_messages()
        self._bg(lambda: chat_service.conversation(conv_id), done)

    def _render_chat_empty(self) -> None:
        clear_window_content(self.chat_pane)
        ctk.CTkLabel(self.chat_pane, text="Kies een gesprek",
                     font=("Segoe UI", 13), text_color=MUTED
                     ).pack(expand=True)

    def _render_chat(self) -> None:
        clear_window_content(self.chat_pane)
        conv = self._active_conv or {}
        head = ctk.CTkFrame(self.chat_pane, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(head, text=self._conv_title(conv),
                     font=("Segoe UI", 14, "bold"),
                     text_color=TEXT, anchor="w").pack(side="left")
        members = conv.get("member_count") or conv.get("members")
        if members:
            ctk.CTkLabel(head, text=f"{members} leden",
                         font=("Segoe UI", 10),
                         text_color=MUTED).pack(side="left", padx=10)

        self.msg_scroll = ctk.CTkScrollableFrame(
            self.chat_pane, fg_color="transparent")
        self.msg_scroll.pack(fill="both", expand=True, padx=10)

        composer = ctk.CTkFrame(self.chat_pane, fg_color="transparent")
        composer.pack(fill="x", padx=12, pady=(0, 12))
        self.msg_input = ctk.CTkTextbox(
            composer, height=64, fg_color=CARD, border_color=BORDER,
            border_width=1, font=("Segoe UI", 11), wrap="word")
        self.msg_input.pack(side="left", fill="both", expand=True,
                            padx=(0, 8))
        btns = ctk.CTkFrame(composer, fg_color="transparent")
        btns.pack(side="right", fill="y")
        ctk.CTkButton(btns, text="📎", width=40, height=40,
                      fg_color=CARD, hover_color=PANEL_ACTIVE,
                      text_color=TEXT, font=("Segoe UI", 14),
                      command=self._share_doc_dialog
                      ).pack(pady=(0, 6))
        ctk.CTkButton(btns, text="Versturen", width=90, height=40,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=self._send_message
                      ).pack()

    def _reload_messages(self) -> None:
        cid = (self._active_conv or {}).get("id")
        if not cid or self._closed:
            return
        def done(res):
            if getattr(res, "ok", False):
                self._messages = _items_list(res.data)
                self._render_messages()
            else:
                self._set_status(self._err(res, "Berichten laden mislukt"))
        self._bg(lambda: chat_service.messages(cid), done)

    def _render_messages(self) -> None:
        if not hasattr(self, "msg_scroll") or self._closed:
            return
        clear_window_content(self.msg_scroll)
        for m in self._messages[-80:]:
            self._render_message(m)
        try:
            self.msg_scroll._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _my_id(self) -> str | None:
        """Authenticated account id — the ONLY ownership signal."""
        try:
            user = session_manager.get().user or {}
            return user.get("id") or user.get("user_id")
        except Exception:
            return None

    def _render_message(self, m: dict) -> None:
        own = _is_own_message(m, self._my_id())
        bubble = ctk.CTkFrame(self.msg_scroll, fg_color=OWN_BUBBLE
                              if own else CARD, corner_radius=10)
        bubble.pack(fill="x", pady=3, padx=(0, 60))
        head = ctk.CTkFrame(bubble, fg_color="transparent")
        head.pack(fill="x", padx=10, pady=(8, 0))
        if own:
            sender = tr("connected.you")
        else:
            s = m.get("sender") if isinstance(m.get("sender"), dict) \
                else {}
            sender = (s.get("display_name") or s.get("username")
                      or m.get("sender_name") or m.get("sender_id")
                      or "?")
        ctk.CTkLabel(head, text=str(sender),
                     font=("Segoe UI", 10, "bold"),
                     text_color="#9DB9FF" if own else ACCENT
                     ).pack(side="left")
        ctk.CTkLabel(head, text=_fmt_time(m.get("created_at")),
                     font=("Segoe UI", 9),
                     text_color=MUTED).pack(side="right")

        share_ref = m.get("share_ref")
        if share_ref and share_ref.get("doc_id"):
            self._render_doc_card(bubble, share_ref)
        elif m.get("deleted"):
            ctk.CTkLabel(bubble, text=tr("connected.msg_deleted"),
                         font=("Segoe UI", 10, "italic"),
                         text_color=MUTED, anchor="w",
                         wraplength=640, justify="left"
                         ).pack(fill="x", padx=10, pady=(2, 8))
        else:
            text = m.get("content") or ""
            if m.get("edited"):
                text += f"  · {tr('connected.msg_edited')}"
            ctk.CTkLabel(bubble, text=text,
                         font=("Segoe UI", 11), text_color=TEXT,
                         anchor="w", wraplength=640, justify="left"
                         ).pack(fill="x", padx=10, pady=(2, 8))

    def _render_doc_card(self, parent, ref: dict) -> None:
        card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=8,
                            border_width=1, border_color=BORDER)
        card.pack(fill="x", padx=10, pady=(2, 8))
        title = ref.get("title") or "Document"
        dtype = ref.get("doc_type") or "whiteboard"
        ctk.CTkLabel(card, text=f"📄 {title}",
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT, anchor="w").pack(
            anchor="w", padx=10, pady=(8, 0))
        ctk.CTkLabel(card, text=f"{dtype} · gedeeld document",
                     font=("Segoe UI", 9), text_color=MUTED,
                     anchor="w").pack(anchor="w", padx=10)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(4, 10))
        ctk.CTkButton(row, text="Openen", width=80, height=26,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Segoe UI", 10),
                      command=lambda: self._open_shared_doc(ref)
                      ).pack(side="left")
        ctk.CTkButton(row, text="Download", width=90, height=26,
                      fg_color="transparent", text_color=TEXT,
                      border_width=1, border_color=BORDER,
                      font=("Segoe UI", 10),
                      command=lambda: self._download_doc(ref)
                      ).pack(side="left", padx=6)

    def _open_shared_doc(self, ref: dict) -> None:
        self._download_doc(ref, open_app=True)

    def _open_doc_in_whiteboard(self, content: bytes,
                                path: "Path") -> None:
        """WP-Connected-4: open the document inside Whiteboard.

        Native WhiteboardDocument JSON (format_version) goes through
        the /__wb_open_doc IPC contract — the document opens in the
        running instance with identity preserved. The canonical
        Share/collab format has no webapp converter yet: fall back to
        save + open Whiteboard so the user can import manually.
        """
        doc = None
        try:
            import json as _json
            parsed = _json.loads(content.decode("utf-8"))
            if isinstance(parsed, dict) and                     parsed.get("format_version"):
                doc = parsed
        except Exception:
            doc = None
        if doc is not None:
            try:
                from apps.whiteboard import open_shared_document
                res = open_shared_document(self.app, doc)
                if res.get("ok"):
                    self._set_status("Document geopend in Whiteboard")
                    return
                self._set_status(
                    f"Openen mislukt ({res.get('error')}): "
                    f"{res.get('detail', '')}")
            except Exception as exc:  # noqa: BLE001
                logger.warning("open_shared_document failed: %s", exc)
        try:
            from apps.whiteboard import open_whiteboard
            open_whiteboard(self.app)
            self._set_status(
                f"Opgeslagen — importeer in Whiteboard: {path.name}")
        except Exception as exc:  # noqa: BLE001
            logger.warning("open_whiteboard failed: %s", exc)

    def _download_doc(self, ref: dict, open_app: bool = False) -> None:
        doc_id = ref.get("doc_id")
        if not doc_id:
            self._set_status("Documentreferentie ontbreekt")
            return

        def done(res):
            if not getattr(res, "ok", False):
                self._set_status(self._err(res, "Document niet "
                                            "toegankelijk"))
                return
            data = res.data or {}
            raw = data.get("content_base64") or data.get("content")
            name = (ref.get("title") or f"doc-{doc_id[:8]}")
            if not str(name).endswith(".json"):
                name += ".json"
            try:
                import base64
                content = base64.b64decode(raw) if raw else b""
            except Exception:
                content = b""
            out_dir = Path.home() / "Documents" / "MarwanaOS Gedeeld"
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / name
            path.write_bytes(content)
            self._set_status(f"Opgeslagen: {path}")
            if open_app:
                self._open_doc_in_whiteboard(content, path)
        self._bg(lambda: share_service.document_content(doc_id), done)

    # ------------------------------------------------- delen in chat ----
    def _send_message(self) -> None:
        cid = (self._active_conv or {}).get("id")
        text = self.msg_input.get("1.0", "end-1c").strip()
        if not cid or not text:
            return
        key = uuid.uuid4().hex

        def done(res):
            if getattr(res, "ok", False):
                self.msg_input.delete("1.0", "end")
                self._reload_messages()
            else:
                self._set_status(self._err(res, "Versturen mislukt"))
        self._bg(lambda: chat_service.send(cid, text, client_key=key),
                 done)

    def _share_doc_dialog(self) -> None:
        cid = (self._active_conv or {}).get("id")
        if not cid:
            self._set_status("Open eerst een gesprek")
            return
        if not self._docs:
            self._set_status("Geen eigen documenten om te delen — "
                             "publiceer er eerst een in MarwanaOS Share")
            return
        dlg = ctk.CTkToplevel(self.window)
        dlg.title("Deel document")
        dlg.geometry("420x360")
        dlg.configure(fg_color=PANEL)
        dlg.transient(self.window)
        dlg.grab_set()
        ctk.CTkLabel(dlg, text="Kies een document om te delen",
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=14,
                                          pady=(12, 8))
        list_frame = ctk.CTkScrollableFrame(dlg, fg_color="transparent")
        list_frame.pack(fill="both", expand=True, padx=10)
        for d in self._docs:
            name = d.get("display_name") or d.get("filename") or "Doc"
            ctk.CTkButton(
                list_frame, text=f"📄 {name}", anchor="w", height=32,
                fg_color="transparent", text_color=TEXT,
                hover_color=CARD,
                command=lambda doc=d, w=dlg: self._share_selected(
                    cid, doc, w)
                ).pack(fill="x", pady=2)

    def _share_selected(self, conv_id: str, doc: dict,
                        dlg) -> None:
        try:
            dlg.destroy()
        except Exception:
            pass
        ref = {"doc_id": doc.get("id"),
               "title": doc.get("display_name") or doc.get("filename"),
               "doc_type": doc.get("doc_type") or "whiteboard"}
        caption = f"Gedeeld: {ref['title']}"
        key = uuid.uuid4().hex

        def done(res):
            if getattr(res, "ok", False):
                self._reload_messages()
            else:
                self._set_status(self._err(res, "Delen mislukt"))
        self._bg(lambda: chat_service.send(
            conv_id, caption, share_ref=ref, client_key=key), done)

    def _new_conversation_dialog(self) -> None:
        dlg = ctk.CTkInputDialog(
            text="Gebruikersnaam of e-mail van de collega:",
            title="Nieuw gesprek")
        who = dlg.get_input()
        if not who:
            return
        def done(res):
            if getattr(res, "ok", False):
                self._refresh_all()
                self._select_tab("conversations")
            else:
                self._set_status(self._err(res, "Aanmaken mislukt"))
        self._bg(lambda: chat_service.create_direct(who.strip()), done)

    def _open_invitations(self) -> None:
        try:
            from ui.invitations_window import open_invitations_window
            open_invitations_window(self.app)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Uitnodigingen: {exc}")

    # --------------------------------------------------------- Teams ----
    def _render_teams(self) -> None:
        wrap = ctk.CTkScrollableFrame(self.content,
                                      fg_color="transparent")
        wrap.pack(fill="both", expand=True)
        if not self._workspaces:
            ctk.CTkLabel(wrap, text="Geen teams gevonden.",
                         text_color=MUTED).pack(anchor="w", pady=20)
            return
        for w in self._workspaces:
            card = self._card(wrap, w.get("name") or "Team")
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=12, pady=(0, 10))
            desc = w.get("description") or ""
            if desc:
                ctk.CTkLabel(inner, text=desc, text_color=MUTED,
                             font=("Segoe UI", 10), anchor="w",
                             wraplength=700).pack(anchor="w", pady=2)
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(fill="x", pady=(4, 0))
            ctk.CTkButton(row, text="Leden & resources",
                          fg_color="transparent", text_color=TEXT,
                          border_width=1, border_color=BORDER,
                          height=28,
                          command=lambda ws=w: self._show_ws(ws)
                          ).pack(side="left")
            ctk.CTkButton(row, text="Open teamgesprek",
                          fg_color=ACCENT, hover_color=ACCENT_HOVER,
                          height=28,
                          command=lambda ws=w: self._open_ws_chat(ws)
                          ).pack(side="left", padx=8)

    def _show_ws(self, ws: dict) -> None:
        wid = ws.get("id")
        if not wid:
            return

        def done(res):
            if not getattr(res, "ok", False):
                self._set_status(self._err(res, "Team laden mislukt"))
                return
            data = res.data or {}
            members = data.get("members") or []
            resources = data.get("resources") or []
            msg = f"{ws.get('name')}: {len(members)} leden"
            if resources:
                msg += f", {len(resources)} resources"
            self._set_status(msg)
            messagebox.showinfo(ws.get("name") or "Team", msg,
                                parent=self.window)
        self._bg(lambda: workspace_service.get(wid), done)

    def _open_ws_chat(self, ws: dict) -> None:
        """Open the workspace's linked group conversation (WP-12B).

        ``workspace_service.chat_link`` is the get-or-create endpoint —
        the same one the standalone Workspaces window uses — so the id
        is authoritative, never guessed from the workspace name. A
        missing/failed link surfaces an honest status, not a wrong chat.
        """
        wid = ws.get("id")
        if not wid:
            self._set_status(tr("connected.nav_unavailable"))
            return
        self._select_tab("conversations")

        def done(res):
            if self._closed:
                return
            if not getattr(res, "ok", False):
                self._set_status(
                    self._err(res, tr("connected.nav_unavailable")))
                return
            data = res.data or {}
            conv_id = data.get("conversation_id") \
                if isinstance(data, dict) else None
            if not conv_id:
                self._set_status(tr("connected.nav_unavailable"))
                return
            self._open_conv(str(conv_id))
        self._bg(lambda: workspace_service.chat_link(wid), done)

    # ------------------------------------------------------ Activiteit ---
    def _render_activity(self) -> None:
        wrap = ctk.CTkScrollableFrame(self.content,
                                      fg_color="transparent")
        wrap.pack(fill="both", expand=True)

        card = self._card(wrap, tr("connected.recent_notifications"))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=(0, 10))
        self._activity_inner = inner
        self._activity_detail = ctk.CTkFrame(card, fg_color="transparent")
        self._activity_detail.pack(fill="x", padx=10, pady=(0, 10))
        self._activity_items = []
        self._activity_selected_id = None
        self._load_activity()

    def _load_activity(self) -> None:
        """Refetch the inbox (source of truth) and repaint list+detail.
        Safe to call from SSE pings and after row actions."""
        def notif_done(res):
            items = []
            if getattr(res, "ok", False):
                items = _items_list(res.data)
            self._activity_items = list(items or [])[:15]
            inner = getattr(self, "_activity_inner", None)
            if inner is not None:
                try:
                    if inner.winfo_exists():
                        self._fill_activity(inner)
                except Exception:
                    pass
            self._render_activity_detail()
            self._refresh_activity_badge()
        self._bg(lambda: notification_center.inbox(), notif_done)

    @staticmethod
    def _notif_unread(n: dict) -> bool:
        return not (n.get("read_at") or n.get("read")
                    or n.get("is_read"))

    def _fill_activity(self, inner) -> None:
        clear_window_content(inner)
        # Flat chronological inbox (server order), unread items marked.
        # No fabricated events — this is the real notification inbox.
        for n in self._activity_items:
            nid = n.get("id")
            unread = self._notif_unread(n)
            title = n.get("title") or tr("connected.notif_fallback")
            ts = _fmt_time(n.get("created_at"))
            label = (f"● {title}" if unread else title) \
                + (f"  · {ts}" if ts else "")
            selected = nid == self._activity_selected_id
            ctk.CTkButton(
                inner, text=label, anchor="w", height=30,
                fg_color=PANEL_ACTIVE if selected else "transparent",
                text_color=TEXT if unread else MUTED,
                hover_color=CARD,
                font=("Segoe UI", 10, "bold" if unread else "normal"),
                command=lambda it=n: self._select_activity(it)
                ).pack(fill="x", pady=1)
        if not self._activity_items:
            ctk.CTkLabel(inner, text=tr("connected.no_recent_activity"),
                         text_color=MUTED, font=("Segoe UI", 10),
                         ).pack(anchor="w", pady=6)

    def _select_activity(self, item: dict) -> None:
        """Select a notification: highlight + detail/actions. Opening
        marks it read (same semantics as the standalone center)."""
        self._activity_selected_id = item.get("id")
        inner = getattr(self, "_activity_inner", None)
        if inner is not None:
            try:
                if inner.winfo_exists():
                    self._fill_activity(inner)
            except Exception:
                pass
        self._render_activity_detail()
        if self._notif_unread(item) and item.get("id"):
            nid = item.get("id")
            item["read"] = True
            def _mark():
                try:
                    notification_center.mark_read(nid)
                except Exception:
                    pass
            threading.Thread(target=_mark, daemon=True).start()

    def _render_activity_detail(self) -> None:
        frame = getattr(self, "_activity_detail", None)
        if frame is None:
            return
        try:
            if not frame.winfo_exists():
                return
        except Exception:
            return
        clear_window_content(frame)
        item = next((n for n in self._activity_items
                     if n.get("id") == self._activity_selected_id), None)
        if item is None:
            ctk.CTkLabel(frame, text=tr("connected.select_notification"),
                         font=("Segoe UI", 10), text_color=MUTED,
                         anchor="w", wraplength=760,
                         justify="left").pack(anchor="w", pady=4)
            return

        ctk.CTkLabel(frame, text=str(item.get("title") or ""),
                     font=("Segoe UI", 11, "bold"), text_color=TEXT,
                     anchor="w", wraplength=760, justify="left"
                     ).pack(anchor="w", pady=(2, 0))
        meta = " · ".join(p for p in (
            str(item.get("category") or ""),
            _fmt_time(item.get("created_at"))) if p)
        if meta:
            ctk.CTkLabel(frame, text=meta, font=("Segoe UI", 9),
                         text_color=MUTED, anchor="w").pack(
                anchor="w", pady=(0, 2))
        body = item.get("body") or item.get("message") or ""
        if body:
            ctk.CTkLabel(frame, text=str(body), font=("Segoe UI", 10),
                         text_color=TEXT, anchor="w", wraplength=760,
                         justify="left").pack(anchor="w", pady=(0, 4))

        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        nid = item.get("id")
        # Open — only when the metadata yields a valid destination;
        # _navigate_to re-authorizes everything through the services.
        dest = connected_nav.destination_from_metadata(
            item.get("metadata"))
        if dest is not None:
            ctk.CTkButton(
                row, text=tr("notif.open_link"), width=90, height=26,
                fg_color=ACCENT, hover_color=ACCENT_HOVER,
                font=("Segoe UI", 10),
                command=lambda: self._activity_open(item)
                ).pack(side="left", padx=(0, 6))
        unread = self._notif_unread(item)
        ctk.CTkButton(
            row,
            text=tr("notif.action.mark_unread") if not unread
            else tr("notif.action.mark_read"),
            width=110, height=26, fg_color="transparent",
            text_color=TEXT, border_width=1, border_color=BORDER,
            font=("Segoe UI", 10),
            command=lambda: self._activity_cmd(
                notification_center.mark_unread if not unread
                else notification_center.mark_read, nid)
            ).pack(side="left", padx=(0, 6))
        if not item.get("archived") and not item.get("is_archived"):
            ctk.CTkButton(
                row, text=tr("notif.action.archive"), width=90,
                height=26, fg_color="transparent", text_color=MUTED,
                border_width=1, border_color=BORDER,
                font=("Segoe UI", 10),
                command=lambda: self._activity_cmd(
                    notification_center.archive, nid)
                ).pack(side="left")

    def _activity_open(self, item: dict) -> None:
        """Deep-link into the destination — re-authorized by
        ``_navigate_to``; never trusts the payload as permission."""
        nid = item.get("id")
        if nid and self._notif_unread(item):
            def _mark():
                try:
                    notification_center.mark_read(nid)
                except Exception:
                    pass
            threading.Thread(target=_mark, daemon=True).start()
        dest = connected_nav.destination_from_metadata(
            item.get("metadata"))
        if dest is None:
            self._set_status(tr("connected.no_destination"))
            return
        self._navigate_to(dest)

    def _activity_cmd(self, fn, nid) -> None:
        """Run a notification action, then refresh inbox + badge."""
        if not nid:
            return

        def done(res):
            if self._closed:
                return
            if getattr(res, "ok", False):
                self._load_activity()
            else:
                self._set_status(self._err(res,
                                           tr("connected.action_failed")))
        self._bg(lambda: fn(nid), done)

    # ------------------------------------------------------ account ----
    def _current_org(self) -> str:
        """Self-declared organization stored on the session user dict.

        Self-declared only — grants NO access; permissions remain
        enforced by Share/Workspace/chat membership checks.
        """
        user = session_manager.get().user or {}
        return str(user.get("organization") or "").strip()

    def _refresh_org_label(self) -> None:
        org = self._current_org()
        try:
            self._org_label.configure(
                text=f"🏫 {org}" if org else "Organisatie instellen")
        except Exception:
            pass

    def _logout(self) -> None:
        try:
            account_auth.logout()
        except Exception as exc:  # noqa: BLE001
            logger.warning("connected logout failed: %s", exc)
        self._cleanup()
        self._set_status("Uitgelogd")
        self._refresh_all()

    def _select_org_dialog(self) -> None:
        dlg = ctk.CTkToplevel(self.window)
        dlg.title("Organisatie")
        dlg.geometry("400x300")
        dlg.configure(fg_color=PANEL)
        dlg.transient(self.window)
        dlg.grab_set()
        ctk.CTkLabel(dlg, text="Bij welke organisatie werk je?",
                     font=("Segoe UI", 13, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=16,
                                          pady=(14, 10))
        current = self._current_org()
        if current:
            ctk.CTkLabel(dlg, text=f"Huidig: {current}",
                         text_color=MUTED,
                         font=("Segoe UI", 10)).pack(anchor="w",
                                                    padx=16)
        ctk.CTkButton(dlg, text="RSG Enkhuizen", height=34,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=lambda: self._set_org("RSG Enkhuizen",
                                                    dlg)
                      ).pack(fill="x", padx=16, pady=8)
        entry = ctk.CTkEntry(dlg, placeholder_text="Andere organisatie…",
                             fg_color=CARD, border_color=BORDER)
        entry.pack(fill="x", padx=16, pady=4)
        ctk.CTkButton(dlg, text="Opslaan", height=32,
                      fg_color="transparent", text_color=TEXT,
                      border_width=1, border_color=BORDER,
                      command=lambda: self._set_org(entry.get().strip(),
                                                    dlg)
                      ).pack(fill="x", padx=16, pady=10)

    def _set_org(self, name: str, dlg) -> None:
        name = (name or "").strip()
        if not name or len(name) > 120:
            self._set_status("Organisatienaam is ongeldig")
            return
        try:
            user = dict(session_manager.get().user or {})
            user["organization"] = name
            session_manager.set_user(user)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Opslaan mislukt: {exc}")
            return
        try:
            dlg.destroy()
        except Exception:
            pass
        self._refresh_org_label()
        self._set_status(f"Organisatie: {name}")
        # Persist on the account profile too (best-effort; the local
        # session copy already works offline).
        try:
            self._bg(lambda: directory_service.set_organization(name),
                     lambda res: None)
        except Exception:
            pass

    # --------------------------------------------------- discovery -----
    def _search_colleagues(self) -> None:
        q = self.colleague_entry.get().strip() or None
        if not self._current_org():
            self._set_status("Stel eerst je organisatie in (header)")
            return
        clear_window_content(self.colleague_results)

        def done(res):
            if not getattr(res, "ok", False):
                self._set_status(self._err(res, "Collega's laden mislukt"))
                return
            data = res.data or {}
            items = data.get("colleagues") if isinstance(data, dict)                 else (data or [])
            if not items:
                ctk.CTkLabel(self.colleague_results,
                             text="Geen collega's gevonden.",
                             text_color=MUTED,
                             font=("Segoe UI", 9)).pack(anchor="w",
                                                        padx=8, pady=2)
                return
            for c in items[:8]:
                label = c.get("display_name") or c.get("username") or "?"
                ctk.CTkButton(
                    self.colleague_results,
                    text=f"👤 {label}", anchor="w", height=26,
                    fg_color="transparent", text_color=TEXT,
                    hover_color=CARD, font=("Segoe UI", 10),
                    command=lambda col=c: self._start_with(col)
                    ).pack(fill="x", pady=1)
        self._bg(lambda: directory_service.colleagues(q), done)

    def _start_with(self, colleague: dict) -> None:
        who = colleague.get("username") or colleague.get("display_name")
        if not who:
            return
        def done(res):
            if getattr(res, "ok", False):
                self._refresh_all()
                self._select_tab("conversations")
                self._set_status(f"Gesprek met {who} geopend")
            else:
                self._set_status(self._err(res, "Starten mislukt"))
        self._bg(lambda: chat_service.create_direct(who), done)

    # -------------------------------------------------------- lifecycle -
    def _on_close(self) -> None:
        self._cleanup()
        try:
            self.window.destroy()
        except Exception:
            pass

    def _cleanup(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self._stream_token is not None:
                chat_service.unsubscribe(self._stream_token)
        except Exception:
            pass
        self._stream_token = None
        try:
            if self._notif_sub is not None:
                notification_center.unsubscribe(self._notif_sub)
        except Exception:
            pass
        self._notif_sub = None

    def _on_destroy(self, event) -> None:
        if str(getattr(event, "widget", "")) == str(self.window):
            self._cleanup()


__all__ = ["open_connected_window"]
