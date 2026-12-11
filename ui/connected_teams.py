"""Teams surface for the Connected shell (WP-Connected-13.2).

Turns the Teams tab into a workspace home: workspace list with
client-side search, and a per-workspace detail view with Overview,
Members, Resources, Projects and Activity sections — all through the
existing ``workspace_service`` facade (same contracts the standalone
``ui/workspaces_window.py`` uses).

Scope decision (owner-approved D1): everyday collaboration lives here —
create, rename, invite/revoke, leave, projects, resource links, team
chat. Destructive administration (archive/restore/delete/transfer,
member removal/role changes, project archive/restore, resource unlink)
stays in the standalone Workspaces window.

``host`` is the ``ui.connected_window._Controller``: the pane uses its
``_bg``/``_set_status``/``_err``/``_closed`` plumbing and its
``_workspaces``/``_docs`` data. All Tk widgets live under
``host.content``. Module-level helpers are pure so they stay
unit-testable without a display.
"""

from __future__ import annotations

from typing import Any

import customtkinter as ctk
from tkinter import messagebox, simpledialog

from core.connected.workspaces import workspace_service
from core.logger import get_logger
from core.window_manager import clear_window_content
from ui.connected_common import (ACCENT, ACCENT_HOVER, BORDER, CARD,
                                 MUTED, PANEL, TEXT, T, _fmt_time,
                                 _items_list)

logger = get_logger("ConnectedTeams")

MANAGE_ROLES = ("owner", "admin")
INVITABLE_ROLES = ("admin", "member", "viewer")
TEAM_TABS = ("overview", "members", "resources", "projects",
             "activity")


def _can_manage(role: str | None) -> bool:
    """owner/admin may invite, rename, create projects and link
    resources — mirrors the server-side require_role checks."""
    return role in MANAGE_ROLES


def _can_invite(role: str | None) -> bool:
    return _can_manage(role)


def _filter_workspaces(workspaces: list[dict], query: str) -> list[dict]:
    """Client-side name/slug filter — the list endpoint returns all
    memberships already, so no extra request is needed."""
    q = (query or "").strip().lower()
    if not q:
        return list(workspaces)
    return [w for w in workspaces
            if q in str(w.get("name") or "").lower()
            or q in str(w.get("slug") or "").lower()]


def _activity_text(a: dict) -> str:
    actor = (a.get("actor") or {})
    who = actor.get("display_name") or actor.get("username") or "?"
    ts = _fmt_time(a.get("created_at"))
    return " · ".join(p for p in (ts, who, str(a.get("action") or ""))
                      if p)


def _member_label(m: dict) -> str:
    u = m.get("user") or {}
    name = u.get("display_name") or u.get("username") or "?"
    handle = u.get("username")
    label = f"{name} (@{handle})" if handle else name
    return f"{label} · {m.get('role')} · " \
           f"{str(m.get('joined_at') or '')[:10]}"


def _invitation_label(inv: dict) -> str:
    return f"{inv.get('recipient_email')} · {inv.get('role')} · " \
           f"{T('ws.inv.expires')} " \
           f"{str(inv.get('expires_at') or '')[:10]}"


def _project_label(p: dict) -> str:
    return f"{p.get('name')} · {p.get('status')} · " \
           f"{p.get('resource_count', 0)} {T('ws.resources.count')}"


def _resource_label(r: dict) -> str:
    return f"{r.get('display_name') or r.get('resource_id')} · " \
           f"{r.get('resource_type')}"


def _resource_openable(r: dict) -> bool:
    """Only 'document' resources map to the Share document path;
    other types have no Connected opener and are shown read-only."""
    return r.get("resource_type") == "document" \
        and bool(r.get("resource_id"))


def _workspace_stats(w: dict) -> list[tuple[str, Any]]:
    owner = (w.get("owner") or {})
    return [
        (T("ws.stat.members"), w.get("member_count")),
        (T("ws.stat.projects"), w.get("project_count")),
        (T("ws.stat.owner"),
         owner.get("display_name") or owner.get("username") or "—"),
    ]


