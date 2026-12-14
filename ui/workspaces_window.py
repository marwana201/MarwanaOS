"""MarwanaOS Workspaces window (Phase H).

Workspace manager: sidebar with the user's workspaces, detail panes
for overview, members, projects, resources, activity and settings.
All network I/O runs on worker threads via
``core.connected.workspaces``; results return through
``window.after(0, ...)``. The REST API is the source of truth —
permission-denied responses surface as errors, never as silent UI.
"""

from __future__ import annotations

import threading
from typing import Any

import customtkinter as ctk
from tkinter import messagebox, simpledialog

from core.connected.workspaces import workspace_service
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import register_window
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

logger = get_logger("WorkspacesWindow")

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

ROLES = ["owner", "admin", "member", "viewer"]


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def open_workspaces_window(app: Any) -> ctk.CTkToplevel:
    window = ctk.CTkToplevel(app)
    window.title(T("ws.window.title"))
    window.geometry("1050x700")
    window.minsize(800, 540)
    window.configure(fg_color=BG)
    register_window(window, "WORKSPACES")
    _Controller(window, app=app)
    return window


class _Controller:
    def __init__(self, window: ctk.CTkToplevel,
                 app: Any = None) -> None:
        self.window = window
        self.app = app
        self.workspaces: list[dict[str, Any]] = []
        self.current: dict[str, Any] | None = None
        self.members: list[dict[str, Any]] = []
        self.projects: list[dict[str, Any]] = []
        self.resources: list[dict[str, Any]] = []
        self.activity: list[dict[str, Any]] = []
        self.invitations: list[dict[str, Any]] = []
        self.tab = "overview"
        self._closed = False
        window.protocol("WM_DELETE_WINDOW", self._on_close)
        # Programmatic destroy() bypasses the WM_DELETE protocol; mark
        # closed on any destroy path so queued callbacks stop early.
        window.bind("<Destroy>", self._on_widget_destroy)
        self._render()
        self.refresh()
        self._install_auth_gate()

    def _install_auth_gate(self) -> None:
        from ui import auth_gate
        app = self.app or self.window.master
        auth_gate.install_gate(
            self.window, app,
            message_key="ws.gate.body",
            return_app="Workspaces",
            on_authed=self.refresh)

    # ------------------------------------------------------------ lifecycle
    def _on_close(self) -> None:
        self._closed = True
        self.window.destroy()

    def _on_widget_destroy(self, event) -> None:
        if getattr(event, "widget", None) is self.window:
            self._closed = True

    def _bg(self, fn, done) -> None:
        def work():
            res = fn()
            try:
                self.window.after(0, self._deliver, done, res)
            except Exception:
                # Window destroyed while the worker was in flight.
                pass
        threading.Thread(target=work, daemon=True).start()

    def _deliver(self, done, res) -> None:
        # Tk `after` events outlive widget destroy — skip UI work for a
        # closed window instead of touching dead widgets (TclError).
        if not self._closed:
            done(res)

    def _err(self, res, title_key="ws.err.title") -> None:
        messagebox.showerror(T(title_key),
                             f"{res.code}: {res.message}")

    # ------------------------------------------------------------ layout
    def _render(self) -> None:
        root = ctk.CTkFrame(self.window, fg_color="transparent")
        root.pack(fill="both", expand=True, padx=14, pady=14)

        # Sidebar
        side = ctk.CTkFrame(root, fg_color=PANEL_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR,
                            width=240)
        side.pack(side="left", fill="y", padx=(0, 12))
        side.pack_propagate(False)
        ctk.CTkLabel(side, text=T("ws.sidebar.title"),
                     font=("Segoe UI", 14, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w",
                                                 padx=14, pady=(12, 6))
        self.ws_list = ctk.CTkScrollableFrame(side, fg_color="transparent")
        self.ws_list.pack(fill="both", expand=True, padx=6, pady=4)
        ctk.CTkButton(
            side, text=T("ws.new"), height=32, corner_radius=6,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self._create_dialog).pack(fill="x", padx=10,
                                              pady=(4, 12))

        # Main
        main = ctk.CTkFrame(root, fg_color="transparent")
        main.pack(side="left", fill="both", expand=True)
        self.tab_bar = ctk.CTkFrame(main, fg_color="transparent")
        self.tab_bar.pack(fill="x", pady=(0, 8))
        self.content = ctk.CTkScrollableFrame(
            main, fg_color="transparent")
        self.content.pack(fill="both", expand=True)
        self.status_lbl = ctk.CTkLabel(
            main, text="", font=("Segoe UI", 10),
            text_color=MUTED_COLOR)
        self.status_lbl.pack(anchor="w", pady=(6, 0))
        self._render_tabs()

    TABS = ["overview", "members", "projects", "resources",
            "activity", "settings"]

    def _render_tabs(self) -> None:
        for c in self.tab_bar.winfo_children():
            c.destroy()
        for t in self.TABS:
            active = t == self.tab
            ctk.CTkButton(
                self.tab_bar, text=T(f"ws.tab.{t}"), width=100,
                height=28, corner_radius=6,
                fg_color=ACCENT if active else "transparent",
                hover_color=ACCENT_HOVER if active else PANEL_BG,
                text_color=TEXT_COLOR if active else MUTED_COLOR,
                font=("Segoe UI", 10),
                command=lambda tt=t: self._select_tab(tt)
            ).pack(side="left", padx=(0, 6))

    def _select_tab(self, tab: str) -> None:
        self.tab = tab
        self._render_tabs()
        self._render_content()

    # ------------------------------------------------------------ data
    def refresh(self) -> None:
        if not workspace_service.is_available():
            self.status_lbl.configure(
                text=T("ws.status.signed_out"))
            return
        self.status_lbl.configure(text=T("ws.status.loading"))
        self._bg(workspace_service.list, self._list_done)

    def _list_done(self, res) -> None:
        if self._closed:
            return
        if not res.ok:
            self.status_lbl.configure(text=res.message or res.code)
            return
        self.workspaces = (res.data or {}).get("items", [])
        self.status_lbl.configure(text="")
        self._fill_sidebar()
        if self.current is None and self.workspaces:
            self.select(self.workspaces[0])
        elif self.current is not None:
            # refresh current detail quietly
            self.select(self.current, quiet=True)
        else:
            self._render_content()

    def _fill_sidebar(self) -> None:
        for c in self.ws_list.winfo_children():
            c.destroy()
        if not self.workspaces:
            ctk.CTkLabel(self.ws_list, text=T("ws.none"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR,
                         wraplength=200).pack(anchor="w", padx=8,
                                              pady=8)
            return
        for w in self.workspaces:
            active = self.current and w["id"] == self.current["id"]
            status_txt = "" if w["status"] == "active" else \
                f" · {w['status']}"
            ctk.CTkButton(
                self.ws_list,
                text=f"{w['name']}\n{w.get('role') or ''}{status_txt}",
                height=52, anchor="w", corner_radius=6,
                fg_color=ACCENT if active else "transparent",
                hover_color=ACCENT_HOVER,
                text_color=TEXT_COLOR,
                font=("Segoe UI", 11),
                command=lambda wid=w["id"]: self._select_id(wid)
            ).pack(fill="x", pady=2, padx=2)

    def _select_id(self, ws_id: str) -> None:
        w = next((x for x in self.workspaces if x["id"] == ws_id), None)
        if w:
            self.select(w)

    def select(self, w: dict[str, Any], quiet: bool = False) -> None:
        self.current = w
        self._fill_sidebar()
        if not quiet:
            self.status_lbl.configure(text=T("ws.status.loading"))
        wid = w["id"]
        def done(res):
            if self._closed or not self.current or \
                    self.current["id"] != wid:
                return
            if res.ok:
                self.current = res.data
                self.members, self.projects, self.resources, \
                    self.activity, self.invitations = [], [], [], \
                    [], []
                self._load_extras(wid)
            else:
                self.status_lbl.configure(
                    text=f"{res.code}: {res.message}")
        self._bg(lambda: workspace_service.get(wid), done)

    def _load_extras(self, wid: str) -> None:
        def finish(*_):
            if self._closed:
                return
            self.status_lbl.configure(text="")
            self._render_content()
        def m_done(res):
            if res.ok:
                self.members = (res.data or {}).get("items", [])
            finish()
        def p_done(res):
            if res.ok:
                self.projects = (res.data or {}).get("items", [])
            finish()
        def r_done(res):
            if res.ok:
                self.resources = (res.data or {}).get("items", [])
            finish()
        def a_done(res):
            if res.ok:
                self.activity = (res.data or {}).get("items", [])
            finish()
        def i_done(res):
            if res.ok:
                self.invitations = (res.data or {}).get("items", [])
            finish()
        self._bg(lambda: workspace_service.members(wid), m_done)
        self._bg(lambda: workspace_service.projects(wid,
                                                    include_archived=True),
                 p_done)
        self._bg(lambda: workspace_service.resources(wid), r_done)
        self._bg(lambda: workspace_service.activity(wid), a_done)
        self._bg(lambda: workspace_service.invitations(wid), i_done)

    # ------------------------------------------------------------ content
    def _render_content(self) -> None:
        for c in self.content.winfo_children():
            c.destroy()
        if self.current is None:
            ctk.CTkLabel(self.content, text=T("ws.select"),
                         font=("Segoe UI", 13),
                         text_color=MUTED_COLOR).pack(
                             expand=True, pady=40)
            return
        getattr(self, f"_tab_{self.tab}")()

    def _head(self, title: str) -> ctk.CTkFrame:
        f = ctk.CTkFrame(self.content, fg_color="transparent")
        f.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(f, text=title, font=("Segoe UI", 15, "bold"),
                     text_color=TEXT_COLOR).pack(side="left")
        if self.current is not None and self.current.get("id"):
            ctk.CTkButton(
                f, text=T("connected.open_in"), width=120, height=26,
                corner_radius=6, fg_color="transparent",
                text_color=TEXT_COLOR, border_width=1,
                border_color=BORDER_COLOR, font=("Segoe UI", 9),
                command=self._open_in_connected
                ).pack(side="right")
        return f

    def _card(self, parent) -> ctk.CTkFrame:
        c = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=8,
                         border_width=1, border_color=BORDER_COLOR)
        c.pack(fill="x", pady=3)
        return c

    # -- overview ---------------------------------------------------
    def _tab_overview(self) -> None:
        w = self.current
        head = self._head(w["name"])
        ctk.CTkLabel(head,
                     text=f"{w.get('slug','')} · "
                          f"{T('ws.role.' + (w.get('role') or 'member'))}"
                          f" · {w['status']}",
                     font=("Segoe UI", 10),
                     text_color=MUTED_COLOR).pack(side="left",
                                                  padx=12)
        body = self._card(self.content)
        body.pack(fill="x")
        inner = ctk.CTkFrame(body, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=12)
        desc = w.get("description") or T("ws.no_description")
        ctk.CTkLabel(inner, text=desc, font=("Segoe UI", 12),
                     text_color=TEXT_COLOR, wraplength=760,
                     justify="left").pack(anchor="w")
        stats = ctk.CTkFrame(inner, fg_color="transparent")
        stats.pack(fill="x", pady=(10, 0))
        for label, val in [
                (T("ws.stat.members"), w.get("member_count")),
                (T("ws.stat.projects"), w.get("project_count")),
                (T("ws.stat.owner"),
                 (w.get("owner") or {}).get("display_name") or "—")]:
            ctk.CTkLabel(stats, text=f"{val}",
                         font=("Segoe UI", 16, "bold"),
                         text_color=TEXT_COLOR).pack(side="left",
                                                     padx=(0, 24))
            ctk.CTkLabel(stats, text=label, font=("Segoe UI", 9),
                         text_color=MUTED_COLOR).pack(side="left",
                                                      padx=(0, 24))
        # recent activity preview
        ctk.CTkLabel(self.content, text=T("ws.recent_activity"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w",
                                                 pady=(14, 4))
        for a in self.activity[:8]:
            row = self._card(self.content)
            ctk.CTkLabel(row, text=self._activity_text(a),
                         font=("Segoe UI", 10),
                         text_color=MUTED_COLOR, anchor="w",
                         wraplength=800, justify="left").pack(
                             fill="x", padx=12, pady=6)

    def _activity_text(self, a: dict) -> str:
        actor = (a.get("actor") or {}).get("display_name") or \
            (a.get("actor") or {}).get("username") or "?"
        return f"{a.get('created_at','')[:16].replace('T',' ')} · " \
               f"{actor} · {a.get('action')}"

    # -- members ----------------------------------------------------
    def _tab_members(self) -> None:
        w = self.current
        head = self._head(T("ws.tab.members"))
        my_role = w.get("role")
        if my_role in ("owner", "admin"):
            ctk.CTkButton(
                head, text=T("ws.member.invite"), width=110, height=28,
                corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 10),
                command=self._invite_dialog).pack(side="right")
        # pending invitations (owner/admin)
        if my_role in ("owner", "admin") and self.invitations:
            ctk.CTkLabel(self.content, text=T("ws.inv.pending"),
                         font=("Segoe UI", 11, "bold"),
                         text_color=WARN_COLOR).pack(anchor="w",
                                                     pady=(4, 2))
            for inv in self.invitations:
                row = self._card(self.content)
                ctk.CTkLabel(
                    row,
                    text=f"{inv['recipient_email']} · "
                         f"{inv.get('role')} · "
                         f"{T('ws.inv.expires')} "
                         f"{(inv.get('expires_at') or '')[:10]}",
                    font=("Segoe UI", 10), text_color=MUTED_COLOR,
                    anchor="w").pack(fill="x", padx=12, pady=(6, 0))
                ctk.CTkButton(
                    row, text=T("ws.inv.revoke"), width=80, height=22,
                    corner_radius=5, fg_color="#3A1D22",
                    hover_color="#4A2430", text_color="#FF9B9B",
                    font=("Segoe UI", 9),
                    command=lambda iid=inv["id"]:
                    self._revoke_invite(iid)).pack(
                        anchor="e", padx=10, pady=(0, 6))
        ctk.CTkLabel(self.content, text=T("ws.members.title"),
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w",
                                                 pady=(10, 4))
        for m in self.members:
            u = m.get("user") or {}
            row = self._card(self.content)
            ctk.CTkLabel(
                row,
                text=f"{u.get('display_name') or u.get('username')} "
                     f"(@{u.get('username')}) · {m['role']} · "
                     f"{(m.get('joined_at') or '')[:10]}",
                font=("Segoe UI", 10), text_color=TEXT_COLOR,
                anchor="w").pack(fill="x", padx=12, pady=(6, 0))
            if my_role == "owner" and m["role"] != "owner":
                btns = ctk.CTkFrame(row, fg_color="transparent")
                btns.pack(fill="x", padx=10, pady=(2, 6))
                for role in ("admin", "member", "viewer"):
                    if role == m["role"]:
                        continue
                    ctk.CTkButton(
                        btns, text=T(f"ws.role.set.{role}"),
                        width=90, height=22, corner_radius=5,
                        fg_color=ACCENT, hover_color=ACCENT_HOVER,
                        text_color=TEXT_COLOR, font=("Segoe UI", 9),
                        command=lambda ref=u.get("username"),
                        r=role, mid=m["id"]:
                        self._set_role(ref, r)).pack(side="left",
                                                     padx=(0, 4))
                ctk.CTkButton(
                    btns, text=T("ws.member.remove"), width=80,
                    height=22, corner_radius=5, fg_color="#3A1D22",
                    hover_color="#4A2430", text_color="#FF9B9B",
                    font=("Segoe UI", 9),
                    command=lambda ref=u.get("username"):
                    self._remove_member(ref)).pack(side="left")
        # leave
        if my_role != "owner":
            ctk.CTkButton(
                self.content, text=T("ws.leave"), width=120, height=28,
                corner_radius=6, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 10),
                command=self._leave).pack(anchor="w", pady=(12, 0))

    # -- projects ---------------------------------------------------
    def _tab_projects(self) -> None:
        w = self.current
        head = self._head(T("ws.tab.projects"))
        if w.get("role") in ("owner", "admin") and \
                w.get("status") == "active":
            ctk.CTkButton(
                head, text=T("ws.project.new"), width=110, height=28,
                corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 10),
                command=self._project_create).pack(side="right")
        if not self.projects:
            ctk.CTkLabel(self.content, text=T("ws.projects.none"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w",
                                                      pady=10)
            return
        for p in self.projects:
            row = self._card(self.content)
            ctk.CTkLabel(
                row,
                text=f"{p['name']} · {p['status']} · "
                     f"{p.get('resource_count', 0)} "
                     f"{T('ws.resources.count')}",
                font=("Segoe UI", 11, "bold"),
                text_color=TEXT_COLOR, anchor="w").pack(
                    fill="x", padx=12, pady=(6, 0))
            if p.get("description"):
                ctk.CTkLabel(row, text=p["description"],
                             font=("Segoe UI", 9),
                             text_color=MUTED_COLOR, anchor="w",
                             wraplength=780, justify="left").pack(
                                 fill="x", padx=12)
            if w.get("role") in ("owner", "admin") and \
                    p["status"] == "active":
                btns = ctk.CTkFrame(row, fg_color="transparent")
                btns.pack(fill="x", padx=10, pady=(2, 6))
                ctk.CTkButton(
                    btns, text=T("ws.project.archive"), width=90,
                    height=22, corner_radius=5, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                    font=("Segoe UI", 9),
                    command=lambda pid=p["id"]:
                    self._project_archive(pid, False)).pack(
                        side="left", padx=(0, 4))
                ctk.CTkButton(
                    btns, text=T("ws.project.complete"), width=90,
                    height=22, corner_radius=5, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                    font=("Segoe UI", 9),
                    command=lambda pid=p["id"]:
                    self._project_archive(pid, True)).pack(
                        side="left", padx=(0, 4))
            elif w.get("role") in ("owner", "admin") and \
                    p["status"] != "active":
                ctk.CTkButton(
                    row, text=T("ws.project.restore"), width=90,
                    height=22, corner_radius=5, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                    font=("Segoe UI", 9),
                    command=lambda pid=p["id"]:
                    self._project_restore(pid)).pack(
                        anchor="e", padx=10, pady=(0, 6))

    # -- resources --------------------------------------------------
    def _tab_resources(self) -> None:
        w = self.current
        head = self._head(T("ws.tab.resources"))
        if w.get("role") in ("owner", "admin") and \
                w.get("status") == "active":
            ctk.CTkButton(
                head, text=T("ws.resource.link"), width=110, height=28,
                corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 10),
                command=self._resource_link).pack(side="right")
        if not self.resources:
            ctk.CTkLabel(self.content, text=T("ws.resources.none"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w",
                                                      pady=10)
            return
        for r in self.resources:
            row = self._card(self.content)
            ctk.CTkLabel(
                row,
                text=f"{r.get('display_name') or r['resource_id']} · "
                     f"{r['resource_type']}",
                font=("Segoe UI", 10), text_color=TEXT_COLOR,
                anchor="w").pack(fill="x", padx=12, pady=(6, 0))
            if w.get("role") in ("owner", "admin"):
                ctk.CTkButton(
                    row, text=T("ws.resource.unlink"), width=80,
                    height=22, corner_radius=5, fg_color="#3A1D22",
                    hover_color="#4A2430", text_color="#FF9B9B",
                    font=("Segoe UI", 9),
                    command=lambda rid=r["id"]:
                    self._resource_unlink(rid)).pack(
                        anchor="e", padx=10, pady=(0, 6))

    # -- activity ---------------------------------------------------
    def _tab_activity(self) -> None:
        self._head(T("ws.tab.activity"))
        if not self.activity:
            ctk.CTkLabel(self.content, text=T("ws.activity.none"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w",
                                                      pady=10)
            return
        for a in self.activity:
            row = self._card(self.content)
            ctk.CTkLabel(row, text=self._activity_text(a),
                         font=("Segoe UI", 10),
                         text_color=MUTED_COLOR, anchor="w",
                         wraplength=800, justify="left").pack(
                             fill="x", padx=12, pady=6)

    # -- settings ---------------------------------------------------
    def _tab_settings(self) -> None:
        w = self.current
        self._head(T("ws.tab.settings"))
        role = w.get("role")
        frame = ctk.CTkFrame(self.content, fg_color=CARD_BG,
                             corner_radius=8, border_width=1,
                             border_color=BORDER_COLOR)
        frame.pack(fill="x", pady=4)
        inner = ctk.CTkFrame(frame, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=12)

        if role in ("owner", "admin") and w.get("status") == "active":
            ctk.CTkLabel(inner, text=T("ws.set.rename"),
                         font=("Segoe UI", 10, "bold"),
                         text_color=TEXT_COLOR).pack(anchor="w")
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(fill="x", pady=4)
            name_e = ctk.CTkEntry(row, width=280,
                                  fg_color=PANEL_BG,
                                  border_color=BORDER_COLOR,
                                  text_color=TEXT_COLOR)
            name_e.insert(0, w["name"])
            name_e.pack(side="left", padx=(0, 8))
            from core import text_limits
            text_limits.guard_paste(name_e, "workspace_name")
            ctk.CTkButton(
                row, text=T("ws.set.save"), width=80, height=28,
                corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 10),
                command=lambda: self._rename(name_e.get())
            ).pack(side="left")

        if role == "owner":
            ctk.CTkLabel(inner, text=T("ws.set.transfer"),
                         font=("Segoe UI", 10, "bold"),
                         text_color=TEXT_COLOR).pack(anchor="w",
                                                     pady=(10, 0))
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(fill="x", pady=4)
            ref_e = ctk.CTkEntry(row, width=220, placeholder_text=
                                 T("ws.set.transfer.hint"),
                                 fg_color=PANEL_BG,
                                 border_color=BORDER_COLOR,
                                 text_color=TEXT_COLOR)
            ref_e.pack(side="left", padx=(0, 8))
            ctk.CTkButton(
                row, text=T("ws.set.transfer.btn"), width=110,
                height=28, corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 10),
                command=lambda: self._transfer(ref_e.get())
            ).pack(side="left")

        # lifecycle buttons
        btns = ctk.CTkFrame(inner, fg_color="transparent")
        btns.pack(fill="x", pady=(14, 4))
        if role in ("owner", "admin"):
            if w.get("status") == "active":
                ctk.CTkButton(
                    btns, text=T("ws.archive"), width=110, height=28,
                    corner_radius=6, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                    font=("Segoe UI", 10),
                    command=self._archive).pack(side="left",
                                                padx=(0, 8))
            elif w.get("status") == "archived" and role == "owner":
                ctk.CTkButton(
                    btns, text=T("ws.restore"), width=110, height=28,
                    corner_radius=6, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                    font=("Segoe UI", 10),
                    command=self._restore).pack(side="left",
                                                padx=(0, 8))
        if role == "owner":
            ctk.CTkButton(
                btns, text=T("ws.delete"), width=110, height=28,
                corner_radius=6, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 10),
                command=self._delete).pack(side="left")
        # chat entry point
        if role != "viewer":
            ctk.CTkButton(
                btns, text=T("ws.open_chat"), width=110, height=28,
                corner_radius=6, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 10),
                command=self._open_chat).pack(side="left", padx=(8, 0))

    # ------------------------------------------------------------ actions
    def _create_dialog(self) -> None:
        name = simpledialog.askstring(T("ws.new.title"),
                                      T("ws.new.name"),
                                      parent=self.window)
        if not name:
            return
        desc = simpledialog.askstring(T("ws.new.title"),
                                      T("ws.new.desc"),
                                      parent=self.window) or ""
        from core import text_limits
        for value, kind in ((name.strip(), "workspace_name"),
                            (desc.strip(), "description")):
            chk = text_limits.validate_text(value, kind)
            if not chk.ok:
                messagebox.showwarning(T("ws.err.title"), chk.message)
                return
        def done(res):
            if res.ok:
                self.refresh()
                if res.data:
                    for w in self.workspaces:
                        if w["id"] == res.data.get("id"):
                            self.select(w)
                            break
            else:
                self._err(res)
        self._bg(lambda: workspace_service.create(
            name.strip(), desc.strip() or None), done)

    def _invite_dialog(self) -> None:
        email = simpledialog.askstring(
            T("ws.member.invite"), T("ws.invite.email"),
            parent=self.window)
        if not email:
            return
        role = simpledialog.askstring(
            T("ws.member.invite"),
            T("ws.invite.role") + " (admin/member/viewer)",
            initialvalue="member", parent=self.window) or "member"
        from core import text_limits
        for value, kind in ((email, "email"), (role, "title")):
            checked = text_limits.validate_text(value.strip(), kind)
            if not checked.ok:
                messagebox.showerror(T("ws.member.invite"), checked.message)
                return
        wid = self.current["id"]

        def done(res):
            if res.ok:
                url = (res.data or {}).get("invite_url", "")
                messagebox.showinfo(
                    T("ws.invite.sent"),
                    f"{T('ws.invite.sent.msg')}\n{url}")
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.invite(
            wid, email.strip(), role.strip().lower()), done)

    def _revoke_invite(self, iid: str) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.invite_revoke(wid, iid),
                 done)

    def _set_role(self, ref, role) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.member_role(
            wid, ref, role), done)

    def _remove_member(self, ref) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.member_remove(wid, ref),
                 done)

    def _leave(self) -> None:
        wid = self.current["id"]
        if not messagebox.askyesno(T("ws.confirm"),
                                   T("ws.leave.q")):
            return

        def done(res):
            if res.ok:
                self.current = None
                self.refresh()
            else:
                self._err(res)
        self._bg(lambda: workspace_service.leave(wid), done)

    def _project_create(self) -> None:
        name = simpledialog.askstring(T("ws.project.new"),
                                      T("ws.project.name"),
                                      parent=self.window)
        if not name:
            return
        from core import text_limits
        chk = text_limits.validate_text(name.strip(), "workspace_name")
        if not chk.ok:
            messagebox.showwarning(T("ws.err.title"), chk.message)
            return
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.project_create(
            wid, name.strip()), done)

    def _project_archive(self, pid, complete) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.project_archive(
            wid, pid, complete), done)

    def _project_restore(self, pid) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.project_restore(wid, pid),
                 done)

    def _resource_link(self) -> None:
        wid = self.current["id"]
        doc_id = simpledialog.askstring(
            T("ws.resource.link"), T("ws.resource.doc_id"),
            parent=self.window)
        if not doc_id:
            return

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.resource_link(
            wid, resource_type="document",
            resource_id=doc_id.strip()), done)

    def _resource_unlink(self, rid) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.select(self.current, quiet=True)
            else:
                self._err(res)
        self._bg(lambda: workspace_service.resource_unlink(wid, rid),
                 done)

    def _rename(self, name) -> None:
        from core import text_limits
        chk = text_limits.validate_text(name, "workspace_name")
        if not chk.ok:
            messagebox.showwarning(T("ws.err.title"), chk.message)
            return
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.refresh()
            else:
                self._err(res)
        self._bg(lambda: workspace_service.update(wid, name=name),
                 done)

    def _transfer(self, ref) -> None:
        if not ref:
            return
        wid = self.current["id"]
        if not messagebox.askyesno(T("ws.confirm"),
                                   T("ws.transfer.q")):
            return

        def done(res):
            if res.ok:
                self.refresh()
            else:
                self._err(res)
        self._bg(lambda: workspace_service.transfer(wid, ref), done)

    def _archive(self) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.refresh()
            else:
                self._err(res)
        self._bg(lambda: workspace_service.archive(wid), done)

    def _restore(self) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                self.refresh()
            else:
                self._err(res)
        self._bg(lambda: workspace_service.restore(wid), done)

    def _delete(self) -> None:
        wid = self.current["id"]
        if not messagebox.askyesno(T("ws.confirm"),
                                   T("ws.delete.q")):
            return

        def done(res):
            if res.ok:
                self.current = None
                self.refresh()
            else:
                self._err(res)
        self._bg(lambda: workspace_service.delete(wid), done)

    def _open_in_connected(self) -> None:
        """WP-Connected-13.3: open this workspace's home inside
        Connected — typed navigation contract, window reuse, and
        server-side re-authorization on the Connected side."""
        w = self.current
        if not w or not w.get("id"):
            return
        from core.connected import navigation as connected_nav
        app = self.app or self.window.master
        dest = connected_nav.parse_destination("workspace",
                                               str(w["id"]))
        if dest is None:
            self.status_lbl.configure(
                text=T("connected.nav_unavailable"))
            return
        connected_nav.activate_connected(app, dest)

    def _open_chat(self) -> None:
        wid = self.current["id"]

        def done(res):
            if res.ok:
                conv_id = (res.data or {}).get("conversation_id")
                try:
                    from ui.chat_window import open_chat_window
                    open_chat_window(self.window.master)
                except Exception:
                    logger.exception("chat open failed")
            else:
                self._err(res, "ws.err.chat")
        self._bg(lambda: workspace_service.chat_link(wid), done)
