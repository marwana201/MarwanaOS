"""MARWANAOS OWNER CONSOLE 2.0
Central System Administration Interface for the Authorized System Owner.
Phase A (local-only) sections:
- Dashboard: live local system status (version, updates, broadcasts,
  notifications, audit integrity, security warnings)
- Broadcast Center 2.0: drafts, preview, confirmed publish, history,
  retraction — with an explicit warning that the remote feed digest is
  NOT a cryptographic signature
- Update Manager: version/channel, manifest signature status, release
  notes, backup/rollback and boot-marker status (read-only + manual check)
- Security Center: provisioning/tamper/lockout status, session
  management, passphrase change with re-authentication, recovery status
- Activity & Audit: tamper-evident hash-chained audit viewer with
  filtering and CSV export

All functionality is local and works fully offline. No backend, no
accounts, no remote services are contacted by this console itself.
"""

from __future__ import annotations

import csv
import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import customtkinter as ctk

from core import audit_chain, broadcast_keys, text_limits
from core.auto_update import auto_update_service
from core.boot_marker import MARKER_DIR
from core.broadcast_service import (
    BroadcastCategory,
    BroadcastDraft,
    broadcast_service,
)
from core.config import APP_DATA_DIR, accent_color, load_config
from core.i18n import tr
from core.logger import get_logger
from core.notification_service import notification_service
from core.owner_auth import AUDIT_LOG_FILE, OwnerSession, owner_auth_service
from core.version import get_version
from core.window_manager import clear_window_content, register_window
from ui import lifecycle
from ui import owner_accounts
from ui.design import DANGER, DANGER_SOFT, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING
from ui.dialogs import open_dialog

logger = get_logger("OwnerConsole")

# Scientific Minimalism UI Palette
CONSOLE_BG = "#070C13"
SIDEBAR_BG = "#0B131E"
CONTENT_BG = "#0D1724"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
CYAN_ACCENT = accent_color()
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
OK_COLOR = SUCCESS
WARN_COLOR = WARNING
BAD_COLOR = DANGER

_UPDATE_BACKUP_DIR = APP_DATA_DIR / "update-backups"
_UPDATER_LOG = Path(tempfile.gettempdir()) / "marwanaos-updater.log"


def T(key: str, **values: Any) -> str:
    """Shortcut for translated owner-console strings."""
    return tr(key, **values)


def open_owner_console(app: Any) -> ctk.CTkToplevel:
    """Launch the MarwanaOS Owner Console window. Enforces owner authentication."""
    window = ctk.CTkToplevel(app)
    window.title(T("owner.console.window_title"))
    window.geometry("1120x760")
    window.minsize(980, 660)
    window.configure(fg_color=CONSOLE_BG)
    register_window(window, "OWNER CONSOLE")

    controller = OwnerConsoleController(window)
    controller.build_view()
    return window