class TeamsPane:
    """Teams-tab UI + workspace state for one shell window.

    Mirrors ``ConversationPane``: the host owns ``content`` and the
    service plumbing; the pane owns workspace selection, detail data
    and every widget under the Teams tab.
    """

    def __init__(self, host: Any) -> None:
        self.h = host
        self.current: dict | None = None
        self.members: list[dict] = []
        self.projects: list[dict] = []
        self.resources: list[dict] = []
        self.activity: list[dict] = []
        self.invitations: list[dict] = []
        self.tab = "overview"
        self._load_seq = 0
        self._built = False
        # widgets (rebuilt per tab visit)
        self.ws_list = None
        self.detail = None
        self.search_var = None
        self._tab_buttons: dict[str, Any] = {}

    # ============================================================ build
    def build(self) -> None:
        """(Re)build the whole Teams tab inside host.content."""
        h = self.h
        body = ctk.CTkFrame(h.content, fg_color="transparent")
        body.pack(fill="both", expand=True)

        side = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=12,
                            width=250)
        side.pack(side="left", fill="y", padx=(0, 12))
        side.pack_propagate(False)
        head = ctk.CTkFrame(side, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=(12, 4))
        ctk.CTkLabel(head, text=T("ws.sidebar.title"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(side="left")
        ctk.CTkButton(head, text=T("ws.new"), width=76, height=24,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Segoe UI", 9),
                      command=self._new_team_dialog
                      ).pack(side="right")
        self.search_var = ctk.StringVar()
        search = ctk.CTkEntry(
            side, textvariable=self.search_var, height=28,
            placeholder_text=T("connected.team_search"),
            fg_color=CARD, border_color=BORDER, font=("Segoe UI", 10))
        search.pack(fill="x", padx=10, pady=(0, 6))
        search.bind("<KeyRelease>", lambda e: self.render_list())
        self.ws_list = ctk.CTkScrollableFrame(side,
                                              fg_color="transparent")
        self.ws_list.pack(fill="both", expand=True, padx=6, pady=4)
        self.render_list()

        self.detail = ctk.CTkFrame(body, fg_color="transparent")
        self.detail.pack(side="left", fill="both", expand=True)
        self._built = True
        if self.current is not None:
            self._render_detail()
        else:
            first = next((w for w in
                          (getattr(self.h, "_workspaces", []) or [])
                          if w.get("id")), None)
            if first is not None:
                self.select_workspace(first["id"], quiet=True)
            else:
                self._render_placeholder()

    # ======================================================== ws list
    def render_list(self) -> None:
        """Repaint the workspace rows from ``host._workspaces`` —
        called after every list refresh and on search keystrokes."""
        if self.ws_list is None or self.h._closed:
            return
        try:
            if not self.ws_list.winfo_exists():
                return
        except Exception:
            return
        clear_window_content(self.ws_list)
        workspaces = _filter_workspaces(
            getattr(self.h, "_workspaces", []) or [],
            self.search_var.get() if self.search_var else "")
        for w in workspaces:
            wid = w.get("id")
            active = self.current and self.current.get("id") == wid
            role = w.get("role") or ""
            status = "" if w.get("status") == "active" \
                else f" · {w.get('status')}"
            label = f"{w.get('name') or T('connected.chat_fallback')}\n" \
                    f"{T('ws.role.' + role) if role else ''}{status}"
            ctk.CTkButton(
                self.ws_list, text=label, anchor="w", height=46,
                fg_color=ACCENT if active else "transparent",
                text_color="#FFFFFF" if active else TEXT,
                hover_color=CARD,
                font=("Segoe UI", 10),
                command=lambda i=wid: self.select_workspace(i, quiet=True)
                ).pack(fill="x", pady=2)
        if not workspaces:
            ctk.CTkLabel(
                self.ws_list,
                text=T("connected.no_teams_found")
                if not (getattr(self.h, "_workspaces", None) or [])
                else T("connected.team_no_match"),
                text_color=MUTED, font=("Segoe UI", 10),
                wraplength=210, justify="left"
                ).pack(anchor="w", pady=8)

    # ================================================== selection/data
    def select_workspace(self, ws_id: str, quiet: bool = False) -> None:
        """Select a workspace by id (list click, deep link, overview)."""
        if not ws_id:
            return
        w = next((x for x in (getattr(self.h, "_workspaces", []) or [])
                  if x.get("id") == ws_id), None)
        if w is None:
            # Deep links may reference a workspace not in the cached
            # list — fetch it through the service (re-authorized).
            self._bg(lambda: workspace_service.get(ws_id),
                     lambda res: self._ws_fetched(res, ws_id))
            return
        self._select(w, quiet=quiet)

    def _ws_fetched(self, res, ws_id: str) -> None:
        if self.h._closed:
            return
        if not getattr(res, "ok", False):
            self.h._set_status(self.h._err(res, T("ws.err.title")))
            return
        data = res.data or {}
        ws = data.get("workspace", data) \
            if isinstance(data, dict) else data
        if isinstance(ws, dict) and ws.get("id"):
            self._select(ws, quiet=False)

    def _select(self, w: dict, quiet: bool = False,
                keep_tab: bool = False) -> None:
        self.current = w
        if not keep_tab:
            self.tab = "overview"
        self.members, self.projects, self.resources, \
            self.activity, self.invitations = [], [], [], [], []
        if not quiet:
            self.h._set_status(T("ws.status.loading"))
        self.render_list()
        if self.detail is not None:
            self._render_detail()
        wid = w.get("id")
        if not wid:
            return
        self._load_seq += 1
        seq = self._load_seq

        def done(res):
            if self.h._closed or seq != self._load_seq or \
                    not self.current or self.current.get("id") != wid:
                return
            if not getattr(res, "ok", False):
                self.h._set_status(
                    self.h._err(res, T("connected.action_failed")))
                return
            data = res.data or {}
            if isinstance(data, dict) and data.get("id"):
                self.current = data
            self._load_extras(wid)

        self._bg(lambda: workspace_service.get(wid), done)

    def refresh_current(self, quiet: bool = True) -> None:
        """Re-fetch detail + extras after a mutation, staying on the
        current section."""
        if self.current and self.current.get("id"):
            self._select(dict(self.current), quiet=quiet,
                         keep_tab=True)

    def _load_extras(self, wid: str) -> None:
        role = (self.current or {}).get("role")
        privileged = role in MANAGE_ROLES

        def finish(*_):
            if self.h._closed:
                return
            self.h._set_status("")
            if self.detail is not None:
                self._render_detail()

        def m_done(res):
            if getattr(res, "ok", False):
                self.members = _items_list(res.data)
            finish()

        def p_done(res):
            if getattr(res, "ok", False):
                self.projects = _items_list(res.data)
            finish()

        def r_done(res):
            if getattr(res, "ok", False):
                self.resources = _items_list(res.data)
            finish()

        def a_done(res):
            if getattr(res, "ok", False):
                data = res.data if isinstance(res.data, dict) else {}
                self.activity = data.get("items") or []
            finish()

        def i_done(res):
            if getattr(res, "ok", False):
                self.invitations = _items_list(res.data)
            finish()

        self._bg(lambda: workspace_service.members(wid), m_done)
        self._bg(lambda: workspace_service.projects(wid,
                                                    include_archived=True),
                 p_done)
        self._bg(lambda: workspace_service.resources(wid), r_done)
        self._bg(lambda: workspace_service.activity(wid), a_done)
        if privileged:
            self._bg(lambda: workspace_service.invitations(wid), i_done)

    # ========================================================= detail
    def _render_placeholder(self) -> None:
        if self.detail is None:
            return
        clear_window_content(self.detail)
        ctk.CTkLabel(self.detail, text=T("ws.select"),
                     font=("Segoe UI", 13), text_color=MUTED
                     ).pack(expand=True, pady=40)

    def _render_detail(self) -> None:
        if self.detail is None or self.current is None:
            return
        clear_window_content(self.detail)
        w = self.current
        role = w.get("role")

        # -- header -------------------------------------------------
        head = ctk.CTkFrame(self.detail, fg_color="transparent")
        head.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(head, text=w.get("name") or "Team",
                     font=("Segoe UI", 15, "bold"),
                     text_color=TEXT).pack(side="left")
        meta = " · ".join(p for p in (
            str(w.get("slug") or ""),
            T("ws.role." + role) if role else "",
            str(w.get("status") or "")) if p)
        if meta:
            ctk.CTkLabel(head, text=meta, font=("Segoe UI", 10),
                         text_color=MUTED).pack(side="left", padx=12)

        actions = ctk.CTkFrame(head, fg_color="transparent")
        actions.pack(side="right")
        if role != "viewer":
            ctk.CTkButton(
                actions, text=T("connected.open_team_chat"), width=130,
                height=28, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                font=("Segoe UI", 10),
                command=lambda: self._open_team_chat(w)
                ).pack(side="left", padx=(0, 6))
        if _can_invite(role) and w.get("status") == "active":
            ctk.CTkButton(
                actions, text=T("ws.member.invite"), width=100,
                height=28, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                font=("Segoe UI", 10),
                command=self._invite_dialog).pack(side="left",
                                                  padx=(0, 6))
            ctk.CTkButton(
                actions, text=T("ws.set.rename"), width=110,
                height=28, fg_color="transparent", text_color=TEXT,
                border_width=1, border_color=BORDER,
                font=("Segoe UI", 10),
                command=self._rename_dialog).pack(side="left",
                                                  padx=(0, 6))
        if role != "owner":
            ctk.CTkButton(
                actions, text=T("ws.leave"), width=90, height=28,
                fg_color="#3A1D22", hover_color="#4A2430",
                text_color="#FF9B9B", font=("Segoe UI", 10),
                command=self._leave).pack(side="left")

        # -- section tabs --------------------------------------------
        tabbar = ctk.CTkFrame(self.detail, fg_color="transparent")
        tabbar.pack(fill="x", pady=(0, 8))
        self._tab_buttons = {}
        for t in TEAM_TABS:
            active = t == self.tab
            btn = ctk.CTkButton(
                tabbar, text=T(f"ws.tab.{t}"), width=96, height=26,
                corner_radius=6,
                fg_color=ACCENT if active else "transparent",
                hover_color=ACCENT_HOVER if active else CARD,
                text_color="#FFFFFF" if active else MUTED,
                font=("Segoe UI", 10),
                command=lambda tt=t: self._select_section(tt))
            btn.pack(side="left", padx=(0, 6))
            self._tab_buttons[t] = btn

        self._section = ctk.CTkScrollableFrame(
            self.detail, fg_color="transparent")
        self._section.pack(fill="both", expand=True)
        getattr(self, f"_section_{self.tab}")()

    def _select_section(self, tab: str) -> None:
        if tab == self.tab or tab not in TEAM_TABS:
            return
        self.tab = tab
        self._render_detail()

    # ---------------------------------------------------------- cards
    def _card(self, parent) -> ctk.CTkFrame:
        c = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=8,
                         border_width=1, border_color=BORDER)
        c.pack(fill="x", pady=3)
        return c

    def _empty(self, text_key: str) -> None:
        ctk.CTkLabel(self._section, text=T(text_key),
                     font=("Segoe UI", 11), text_color=MUTED,
                     anchor="w").pack(anchor="w", pady=10)

    # ------------------------------------------------------ overview
    def _section_overview(self) -> None:
        w = self.current or {}
        card = self._card(self._section)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=12)
        ctk.CTkLabel(inner, text=w.get("description")
                     or T("ws.no_description"),
                     font=("Segoe UI", 12), text_color=TEXT,
                     wraplength=720, justify="left").pack(anchor="w")
        stats = ctk.CTkFrame(inner, fg_color="transparent")
        stats.pack(fill="x", pady=(10, 0))
        for label, val in _workspace_stats(w):
            ctk.CTkLabel(stats, text=str(val if val is not None else "—"),
                         font=("Segoe UI", 16, "bold"),
                         text_color=TEXT).pack(side="left", padx=(0, 24))
            ctk.CTkLabel(stats, text=label, font=("Segoe UI", 9),
                         text_color=MUTED).pack(side="left", padx=(0, 24))

        ctk.CTkLabel(self._section, text=T("ws.recent_activity"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(anchor="w", pady=(14, 4))
        if not self.activity:
            self._empty("ws.activity.none")
            return
        for a in self.activity[:8]:
            row = self._card(self._section)
            ctk.CTkLabel(row, text=_activity_text(a),
                         font=("Segoe UI", 10), text_color=MUTED,
                         anchor="w", wraplength=760, justify="left"
                         ).pack(fill="x", padx=12, pady=6)

    # ------------------------------------------------------- members
    def _section_members(self) -> None:
        w = self.current or {}
        role = w.get("role")
        head = ctk.CTkFrame(self._section, fg_color="transparent")
        head.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(head, text=T("ws.members.title"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(side="left")
        if _can_invite(role):
            ctk.CTkButton(
                head, text=T("ws.member.invite"), width=110, height=26,
                fg_color=ACCENT, hover_color=ACCENT_HOVER,
                font=("Segoe UI", 10),
                command=self._invite_dialog).pack(side="right")

        if role in MANAGE_ROLES and self.invitations:
            ctk.CTkLabel(self._section, text=T("ws.inv.pending"),
                         font=("Segoe UI", 11, "bold"),
                         text_color="#E8B44A").pack(anchor="w", pady=(4, 2))
            for inv in self.invitations:
                row = self._card(self._section)
                ctk.CTkLabel(row, text=_invitation_label(inv),
                             font=("Segoe UI", 10), text_color=MUTED,
                             anchor="w").pack(fill="x", padx=12,
                                              pady=(6, 0))
                ctk.CTkButton(
                    row, text=T("ws.inv.revoke"), width=80, height=22,
                    corner_radius=5, fg_color="#3A1D22",
                    hover_color="#4A2430", text_color="#FF9B9B",
                    font=("Segoe UI", 9),
                    command=lambda iid=inv.get("id"):
                    self._revoke_invite(iid)
                    ).pack(anchor="e", padx=10, pady=(0, 6))

        if not self.members:
            self._empty("ws.members.title")
            return
        for m in self.members:
            row = self._card(self._section)
            ctk.CTkLabel(row, text=_member_label(m),
                         font=("Segoe UI", 10), text_color=TEXT,
                         anchor="w").pack(fill="x", padx=12, pady=6)

    # ---------------------------------------------------- resources
    def _section_resources(self) -> None:
        w = self.current or {}
        role = w.get("role")
        head = ctk.CTkFrame(self._section, fg_color="transparent")
        head.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(head, text=T("ws.tab.resources"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(side="left")
        if _can_manage(role) and w.get("status") == "active":
            ctk.CTkButton(
                head, text=T("ws.resource.link"), width=110, height=26,
                fg_color=ACCENT, hover_color=ACCENT_HOVER,
                font=("Segoe UI", 10),
                command=self._resource_link).pack(side="right")
        if not self.resources:
            self._empty("ws.resources.none")
            return
        for r in self.resources:
            row = self._card(self._section)
            ctk.CTkLabel(row, text=_resource_label(r),
                         font=("Segoe UI", 10), text_color=TEXT,
                         anchor="w").pack(fill="x", padx=12, pady=(6, 0))
            btns = ctk.CTkFrame(row, fg_color="transparent")
            btns.pack(fill="x", padx=10, pady=(2, 6))
            if _resource_openable(r):
                ctk.CTkButton(
                    btns, text=T("connected.open"), width=70, height=22,
                    corner_radius=5, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, text_color="#FFFFFF",
                    font=("Segoe UI", 9),
                    command=lambda it=r: self._open_resource(it)
                    ).pack(side="left")
            else:
                ctk.CTkLabel(btns, text=T("connected.team_no_open"),
                             font=("Segoe UI", 9),
                             text_color=MUTED).pack(side="left")

    # ------------------------------------------------------ projects
    def _section_projects(self) -> None:
        w = self.current or {}
        role = w.get("role")
        head = ctk.CTkFrame(self._section, fg_color="transparent")
        head.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(head, text=T("ws.tab.projects"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(side="left")
        if _can_manage(role) and w.get("status") == "active":
            ctk.CTkButton(
                head, text=T("ws.project.new"), width=110, height=26,
                fg_color=ACCENT, hover_color=ACCENT_HOVER,
                font=("Segoe UI", 10),
                command=self._project_create).pack(side="right")
        if not self.projects:
            self._empty("ws.projects.none")
            return
        for p in self.projects:
            row = self._card(self._section)
            ctk.CTkLabel(row, text=_project_label(p),
                         font=("Segoe UI", 11, "bold"),
                         text_color=TEXT, anchor="w").pack(
                             fill="x", padx=12, pady=(6, 0))
            if p.get("description"):
                ctk.CTkLabel(row, text=str(p["description"]),
                             font=("Segoe UI", 9), text_color=MUTED,
                             anchor="w", wraplength=720,
                             justify="left").pack(fill="x", padx=12)

    # ------------------------------------------------------ activity
    def _section_activity(self) -> None:
        ctk.CTkLabel(self._section, text=T("ws.tab.activity"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(anchor="w", pady=(0, 6))
        if not self.activity:
            self._empty("ws.activity.none")
            return
        for a in self.activity:
            row = self._card(self._section)
            ctk.CTkLabel(row, text=_activity_text(a),
                         font=("Segoe UI", 10), text_color=MUTED,
                         anchor="w", wraplength=760, justify="left"
                         ).pack(fill="x", padx=12, pady=6)

    # ======================================================= actions
    def _do_create_team(self, name: str, desc: str) -> None:
        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self.h._refresh_workspaces()
            else:
                self.h._set_status(
                    self.h._err(res, T("connected.action_failed")))
        self._bg(lambda: workspace_service.create(
            name, desc or None), done)

    def _bg(self, fn, done) -> None:
        self.h._bg(fn, done)

    def _mutation_done(self, res, quiet_refresh: bool = True):
        if self.h._closed:
            return
        if getattr(res, "ok", False):
            self.refresh_current(quiet=quiet_refresh)
        else:
            self.h._set_status(
                self.h._err(res, T("connected.action_failed")))

    def _new_team_dialog(self) -> None:
        dlg = ctk.CTkToplevel(self.h.window)
        dlg.title(T("ws.new.title"))
        dlg.geometry("380x240")
        dlg.configure(fg_color=PANEL)
        dlg.transient(self.h.window)
        dlg.grab_set()
        ctk.CTkLabel(dlg, text=T("ws.new.name"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=16,
                                          pady=(14, 4))
        name_e = ctk.CTkEntry(dlg, width=340, fg_color=CARD,
                              border_color=BORDER, text_color=TEXT)
        name_e.pack(padx=16, pady=4)
        from core import text_limits
        text_limits.guard_paste(name_e, "workspace_name")
        ctk.CTkLabel(dlg, text=T("ws.new.desc"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=16,
                                          pady=(10, 4))
        desc_e = ctk.CTkEntry(dlg, width=340, fg_color=CARD,
                              border_color=BORDER, text_color=TEXT)
        desc_e.pack(padx=16, pady=4)

        def create():
            name = name_e.get().strip()
            desc = desc_e.get().strip()
            if not name:
                return
            for value, kind in ((name, "workspace_name"),
                                (desc, "description")):
                chk = text_limits.validate_text(value, kind)
                if not chk.ok:
                    messagebox.showwarning(T("ws.err.title"),
                                           chk.message,
                                           parent=self.h.window)
                    return
            dlg.destroy()
            self._do_create_team(name, desc)
        ctk.CTkButton(dlg, text=T("connected.team_create"), width=140,
                      height=30, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, font=("Segoe UI", 10),
                      command=create).pack(pady=14)

    def _invite_dialog(self) -> None:
        wid = (self.current or {}).get("id")
        if not wid:
            return
        email = simpledialog.askstring(
            T("ws.member.invite"), T("ws.invite.email"),
            parent=self.h.window)
        if not email:
            return
        role = simpledialog.askstring(
            T("ws.member.invite"),
            T("ws.invite.role") + " (" + "/".join(INVITABLE_ROLES) + ")",
            initialvalue="member", parent=self.h.window) or "member"
        email, role = email.strip(), role.strip().lower()
        from core import text_limits
        for value, kind in ((email, "email"), (role, "title")):
            chk = text_limits.validate_text(value, kind)
            if not chk.ok:
                messagebox.showerror(T("ws.member.invite"), chk.message,
                                     parent=self.h.window)
                return
        self._do_invite(wid, email, role)

    def _do_invite(self, wid: str, email: str, role: str) -> None:
        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                url = (res.data or {}).get("invite_url", "")
                messagebox.showinfo(
                    T("ws.invite.sent"),
                    f"{T('ws.invite.sent.msg')}\n{url}",
                    parent=self.h.window)
                self.refresh_current()
            else:
                self.h._set_status(
                    self.h._err(res, T("connected.action_failed")))
        self._bg(lambda: workspace_service.invite(wid, email, role),
                 done)

    def _revoke_invite(self, iid: str) -> None:
        wid = (self.current or {}).get("id")
        if not wid or not iid:
            return
        self._bg(lambda: workspace_service.invite_revoke(wid, iid),
                 self._mutation_done)

    def _rename_dialog(self) -> None:
        w = self.current or {}
        wid = w.get("id")
        if not wid:
            return
        name = simpledialog.askstring(
            T("ws.set.rename"), T("ws.new.name"),
            initialvalue=w.get("name") or "", parent=self.h.window)
        if not name or not name.strip():
            return
        from core import text_limits
        chk = text_limits.validate_text(name.strip(), "workspace_name")
        if not chk.ok:
            messagebox.showwarning(T("ws.err.title"), chk.message,
                                   parent=self.h.window)
            return
        self._do_rename(wid, name.strip())

    def _do_rename(self, wid: str, name: str) -> None:
        self._bg(lambda: workspace_service.update(
            wid, name=name), self._mutation_done)

    def _leave(self) -> None:
        wid = (self.current or {}).get("id")
        if not wid:
            return
        if not messagebox.askyesno(T("ws.confirm"), T("ws.leave.q"),
                                   parent=self.h.window):
            return
        self._do_leave(wid)

    def _do_leave(self, wid: str) -> None:
        def done(res):
            if self.h._closed:
                return
            if getattr(res, "ok", False):
                self.current = None
                self.h._refresh_workspaces()
                self.h._set_status(T("connected.team_left"))
                if self.detail is not None:
                    self._render_placeholder()
            else:
                self.h._set_status(
                    self.h._err(res, T("connected.action_failed")))
        self._bg(lambda: workspace_service.leave(wid), done)

    def _project_create(self) -> None:
        wid = (self.current or {}).get("id")
        if not wid:
            return
        name = simpledialog.askstring(
            T("ws.project.new"), T("ws.project.name"),
            parent=self.h.window)
        if not name or not name.strip():
            return
        from core import text_limits
        chk = text_limits.validate_text(name.strip(), "workspace_name")
        if not chk.ok:
            messagebox.showwarning(T("ws.err.title"), chk.message,
                                   parent=self.h.window)
            return
        self._do_project_create(wid, name.strip())

    def _do_project_create(self, wid: str, name: str) -> None:
        self._bg(lambda: workspace_service.project_create(
            wid, name), self._mutation_done)

    def _resource_link(self) -> None:
        """Link one of the user's own Share documents to this team —
        picker over ``host._docs`` (already permission-filtered by
        share_service); the resource row stores only the doc id, and
        opening it still goes through Share authorization."""
        wid = (self.current or {}).get("id")
        if not wid:
            return
        docs = [d for d in (getattr(self.h, "_docs", None) or [])
                if d.get("id")]
        if not docs:
            self.h._set_status(T("connected.team_no_docs"))
            return
        dlg = ctk.CTkToplevel(self.h.window)
        dlg.title(T("ws.resource.link"))
        dlg.geometry("400x320")
        dlg.configure(fg_color=PANEL)
        dlg.transient(self.h.window)
        dlg.grab_set()
        ctk.CTkLabel(dlg, text=T("connected.team_link_doc"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=14,
                                          pady=(12, 8))
        frame = ctk.CTkScrollableFrame(dlg, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=10)
        for d in docs:
            label = d.get("display_name") or d.get("filename") \
                or str(d.get("id"))
            ctk.CTkButton(
                frame, text=f"📄 {label}", anchor="w", height=30,
                fg_color="transparent", text_color=TEXT,
                hover_color=CARD,
                command=lambda doc=d, w=dlg: self._link_doc(wid, doc, w)
                ).pack(fill="x", pady=2)

    def _link_doc(self, wid: str, doc: dict, dlg) -> None:
        try:
            dlg.destroy()
        except Exception:
            pass
        self._bg(lambda: workspace_service.resource_link(
            wid, resource_type="document",
            resource_id=str(doc.get("id"))), self._mutation_done)

    def _open_resource(self, r: dict) -> None:
        """Open a linked document through the existing Share path —
        ``share_service.document_content`` enforces viewer/editor
        permissions; nothing here bypasses authorization."""
        if not _resource_openable(r):
            return
        ref = {"doc_id": r.get("resource_id"),
               "title": r.get("display_name") or "Document",
               "doc_type": "document"}
        self.h._open_shared_doc(ref)

    def _open_team_chat(self, w: dict) -> None:
        """Delegate to the shell's WP-12B chat-link flow — one
        implementation, same get-or-create contract, tests unchanged."""
        self.h._open_ws_chat(w)


__all__ = ["TeamsPane"]
