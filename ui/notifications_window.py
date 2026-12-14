"""Notification Center window (Phase D) — personal online inbox.

Lists persistent account notifications with category/status filters,
search, read/unread/archive actions and server-side preferences. All
backend calls run on worker threads via ``core.connected.notifications``;
results return through ``window.after(0, ...)``. The inbox on the server
is the source of truth — nothing is cached authoritatively here.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

import customtkinter as ctk

from core.connected.notifications import notification_center
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import clear_window_content, register_window
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING
from ui.dialogs import open_dialog

logger = get_logger("NotificationCenter")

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
UNREAD_DOT = SUCCESS

CATEGORIES = ["", "system", "security", "account", "announcement",
              "update", "maintenance", "general"]
STATUS_FILTERS = ["", "unread", "read"]


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt
        mins = int(delta.total_seconds() // 60)
        if mins < 1:
            return T("notif.time.now")
        if mins < 60:
            return T("notif.time.minutes", n=mains)
        if mins < 60 * 24:
            return T("notif.time.hours", n=mins // 60)
        return T("notif.time.days", n=mins // (60 * 24))
    except Exception:
        return ""


def open_notifications_window(app: Any) -> ctk.CTkToplevel:
    window = ctk.CTkToplevel(app)
    window.title(T("notif.window.title"))
    window.geometry("760x640")
    window.minsize(620, 480)
    window.configure(fg_color=BG)
    register_window(window, "NOTIFICATIONS")
    _Controller(window, app=app)
    return window


class _Controller:
    def __init__(self, window: ctk.CTkToplevel,
                 app: Any = None) -> None:
        self.window = window
        self.app = app
        self.items: list[dict[str, Any]] = []
        self.selected_id: str | None = None
        self._sub_token: str | None = None
        self._closed = False
        try:
            self._sub_token = notification_center.subscribe(
                self._on_sse_event, self._on_sse_status)
        except Exception:
            self._sub_token = None
        self.window.bind("<Destroy>", self._on_destroy)
        self._render()
        from ui import auth_gate
        auth_gate.watch_auth(self.window, lambda _s: self._render())

    def _on_sse_event(self, evt: dict) -> None:
        """SSE ping — refetch badge + inbox (inbox is source of truth)."""
        _post(self.window, self._on_sse_event_ui)

    def _on_sse_event_ui(self) -> None:
        if self._closed or not self.window.winfo_exists():
            return
        self._poll_once(force=True)
        self._apply_filters()

    def _on_sse_status(self, status: str) -> None:
        pass  # status surfaced via realtime_active() in the poll path

    def _on_destroy(self, event) -> None:
        if str(getattr(event, "widget", "")) == str(self.window):
            self._closed = True
            try:
                notification_center.unsubscribe(self._sub_token)
            except Exception:
                pass
            self._sub_token = None

    # ------------------------------------------------------------ render
    def _render(self) -> None:
        clear_window_content(self.window)
        root = ctk.CTkFrame(self.window, fg_color="transparent")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        # ---- header ----
        header = ctk.CTkFrame(root, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(header, text=T("notif.window.title"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT_COLOR).pack(side="left")
        self.badge_lbl = ctk.CTkLabel(
            header, text="", font=("Segoe UI", 10, "bold"),
            text_color=OK_COLOR)
        self.badge_lbl.pack(side="left", padx=(10, 0))

        btns = ctk.CTkFrame(header, fg_color="transparent")
        btns.pack(side="right")
        self.refresh_btn = ctk.CTkButton(
            btns, text=T("notif.refresh"), width=90, height=30,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self._refresh)
        self.refresh_btn.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text=T("notif.prefs"), width=90, height=30,
            corner_radius=6, fg_color="transparent",
            hover_color="#16283C", text_color=MUTED_COLOR,
            font=("Segoe UI", 10),
            command=self._open_prefs).pack(side="left")

        if not notification_center.is_available():
            self._render_signed_out(root)
            return

        # ---- filter bar ----
        bar = ctk.CTkFrame(root, fg_color=CARD_BG, corner_radius=8,
                           border_width=1, border_color=BORDER_COLOR)
        bar.pack(fill="x", pady=(0, 10))

        self.cat_var = ctk.StringVar(value="")
        self.status_var = ctk.StringVar(value="")
        self.search_var = ctk.StringVar(value="")

        ctk.CTkOptionMenu(
            bar, values=[T(f"notif.cat.{c}") if c else T("notif.cat.all")
                         for c in CATEGORIES],
            variable=self.cat_var, width=130, height=30,
            fg_color="#0D1724", button_color=ACCENT,
            button_hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
            font=("Segoe UI", 10),
            command=lambda _v: self._apply_filters()).pack(
            side="left", padx=(10, 6), pady=8)
        # map display label back to category key
        self._cat_labels = {T(f"notif.cat.{c}") if c
                            else T("notif.cat.all"): c
                            for c in CATEGORIES}

        ctk.CTkOptionMenu(
            bar, values=[T("notif.status.all"), T("notif.status.unread"),
                         T("notif.status.read")],
            variable=self.status_var, width=120, height=30,
            fg_color="#0D1724", button_color=ACCENT,
            button_hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
            font=("Segoe UI", 10),
            command=lambda _v: self._apply_filters()).pack(
            side="left", padx=6)

        self.search_entry = ctk.CTkEntry(
            bar, textvariable=self.search_var, width=200, height=30,
            placeholder_text=T("notif.search_ph"),
            fg_color="#0D1724", border_color=BORDER_COLOR,
            font=("Segoe UI", 10))
        self.search_entry.pack(side="left", padx=6)
        from core import text_limits
        text_limits.guard_paste(self.search_entry, "search")
        self.search_entry.bind("<Return>", lambda _e: self._apply_filters())

        self.archived_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            bar, text=T("notif.show_archived"), variable=self.archived_var,
            command=self._apply_filters, font=("Segoe UI", 9),
            text_color=MUTED_COLOR, fg_color=ACCENT,
            hover_color=ACCENT_HOVER).pack(side="left", padx=(10, 6))

        # default display values for the two option menus
        self.cat_var.set(T("notif.cat.all"))
        self.status_var.set(T("notif.status.all"))

        # ---- body: list + detail ----
        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True)

        left = ctk.CTkFrame(body, fg_color=CARD_BG, corner_radius=8,
                            border_width=1, border_color=BORDER_COLOR,
                            width=330)
        left.pack(side="left", fill="both", padx=(0, 10))
        left.pack_propagate(False)
        ctk.CTkLabel(left, text=T("notif.list.title"),
                     font=("Segoe UI", 11, "bold"), text_color=TEXT_COLOR,
                     anchor="w").pack(fill="x", padx=12, pady=(10, 6))
        self.list_frame = ctk.CTkScrollableFrame(
            left, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        right = ctk.CTkFrame(body, fg_color=CARD_BG, corner_radius=8,
                             border_width=1, border_color=BORDER_COLOR)
        right.pack(side="left", fill="both", expand=True)
        self.detail_frame = ctk.CTkFrame(right, fg_color="transparent")
        self.detail_frame.pack(fill="both", expand=True, padx=16, pady=16)
        self._render_detail_placeholder()

        self.status_lbl = ctk.CTkLabel(
            root, text="", font=("Segoe UI", 10), text_color=MUTED_COLOR,
            anchor="w")
        self.status_lbl.pack(fill="x", pady=(8, 0))

        self._start_poll()
        self._refresh()

    def _render_signed_out(self, root) -> None:
        card = ctk.CTkFrame(root, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR)
        card.pack(fill="both", expand=True)
        ctk.CTkLabel(card, text=T("notif.signed_out.title"),
                     font=("Segoe UI", 14, "bold"),
                     text_color=TEXT_COLOR).pack(pady=(30, 8))
        ctk.CTkLabel(card, text=T("notif.signed_out.body"),
                     font=("Segoe UI", 11), text_color=MUTED_COLOR,
                     wraplength=420, justify="center").pack(pady=(0, 16))
        from ui import auth_gate
        app = getattr(self, "app", None) or self.window.master

        def _alive() -> bool:
            try:
                return bool(self.window.winfo_exists())
            except Exception:
                return False

        auth_gate._gate_button(
            card,
            lambda: auth_gate.request_login(
                app, return_app="Notifications", alive=_alive)
        ).pack(pady=(0, 20))

    # ----------------------------------------------------------- filters
    def _apply_filters(self) -> None:
        cat_key = self._cat_labels.get(self.cat_var.get(), "")
        status_map = {T("notif.status.unread"): "unread",
                      T("notif.status.read"): "read"}
        sf = status_map.get(self.status_var.get())
        self._load(cat=cat_key or None, status=sf,
                   archived=self.archived_var.get(),
                   search=self.search_var.get().strip() or None)

    # ------------------------------------------------------------ load
    def _start_poll(self) -> None:
        """Periodic unread-count refresh — the documented fallback for
        realtime. SSE pings (when connected elsewhere) still land via
        inbox refetches; the inbox is the source of truth."""
        self.window.after(2000, self._poll_once)

    def _poll_once(self, force: bool = False) -> None:
        if self._closed or not self.window.winfo_exists():
            return

        def _work() -> None:
            # SSE is the preferred channel: while it is demonstrably
            # live, pings drive refreshes and polling is suppressed —
            # unless the caller forces a one-shot refresh (SSE event).
            if not force and notification_center.realtime_active():
                def _skip() -> None:
                    if self.window.winfo_exists():
                        self.window.after(
                            notification_center.POLL_INTERVAL_SECONDS
                            * 1000, self._poll_once)
                _post(self.window, _skip)
                return
            res = notification_center.unread_count()

            def _done() -> None:
                if not self.window.winfo_exists():
                    return
                if res.ok and isinstance(res.data, int):
                    self.badge_lbl.configure(
                        text=T("notif.unread_badge", n=res.data)
                        if res.data else "")
                self.window.after(
                    notification_center.POLL_INTERVAL_SECONDS * 1000,
                    self._poll_once)
            _post(self.window, _done)
        threading.Thread(target=_work, daemon=True).start()

    def _refresh(self) -> None:
        self._apply_filters()

    def _load(self, *, cat=None, status=None, archived=False,
              search=None) -> None:
        self.status_lbl.configure(text=T("notif.loading"),
                                  text_color=MUTED_COLOR)
        for child in self.list_frame.winfo_children():
            child.destroy()

        def _work() -> None:
            res = notification_center.inbox(
                category=cat, status_filter=status, archived=archived,
                search=search, page_size=50)

            def _done() -> None:
                if not self.window.winfo_exists():
                    return
                if not res.ok:
                    msg = (T("notif.offline") if res.offline
                           else T("notif.error", msg=res.message))
                    self.status_lbl.configure(
                        text=msg, text_color=WARN_COLOR)
                    ctk.CTkLabel(
                        self.list_frame, text=msg,
                        font=("Segoe UI", 10), text_color=MUTED_COLOR,
                        wraplength=280, justify="left").pack(
                        padx=8, pady=12, anchor="w")
                    return
                self.items = res.data if isinstance(res.data, list) else []
                self._paint_list()
                if not self.items:
                    self.status_lbl.configure(
                        text=T("notif.empty"), text_color=MUTED_COLOR)
                else:
                    self.status_lbl.configure(text="")
                    # auto-open first unread if nothing selected
                    if self.selected_id is None:
                        for it in self.items:
                            if not it.get("read"):
                                self._select(it)
                                break
            _post(self.window, _done)
        threading.Thread(target=_work, daemon=True).start()

    def _paint_list(self) -> None:
        for child in self.list_frame.winfo_children():
            child.destroy()
        for item in self.items:
            self._paint_row(item)

    def _paint_row(self, item: dict[str, Any]) -> None:
        unread = not item.get("read")
        row = ctk.CTkFrame(self.list_frame, fg_color="#0D1724",
                           corner_radius=6, border_width=1,
                           border_color=BORDER_COLOR if not unread
                           else ACCENT_HOVER)
        row.pack(fill="x", pady=3)
        # CTkButton grids its internal label — it cannot host children.
        # The whole row is the click target instead (bound after the
        # inner widgets exist so every descendant receives the binding).
        def _select_row(_e=None, i=item):
            self._select(i)

        inner = ctk.CTkFrame(row, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=10, pady=8)

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x")
        if unread:
            ctk.CTkLabel(top, text="●", font=("Segoe UI", 9),
                         text_color=UNREAD_DOT).pack(side="left",
                                                    padx=(0, 6))
        ctk.CTkLabel(top, text=str(item.get("title", ""))[:80],
                     font=("Segoe UI", 10, "bold" if unread else "normal"),
                     text_color=TEXT_COLOR if unread else MUTED_COLOR,
                     anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(top, text=_fmt_time(item.get("created_at")),
                     font=("Segoe UI", 8), text_color=MUTED_COLOR,
                     anchor="e").pack(side="right", padx=(8, 0))

        cat = str(item.get("category", ""))
        if cat:
            ctk.CTkLabel(inner, text=T(f"notif.cat.{cat}"),
                         font=("Segoe UI", 8), text_color=MUTED_COLOR,
                         anchor="w").pack(fill="x", pady=(2, 0))

        def _walk(w):
            w.bind("<Button-1>", _select_row)
            for child in w.winfo_children():
                _walk(child)
        _walk(row)

    # ------------------------------------------------------------ detail
    def _render_detail_placeholder(self) -> None:
        for child in self.detail_frame.winfo_children():
            child.destroy()
        ctk.CTkLabel(self.detail_frame, text=T("notif.detail.empty"),
                     font=("Segoe UI", 11), text_color=MUTED_COLOR,
                     justify="left", wraplength=380).pack(
            anchor="w", pady=20)

    def _select(self, item: dict[str, Any]) -> None:
        self.selected_id = item.get("id")
        for child in self.detail_frame.winfo_children():
            child.destroy()

        nid = self.selected_id
        title = ctk.CTkLabel(self.detail_frame,
                             text=str(item.get("title", "")),
                             font=("Segoe UI", 13, "bold"),
                             text_color=TEXT_COLOR, anchor="w",
                             wraplength=380, justify="left")
        title.pack(fill="x", pady=(0, 4))

        cat_key = str(item.get("category", ""))
        prio_key = str(item.get("priority", "normal"))
        meta = ctk.CTkLabel(
            self.detail_frame,
            text=(f"{T(f'notif.cat.{cat_key}')}"
                  f"  ·  {T(f'notif.prio.{prio_key}')}"
                  f"  ·  {_fmt_time(item.get('created_at'))}"),
            font=("Segoe UI", 9), text_color=MUTED_COLOR, anchor="w")
        meta.pack(fill="x", pady=(0, 10))

        body_lbl = ctk.CTkLabel(self.detail_frame,
                                text=str(item.get("body", "")),
                                font=("Segoe UI", 11),
                                text_color=TEXT_COLOR, anchor="w",
                                wraplength=380, justify="left")
        body_lbl.pack(fill="x", pady=(0, 14))

        # mark read on open
        if not item.get("read"):
            def _mark() -> None:
                notification_center.mark_read(nid)
            threading.Thread(target=_mark, daemon=True).start()
            item["read"] = True

        acts = ctk.CTkFrame(self.detail_frame, fg_color="transparent")
        acts.pack(fill="x", pady=(6, 0))

        # Deep link (WP-Connected-11B): metadata is only a hint — the
        # Connected window re-fetches the destination through the
        # authenticated services, re-checking all permissions.
        from core.connected import navigation as _nav
        dest = _nav.destination_from_metadata(item.get("metadata"))
        if dest is not None:
            def _open_dest(d=dest):
                app = self.app or self.window.master
                _nav.activate_connected(app, d)
            ctk.CTkButton(
                acts, text=T("notif.open_link"), width=110, height=28,
                corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                text_color=TEXT_COLOR, font=("Segoe UI", 10),
                command=_open_dest).pack(side="left", padx=(0, 6))

        def _action(fn, refresh=True):
            def _run():
                fn(nid)
                if refresh:
                    def _later() -> None:
                        # `after` events outlive the window — don't
                        # touch widgets of a destroyed toplevel.
                        if self.window.winfo_exists():
                            self._apply_filters()
                    try:
                        self.window.after(300, _later)
                    except Exception:
                        pass
            threading.Thread(target=_run, daemon=True).start()

        if item.get("archived"):
            ctk.CTkButton(
                acts, text=T("notif.action.unarchive_hint"),
                state="disabled", height=30, fg_color="transparent",
                text_color=MUTED_COLOR).pack(side="left")
        else:
            ctk.CTkButton(
                acts, text=(T("notif.action.mark_unread")
                            if item.get("read")
                            else T("notif.action.mark_read")),
                width=120, height=30, corner_radius=6,
                fg_color="transparent", hover_color="#16283C",
                text_color=TEXT_COLOR, font=("Segoe UI", 10),
                command=lambda: _action(
                    notification_center.mark_unread
                    if item.get("read")
                    else notification_center.mark_read)).pack(
                side="left", padx=(0, 6))
            ctk.CTkButton(
                acts, text=T("notif.action.archive"), width=110,
                height=30, corner_radius=6, fg_color="transparent",
                hover_color="#16283C", text_color=MUTED_COLOR,
                font=("Segoe UI", 10),
                command=lambda: _action(notification_center.archive)
            ).pack(side="left")

        if item.get("expires_at"):
            ctk.CTkLabel(
                self.detail_frame,
                text=T("notif.expires", when=_fmt_time(
                    item.get("expires_at"))),
                font=("Segoe UI", 9), text_color=MUTED_COLOR,
                anchor="w").pack(fill="x", pady=(10, 0))

        self._paint_list()  # refresh read-state dots

    # --------------------------------------------------------- preferences
    def _open_prefs(self) -> None:
        dlg = open_dialog(self.window, title=T("notif.prefs.title"),
                          geometry="380x380", modal=False,
                          escape_closes=True, resizable=True)
        dlg.configure(fg_color=BG)

        ctk.CTkLabel(dlg, text=T("notif.prefs.subtitle"),
                     font=("Segoe UI", 11), text_color=MUTED_COLOR,
                     wraplength=340, justify="left").pack(
            anchor="w", padx=18, pady=(16, 8))

        holder: dict[str, Any] = {"vars": {}, "rows": {}}
        status_lbl = ctk.CTkLabel(dlg, text="", font=("Segoe UI", 10),
                                  text_color=MUTED_COLOR, anchor="w")

        def _load() -> None:
            res = notification_center.preferences()

            def _done() -> None:
                if not dlg.winfo_exists():
                    return
                if not res.ok:
                    status_lbl.configure(
                        text=T("notif.offline") if res.offline
                        else T("notif.error", msg=res.message))
                    status_lbl.pack(fill="x", padx=18)
                    return
                prefs = (res.data or {}).get("preferences", [])
                for p in prefs:
                    cat = p["category"]
                    var = ctk.BooleanVar(value=bool(p["enabled"]))
                    holder["vars"][cat] = var
                    row = ctk.CTkFrame(dlg, fg_color="transparent")
                    row.pack(fill="x", padx=18, pady=2)
                    lbl = ctk.CTkLabel(
                        row, text=T(f"notif.cat.{cat}"),
                        font=("Segoe UI", 10), text_color=TEXT_COLOR,
                        anchor="w")
                    lbl.pack(side="left")
                    if p.get("mandatory"):
                        ctk.CTkLabel(row, text=T("notif.prefs.mandatory"),
                                     font=("Segoe UI", 8),
                                     text_color=OK_COLOR).pack(
                            side="left", padx=(8, 0))
                        # mandatory shown but locked
                        var.set(True)
                    chk = ctk.CTkCheckBox(
                        row, text="", variable=var,
                        state="disabled" if p.get("mandatory")
                        else "normal",
                        fg_color=ACCENT, hover_color=ACCENT_HOVER)
                    chk.pack(side="right")
            _post(self.window, _done)
        threading.Thread(target=_load, daemon=True).start()

        def _save() -> None:
            enabled = {cat: bool(v.get())
                       for cat, v in holder["vars"].items()}
            status_lbl.configure(text=T("notif.prefs.saving"))
            status_lbl.pack(fill="x", padx=18)

            def _work() -> None:
                res = notification_center.update_preferences(enabled)

                def _done() -> None:
                    if not dlg.winfo_exists():
                        return
                    status_lbl.configure(
                        text=(T("notif.prefs.saved") if res.ok
                              else T("notif.error", msg=res.message)),
                        text_color=OK_COLOR if res.ok else BAD_COLOR)
                _post(self.window, _done)
            threading.Thread(target=_work, daemon=True).start()

        ctk.CTkButton(dlg, text=T("notif.prefs.save"), height=34,
                      corner_radius=8, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                      font=("Segoe UI", 11, "bold"),
                      command=_save).pack(fill="x", padx=18, pady=16)
