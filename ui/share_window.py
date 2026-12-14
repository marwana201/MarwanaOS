"""MarwanaOS Share management window (Phase E).

Lets a signed-in user publish local .mwb Whiteboards, create and manage
secure share links (permission, optional password, optional expiry),
share with specific accounts, and inspect documents shared with them.
All backend calls run on worker threads via ``core.connected.share``;
results return through ``window.after(0, ...)``. Plaintext link tokens
exist only in the creation response — they are never retrievable again
and are never persisted by this window.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

import customtkinter as ctk
from tkinter import filedialog, messagebox

from core import text_limits
from core.connected.share import share_service
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import clear_window_content, register_window
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

logger = get_logger("ShareWindow")

def _post(window, fn, *args) -> None:
    """Marshal a callback onto the Tk thread; no-op if the window is
    already destroyed (worker threads can outlive their window)."""
    try:
        window.after(0, fn, *args)
    except Exception:
        pass


BG = "#0B131E"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
OK_COLOR = SUCCESS
WARN_COLOR = WARNING
BAD_COLOR = DANGER
ACCENT = PANEL_ACTIVE
ACCENT_HOVER = "#234668"


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _fmt_dt(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return str(iso)


def open_share_window(app: Any):
    from ui.beta_gate import ensure_beta_ack
    if not ensure_beta_ack("share", parent=app):
        return None
    window = ctk.CTkToplevel(app)
    window.title(T("share.window.title"))
    window.geometry("980x680")
    window.minsize(820, 560)
    window.configure(fg_color=BG)
    register_window(window, "SHARE")
    _Controller(window, app=app)
    return window


class _Controller:
    def __init__(self, window: ctk.CTkToplevel,
                 app: Any = None) -> None:
        self.window = window
        self.app = app
        self.documents: list[dict[str, Any]] = []
        self.shared_with_me: list[dict[str, Any]] = []
        self.selected_doc: dict[str, Any] | None = None
        self.links: list[dict[str, Any]] = []
        self.shares: list[dict[str, Any]] = []
        self._closed = False
        window.bind("<Destroy>", self._on_widget_destroy)
        self._render()
        from ui import auth_gate
        auth_gate.watch_auth(self.window, lambda _s: self._render())

    # ------------------------------------------------------------ render
    def _render(self) -> None:
        clear_window_content(self.window)
        root = ctk.CTkFrame(self.window, fg_color="transparent")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(header, text=T("share.window.title"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT_COLOR).pack(side="left")
        btns = ctk.CTkFrame(header, fg_color="transparent")
        btns.pack(side="right")
        ctk.CTkButton(
            btns, text=T("share.publish"), width=130, height=30,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self._publish_dialog).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("share.refresh"), width=90, height=30,
            corner_radius=6, fg_color="transparent",
            hover_color="#16283C", text_color=MUTED_COLOR,
            font=("Segoe UI", 10),
            command=self._refresh).pack(side="left")

        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # ---- left: document list ----
        left = ctk.CTkFrame(body, width=320, fg_color=CARD_BG,
                            corner_radius=10, border_width=1,
                            border_color=BORDER_COLOR)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)
        ctk.CTkLabel(left, text=T("share.documents"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w",
                                                 padx=12, pady=(10, 4))
        self.doc_scroll = ctk.CTkScrollableFrame(
            left, fg_color="transparent")
        self.doc_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        ctk.CTkLabel(left, text=T("share.shared_with_me"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w",
                                                 padx=12, pady=(4, 4))
        self.me_scroll = ctk.CTkScrollableFrame(
            left, fg_color="transparent", height=140)
        self.me_scroll.pack(fill="x", padx=8, pady=(0, 8))

        # ---- right: detail ----
        right = ctk.CTkFrame(body, fg_color=CARD_BG, corner_radius=10,
                             border_width=1, border_color=BORDER_COLOR)
        right.pack(side="left", fill="both", expand=True)
        self.detail = ctk.CTkFrame(right, fg_color="transparent")
        self.detail.pack(fill="both", expand=True, padx=14, pady=14)
        self._render_detail_placeholder()

        if not share_service.is_available():
            self._render_signed_out()
            return
        self._refresh()

    def _render_detail_placeholder(self) -> None:
        for child in self.detail.winfo_children():
            child.destroy()
        ctk.CTkLabel(
            self.detail, text=T("share.select_doc"),
            font=("Segoe UI", 13), text_color=MUTED_COLOR,
            wraplength=420).pack(expand=True)

    def _render_signed_out(self) -> None:
        for child in self.detail.winfo_children():
            child.destroy()
        from ui import auth_gate
        app = self.app or self.window.master
        wrap = ctk.CTkFrame(self.detail, fg_color="transparent")
        wrap.pack(expand=True)
        auth_gate.login_card(
            wrap, app,
            body_key="share.signed_out",
            return_app="MarwanaOS Share").pack()

    def _on_widget_destroy(self, event) -> None:
        # Programmatic destroy() bypasses WM_DELETE_WINDOW; Tk `after`
        # callbacks are interpreter-level and still fire — mark closed
        # so queued workers can't touch dead widgets.
        if getattr(event, "widget", None) is self.window:
            self._closed = True

    # ------------------------------------------------------------- data
    def _bg(self, fn, done):
        def work():
            res = fn()
            _post(self.window, self._deliver, done, res)
        threading.Thread(target=work, daemon=True).start()

    def _deliver(self, done, res) -> None:
        if not self._closed:
            done(res)

    def _refresh(self) -> None:
        def done(res):
            if res.ok:
                self.documents = res.data or []
                self._render_doc_list()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(share_service.documents, done)
        def done2(res):
            if res.ok:
                self.shared_with_me = res.data or []
                self._render_shared_with_me()
        self._bg(share_service.shared_with_me, done2)

    def _render_doc_list(self) -> None:
        for child in self.doc_scroll.winfo_children():
            child.destroy()
        if not self.documents:
            ctk.CTkLabel(self.doc_scroll, text=T("share.no_docs"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR,
                         wraplength=280).pack(anchor="w", pady=8)
            return
        for doc in self.documents:
            name = doc.get("display_name") or doc.get("filename") \
                or doc.get("id", "")[:8]
            status = doc.get("status", "")
            links = doc.get("active_link_count") or 0
            shares_n = doc.get("shared_account_count") or 0
            btn = ctk.CTkButton(
                self.doc_scroll, text=(
                    f"{name}\n"
                    f"{status} · v{doc.get('current_version', 0)} · "
                    f"{links} link(s) · {shares_n} shared"),
                anchor="w", height=52, corner_radius=6,
                fg_color=CARD_BG if self.selected_doc and
                self.selected_doc.get("id") == doc.get("id") else ACCENT,
                hover_color="#1A2C40", text_color=TEXT_COLOR,
                font=("Segoe UI", 10),
                command=lambda d=doc: self._select_doc(d))
            btn.pack(fill="x", pady=3)

    def _render_shared_with_me(self) -> None:
        for child in self.me_scroll.winfo_children():
            child.destroy()
        if not self.shared_with_me:
            ctk.CTkLabel(self.me_scroll, text=T("share.none_shared"),
                         font=("Segoe UI", 10),
                         text_color=MUTED_COLOR).pack(anchor="w")
            return
        for doc in self.shared_with_me:
            name = doc.get("display_name") or doc.get("filename") \
                or doc.get("id", "")[:8]
            perm = doc.get("permission", "viewer")
            row = ctk.CTkFrame(self.me_scroll, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=f"{name} · {perm}",
                         font=("Segoe UI", 10),
                         text_color=TEXT_COLOR, anchor="w").pack(
                             side="left", fill="x", expand=True)
            ctk.CTkButton(
                row, text=T("share.download"), width=80, height=22,
                corner_radius=5, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                text_color=TEXT_COLOR, font=("Segoe UI", 9),
                command=lambda d=doc: self._download_shared(d)
            ).pack(side="right", padx=(4, 0))

    def _select_doc(self, doc: dict[str, Any]) -> None:
        self.selected_doc = doc
        self._render_doc_list()
        self._render_detail()

    # ------------------------------------------------------------ detail
    def _render_detail(self) -> None:
        for child in self.detail.winfo_children():
            child.destroy()
        doc = self.selected_doc
        if not doc:
            self._render_detail_placeholder()
            return
        name = doc.get("display_name") or doc.get("filename") or ""
        ctk.CTkLabel(self.detail, text=name,
                     font=("Segoe UI", 15, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w")
        ctk.CTkLabel(
            self.detail,
            text=(f"{doc.get('doc_type')} · v{doc.get('current_version')} · "
                  f"{doc.get('size_bytes', 0)} bytes · "
                  f"{doc.get('status')} · {_fmt_dt(doc.get('updated_at'))}"),
            font=("Segoe UI", 10), text_color=MUTED_COLOR,
            wraplength=560).pack(anchor="w", pady=(2, 10))

        tabs = ctk.CTkFrame(self.detail, fg_color="transparent")
        tabs.pack(fill="x", pady=(0, 8))
        for label, key in ((T("share.tab.links"), "links"),
                           (T("share.tab.people"), "people")):
            ctk.CTkButton(
                tabs, text=label, width=110, height=28,
                corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                text_color=TEXT_COLOR, font=("Segoe UI", 10),
                command=lambda k=key: self._render_tab(k)
            ).pack(side="left", padx=(0, 6))
        self._tab_body = ctk.CTkFrame(self.detail, fg_color="transparent")
        self._tab_body.pack(fill="both", expand=True)
        self._render_tab("links")

    def _render_tab(self, which: str) -> None:
        for child in self._tab_body.winfo_children():
            child.destroy()
        if which == "links":
            self._render_links_tab()
        else:
            self._render_people_tab()

    def _load_links(self) -> None:
        doc = self.selected_doc
        if not doc:
            return
        def done(res):
            if res.ok:
                self.links = res.data or []
                self._render_links_list()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(lambda: share_service.list_links(doc["id"]), done)

    def _render_links_tab(self) -> None:
        # create-link form
        form = ctk.CTkFrame(self._tab_body, fg_color=CARD_BG,
                            corner_radius=8, border_width=1,
                            border_color=BORDER_COLOR)
        form.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(form, text=T("share.new_link"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w",
                                                 padx=10, pady=(8, 4))
        row = ctk.CTkFrame(form, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=4)
        self.link_perm = ctk.CTkOptionMenu(
            row, values=["viewer", "editor"], width=100,
            fg_color=ACCENT, button_color=ACCENT_HOVER,
            text_color=TEXT_COLOR)
        self.link_perm.set("viewer")
        self.link_perm.pack(side="left", padx=(0, 8))
        self.link_password = ctk.CTkEntry(
            row, placeholder_text=T("share.link_password_ph"),
            width=160, fg_color="#0D1724", border_color=BORDER_COLOR,
            text_color=TEXT_COLOR)
        self.link_password.pack(side="left", padx=(0, 8))
        self.link_expiry = ctk.CTkEntry(
            row, placeholder_text=T("share.link_expiry_ph"),
            width=150, fg_color="#0D1724", border_color=BORDER_COLOR,
            text_color=TEXT_COLOR)
        self.link_expiry.pack(side="left", padx=(0, 8))
        text_limits.guard_paste(self.link_password, "password")
        text_limits.guard_paste(self.link_expiry, "title")
        ctk.CTkButton(
            row, text=T("share.create_link"), width=100, height=28,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self._create_link).pack(side="left")
        ctk.CTkLabel(
            form, text=T("share.expiry_hint"),
            font=("Segoe UI", 9), text_color=MUTED_COLOR,
            wraplength=520).pack(anchor="w", padx=10, pady=(0, 8))

        self.links_scroll = ctk.CTkScrollableFrame(
            self._tab_body, fg_color="transparent")
        self.links_scroll.pack(fill="both", expand=True)
        self._load_links()

    def _render_links_list(self) -> None:
        for child in self.links_scroll.winfo_children():
            child.destroy()
        if not self.links:
            ctk.CTkLabel(self.links_scroll, text=T("share.no_links"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w")
            return
        for link in self.links:
            state = ("revoked" if link.get("revoked")
                     else "expired" if link.get("expired")
                     else "active")
            row = ctk.CTkFrame(self.links_scroll, fg_color=CARD_BG,
                               corner_radius=6, border_width=1,
                               border_color=BORDER_COLOR)
            row.pack(fill="x", pady=3)
            info = (f"{link.get('permission')} · {state} · "
                    f"{link.get('access_count', 0)} "
                    f"{T('share.accesses')} · "
                    f"{T('share.expires')}: "
                    f"{_fmt_dt(link.get('expires_at')) or '—'}")
            ctk.CTkLabel(row, text=info,
                         font=("Segoe UI", 10),
                         text_color=TEXT_COLOR if state == "active"
                         else MUTED_COLOR, anchor="w",
                         wraplength=480).pack(
                             side="left", fill="x", expand=True,
                             padx=(10, 4), pady=6)
            if link.get("has_password"):
                ctk.CTkLabel(row, text="🔒", font=("Segoe UI", 10)
                             ).pack(side="left")
            if state == "active" and self.selected_doc:
                perm_menu = ctk.CTkOptionMenu(
                    row, values=["viewer", "editor"], width=86,
                    fg_color=ACCENT, button_color=ACCENT_HOVER,
                    text_color=TEXT_COLOR, font=("Segoe UI", 9),
                    command=lambda v, l=link: self._change_link_perm(l, v))
                perm_menu.set(link.get("permission", "viewer"))
                perm_menu.pack(side="left", padx=2)
                ctk.CTkButton(
                    row, text=T("share.revoke"), width=64, height=24,
                    corner_radius=5, fg_color="#3A1D22",
                    hover_color="#4A2430", text_color="#FF9B9B",
                    font=("Segoe UI", 9),
                    command=lambda l=link: self._revoke_link(l)
                ).pack(side="left", padx=2)

    def _render_people_tab(self) -> None:
        form = ctk.CTkFrame(self._tab_body, fg_color=CARD_BG,
                            corner_radius=8, border_width=1,
                            border_color=BORDER_COLOR)
        form.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(form, text=T("share.new_account_share"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w",
                                                 padx=10, pady=(8, 4))
        row = ctk.CTkFrame(form, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=4)
        self.share_recipient = ctk.CTkEntry(
            row, placeholder_text=T("share.recipient_ph"),
            width=200, fg_color="#0D1724", border_color=BORDER_COLOR,
            text_color=TEXT_COLOR)
        self.share_recipient.pack(side="left", padx=(0, 8))
        text_limits.guard_paste(self.share_recipient, "share_recipient")
        self.share_perm = ctk.CTkOptionMenu(
            row, values=["viewer", "editor"], width=100,
            fg_color=ACCENT, button_color=ACCENT_HOVER,
            text_color=TEXT_COLOR)
        self.share_perm.set("viewer")
        self.share_perm.pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            row, text=T("share.share"), width=90, height=28,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self._create_share).pack(side="left")
        ctk.CTkLabel(
            form, text=T("share.recipient_hint"),
            font=("Segoe UI", 9), text_color=MUTED_COLOR,
            wraplength=520).pack(anchor="w", padx=10, pady=(0, 8))

        self.shares_scroll = ctk.CTkScrollableFrame(
            self._tab_body, fg_color="transparent")
        self.shares_scroll.pack(fill="both", expand=True)
        self._load_shares()

    def _load_shares(self) -> None:
        doc = self.selected_doc
        if not doc:
            return
        def done(res):
            if res.ok:
                self.shares = [s for s in (res.data or [])
                               if not s.get("revoked")]
                self._render_shares_list()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(lambda: share_service.list_shares(doc["id"]), done)

    def _render_shares_list(self) -> None:
        for child in self.shares_scroll.winfo_children():
            child.destroy()
        if not self.shares:
            ctk.CTkLabel(self.shares_scroll, text=T("share.no_shares"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w")
            return
        for share in self.shares:
            row = ctk.CTkFrame(self.shares_scroll, fg_color=CARD_BG,
                               corner_radius=6, border_width=1,
                               border_color=BORDER_COLOR)
            row.pack(fill="x", pady=3)
            who = share.get("recipient_username") or \
                (share.get("recipient_user_id") or "")[:8]
            ctk.CTkLabel(row, text=f"{who} · {share.get('permission')}",
                         font=("Segoe UI", 10), text_color=TEXT_COLOR,
                         anchor="w").pack(
                             side="left", fill="x", expand=True,
                             padx=(10, 4), pady=6)
            perm_menu = ctk.CTkOptionMenu(
                row, values=["viewer", "editor"], width=86,
                fg_color=ACCENT, button_color=ACCENT_HOVER,
                text_color=TEXT_COLOR, font=("Segoe UI", 9),
                command=lambda v, s=share: self._change_share_perm(s, v))
            perm_menu.set(share.get("permission", "viewer"))
            perm_menu.pack(side="left", padx=2)
            ctk.CTkButton(
                row, text=T("share.revoke"), width=64, height=24,
                corner_radius=5, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 9),
                command=lambda s=share: self._revoke_share(s)
            ).pack(side="left", padx=2)

    # --------------------------------------------------------- actions
    def _publish_dialog(self) -> None:
        path = filedialog.askopenfilename(
            title=T("share.publish"),
            filetypes=[("MarwanaOS Whiteboard", "*.mwb"),
                       ("All files", "*.*")])
        if not path:
            return
        self._toast(T("share.publishing"))
        def done(res):
            if res.ok:
                self._toast(T("share.published"))
                self._refresh()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(lambda: share_service.publish_file(path), done)

    def _create_link(self) -> None:
        doc = self.selected_doc
        if not doc:
            return
        password = self.link_password.get().strip() or None
        expiry = self.link_expiry.get().strip() or None
        if expiry:
            try:
                datetime.fromisoformat(expiry.replace("Z", "+00:00"))
            except ValueError:
                self._toast(T("share.expiry_invalid"), bad=True)
                return
        perm = self.link_perm.get()
        def done(res):
            if res.ok:
                data = res.data or {}
                url = data.get("url", "")
                # Token shown exactly once — copy it now, never stored.
                try:
                    self.window.clipboard_clear()
                    self.window.clipboard_append(url)
                except Exception:
                    pass
                messagebox.showinfo(
                    T("share.link_created_title"),
                    T("share.link_created_msg", url=url))
                self.link_password.delete(0, "end")
                self.link_expiry.delete(0, "end")
                self._load_links()
                self._refresh()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(lambda: share_service.create_link(
            doc["id"], permission=perm, password=password,
            expires_at=expiry), done)

    def _change_link_perm(self, link: dict[str, Any], perm: str) -> None:
        doc = self.selected_doc
        if not doc:
            return
        def done(res):
            if res.ok:
                self._toast(T("share.permission_updated"))
                self._load_links()
                self._refresh()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
                self._load_links()
        self._bg(lambda: share_service.update_link(
            doc["id"], link["id"], permission=perm), done)

    def _revoke_link(self, link: dict[str, Any]) -> None:
        doc = self.selected_doc
        if not doc:
            return
        if not messagebox.askyesno(
                T("share.revoke_link_title"),
                T("share.revoke_link_msg")):
            return
        def done(res):
            if res.ok:
                self._toast(T("share.revoked"))
                self._load_links()
                self._refresh()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(lambda: share_service.revoke_link(doc["id"], link["id"]),
                 done)

    def _create_share(self) -> None:
        doc = self.selected_doc
        if not doc:
            return
        recipient = self.share_recipient.get().strip()
        if not recipient:
            return
        perm = self.share_perm.get()
        def done(res):
            if res.ok:
                self._toast(T("share.shared_ok"))
                self.share_recipient.delete(0, "end")
                self._load_shares()
                self._refresh()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(lambda: share_service.create_share(
            doc["id"], recipient, perm), done)

    def _change_share_perm(self, share: dict[str, Any], perm: str) -> None:
        doc = self.selected_doc
        if not doc:
            return
        def done(res):
            if res.ok:
                self._toast(T("share.permission_updated"))
                self._load_shares()
                self._refresh()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
                self._load_shares()
        self._bg(lambda: share_service.update_share(
            doc["id"], share["id"], perm), done)

    def _revoke_share(self, share: dict[str, Any]) -> None:
        doc = self.selected_doc
        if not doc:
            return
        who = share.get("recipient_username") or \
            (share.get("recipient_user_id") or "")[:8]
        if not messagebox.askyesno(
                T("share.revoke_share_title"),
                T("share.revoke_share_msg", who=who)):
            return
        def done(res):
            if res.ok:
                self._toast(T("share.revoked"))
                self._load_shares()
                self._refresh()
            else:
                self._toast(f"{res.code}: {res.message}", bad=True)
        self._bg(lambda: share_service.revoke_share(doc["id"],
                                                    share["id"]), done)

    def _download_shared(self, doc: dict[str, Any]) -> None:
        path = filedialog.asksaveasfilename(
            title=T("share.download"),
            initialfile=doc.get("filename") or "document.mwb",
            defaultextension=".mwb",
            filetypes=[("MarwanaOS Whiteboard", "*.mwb")])
        if not path:
            return
        def done(res):
            if not res.ok:
                self._toast(f"{res.code}: {res.message}", bad=True)
                return
            import base64
            try:
                raw = base64.b64decode(res.data["content_base64"])
            except Exception:
                self._toast(T("share.download_failed"), bad=True)
                return
            try:
                with open(path, "wb") as fh:
                    fh.write(raw)
                self._toast(T("share.downloaded"))
            except OSError:
                self._toast(T("share.download_failed"), bad=True)
        self._bg(lambda: share_service.document_content(doc["id"]), done)

    # ------------------------------------------------------------ misc
    def _toast(self, msg: str, bad: bool = False) -> None:
        logger.info("share: %s", msg)
        try:
            messagebox.showinfo("MarwanaOS Share", msg)
        except Exception:
            pass


__all__ = ["open_share_window"]
