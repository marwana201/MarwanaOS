"""MARWANAOS OWNER CONSOLE
Central System Administration Interface for the Authorized System Owner.
Sections:
- Dashboard: Real-time system health, versions, activity
- Broadcast Center: Author, preview and dispatch official signed messages
- Update Manager: View published releases and manifest details
- Message History: Inspection and retraction of past broadcasts
- Security & Audit Log: Cryptographic authentication events and tamper logs
Styled strictly according to MarwanaOS Scientific Minimalism.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import customtkinter as ctk

from core.auto_update import auto_update_service
from core.config import accent_color
from core.broadcast_service import (
    BroadcastCategory,
    BroadcastMessage,
    broadcast_service,
)
from core.logger import get_logger
from core.owner_auth import OwnerSession, owner_auth_service
from core.version import get_version
from core.window_manager import register_window

logger = get_logger("OwnerConsole")

# Scientific Minimalism UI Palette
CONSOLE_BG = "#070C13"
SIDEBAR_BG = "#0B131E"
CONTENT_BG = "#0D1724"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
CYAN_ACCENT = accent_color()
TEXT_COLOR = "#EAF3F8"
MUTED_COLOR = "#8FA9BB"


def open_owner_console(app: Any) -> ctk.CTkToplevel:
    """Launch the MarwanaOS Owner Console window. Enforces owner authentication."""
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // OWNER CONSOLE — CENTRAL SYSTEM ADMINISTRATION")
    window.geometry("1080x720")
    window.minsize(960, 640)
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

    def build_view(self) -> None:
        """Clear window and build view based on authentication state."""
        for child in self.window.winfo_children():
            child.destroy()

        if self.current_session and self.current_session.is_valid():
            self._build_admin_shell()
        else:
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
            text="MARWANAOS OWNER CONSOLE",
            font=("Segoe UI", 16, "bold"),
            text_color=TEXT_COLOR,
        ).pack(pady=(28, 4), padx=30)

        ctk.CTkLabel(
            center_card,
            text="CENTRAL SYSTEM ADMINISTRATION",
            font=("Consolas", 10, "bold"),
            text_color=CYAN_ACCENT,
        ).pack(pady=(0, 16), padx=30)

        if is_tampered:
            status_text = "Security Alert: Authentication files modified or damaged.\nSystem locked against unauthorized re-registration."
            status_color = "#FF6B6B"
        elif not is_prov:
            if has_token:
                status_text = "Authorized Provisioning Mode: Enter Owner Details & Token"
                status_color = "#4CC38A"
            else:
                status_text = "Registration Locked: Requires Provisioning Token via Management CLI."
                status_color = "#FFB454"
        else:
            status_text = "Enter Owner Credentials"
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
                text="Master Provisioning Token:",
                font=("Consolas", 10, "bold"),
                text_color=MUTED_COLOR,
                anchor="w",
            ).pack(fill="x", padx=30, pady=(0, 2))
            token_entry = ctk.CTkEntry(
                center_card,
                placeholder_text="Enter 48-char hex authorization token",
                width=420,
                height=36,
                fg_color=CONTENT_BG,
                border_color=BORDER_COLOR,
                font=("Consolas", 11),
            )
            token_entry.pack(pady=(0, 8), padx=30)

        ctk.CTkLabel(
            center_card,
            text="Owner Handle:",
            font=("Consolas", 10, "bold"),
            text_color=MUTED_COLOR,
            anchor="w",
        ).pack(fill="x", padx=30, pady=(0, 2))
        handle_entry = ctk.CTkEntry(
            center_card,
            placeholder_text="e.g. marwana",
            width=420,
            height=36,
            fg_color=CONTENT_BG,
            border_color=BORDER_COLOR,
        )
        handle_entry.pack(pady=(0, 8), padx=30)

        ctk.CTkLabel(
            center_card,
            text="Master Passphrase (Password/Passphrase):",
            font=("Consolas", 10, "bold"),
            text_color=MUTED_COLOR,
            anchor="w",
        ).pack(fill="x", padx=30, pady=(0, 2))
        secret_entry = ctk.CTkEntry(
            center_card,
            placeholder_text="Minimum 10 characters (Note: Not WebAuthn/FIDO2 hardware)",
            show="●",
            width=420,
            height=36,
            fg_color=CONTENT_BG,
            border_color=BORDER_COLOR,
        )
        secret_entry.pack(pady=(0, 6), padx=30)

        err_label = ctk.CTkLabel(center_card, text="", text_color="#FF6B6B", font=("Segoe UI", 11), wraplength=420)
        err_label.pack(pady=4)

        def _on_submit() -> None:
            if is_tampered:
                err_label.configure(text="Action blocked: Security files modified or missing.")
                return

            handle = handle_entry.get().strip()
            secret = secret_entry.get().strip()
            if not handle or not secret:
                err_label.configure(text="Please fill in both handle and passphrase.")
                return

            if not is_prov:
                if not token_entry:
                    err_label.configure(text="Provisioning token required.")
                    return
                prov_tok = token_entry.get().strip()
                if not prov_tok:
                    err_label.configure(text="Please enter the Master Provisioning Token.")
                    return

                # Provision first with token
                ok, msg = owner_auth_service.provision_owner(handle, secret, provisioning_token=prov_tok)
                if not ok:
                    err_label.configure(text=msg)
                    return
                # Immediately authenticate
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

        btn_text = "AUTHENTICATE & ENTER" if is_prov else "INITIALIZE OWNER PROFILE"
        action_btn = ctk.CTkButton(
            center_card,
            text=btn_text,
            width=420,
            height=42,
            corner_radius=8,
            fg_color="#1D3145" if not is_tampered else "#3A1E24",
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
        # Top banner / header
        top_bar = ctk.CTkFrame(self.window, height=48, fg_color=SIDEBAR_BG, corner_radius=0)
        top_bar.pack(fill="x", side="top")

        ctk.CTkLabel(
            top_bar,
            text="⚡ MARWANAOS OWNER CONSOLE",
            font=("Segoe UI", 13, "bold"),
            text_color=TEXT_COLOR,
        ).pack(side="left", padx=20)

        ctk.CTkLabel(
            top_bar,
            text="SESSION ACTIVE ●",
            font=("Consolas", 10, "bold"),
            text_color="#4CC38A",
        ).pack(side="left", padx=10)

        logout_btn = ctk.CTkButton(
            top_bar,
            text="LOGOUT",
            width=80,
            height=28,
            corner_radius=6,
            fg_color="#3A1E24",
            hover_color="#3D242C",
            text_color="#FF6B6B",
            font=("Consolas", 10, "bold"),
            command=self._logout,
        )
        logout_btn.pack(side="right", padx=16)

        # Body Frame (Sidebar + Content)
        body = ctk.CTkFrame(self.window, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # Sidebar
        sidebar = ctk.CTkFrame(body, width=220, fg_color=SIDEBAR_BG, corner_radius=0)
        sidebar.pack(fill="y", side="left")

        self.content_area = ctk.CTkFrame(body, fg_color=CONTENT_BG, corner_radius=0)
        self.content_area.pack(fill="both", expand=True, side="right")

        # Sidebar Buttons
        tabs = [
            ("dashboard", "📊  Dashboard"),
            ("broadcast", "📢  Broadcast Center"),
            ("updates", "🔄  Update Manager"),
            ("history", "📜  Message History"),
            ("security", "🔒  Security & Audit"),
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
                fg_color="#1D3145" if tab_id == self.current_tab else "transparent",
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
                btn.configure(fg_color="#1D3145", text_color=TEXT_COLOR)
            else:
                btn.configure(fg_color="transparent", text_color=MUTED_COLOR)
        self._render_current_tab()

    def _render_current_tab(self) -> None:
        for child in self.content_area.winfo_children():
            child.destroy()

        if self.current_tab == "dashboard":
            self._render_dashboard()
        elif self.current_tab == "broadcast":
            self._render_broadcast_center()
        elif self.current_tab == "updates":
            self._render_update_manager()
        elif self.current_tab == "history":
            self._render_message_history()
        elif self.current_tab == "security":
            self._render_security_log()

    def _logout(self) -> None:
        if self.current_session:
            owner_auth_service.revoke_session(self.current_session.token)
            self.current_session = None
        self.build_view()

    # ========================================================
    # TABS IMPLEMENTATION
    # ========================================================

    def _render_dashboard(self) -> None:
        """Render Dashboard with authoritative system stats."""
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            frame,
            text="SYSTEM DASHBOARD",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_COLOR,
            anchor="w",
        ).pack(fill="x", pady=(0, 16))

        # Stats Cards Grid
        grid = ctk.CTkFrame(frame, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 20))

        # Card 1: Installed Version
        c1 = ctk.CTkFrame(grid, fg_color=CARD_BG, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        c1.pack(side="left", fill="both", expand=True, padx=6)
        ctk.CTkLabel(c1, text="INSTALLED VERSION", font=("Consolas", 10, "bold"), text_color=MUTED_COLOR).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(c1, text=f"v{get_version()}", font=("Segoe UI", 20, "bold"), text_color=CYAN_ACCENT).pack(anchor="w", padx=16, pady=(0, 14))

        # Card 2: Published Broadcasts Count
        broadcasts = broadcast_service.get_published_broadcasts()
        c2 = ctk.CTkFrame(grid, fg_color=CARD_BG, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        c2.pack(side="left", fill="both", expand=True, padx=6)
        ctk.CTkLabel(c2, text="TOTAL BROADCASTS", font=("Consolas", 10, "bold"), text_color=MUTED_COLOR).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(c2, text=str(len(broadcasts)), font=("Segoe UI", 20, "bold"), text_color="#4CC38A").pack(anchor="w", padx=16, pady=(0, 14))

        # Card 3: Security Status
        c3 = ctk.CTkFrame(grid, fg_color=CARD_BG, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        c3.pack(side="left", fill="both", expand=True, padx=6)
        ctk.CTkLabel(c3, text="SECURITY ARCHITECTURE", font=("Consolas", 10, "bold"), text_color=MUTED_COLOR).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(c3, text="SCRYPT ENFORCED", font=("Segoe UI", 16, "bold"), text_color="#FFB454").pack(anchor="w", padx=16, pady=(0, 14))

        # Recent Broadcasts Section
        ctk.CTkLabel(frame, text="LATEST PUBLISHED BROADCAST", font=("Segoe UI", 13, "bold"), text_color=TEXT_COLOR, anchor="w").pack(fill="x", pady=(10, 6))
        if broadcasts:
            latest = broadcasts[0]
            card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=8, border_width=1, border_color=BORDER_COLOR)
            card.pack(fill="x", pady=4)
            ctk.CTkLabel(card, text=f"[{latest.category.upper()}]  {latest.title}", font=("Segoe UI", 12, "bold"), text_color=CYAN_ACCENT, anchor="w").pack(fill="x", padx=14, pady=(10, 2))
            ctk.CTkLabel(card, text=latest.body, font=("Segoe UI", 11), text_color=TEXT_COLOR, anchor="w", wraplength=700, justify="left").pack(fill="x", padx=14, pady=(2, 10))
        else:
            ctk.CTkLabel(frame, text="No broadcasts published yet.", text_color=MUTED_COLOR).pack(anchor="w", pady=4)

    def _render_broadcast_center(self) -> None:
        """Render authoring tools for publishing signed system broadcasts."""
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            frame,
            text="BROADCAST CENTER — CREATE OFFICIAL MESSAGE",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_COLOR,
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        # Form
        ctk.CTkLabel(frame, text="Message Title", font=("Segoe UI", 11, "bold"), text_color=MUTED_COLOR, anchor="w").pack(fill="x", pady=(4, 2))
        title_entry = ctk.CTkEntry(frame, placeholder_text="e.g. Scheduled Maintenance or New Feature Release", height=36, fg_color=CARD_BG, border_color=BORDER_COLOR)
        title_entry.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(frame, text="Category", font=("Segoe UI", 11, "bold"), text_color=MUTED_COLOR, anchor="w").pack(fill="x", pady=(4, 2))
        cat_var = ctk.StringVar(value="announcement")
        ctk.CTkSegmentedButton(frame, values=["announcement", "important", "maintenance", "update", "security"], variable=cat_var).pack(anchor="w", pady=(0, 8))

        ctk.CTkLabel(frame, text="Priority", font=("Segoe UI", 11, "bold"), text_color=MUTED_COLOR, anchor="w").pack(fill="x", pady=(4, 2))
        prio_var = ctk.StringVar(value="normal")
        ctk.CTkSegmentedButton(frame, values=["low", "normal", "high", "critical"], variable=prio_var).pack(anchor="w", pady=(0, 8))

        ctk.CTkLabel(frame, text="Message Body", font=("Segoe UI", 11, "bold"), text_color=MUTED_COLOR, anchor="w").pack(fill="x", pady=(4, 2))
        body_text = ctk.CTkTextbox(frame, height=140, fg_color=CARD_BG, border_width=1, border_color=BORDER_COLOR)
        body_text.pack(fill="x", pady=(0, 10))

        status_msg = ctk.CTkLabel(frame, text="", font=("Segoe UI", 11), text_color=CYAN_ACCENT, anchor="w")
        status_msg.pack(fill="x", pady=2)

        def _publish() -> None:
            t = title_entry.get().strip()
            b = body_text.get("1.0", "end-1c").strip()
            if not t or not b:
                status_msg.configure(text="Title and body are required.", text_color="#FF6B6B")
                return

            if not self.current_session:
                status_msg.configure(text="No active session.", text_color="#FF6B6B")
                return

            msg, err = broadcast_service.publish_broadcast(
                token=self.current_session.token,
                title=t,
                body=b,
                category=cat_var.get(),
                priority=prio_var.get(),
            )

            if msg:
                status_msg.configure(text=f"Broadcast '{msg.title}' published successfully! (ID: {msg.id})", text_color="#4CC38A")
                title_entry.delete(0, "end")
                body_text.delete("1.0", "end")
                # Immediately poll on local client
                broadcast_service.fetch_and_apply_new_broadcasts()
                # Push the shared feed so remote installs receive it (~5 min poll)
                import threading
                def _push():
                    try:
                        from core.broadcast_sync import push_local_broadcasts
                        ok, note = push_local_broadcasts()
                        if self.window.winfo_exists():
                            self.window.after(0, lambda: status_msg.configure(
                                text=status_msg.cget("text") + f" | Remote: {note}",
                                text_color="#4CC38A" if ok else "#FFB454"))
                    except Exception:
                        pass
                threading.Thread(target=_push, daemon=True).start()
            else:
                status_msg.configure(text=f"Publish failed: {err}", text_color="#FF6B6B")

        ctk.CTkButton(
            frame,
            text="SIGN & PUBLISH BROADCAST",
            height=40,
            corner_radius=8,
            fg_color="#1D3145",
            hover_color="#234668",
            text_color=TEXT_COLOR,
            font=("Segoe UI", 12, "bold"),
            command=_publish,
        ).pack(anchor="w", pady=(6, 20))

    def _render_update_manager(self) -> None:
        """Render update status and release controls."""
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            frame,
            text="UPDATE MANAGER",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_COLOR,
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        status_card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        status_card.pack(fill="x", pady=10)

        ctk.CTkLabel(status_card, text="LOCAL VERSION: " + get_version(), font=("Consolas", 12, "bold"), text_color=TEXT_COLOR).pack(anchor="w", padx=16, pady=(14, 4))
        
        last = auto_update_service.get_last_status()
        last_str = last.checked_at if last else "Not checked yet"
        ctk.CTkLabel(status_card, text=f"Last checked: {last_str}", font=("Segoe UI", 11), text_color=MUTED_COLOR).pack(anchor="w", padx=16, pady=(0, 14))

        update_info_lbl = ctk.CTkLabel(frame, text="", font=("Segoe UI", 11), text_color=CYAN_ACCENT, anchor="w")
        update_info_lbl.pack(fill="x", pady=4)

        def _check_updates_now() -> None:
            update_info_lbl.configure(text="Checking for updates in background...")
            def _cb(st: Any) -> None:
                def _gui_update() -> None:
                    if st.is_available:
                        update_info_lbl.configure(text=f"Update found: v{st.latest_version}! Desktop notified.", text_color="#4CC38A")
                    elif st.error_message:
                        update_info_lbl.configure(text=f"Check failed: {st.error_message}", text_color="#FF6B6B")
                    else:
                        update_info_lbl.configure(text=f"System up to date (v{st.current_version}).", text_color=MUTED_COLOR)
                try:
                    if self.window.winfo_exists():
                        self.window.after(0, _gui_update)
                except Exception:
                    pass

            auto_update_service.check_for_updates_async(manual=True, on_complete=_cb)

        ctk.CTkButton(
            frame,
            text="CHECK FOR UPDATES NOW",
            height=38,
            corner_radius=8,
            fg_color="#1D3145",
            hover_color="#234668",
            text_color=TEXT_COLOR,
            font=("Segoe UI", 12, "bold"),
            command=_check_updates_now,
        ).pack(anchor="w", pady=(4, 14))

    def _render_message_history(self) -> None:
        """Render all historical broadcasts."""
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            frame,
            text="MESSAGE HISTORY",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_COLOR,
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        broadcasts = broadcast_service.get_published_broadcasts()
        if not broadcasts:
            ctk.CTkLabel(frame, text="No broadcasts in history.", text_color=MUTED_COLOR).pack(anchor="w")
            return

        for bc in broadcasts:
            card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=8, border_width=1, border_color=BORDER_COLOR)
            card.pack(fill="x", pady=6)

            header = ctk.CTkFrame(card, fg_color="transparent")
            header.pack(fill="x", padx=14, pady=(10, 2))

            ctk.CTkLabel(header, text=f"[{bc.category.upper()}] {bc.title}", font=("Segoe UI", 12, "bold"), text_color=CYAN_ACCENT).pack(side="left")
            ctk.CTkLabel(header, text=bc.published_at[:16].replace("T", " "), font=("Consolas", 10), text_color=MUTED_COLOR).pack(side="right")

            ctk.CTkLabel(card, text=bc.body, font=("Segoe UI", 11), text_color=TEXT_COLOR, wraplength=700, justify="left", anchor="w").pack(fill="x", padx=14, pady=(2, 6))

            footer = ctk.CTkLabel(card, text=f"ID: {bc.id} | Publisher: {bc.publisher_handle} | Sig: {bc.signature[:16]}...", font=("Consolas", 9), text_color=MUTED_COLOR, anchor="w")
            footer.pack(fill="x", padx=14, pady=(0, 10))

    def _render_security_log(self) -> None:
        """Render cryptographic security audit log."""
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=24, pady=20)

        ctk.CTkLabel(
            frame,
            text="SECURITY AUDIT LOG",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_COLOR,
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        if not self.current_session:
            return

        logs = owner_auth_service.get_audit_log(self.current_session.token) or []
        if not logs:
            ctk.CTkLabel(frame, text="Audit log empty.", text_color=MUTED_COLOR).pack(anchor="w")
            return

        for entry in logs:
            row = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=6, border_width=1, border_color=BORDER_COLOR)
            row.pack(fill="x", pady=3)

            status_color = "#4CC38A" if entry.get("success") else "#FF6B6B"
            ctk.CTkLabel(row, text="●", text_color=status_color, width=16, font=("Consolas", 12)).pack(side="left", padx=(10, 4))
            ctk.CTkLabel(row, text=str(entry.get("timestamp", ""))[:19].replace("T", " "), font=("Consolas", 10), text_color=MUTED_COLOR).pack(side="left", padx=6)
            ctk.CTkLabel(row, text=str(entry.get("action", "")), font=("Consolas", 10, "bold"), text_color=TEXT_COLOR).pack(side="left", padx=10)
            ctk.CTkLabel(row, text=str(entry.get("details", "")), font=("Segoe UI", 10), text_color=MUTED_COLOR, anchor="w").pack(side="left", fill="x", expand=True, padx=10)