class OwnerConsoleController:
    """Controller managing tabs, authentication gate and administration actions."""

    def __init__(self, window: ctk.CTkToplevel) -> None:
        self.window = window
        self.current_session: OwnerSession | None = None
        self.current_tab = "dashboard"
        self._editing_draft_id: str | None = None
        self._dashboard_job: str | None = None

    # ------------------------------------------------------------------
    # View switching
    # ------------------------------------------------------------------

    def build_view(self) -> None:
        """Clear window and build view based on authentication state."""
        self._cancel_dashboard_refresh()
        clear_window_content(self.window)

        if self.current_session and self.current_session.is_valid():
            self._build_admin_shell()
        else:
            self.current_session = None
            self._build_auth_gate()

    # ========================================================
    # AUTHENTICATION GATE
    # ========================================================

    def _build_auth_gate(self) -> None:
        """Render the secure login / provisioning screen."""
        is_prov = owner_auth_service.is_provisioned()
        is_tampered = owner_auth_service.is_tampered()
        has_token = owner_auth_service.has_provisioning_token()

        center_card = ctk.CTkFrame(
            self.window,
            width=500,
            fg_color=SIDEBAR_BG,
            corner_radius=12,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        center_card.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            center_card,
            text=T("owner.gate.title"),
            font=("Segoe UI", 16, "bold"),
            text_color=TEXT_COLOR,
        ).pack(pady=(28, 4), padx=30)

        ctk.CTkLabel(
            center_card,
            text=T("owner.gate.subtitle"),
            font=("Consolas", 10, "bold"),
            text_color=CYAN_ACCENT,
        ).pack(pady=(0, 16), padx=30)

        if is_tampered:
            status_text = T("owner.gate.status_tampered")
            status_color = BAD_COLOR
        elif not is_prov:
            if has_token:
                status_text = T("owner.gate.status_provisioning")
                status_color = OK_COLOR
            else:
                status_text = T("owner.gate.status_locked")
                status_color = WARN_COLOR
        else:
            status_text = T("owner.gate.status_login")
            status_color = MUTED_COLOR

        status_lbl = ctk.CTkLabel(
            center_card,
            text=status_text,
            font=("Segoe UI", 11),
            text_color=status_color,
            justify="center",
            wraplength=420,
        )
        status_lbl.pack(pady=(0, 14), padx=30)

        token_entry = None
        if not is_prov and not is_tampered:
            ctk.CTkLabel(
                center_card,
                text=T("owner.gate.token_label"),
                font=("Consolas", 10, "bold"),
                text_color=MUTED_COLOR,
                anchor="w",
            ).pack(fill="x", padx=30, pady=(0, 2))
            token_entry = ctk.CTkEntry(
                center_card,
                placeholder_text=T("owner.gate.token_placeholder"),
                width=420,
                height=36,
                fg_color=CONTENT_BG,
                border_color=BORDER_COLOR,
                font=("Consolas", 11),
            )
            token_entry.pack(pady=(0, 8), padx=30)

        ctk.CTkLabel(
            center_card,
            text=T("owner.gate.handle_label"),
            font=("Consolas", 10, "bold"),
            text_color=MUTED_COLOR,
            anchor="w",
        ).pack(fill="x", padx=30, pady=(0, 2))
        handle_entry = ctk.CTkEntry(
            center_card,
            placeholder_text=T("owner.gate.handle_placeholder"),
            width=420,
            height=36,
            fg_color=CONTENT_BG,
            border_color=BORDER_COLOR,
        )
        handle_entry.pack(pady=(0, 8), padx=30)

        ctk.CTkLabel(
            center_card,
            text=T("owner.gate.passphrase_label"),
            font=("Consolas", 10, "bold"),
            text_color=MUTED_COLOR,
            anchor="w",
        ).pack(fill="x", padx=30, pady=(0, 2))
        from ui.password_field import password_entry
        secret_holder = password_entry(
            center_card, mask="●",
            placeholder_text=T("owner.gate.passphrase_placeholder"),
            height=36,
            fg_color=CONTENT_BG,
            border_color=BORDER_COLOR,
        )
        secret_holder.pack(fill="x", pady=(0, 6), padx=30)
        secret_entry = secret_holder.password_entry
        text_limits.guard_paste(token_entry, "password")
        text_limits.guard_paste(handle_entry, "username")
        text_limits.guard_paste(secret_entry, "password")

        err_label = ctk.CTkLabel(
            center_card, text="", text_color=BAD_COLOR,
            font=("Segoe UI", 11), wraplength=420,
        )
        err_label.pack(pady=4)

        def _on_submit() -> None:
            if is_tampered:
                err_label.configure(text=T("owner.gate.blocked_tampered"))
                return

            handle = handle_entry.get().strip()
            secret = secret_entry.get().strip()
            if not handle or not secret:
                err_label.configure(text=T("owner.gate.fill_required"))
                return

            if not is_prov:
                if not token_entry:
                    err_label.configure(text=T("owner.gate.token_required"))
                    return
                prov_tok = token_entry.get().strip()
                if not prov_tok:
                    err_label.configure(text=T("owner.gate.enter_token"))
                    return

                ok, msg = owner_auth_service.provision_owner(handle, secret, provisioning_token=prov_tok)
                if not ok:
                    err_label.configure(text=msg)
                    return
                sess, auth_msg = owner_auth_service.authenticate(handle, secret)
                if sess:
                    self.current_session = sess
                    self.build_view()
                else:
                    err_label.configure(text=auth_msg)
            else:
                sess, auth_msg = owner_auth_service.authenticate(handle, secret)
                if sess:
                    self.current_session = sess
                    self.build_view()
                else:
                    err_label.configure(text=auth_msg)

        btn_text = T("owner.gate.authenticate") if is_prov else T("owner.gate.initialize")
        action_btn = ctk.CTkButton(
            center_card,
            text=btn_text,
            width=420,
            height=42,
            corner_radius=8,
            fg_color=PANEL_ACTIVE if not is_tampered else DANGER_SOFT,
            hover_color="#234668" if not is_tampered else "#3D242C",
            text_color=TEXT_COLOR,
            font=("Segoe UI", 12, "bold"),
            command=_on_submit,
        )
        action_btn.pack(pady=(10, 24), padx=30)

        secret_entry.bind("<Return>", lambda _e: _on_submit())

    # ========================================================
    # ADMIN SHELL
    # ========================================================

    def _build_admin_shell(self) -> None:
        """Render the authenticated sidebar and central content container."""
        top_bar = ctk.CTkFrame(self.window, height=48, fg_color=SIDEBAR_BG, corner_radius=0)
        top_bar.pack(fill="x", side="top")

        ctk.CTkLabel(
            top_bar,
            text="⚡ " + T("owner.console.title"),
            font=("Segoe UI", 13, "bold"),
            text_color=TEXT_COLOR,
        ).pack(side="left", padx=20)

        ctk.CTkLabel(
            top_bar,
            text=T("owner.session.active"),
            font=("Consolas", 10, "bold"),
            text_color=OK_COLOR,
        ).pack(side="left", padx=10)

        logout_btn = ctk.CTkButton(
            top_bar,
            text=T("owner.logout"),
            width=80,
            height=28,
            corner_radius=6,
            fg_color=DANGER_SOFT,
            hover_color="#3D242C",
            text_color=BAD_COLOR,
            font=("Consolas", 10, "bold"),
            command=self._logout,
        )
        logout_btn.pack(side="right", padx=16)

        body = ctk.CTkFrame(self.window, fg_color="transparent")
        body.pack(fill="both", expand=True)

        sidebar = ctk.CTkFrame(body, width=220, fg_color=SIDEBAR_BG, corner_radius=0)
        sidebar.pack(fill="y", side="left")

        self.content_area = ctk.CTkFrame(body, fg_color=CONTENT_BG, corner_radius=0)
        self.content_area.pack(fill="both", expand=True, side="right")

        tabs = [
            ("dashboard", T("owner.tab.dashboard")),
            ("broadcast", T("owner.tab.broadcast")),
            ("updates", T("owner.tab.updates")),
            ("security", T("owner.tab.security")),
            ("accounts", T("owner.tab.accounts")),
            ("notifications", T("owner.tab.notifications")),
            ("share", T("owner.tab.share")),
            ("invitations", T("owner.tab.invitations")),
            ("chat", T("owner.tab.chat")),
            ("workspaces", T("owner.tab.workspaces")),
            ("releases", T("owner.tab.releases")),
            ("audit", T("owner.tab.audit")),
        ]

        self.tab_buttons: dict[str, ctk.CTkButton] = {}
        for tab_id, tab_label in tabs:
            btn = ctk.CTkButton(
                sidebar,
                text=tab_label,
                anchor="w",
                height=42,
                corner_radius=6,
                font=("Segoe UI", 12),
                fg_color=PANEL_ACTIVE if tab_id == self.current_tab else "transparent",
                hover_color="#1F344D",
                text_color=TEXT_COLOR if tab_id == self.current_tab else MUTED_COLOR,
                command=lambda t=tab_id: self._select_tab(t),
            )
            btn.pack(fill="x", padx=10, pady=4)
            self.tab_buttons[tab_id] = btn

        self._render_current_tab()

    def _select_tab(self, tab_id: str) -> None:
        self.current_tab = tab_id
        for tid, btn in self.tab_buttons.items():
            if tid == tab_id:
                btn.configure(fg_color=PANEL_ACTIVE, text_color=TEXT_COLOR)
            else:
                btn.configure(fg_color="transparent", text_color=MUTED_COLOR)
        self._render_current_tab()

    def _render_current_tab(self) -> None:
        self._cancel_dashboard_refresh()
        for child in self.content_area.winfo_children():
            child.destroy()

        if self.current_tab == "dashboard":
            self._render_dashboard()
        elif self.current_tab == "broadcast":
            self._render_broadcast_center()
        elif self.current_tab == "updates":
            self._render_update_manager()
        elif self.current_tab == "security":
            self._render_security_center()
        elif self.current_tab == "accounts":
            owner_accounts.render(self)
        elif self.current_tab == "notifications":
            from ui import owner_notifications
            owner_notifications.render(self)
        elif self.current_tab == "share":
            from ui import owner_share
            owner_share.render(self)
        elif self.current_tab == "invitations":
            from ui import owner_invitations
            owner_invitations.render(self)
        elif self.current_tab == "chat":
            from ui import owner_chat
            owner_chat.render(self)
        elif self.current_tab == "workspaces":
            from ui import owner_workspaces
            owner_workspaces.render(self)
        elif self.current_tab == "releases":
            self._render_release_manager()
        elif self.current_tab == "audit":
            self._render_audit_viewer()

    def _render_release_manager(self) -> None:
        """Owner-only Release Management section (embedded panel).

        The panel re-verifies the live owner session through the service on
        every call; if the session was revoked or expired after login the
        service refuses and the panel shows the denial — no fallback.
        """
        token = self.current_session.token if self.current_session else None
        from ui.release_manager_window import embed_release_manager_panel
        embed_release_manager_panel(
            self.content_area, owner_token=token)

    def _cancel_dashboard_refresh(self) -> None:
        if self._dashboard_job:
            try:
                self.window.after_cancel(self._dashboard_job)
            except Exception:
                pass
            self._dashboard_job = None

    def _logout(self) -> None:
        if self.current_session:
            owner_auth_service.revoke_session(self.current_session.token)
            self.current_session = None
        self.build_view()

    # ========================================================
    # SHARED UI HELPERS
    # ========================================================

    def _page_header(self, frame: ctk.CTkFrame, text: str) -> None:
        ctk.CTkLabel(
            frame,
            text=text,
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_COLOR,
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

    def _card(self, parent: Any, **pack_kwargs: Any) -> ctk.CTkFrame:
        card = ctk.CTkFrame(
            parent,
            fg_color=CARD_BG,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_COLOR,
        )
        card.pack(fill="x", pady=6, **pack_kwargs)
        return card

    @staticmethod
    def _stat_row(card: ctk.CTkFrame, label: str, value: str,
                  value_color: str = TEXT_COLOR) -> None:
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=3)
        ctk.CTkLabel(
            row, text=label, font=("Segoe UI", 11),
            text_color=MUTED_COLOR, anchor="w",
        ).pack(side="left")
        ctk.CTkLabel(
            row, text=value, font=("Consolas", 11, "bold"),
            text_color=value_color, anchor="e",
        ).pack(side="right")

    def _section_title(self, parent: Any, text: str) -> None:
        ctk.CTkLabel(
            parent, text=text, font=("Segoe UI", 13, "bold"),
            text_color=TEXT_COLOR, anchor="w",
        ).pack(fill="x", pady=(12, 4))

    def _confirm_dialog(
        self, title: str, message: str, confirm_text: str,
        on_confirm: Any, danger: bool = False,
    ) -> None:
        """Small modal confirmation dialog (5.1 dialog contract)."""
        dlg = open_dialog(self.window, title=title, geometry="440x190",
                          modal=True, escape_closes=True)
        dlg.configure(fg_color=SIDEBAR_BG)

        ctk.CTkLabel(
            dlg, text=title, font=("Segoe UI", 13, "bold"),
            text_color=TEXT_COLOR,
        ).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            dlg, text=message, font=("Segoe UI", 11),
            text_color=MUTED_COLOR, wraplength=400, justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 14))

        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(0, 16))

        def _confirm() -> None:
            dlg.destroy()
            on_confirm()

        ctk.CTkButton(
            btns, text=T("owner.common.cancel"), width=110, height=32,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=dlg.destroy,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btns, text=confirm_text, width=140, height=32,
            corner_radius=6,
            fg_color=DANGER_SOFT if danger else PANEL_ACTIVE,
            hover_color="#3D242C" if danger else "#234668",
            text_color=BAD_COLOR if danger else TEXT_COLOR,
            font=("Segoe UI", 11, "bold"),
            command=_confirm,
        ).pack(side="right")

    # ========================================================
    # TAB: DASHBOARD
    # ========================================================

    def _render_dashboard(self) -> None:
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", pady=(0, 14))
        self._page_header(header, T("owner.dash.title"))
        ctk.CTkButton(
            header, text=T("owner.common.refresh"), width=110, height=30,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=self._render_current_tab,
        ).pack(side="right")

        # ---- status cards ----
        grid = ctk.CTkFrame(frame, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 10))

        cfg = load_config()
        update_channel = str(cfg.get("updates", {}).get("channel", "stable") or "stable")
        last_update = auto_update_service.get_last_status()
        broadcasts = broadcast_service.get_published_broadcasts()
        active_broadcasts = [b for b in broadcasts if b.status != "retracted"]
        drafts = broadcast_service.list_drafts(
            self.current_session.token if self.current_session else "")
        notif_cfg = cfg.get("notifications", {})
        unread = notification_service.get_unread_count()
        chain_status = audit_chain.get_status(AUDIT_LOG_FILE)
        overview = owner_auth_service.get_security_overview()

        cards = [
            (T("owner.dash.version"), f"v{get_version()}\n{update_channel}", CYAN_ACCENT),
            (T("owner.dash.updates"), self._update_summary(last_update),
             OK_COLOR if last_update and not last_update.is_available else TEXT_COLOR),
            (T("owner.dash.broadcasts"),
             T("owner.dash.broadcasts_value",
               active=len(active_broadcasts),
               drafts=len(drafts),
               total=len(broadcasts)),
             TEXT_COLOR),
            (T("owner.dash.notifications"),
             T("owner.dash.notifications_value",
               state=T("owner.state.enabled") if notif_cfg.get("enabled", True) else T("owner.state.disabled"),
               unread=unread),
             TEXT_COLOR),
            (T("owner.dash.audit_integrity"),
             T("owner.dash.audit_ok", count=chain_status["entries"])
             if chain_status["ok"] else T("owner.dash.audit_bad", count=chain_status["error_count"]),
             OK_COLOR if chain_status["ok"] else BAD_COLOR),
            (T("owner.dash.security"),
             T("owner.dash.security_value",
               tamper=T("owner.state.yes") if overview["tampered"] else T("owner.state.no"),
               sessions=overview["active_session_count"]),
             BAD_COLOR if overview["tampered"] else TEXT_COLOR),
        ]

        for label, value, color in cards:
            card = ctk.CTkFrame(grid, fg_color=CARD_BG, corner_radius=10,
                                border_width=1, border_color=BORDER_COLOR)
            card.pack(side="left", fill="both", expand=True, padx=5)
            ctk.CTkLabel(card, text=label, font=("Consolas", 10, "bold"),
                         text_color=MUTED_COLOR).pack(anchor="w", padx=14, pady=(12, 2))
            ctk.CTkLabel(card, text=value, font=("Segoe UI", 14, "bold"),
                         text_color=color, justify="left").pack(anchor="w", padx=14, pady=(0, 12))

        # ---- warnings ----
        self._section_title(frame, T("owner.dash.warnings"))
        warnings = self._collect_warnings(overview, chain_status)
        if warnings:
            for w_text, w_color in warnings:
                warn_card = ctk.CTkFrame(frame, fg_color="#1A1410", corner_radius=8,
                                         border_width=1, border_color="#4A3A20")
                warn_card.pack(fill="x", pady=3)
                ctk.CTkLabel(warn_card, text="⚠ " + w_text, font=("Segoe UI", 11),
                             text_color=w_color, anchor="w", justify="left",
                             wraplength=900).pack(fill="x", padx=14, pady=8)
        else:
            ctk.CTkLabel(frame, text=T("owner.dash.no_warnings"),
                         text_color=OK_COLOR, font=("Segoe UI", 11)).pack(anchor="w", pady=4)

        ctk.CTkLabel(
            frame,
            text=T("owner.dash.unsigned_note"),
            font=("Segoe UI", 10), text_color=MUTED_COLOR,
            anchor="w", justify="left", wraplength=900,
        ).pack(fill="x", pady=(10, 0))

        # ---- latest broadcast ----
        self._section_title(frame, T("owner.dash.latest_broadcast"))
        active_sorted = sorted(active_broadcasts,
                               key=lambda b: b.published_at, reverse=True)
        if active_sorted:
            latest = active_sorted[0]
            card = self._card(frame)
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=14, pady=10)
            ctk.CTkLabel(inner, text=f"[{latest.category.upper()}]  {latest.title}",
                         font=("Segoe UI", 12, "bold"), text_color=CYAN_ACCENT,
                         anchor="w").pack(fill="x")
            ctk.CTkLabel(inner, text=latest.body, font=("Segoe UI", 11),
                         text_color=TEXT_COLOR, anchor="w", wraplength=900,
                         justify="left").pack(fill="x", pady=(2, 0))
        else:
            ctk.CTkLabel(frame, text=T("owner.dash.no_broadcasts"),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=4)

        # ---- recent owner activity ----
        self._section_title(frame, T("owner.dash.recent_activity"))
        entries = list(audit_chain.iter_entries(AUDIT_LOG_FILE))
        recent = entries[-8:][::-1]
        if recent:
            for e in recent:
                row = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=6,
                                   border_width=1, border_color=BORDER_COLOR)
                row.pack(fill="x", pady=2)
                dot = OK_COLOR if e.get("success") else BAD_COLOR
                ctk.CTkLabel(row, text="●", text_color=dot, width=18,
                             font=("Consolas", 11)).pack(side="left", padx=(10, 2))
                ctk.CTkLabel(row, text=str(e.get("ts", ""))[:19].replace("T", " "),
                             font=("Consolas", 9), text_color=MUTED_COLOR).pack(side="left", padx=4)
                ctk.CTkLabel(row, text=str(e.get("event", "")),
                             font=("Consolas", 10, "bold"), text_color=TEXT_COLOR).pack(side="left", padx=8)
                ctk.CTkLabel(row, text=str(e.get("details", ""))[:110],
                             font=("Segoe UI", 10), text_color=MUTED_COLOR,
                             anchor="w").pack(side="left", fill="x", expand=True, padx=8)
        else:
            ctk.CTkLabel(frame, text=T("owner.dash.no_activity"),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=4)

        # schedule next refresh (30 s) while dashboard stays visible
        try:
            if self.window.winfo_exists():
                self._dashboard_job = self.window.after(30000, self._dashboard_tick)
        except Exception:
            pass

    def _dashboard_tick(self) -> None:
        self._dashboard_job = None
        if self.current_tab == "dashboard" and self.window.winfo_exists():
            self._render_current_tab()

    @staticmethod
    def _update_summary(status: Any) -> str:
        if status is None:
            return T("owner.upd.never_checked")
        if status.error_message:
            return T("owner.upd.check_failed")
        if status.is_available:
            return T("owner.upd.available_value", version=status.latest_version or "?")
        return T("owner.upd.up_to_date", version=status.current_version)

    def _collect_warnings(self, overview: dict, chain: dict) -> list[tuple[str, str]]:
        warnings: list[tuple[str, str]] = []
        if overview["tampered"]:
            warnings.append((T("owner.warn.tampered"), BAD_COLOR))
        if overview["lockout"]["locked"]:
            warnings.append((
                T("owner.warn.lockout", seconds=overview["lockout"]["remaining_seconds"]),
                WARN_COLOR))
        if not chain["ok"]:
            warnings.append((
                T("owner.warn.audit", count=chain["error_count"]), BAD_COLOR))
        if not owner_auth_service.is_provisioned():
            warnings.append((T("owner.warn.unprovisioned"), WARN_COLOR))
        if broadcast_keys.owner_key_status().get("available"):
            warnings.append((T("owner.warn.signed_feed"), OK_COLOR))
        else:
            warnings.append((T("owner.warn.unsigned_feed"), MUTED_COLOR))
        return warnings

    # ========================================================
    # TAB: BROADCAST CENTER 2.0
    # ========================================================

    def _render_broadcast_center(self) -> None:
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        self._page_header(frame, T("owner.bc.title"))

        # Signing status — ed25519 when a key exists, honest warning otherwise
        key_status = broadcast_keys.owner_key_status()
        if key_status.get("available"):
            status_card = ctk.CTkFrame(frame, fg_color="#0F1A14", corner_radius=8,
                                      border_width=1, border_color="#1E4A30")
            status_card.pack(fill="x", pady=(0, 10))
            ctk.CTkLabel(
                status_card,
                text=T("owner.bc.signing_active", key_id=key_status["key_id"]),
                font=("Segoe UI", 10), text_color=OK_COLOR, anchor="w",
                justify="left", wraplength=900,
            ).pack(fill="x", padx=14, pady=8)
        else:
            warn_card = ctk.CTkFrame(frame, fg_color="#1A1410", corner_radius=8,
                                     border_width=1, border_color="#4A3A20")
            warn_card.pack(fill="x", pady=(0, 10))
            ctk.CTkLabel(
                warn_card, text="⚠ " + T("owner.bc.digest_warning"),
                font=("Segoe UI", 10), text_color=WARN_COLOR, anchor="w",
                justify="left", wraplength=900,
            ).pack(fill="x", padx=14, pady=8)
            ctk.CTkLabel(
                warn_card, text=T("owner.bc.signing_missing"),
                font=("Segoe UI", 10), text_color=MUTED_COLOR, anchor="w",
                justify="left", wraplength=900,
            ).pack(fill="x", padx=14, pady=(0, 8))

        # ---------- compose form ----------
        form_card = self._card(frame)
        form_inner = ctk.CTkFrame(form_card, fg_color="transparent")
        form_inner.pack(fill="x", padx=16, pady=14)

        ctk.CTkLabel(form_inner, text=T("owner.bc.compose"),
                     font=("Segoe UI", 12, "bold"), text_color=TEXT_COLOR,
                     anchor="w").pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(form_inner, text=T("owner.bc.f_title"),
                     font=("Segoe UI", 10, "bold"), text_color=MUTED_COLOR,
                     anchor="w").pack(fill="x", pady=(4, 2))
        title_entry = ctk.CTkEntry(
            form_inner,
            placeholder_text=T("owner.bc.title_placeholder"),
            height=34, fg_color=CONTENT_BG, border_color=BORDER_COLOR,
        )
        title_entry.pack(fill="x", pady=(0, 8))
        text_limits.guard_paste(title_entry, "title")

        row = ctk.CTkFrame(form_inner, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(row, text=T("owner.bc.f_category"),
                     font=("Segoe UI", 10, "bold"), text_color=MUTED_COLOR,
                     anchor="w").pack(side="left", padx=(0, 8))
        cat_var = ctk.StringVar(value="announcement")
        ctk.CTkSegmentedButton(
            row, values=[c.value for c in BroadcastCategory],
            variable=cat_var,
        ).pack(side="left", padx=(0, 20))

        ctk.CTkLabel(row, text=T("owner.bc.f_priority"),
                     font=("Segoe UI", 10, "bold"), text_color=MUTED_COLOR,
                     anchor="w").pack(side="left", padx=(0, 8))
        prio_var = ctk.StringVar(value="normal")
        ctk.CTkSegmentedButton(
            row, values=["low", "normal", "high", "critical"],
            variable=prio_var,
        ).pack(side="left")

        ctk.CTkLabel(form_inner, text=T("owner.bc.f_body"),
                     font=("Segoe UI", 10, "bold"), text_color=MUTED_COLOR,
                     anchor="w").pack(fill="x", pady=(4, 2))
        body_text = ctk.CTkTextbox(
            form_inner, height=120, fg_color=CONTENT_BG,
            border_width=1, border_color=BORDER_COLOR,
        )
        body_text.pack(fill="x", pady=(0, 8))
        text_limits.guard_paste(body_text, "notification_body")

        opt_row = ctk.CTkFrame(form_inner, fg_color="transparent")
        opt_row.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(opt_row, text=T("owner.bc.f_expires"),
                     font=("Segoe UI", 10, "bold"), text_color=MUTED_COLOR,
                     anchor="w").pack(side="left", padx=(0, 6))
        expires_var = ctk.StringVar(value="14")
        ctk.CTkEntry(opt_row, textvariable=expires_var, width=60, height=30,
                     fg_color=CONTENT_BG, border_color=BORDER_COLOR,
                     font=("Consolas", 11)).pack(side="left", padx=(0, 20))

        ctk.CTkLabel(opt_row, text=T("owner.bc.f_target"),
                     font=("Segoe UI", 10, "bold"), text_color=MUTED_COLOR,
                     anchor="w").pack(side="left", padx=(0, 6))
        target_entry = ctk.CTkEntry(opt_row, width=140, height=30,
                                    placeholder_text=T("owner.bc.target_placeholder"),
                                    fg_color=CONTENT_BG, border_color=BORDER_COLOR,
                                    font=("Consolas", 11))
        target_entry.pack(side="left")
        text_limits.guard_paste(target_entry, "share_recipient")

        status_msg = ctk.CTkLabel(form_inner, text="", font=("Segoe UI", 11),
                                  text_color=CYAN_ACCENT, anchor="w")
        status_msg.pack(fill="x", pady=2)

        def _expires_days() -> int | None:
            try:
                v = int(expires_var.get().strip())
                return v if v > 0 else None
            except (ValueError, TypeError):
                return 14

        def _collect_fields() -> tuple[str, str]:
            return title_entry.get().strip(), body_text.get("1.0", "end-1c").strip()

        def _clear_form() -> None:
            self._editing_draft_id = None
            title_entry.delete(0, "end")
            body_text.delete("1.0", "end")
            target_entry.delete(0, "end")
            expires_var.set("14")
            cat_var.set("announcement")
            prio_var.set("normal")

        def _save_draft() -> None:
            t, b = _collect_fields()
            if not self.current_session:
                status_msg.configure(text=T("owner.common.no_session"), text_color=BAD_COLOR)
                return
            draft, msg = broadcast_service.save_draft(
                token=self.current_session.token,
                title=t, body=b,
                category=cat_var.get(), priority=prio_var.get(),
                expires_days=_expires_days(),
                target_version=target_entry.get().strip() or None,
                draft_id=self._editing_draft_id,
            )
            if draft:
                self._editing_draft_id = draft.id
                status_msg.configure(text=T("owner.bc.draft_saved", id=draft.id),
                                     text_color=OK_COLOR)
            else:
                status_msg.configure(text=msg, text_color=BAD_COLOR)

        def _do_publish() -> None:
            t, b = _collect_fields()
            if not self.current_session:
                status_msg.configure(text=T("owner.common.no_session"), text_color=BAD_COLOR)
                return
            if self._editing_draft_id:
                msg, err = broadcast_service.publish_draft(
                    self.current_session.token, self._editing_draft_id)
            else:
                msg, err = broadcast_service.publish_broadcast(
                    token=self.current_session.token,
                    title=t, body=b,
                    category=cat_var.get(), priority=prio_var.get(),
                    expires_days=_expires_days(),
                    target_version=target_entry.get().strip() or None,
                )
            if msg:
                _clear_form()
                status_msg.configure(
                    text=T("owner.bc.published_ok", id=msg.id), text_color=OK_COLOR)
                broadcast_service.fetch_and_apply_new_broadcasts()
                self._push_remote(status_msg)
            else:
                status_msg.configure(text=T("owner.bc.publish_failed", err=err),
                                     text_color=BAD_COLOR)

        def _preview() -> None:
            t, b = _collect_fields()
            err = broadcast_service._validate_fields(t, b)
            if err:
                status_msg.configure(text=err, text_color=BAD_COLOR)
                return
            self._preview_dialog(
                title=t, body=b, category=cat_var.get(),
                priority=prio_var.get(), expires_days=_expires_days(),
                target_version=target_entry.get().strip() or None,
                on_publish=_do_publish, on_save_draft=_save_draft,
            )

        btn_row = ctk.CTkFrame(form_inner, fg_color="transparent")
        btn_row.pack(fill="x", pady=(4, 0))
        ctk.CTkButton(
            btn_row, text=T("owner.bc.preview_publish"), height=38,
            corner_radius=8, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 12, "bold"),
            command=_preview,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btn_row, text=T("owner.bc.save_draft"), height=38,
            corner_radius=8, fg_color="transparent", hover_color="#1F344D",
            text_color=MUTED_COLOR, font=("Segoe UI", 12),
            command=_save_draft,
        ).pack(side="left")
        if self._editing_draft_id:
            ctk.CTkLabel(btn_row, text=T("owner.bc.editing_draft",
                                         id=self._editing_draft_id),
                         font=("Consolas", 10), text_color=WARN_COLOR,
                         anchor="w").pack(side="left", padx=12)

        # ---------- drafts ----------
        self._section_title(frame, T("owner.bc.drafts"))
        drafts = broadcast_service.list_drafts(
            self.current_session.token if self.current_session else "")
        if drafts:
            for d in drafts:
                self._draft_row(frame, d, form_fill=lambda dd=d: self._load_draft_into_form(
                    dd, title_entry, body_text, cat_var, prio_var,
                    expires_var, target_entry))
        else:
            ctk.CTkLabel(frame, text=T("owner.bc.no_drafts"),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=4)

        # ---------- published history ----------
        self._section_title(frame, T("owner.bc.history"))
        published = broadcast_service.get_published_broadcasts()
        if not published:
            ctk.CTkLabel(frame, text=T("owner.bc.no_history"),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=4)
        for bc in published:
            self._published_row(frame, bc)

    def _push_remote(self, status_msg: ctk.CTkLabel) -> None:
        """Push local broadcasts to the GitHub feed off the UI thread."""
        import threading

        def _push() -> None:
            try:
                from core.broadcast_sync import push_local_broadcasts
                ok, note = push_local_broadcasts()
                lifecycle.post(
                    self.window,
                    lambda: status_msg.configure(
                        text=status_msg.cget("text")
                             + f" | Remote: {note}",
                        text_color=OK_COLOR if ok else WARN_COLOR)
                    if lifecycle.alive(status_msg) else None)
            except Exception:
                pass

        threading.Thread(target=_push, daemon=True).start()

    def _preview_dialog(
        self, *, title: str, body: str, category: str, priority: str,
        expires_days: int | None, target_version: str | None,
        on_publish: Any, on_save_draft: Any,
    ) -> None:
        """Modal preview requiring explicit confirmation before publish."""
        dlg = open_dialog(self.window, title=T("owner.bc.preview_title"),
                          geometry="560x420", modal=True, escape_closes=True,
                          resizable=True)
        dlg.configure(fg_color=SIDEBAR_BG)

        ctk.CTkLabel(dlg, text=T("owner.bc.preview_title"),
                     font=("Segoe UI", 14, "bold"),
                     text_color=TEXT_COLOR).pack(anchor="w", padx=18, pady=(16, 4))

        card = ctk.CTkFrame(dlg, fg_color=CARD_BG, corner_radius=8,
                            border_width=1, border_color=BORDER_COLOR)
        card.pack(fill="both", expand=True, padx=18, pady=8)

        ctk.CTkLabel(card, text=f"[{category.upper()} · {priority.upper()}]  {title}",
                     font=("Segoe UI", 12, "bold"), text_color=CYAN_ACCENT,
                     anchor="w").pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(card, text=body, font=("Segoe UI", 11),
                     text_color=TEXT_COLOR, anchor="w", justify="left",
                     wraplength=500).pack(fill="x", padx=14, pady=(0, 8))

        meta = []
        if expires_days:
            meta.append(T("owner.bc.meta_expires", days=expires_days))
        if target_version:
            meta.append(T("owner.bc.meta_target", version=target_version))
        meta.append(T("owner.bc.meta_feed"))
        ctk.CTkLabel(card, text="  ·  ".join(meta), font=("Consolas", 9),
                     text_color=MUTED_COLOR, anchor="w").pack(fill="x", padx=14, pady=(0, 12))

        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(0, 16))

        def _publish() -> None:
            dlg.destroy()
            on_publish()

        def _draft() -> None:
            dlg.destroy()
            on_save_draft()

        ctk.CTkButton(
            btns, text=T("owner.common.cancel"), width=100, height=32,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=dlg.destroy,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btns, text=T("owner.bc.preview_save_draft"), width=130, height=32,
            corner_radius=6, fg_color="transparent", hover_color="#1F344D",
            text_color=MUTED_COLOR, font=("Segoe UI", 11),
            command=_draft,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btns, text=T("owner.bc.preview_confirm"), width=150, height=32,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=_publish,
        ).pack(side="right")

    def _load_draft_into_form(
        self, draft: BroadcastDraft, title_entry: ctk.CTkEntry,
        body_text: ctk.CTkTextbox, cat_var: ctk.StringVar,
        prio_var: ctk.StringVar, expires_var: ctk.StringVar,
        target_entry: ctk.CTkEntry,
    ) -> None:
        self._editing_draft_id = draft.id
        title_entry.delete(0, "end")
        title_entry.insert(0, draft.title)
        body_text.delete("1.0", "end")
        body_text.insert("1.0", draft.body)
        cat_var.set(draft.category or "announcement")
        prio_var.set(draft.priority or "normal")
        expires_var.set(str(draft.expires_days or 14))
        target_entry.delete(0, "end")
        if draft.target_version:
            target_entry.insert(0, draft.target_version)

    def _draft_row(self, parent: Any, draft: BroadcastDraft, form_fill: Any) -> None:
        card = self._card(parent)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=10)

        ctk.CTkLabel(row, text=T("owner.bc.draft_badge"),
                     font=("Consolas", 9, "bold"), text_color=WARN_COLOR).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(row, text=f"{draft.title}  ·  {draft.updated_at[:16].replace('T', ' ')}",
                     font=("Segoe UI", 11, "bold"), text_color=TEXT_COLOR,
                     anchor="w").pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            row, text=T("owner.common.edit"), width=70, height=26,
            corner_radius=5, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Consolas", 9, "bold"),
            command=form_fill,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            row, text=T("owner.common.delete"), width=70, height=26,
            corner_radius=5, fg_color=DANGER_SOFT, hover_color="#3D242C",
            text_color=BAD_COLOR, font=("Consolas", 9, "bold"),
            command=lambda: self._delete_draft(draft.id),
        ).pack(side="right")

    def _delete_draft(self, draft_id: str) -> None:
        if not self.current_session:
            return
        ok, msg = broadcast_service.delete_draft(self.current_session.token, draft_id)
        if ok and self._editing_draft_id == draft_id:
            self._editing_draft_id = None
        self._render_current_tab()

    def _published_row(self, parent: Any, bc: Any) -> None:
        card = self._card(parent)
        header = ctk.CTkFrame(card, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(10, 2))

        is_retracted = getattr(bc, "status", "published") == "retracted"
        badge_text = T("owner.bc.status_retracted") if is_retracted else T("owner.bc.status_published")
        badge_color = BAD_COLOR if is_retracted else OK_COLOR
        ctk.CTkLabel(header, text=badge_text, font=("Consolas", 9, "bold"),
                     text_color=badge_color).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(header, text=f"[{bc.category.upper()}] {bc.title}",
                     font=("Segoe UI", 12, "bold"), text_color=CYAN_ACCENT).pack(side="left")
        ctk.CTkLabel(header, text=bc.published_at[:16].replace("T", " "),
                     font=("Consolas", 10), text_color=MUTED_COLOR).pack(side="right")

        ctk.CTkLabel(card, text=bc.body, font=("Segoe UI", 11),
                     text_color=MUTED_COLOR if is_retracted else TEXT_COLOR,
                     wraplength=900, justify="left", anchor="w").pack(
            fill="x", padx=14, pady=(2, 4))

        footer = ctk.CTkFrame(card, fg_color="transparent")
        footer.pack(fill="x", padx=14, pady=(0, 8))
        if bc.signature_alg == "ed25519" and bc.signature:
            sig_label = T("owner.bc.sig_signed", prefix=bc.signature[:12])
            sig_color = OK_COLOR
        elif bc.signature:
            sig_label = T("owner.bc.sig_digest", prefix=bc.signature[:12])
            sig_color = MUTED_COLOR
        else:
            sig_label = T("owner.bc.sig_none")
            sig_color = MUTED_COLOR
        ctk.CTkLabel(footer, text=f"ID: {bc.id} | {sig_label}",
                     font=("Consolas", 9), text_color=sig_color,
                     anchor="w").pack(side="left")
        if bc.retracted_at:
            ctk.CTkLabel(footer, text=T("owner.bc.retracted_at",
                                        at=bc.retracted_at[:16].replace("T", " ")),
                         font=("Consolas", 9), text_color=BAD_COLOR,
                         anchor="e").pack(side="right")
        elif not is_retracted and self.current_session:
            ctk.CTkButton(
                footer, text=T("owner.bc.retract"), width=90, height=24,
                corner_radius=5, fg_color=DANGER_SOFT, hover_color="#3D242C",
                text_color=BAD_COLOR, font=("Consolas", 9, "bold"),
                command=lambda bid=bc.id: self._retract_broadcast(bid),
            ).pack(side="right")

    def _retract_broadcast(self, broadcast_id: str) -> None:
        if not self.current_session:
            return
        bc = next((b for b in broadcast_service.get_published_broadcasts()
                   if b.id == broadcast_id), None)
        title = bc.title if bc else broadcast_id
        self._confirm_dialog(
            T("owner.bc.retract_title"),
            T("owner.bc.retract_confirm", title=title),
            T("owner.bc.retract"),
            lambda: self._do_retract(broadcast_id),
            danger=True,
        )

    def _do_retract(self, broadcast_id: str) -> None:
        if not self.current_session:
            return
        msg, err = broadcast_service.retract_broadcast(
            self.current_session.token, broadcast_id)
        if msg:
            broadcast_service.fetch_and_apply_new_broadcasts()
            self._push_remote_to_feed_only()
        self._render_current_tab()

    def _push_remote_to_feed_only(self) -> None:
        """Best-effort feed sync after retraction (status field propagates)."""
        import threading

        def _push() -> None:
            try:
                from core.broadcast_sync import push_local_broadcasts
                push_local_broadcasts(action="retract")
            except Exception:
                pass

        threading.Thread(target=_push, daemon=True).start()

    # ========================================================
    # TAB: UPDATE MANAGER
    # ========================================================

    def _render_update_manager(self) -> None:
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        self._page_header(frame, T("owner.upd.title"))

        cfg = load_config()
        channel = str(cfg.get("updates", {}).get("channel", "stable") or "stable")
        last = auto_update_service.get_last_status()

        status_card = self._card(frame)
        self._stat_row(status_card, T("owner.upd.installed"), f"v{get_version()}")
        self._stat_row(status_card, T("owner.upd.channel"), channel)
        self._stat_row(status_card, T("owner.upd.last_check"),
                       last.checked_at[:19].replace("T", " ") if last else T("owner.upd.never"))
        self._stat_row(status_card, T("owner.upd.latest"),
                       last.latest_version or "—")
        if last is not None:
            if last.error_message:
                self._stat_row(status_card, T("owner.upd.result"),
                               T("owner.upd.check_failed"), BAD_COLOR)
            elif last.is_available:
                self._stat_row(status_card, T("owner.upd.result"),
                               T("owner.upd.available_value", version=last.latest_version or "?"),
                               OK_COLOR)
            else:
                self._stat_row(status_card, T("owner.upd.result"),
                               T("owner.upd.up_to_date", version=last.current_version),
                               MUTED_COLOR)
            self._stat_row(status_card, T("owner.upd.manifest"),
                           self._manifest_status_text(last),
                           OK_COLOR if last.manifest_verified else WARN_COLOR)
            if last.release_notes:
                notes_card = self._card(frame)
                ctk.CTkLabel(notes_card, text=T("owner.upd.release_notes"),
                             font=("Segoe UI", 11, "bold"), text_color=MUTED_COLOR,
                             anchor="w").pack(fill="x", padx=16, pady=(10, 2))
                ctk.CTkLabel(notes_card, text=last.release_notes,
                             font=("Segoe UI", 11), text_color=TEXT_COLOR,
                             anchor="w", justify="left", wraplength=900).pack(
                    fill="x", padx=16, pady=(0, 10))

        update_info_lbl = ctk.CTkLabel(frame, text="", font=("Segoe UI", 11),
                                       text_color=CYAN_ACCENT, anchor="w")
        update_info_lbl.pack(fill="x", pady=4)

        def _check_updates_now() -> None:
            update_info_lbl.configure(text=T("owner.upd.checking"))

            def _cb(st: Any) -> None:
                def _gui_update() -> None:
                    if not lifecycle.alive(update_info_lbl):
                        return
                    if st.is_available:
                        update_info_lbl.configure(
                            text=T("owner.upd.found", version=st.latest_version or "?"),
                            text_color=OK_COLOR)
                    elif st.error_message:
                        update_info_lbl.configure(
                            text=T("owner.upd.failed", err=st.error_message),
                            text_color=BAD_COLOR)
                    else:
                        update_info_lbl.configure(
                            text=T("owner.upd.uptodate", version=st.current_version),
                            text_color=MUTED_COLOR)
                try:
                    lifecycle.post(self.window, _gui_update)
                except Exception:
                    pass

            auto_update_service.check_for_updates_async(manual=True, on_complete=_cb)

        btn_row = ctk.CTkFrame(frame, fg_color="transparent")
        btn_row.pack(fill="x", pady=(4, 6))
        ctk.CTkButton(
            btn_row, text=T("owner.upd.check_now"), height=36,
            corner_radius=8, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 12, "bold"),
            command=_check_updates_now,
        ).pack(side="left", padx=(0, 8))

        # Manual install — only when a verified update is available.
        if last is not None and last.is_available:
            ctk.CTkButton(
                btn_row, text=T("owner.upd.install"), height=36,
                corner_radius=8, fg_color="#3A2A14", hover_color="#4A3418",
                text_color=WARN_COLOR, font=("Segoe UI", 12, "bold"),
                command=lambda: self._confirm_install(),
            ).pack(side="left")

        # ---- updater log tail ----
        self._section_title(frame, T("owner.upd.updater_status"))
        log_lines = self._read_updater_log_tail()
        if log_lines:
            log_card = self._card(frame)
            for line in log_lines:
                ctk.CTkLabel(log_card, text=line, font=("Consolas", 9),
                             text_color=MUTED_COLOR, anchor="w",
                             justify="left").pack(fill="x", padx=16, pady=1)
        else:
            ctk.CTkLabel(frame, text=T("owner.upd.no_updater_log"),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=4)

        # ---- backups / rollback ----
        self._section_title(frame, T("owner.upd.backup_rollback"))
        backups = self._list_update_backups()
        if backups:
            for name, mtime in backups[:5]:
                self._stat_row(self._card(frame), name,
                               mtime.strftime("%Y-%m-%d %H:%M"))
        else:
            ctk.CTkLabel(frame, text=T("owner.upd.no_backups"),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=4)

        # ---- boot marker ----
        self._section_title(frame, T("owner.upd.boot_marker"))
        boot = self._latest_boot_marker()
        boot_card = self._card(frame)
        if boot:
            self._stat_row(boot_card, T("owner.upd.boot_version"), boot.get("version", "?"))
            self._stat_row(boot_card, T("owner.upd.boot_time"),
                           datetime.fromtimestamp(boot["timestamp"]).strftime("%Y-%m-%d %H:%M:%S")
                           if boot.get("timestamp") else "?")
            self._stat_row(boot_card, T("owner.upd.boot_pid"), str(boot.get("pid", "?")))
        else:
            self._stat_row(boot_card, T("owner.upd.boot_marker"), T("owner.upd.no_boot_marker"))

    @staticmethod
    def _manifest_status_text(status: Any) -> str:
        if status.manifest_verified is True:
            return T("owner.upd.sig_signed")
        if status.manifest_verified is False:
            return T("owner.upd.sig_unsigned")
        return T("owner.upd.sig_unknown")

    def _confirm_install(self) -> None:
        self._confirm_dialog(
            T("owner.upd.install_title"),
            T("owner.upd.install_confirm"),
            T("owner.upd.install"),
            self._do_install,
            danger=True,
        )

    def _do_install(self) -> None:
        """Hand off to the standalone updater. The app will be restarted
        by the updater process — this is a manual, confirmed action only."""
        ok = auto_update_service.install_update()
        dlg = ctk.CTkToplevel(self.window)
        dlg.title(T("owner.upd.install_title"))
        dlg.geometry("460x180")
        dlg.configure(fg_color=SIDEBAR_BG)
        dlg.transient(self.window)
        ctk.CTkLabel(
            dlg,
            text=T("owner.upd.handoff_ok") if ok else T("owner.upd.handoff_fail"),
            font=("Segoe UI", 11), text_color=TEXT_COLOR if ok else BAD_COLOR,
            wraplength=420, justify="left",
        ).pack(anchor="w", padx=18, pady=(18, 8))
        ctk.CTkLabel(
            dlg, text=T("owner.upd.handoff_note"), font=("Segoe UI", 10),
            text_color=MUTED_COLOR, wraplength=420, justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 14))
        ctk.CTkButton(
            dlg, text=T("owner.common.ok"), width=100, height=30,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=dlg.destroy,
        ).pack(anchor="e", padx=18, pady=(0, 14))

    @staticmethod
    def _read_updater_log_tail(lines: int = 6) -> list[str]:
        try:
            if not _UPDATER_LOG.is_file():
                return []
            content = _UPDATER_LOG.read_text(encoding="utf-8", errors="replace")
            tail = [l for l in content.splitlines() if l.strip()][-lines:]
            return [l[:160] for l in tail]
        except Exception:
            return []

    @staticmethod
    def _list_update_backups() -> list[tuple[str, datetime]]:
        try:
            if not _UPDATE_BACKUP_DIR.is_dir():
                return []
            rows = []
            for child in _UPDATE_BACKUP_DIR.iterdir():
                try:
                    rows.append((child.name, datetime.fromtimestamp(child.stat().st_mtime)))
                except OSError:
                    continue
            rows.sort(key=lambda r: r[1], reverse=True)
            return rows
        except Exception:
            return []

    @staticmethod
    def _latest_boot_marker() -> dict[str, Any] | None:
        try:
            if not MARKER_DIR.is_dir():
                return None
            best = None
            best_mtime = -1.0
            for path in MARKER_DIR.glob("boot-ok-*.json"):
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    continue
                if mtime > best_mtime:
                    best_mtime = mtime
                    best = path
            if best is None:
                return None
            data = json.loads(best.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    # ========================================================
    # TAB: SECURITY CENTER
    # ========================================================

    def _render_security_center(self) -> None:
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        self._page_header(frame, T("owner.sec.title"))
        ctk.CTkLabel(
            frame,
            text=T("owner.sec.subtitle"),
            font=("Segoe UI", 11), text_color=MUTED_COLOR, anchor="w",
            justify="left", wraplength=900,
        ).pack(fill="x", pady=(0, 10))

        if not self.current_session:
            return
        token = self.current_session.token

        overview = owner_auth_service.get_security_overview()
        chain_status = audit_chain.get_status(AUDIT_LOG_FILE)

        # ---------- overview ----------
        self._section_title(frame, T("owner.sec.overview"))
        ov = self._card(frame)
        self._stat_row(ov, T("owner.sec.provisioning"),
                       T("owner.state.yes") if overview["provisioned"] else T("owner.state.no"),
                       OK_COLOR if overview["provisioned"] else WARN_COLOR)
        self._stat_row(ov, T("owner.sec.owner_handle"), overview["handle"] or "—")
        self._stat_row(ov, T("owner.sec.registration_lock"),
                       T("owner.state.active") if overview["lock_active"] else T("owner.state.inactive"),
                       OK_COLOR if overview["lock_active"] else WARN_COLOR)
        self._stat_row(ov, T("owner.sec.tamper"),
                       T("owner.state.detected") if overview["tampered"] else T("owner.state.clear"),
                       BAD_COLOR if overview["tampered"] else OK_COLOR)
        lock = overview["lockout"]
        self._stat_row(ov, T("owner.sec.lockout"),
                       T("owner.sec.lockout_active", seconds=lock["remaining_seconds"])
                       if lock["locked"] else T("owner.sec.lockout_inactive",
                                                attempts=lock["failed_attempts"]),
                       BAD_COLOR if lock["locked"] else MUTED_COLOR)
        self._stat_row(ov, T("owner.sec.audit_chain"),
                       T("owner.dash.audit_ok", count=chain_status["entries"])
                       if chain_status["ok"] else T("owner.dash.audit_bad", count=chain_status["error_count"]),
                       OK_COLOR if chain_status["ok"] else BAD_COLOR)

        # ---------- sessions ----------
        self._section_title(frame, T("owner.sec.sessions"))
        sess_card = self._card(frame)
        sessions = owner_auth_service.list_sessions(token)
        valid_sessions = [s for s in sessions if s["valid"] and not s["revoked"]]
        if not valid_sessions:
            ctk.CTkLabel(sess_card, text=T("owner.sec.no_sessions"),
                         text_color=MUTED_COLOR).pack(anchor="w", padx=16, pady=10)
        for s in sessions:
            row = ctk.CTkFrame(sess_card, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=4)
            state = T("owner.sec.session_current") if s["is_current"] else (
                T("owner.state.revoked") if s["revoked"] or not s["valid"]
                else T("owner.state.active"))
            state_color = CYAN_ACCENT if s["is_current"] else (
                MUTED_COLOR if (s["revoked"] or not s["valid"]) else OK_COLOR)
            ctk.CTkLabel(
                row,
                text=(f"{s['handle']}  ·  {T('owner.sec.created')} {s['created_at'][:16].replace('T', ' ')}"
                      f"  ·  {T('owner.sec.expires')} {s['expires_at'][:16].replace('T', ' ')}"
                      f"  ·  {state}"),
                font=("Consolas", 10), text_color=state_color, anchor="w",
            ).pack(side="left", fill="x", expand=True)
            if not s["is_current"] and s["valid"] and not s["revoked"]:
                ctk.CTkButton(
                    row, text=T("owner.sec.revoke"), width=70, height=24,
                    corner_radius=5, fg_color=DANGER_SOFT, hover_color="#3D242C",
                    text_color=BAD_COLOR, font=("Consolas", 9, "bold"),
                    command=lambda h=s["handle"]: self._revoke_session(h),
                ).pack(side="right", padx=(6, 0))
        other_count = len([s for s in valid_sessions if not s["is_current"]])
        if other_count:
            ctk.CTkButton(
                sess_card, text=T("owner.sec.revoke_others", count=other_count),
                height=28, corner_radius=6, fg_color=DANGER_SOFT,
                hover_color="#3D242C", text_color=BAD_COLOR,
                font=("Consolas", 10, "bold"),
                command=self._revoke_other_sessions,
            ).pack(anchor="w", padx=14, pady=(6, 10))

        # ---------- change passphrase ----------
        self._section_title(frame, T("owner.sec.password"))
        pw_card = self._card(frame)
        ctk.CTkLabel(pw_card, text=T("owner.sec.password_hint"),
                     font=("Segoe UI", 10), text_color=MUTED_COLOR,
                     anchor="w", justify="left", wraplength=880).pack(
            fill="x", padx=16, pady=(10, 6))

        from ui.password_field import password_entry as _pw_entry
        cur_holder = _pw_entry(pw_card, mask="●", height=32,
                               placeholder_text=T("owner.sec.pw_current"),
                               fg_color=CONTENT_BG,
                               border_color=BORDER_COLOR)
        cur_holder.pack(fill="x", padx=16, pady=3)
        cur_entry = cur_holder.password_entry
        new_holder = _pw_entry(pw_card, mask="●", height=32,
                               placeholder_text=T("owner.sec.pw_new"),
                               fg_color=CONTENT_BG,
                               border_color=BORDER_COLOR)
        new_holder.pack(fill="x", padx=16, pady=3)
        new_entry = new_holder.password_entry
        conf_holder = _pw_entry(pw_card, mask="●", height=32,
                                placeholder_text=T("owner.sec.pw_confirm"),
                                fg_color=CONTENT_BG,
                                border_color=BORDER_COLOR)
        conf_holder.pack(fill="x", padx=16, pady=(3, 8))
        conf_entry = conf_holder.password_entry
        text_limits.guard_paste(cur_entry, "password")
        text_limits.guard_paste(new_entry, "password")
        text_limits.guard_paste(conf_entry, "password")
        pw_status = ctk.CTkLabel(pw_card, text="", font=("Segoe UI", 10),
                                 text_color=MUTED_COLOR, anchor="w")
        pw_status.pack(fill="x", padx=16, pady=(0, 10))

        def _change_pw() -> None:
            cur, new, conf = cur_entry.get(), new_entry.get(), conf_entry.get()
            if new != conf:
                pw_status.configure(text=T("owner.sec.pw_mismatch"), text_color=BAD_COLOR)
                return
            ok, msg = owner_auth_service.change_password(token, cur, new)
            if ok:
                pw_status.configure(text=T("owner.sec.pw_changed"), text_color=OK_COLOR)
                self.current_session = None
                lifecycle.later(self.window, 1200, self.build_view)
            else:
                pw_status.configure(text=msg, text_color=BAD_COLOR)

        ctk.CTkButton(
            pw_card, text=T("owner.sec.pw_change"), height=32,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=_change_pw,
        ).pack(anchor="w", padx=16, pady=(0, 12))

        # ---------- recovery ----------
        self._section_title(frame, T("owner.sec.recovery"))
        rec_card = self._card(frame)
        rec_status = self._recovery_status_text()
        rec_color = WARN_COLOR if "in_progress" in rec_status.lower() or "fail" in rec_status.lower() else MUTED_COLOR
        ctk.CTkLabel(rec_card, text=rec_status, font=("Segoe UI", 11),
                     text_color=rec_color, anchor="w", justify="left",
                     wraplength=880).pack(fill="x", padx=16, pady=(10, 4))
        ctk.CTkLabel(rec_card, text=T("owner.sec.recovery_hint"),
                     font=("Segoe UI", 10), text_color=MUTED_COLOR,
                     anchor="w", justify="left", wraplength=880).pack(
            fill="x", padx=16, pady=(0, 6))
        cmd_row = ctk.CTkFrame(rec_card, fg_color="transparent")
        cmd_row.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkLabel(cmd_row, text="python tools\\recover_owner.py",
                     font=("Consolas", 10), text_color=TEXT_COLOR,
                     anchor="w").pack(side="left")
        ctk.CTkButton(
            cmd_row, text=T("owner.sec.copy_command"), width=120, height=24,
            corner_radius=5, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Consolas", 9, "bold"),
            command=lambda: self._copy_recovery_command(),
        ).pack(side="right")

        # ---------- login activity summary ----------
        self._section_title(frame, T("owner.sec.activity"))
        act_card = self._card(frame)
        counts = self._security_event_counts()
        self._stat_row(act_card, T("owner.sec.act_success"), str(counts["success"]))
        self._stat_row(act_card, T("owner.sec.act_failed"), str(counts["failed"]))
        self._stat_row(act_card, T("owner.sec.act_sessions"), str(counts["sessions"]))
        self._stat_row(act_card, T("owner.sec.act_recovery"), str(counts["recovery"]))

    def _revoke_session(self, handle: str) -> None:
        if not self.current_session:
            return
        ok, msg = owner_auth_service.revoke_session_by_handle(
            self.current_session.token, handle)
        self._render_current_tab()

    def _revoke_other_sessions(self) -> None:
        if not self.current_session:
            return
        owner_auth_service.revoke_other_sessions(self.current_session.token)
        self._render_current_tab()

    def _recovery_status_text(self) -> str:
        try:
            from core.owner_recovery import recovery_status
            journal = recovery_status()
        except Exception:
            journal = None
        if not journal:
            return T("owner.sec.recovery_none")
        status = str(journal.get("status", "unknown"))
        txid = str(journal.get("txid", "?"))
        started = str(journal.get("started_at", ""))[:19].replace("T", " ")
        return T("owner.sec.recovery_status", status=status, txid=txid, at=started)

    def _copy_recovery_command(self) -> None:
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append("python tools\\recover_owner.py")
        except Exception:
            pass

    def _security_event_counts(self) -> dict[str, int]:
        counts = {"success": 0, "failed": 0, "sessions": 0, "recovery": 0}
        try:
            for e in audit_chain.iter_entries(AUDIT_LOG_FILE):
                event = str(e.get("event", ""))
                if event == "AUTH_SUCCESS":
                    counts["success"] += 1
                elif event.startswith(("AUTH_", "PASSWORD_")) and not e.get("success", True):
                    counts["failed"] += 1
                elif event.startswith("SESSION"):
                    counts["sessions"] += 1
                elif "RECOVERY" in event:
                    counts["recovery"] += 1
        except Exception:
            pass
        return counts

    # ========================================================
    # TAB: ACTIVITY & AUDIT
    # ========================================================

    def _render_audit_viewer(self) -> None:
        frame = ctk.CTkFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))
        self._page_header(header, T("owner.audit.title"))

        report = audit_chain.validate_chain(AUDIT_LOG_FILE)
        if report.ok:
            banner = ctk.CTkFrame(frame, fg_color="#0F1A14", corner_radius=8,
                                  border_width=1, border_color="#1E3A2A")
            banner.pack(fill="x", pady=(0, 8))
            ctk.CTkLabel(banner, text="✓ " + T("owner.audit.chain_ok",
                                               count=report.entries,
                                               first=report.first_seq,
                                               last=report.last_seq),
                         font=("Segoe UI", 11), text_color=OK_COLOR,
                         anchor="w").pack(fill="x", padx=14, pady=8)
        else:
            banner = ctk.CTkFrame(frame, fg_color="#1A1410", corner_radius=8,
                                  border_width=1, border_color="#4A3A20")
            banner.pack(fill="x", pady=(0, 8))
            ctk.CTkLabel(banner, text="⚠ " + T("owner.audit.chain_bad",
                                               count=len(report.errors)),
                         font=("Segoe UI", 11, "bold"), text_color=BAD_COLOR,
                         anchor="w").pack(fill="x", padx=14, pady=(8, 2))
            for err in report.errors[:5]:
                ctk.CTkLabel(banner, text="  • " + err, font=("Consolas", 9),
                             text_color=WARN_COLOR, anchor="w", justify="left",
                             wraplength=900).pack(fill="x", padx=14, pady=1)
            ctk.CTkLabel(
                banner, text=T("owner.audit.limitation"),
                font=("Segoe UI", 9), text_color=MUTED_COLOR, anchor="w",
                justify="left", wraplength=900).pack(fill="x", padx=14, pady=(4, 8))

        # filter + export row
        ctrl = ctk.CTkFrame(frame, fg_color="transparent")
        ctrl.pack(fill="x", pady=(0, 8))
        filter_var = ctk.StringVar(value=getattr(self, "_audit_filter", ""))
        filter_entry = ctk.CTkEntry(
            ctrl, textvariable=filter_var, height=30,
            placeholder_text=T("owner.audit.filter"),
            fg_color=CARD_BG, border_color=BORDER_COLOR, font=("Segoe UI", 11),
        )
        filter_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        text_limits.guard_paste(filter_entry, "search")
        ctk.CTkButton(
            ctrl, text=T("owner.common.apply"), width=90, height=30,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=lambda: self._apply_audit_filter(filter_var.get()),
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            ctrl, text=T("owner.audit.export"), width=110, height=30,
            corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
            text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"),
            command=lambda: self._export_audit_csv(filter_var.get().strip()),
        ).pack(side="right")

        list_frame = ctk.CTkScrollableFrame(frame, fg_color="transparent")
        list_frame.pack(fill="both", expand=True)

        entries = list(audit_chain.iter_entries(AUDIT_LOG_FILE))
        entries.reverse()  # newest first

        needle = filter_var.get().strip().lower()
        shown = 0
        for e in entries:
            if needle:
                hay = f"{e.get('event','')} {e.get('details','')} {e.get('actor','')}".lower()
                if needle not in hay:
                    continue
            shown += 1
            if shown > 500:
                ctk.CTkLabel(list_frame,
                             text=T("owner.audit.truncated", count=shown),
                             text_color=MUTED_COLOR).pack(anchor="w", pady=4)
                break
            self._audit_row(list_frame, e)

        if shown == 0:
            ctk.CTkLabel(list_frame, text=T("owner.audit.empty"),
                         text_color=MUTED_COLOR).pack(anchor="w", pady=8)

    def _apply_audit_filter(self, value: str) -> None:
        self._audit_filter = value.strip()
        self._render_current_tab()

    def _audit_row(self, parent: Any, e: dict[str, Any]) -> None:
        row = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=6,
                           border_width=1, border_color=BORDER_COLOR)
        row.pack(fill="x", pady=2)

        dot = OK_COLOR if e.get("success", True) else BAD_COLOR
        ctk.CTkLabel(row, text="●", text_color=dot, width=16,
                     font=("Consolas", 11)).pack(side="left", padx=(10, 2))
        ctk.CTkLabel(row, text=f"#{e.get('seq', '?')}", font=("Consolas", 9),
                     text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
        ctk.CTkLabel(row, text=str(e.get("ts", ""))[:19].replace("T", " "),
                     font=("Consolas", 9), text_color=MUTED_COLOR).pack(side="left", padx=4)
        ctk.CTkLabel(row, text=str(e.get("event", "")), font=("Consolas", 10, "bold"),
                     text_color=TEXT_COLOR).pack(side="left", padx=8)
        ctk.CTkLabel(row, text=str(e.get("details", ""))[:120],
                     font=("Segoe UI", 10), text_color=MUTED_COLOR,
                     anchor="w").pack(side="left", fill="x", expand=True, padx=8)
        ctk.CTkLabel(row, text=str(e.get("hash", ""))[:10], font=("Consolas", 8),
                     text_color="#3E5A72").pack(side="right", padx=8)

    def _export_audit_csv(self, needle: str) -> None:
        try:
            path = ctk.filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV", "*.csv")],
                initialfile=f"owner_audit_{datetime.now():%Y%m%d}.csv",
            )
        except Exception:
            path = None
        if not path:
            return
        try:
            entries = list(audit_chain.iter_entries(AUDIT_LOG_FILE))
            entries.reverse()
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["seq", "timestamp", "event", "actor",
                                 "success", "details", "prev_hash", "hash"])
                for e in entries:
                    if needle:
                        hay = f"{e.get('event','')} {e.get('details','')}".lower()
                        if needle.lower() not in hay:
                            continue
                    writer.writerow([
                        e.get("seq", ""), e.get("ts", ""), e.get("event", ""),
                        e.get("actor", ""), e.get("success", ""),
                        e.get("details", ""), e.get("prev_hash", ""),
                        e.get("hash", ""),
                    ])
        except Exception as err:
            logger.error("Audit CSV export failed: %s", err)
