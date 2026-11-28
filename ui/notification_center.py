"""Notification Center Slide-out Panel for MarwanaOS.
Displays notification history grouped by date, unread filtering, dismiss controls,
and settings shortcuts, styled in MarwanaOS Scientific Minimalism.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

import customtkinter as ctk

from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.logger import get_logger
from core.notification_service import (
    Notification,
    NotificationPriority,
    notification_service,
)
from ui.design import (
    ACCENT, BORDER, MUTED, PANEL, PANEL_HOVER, TEXT, font,
)
from ui.toast import PRIORITY_COLORS, CATEGORY_ICONS

logger = get_logger("NotificationCenter")

PANEL_BG = "#070B12"
PANEL_BORDER = BORDER
CARD_BG = PANEL
CARD_HOVER = PANEL_HOVER
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
CYAN_ACCENT = ACCENT


class NotificationCenter:
    """Slide-out drawer on the right side of the screen displaying system notification history."""

    def __init__(self, master: Any, on_state_change: Callable[[bool], None] | None = None) -> None:
        self.master = master
        self.on_state_change = on_state_change
        self.panel: ctk.CTkFrame | None = None
        self._is_open = False
        self._filter_unread_only = False
        self._category_filter: str | None = None

        # Subscribe to notification updates to refresh if open
        event_bus.subscribe(SystemEvents.NOTIFICATION_CREATED, self._on_event_refresh)
        event_bus.subscribe(SystemEvents.NOTIFICATION_DISMISSED, self._on_event_refresh)
        event_bus.subscribe(SystemEvents.NOTIFICATION_READ, self._on_event_refresh)
        event_bus.subscribe(SystemEvents.NOTIFICATION_CLEARED, self._on_event_refresh)

    def is_open(self) -> bool:
        return self._is_open

    def toggle(self) -> None:
        if self._is_open:
            self.close()
        else:
            self.open()

    def open(self) -> None:
        if self._is_open:
            if self.panel and self.panel.winfo_exists():
                self.panel.lift()
            return
        self._is_open = True
        self._build_panel()
        if self.on_state_change:
            self.on_state_change(True)
        event_bus.publish(SystemEvents.NOTIFICATION_CENTER_OPENED, publisher="NotificationCenter")

    def close(self) -> None:
        if not self._is_open:
            return
        self._is_open = False
        panel = self.panel
        self.panel = None
        if panel and panel.winfo_exists():
            try:
                panel.destroy()
            except Exception:
                pass
        if self.on_state_change:
            self.on_state_change(False)
        event_bus.publish(SystemEvents.NOTIFICATION_CENTER_CLOSED, publisher="NotificationCenter")

    def _on_event_refresh(self, _event: Any) -> None:
        if self._is_open and self.panel and self.panel.winfo_exists():
            self._render_notifications()

    def _build_panel(self) -> None:
        """Construct the drawer panel anchored to the right side of master."""
        width = 380
        # Position from top down to taskbar (leaving bottom 60px for taskbar)
        self.panel = ctk.CTkFrame(
            self.master,
            width=width,
            fg_color=PANEL_BG,
            corner_radius=0,
            border_width=1,
            border_color=PANEL_BORDER,
        )
        self.panel.place(
            relx=1.0,
            y=0,
            x=0,
            anchor="ne",
            relheight=1.0,
        )
        self.panel.lift()

        # Header Frame
        header = ctk.CTkFrame(self.panel, fg_color="transparent", height=50)
        header.pack(fill="x", padx=18, pady=(16, 8))

        ctk.CTkLabel(
            header,
            text="NOTIFICATIONS",
            font=font("heading", "bold"),
            text_color=TEXT_COLOR,
        ).pack(side="left")

        # Close Drawer Button
        close_btn = ctk.CTkButton(
            header,
            text="✕",
            width=28,
            height=28,
            corner_radius=6,
            fg_color="transparent",
            hover_color=CARD_BG,
            text_color=MUTED_COLOR,
            command=self.close,
        )
        close_btn.pack(side="right")

        # Action bar: Mark All Read & Clear All
        action_bar = ctk.CTkFrame(self.panel, fg_color="transparent", height=32)
        action_bar.pack(fill="x", padx=18, pady=(0, 10))

        mark_all_btn = ctk.CTkButton(
            action_bar,
            text="Mark all read",
            width=90,
            height=26,
            corner_radius=5,
            fg_color=CARD_BG,
            hover_color=CARD_HOVER,
            text_color=CYAN_ACCENT,
            font=font("small"),
            command=self._mark_all_read,
        )
        mark_all_btn.pack(side="left", padx=(0, 6))

        clear_all_btn = ctk.CTkButton(
            action_bar,
            text="Clear all",
            width=70,
            height=26,
            corner_radius=5,
            fg_color=CARD_BG,
            hover_color="#3A1C20",
            text_color="#FF6B6B",
            font=font("small"),
            command=self._clear_all,
        )
        clear_all_btn.pack(side="left")

        # Unread-only filter toggle
        self._unread_btn = ctk.CTkButton(
            action_bar,
            text="Ongelezen",
            width=90,
            height=26,
            corner_radius=5,
            fg_color=CARD_BG,
            hover_color=CARD_HOVER,
            text_color=MUTED_COLOR,
            font=font("small"),
            command=self._toggle_unread_filter,
        )
        self._unread_btn.pack(side="left", padx=(10, 6))

        # Category filter dropdown
        self._cat_menu = ctk.CTkOptionMenu(
            action_bar,
            width=130,
            height=26,
            corner_radius=5,
            fg_color=CARD_BG,
            button_color=CARD_HOVER,
            button_hover_color="#243447",
            text_color=TEXT_COLOR,
            font=font("small"),
            values=["Alle categorieën"],
            command=self._on_category_filter,
        )
        self._cat_menu.pack(side="left")

        # Scrollable Notifications Container
        self.scroll_frame = ctk.CTkScrollableFrame(
            self.panel,
            fg_color="transparent",
            corner_radius=0,
        )
        self.scroll_frame.pack(fill="both", expand=True, padx=12, pady=(0, 70))

        self._render_notifications()

    def _toggle_unread_filter(self) -> None:
        self._filter_unread_only = not self._filter_unread_only
        if self._filter_unread_only:
            self._unread_btn.configure(
                text_color=CYAN_ACCENT,
                border_width=1,
                border_color=CYAN_ACCENT,
            )
        else:
            self._unread_btn.configure(
                text_color=MUTED_COLOR,
                border_width=0,
            )
        self._render_notifications()

    def _on_category_filter(self, value: str) -> None:
        self._category_filter = (
            None if value == "Alle categorieën" else value.lower())
        self._render_notifications()

    def _refresh_category_filter(self, notifications: list[Notification]) -> None:
        """Populate the category dropdown with categories actually present."""
        cats = sorted({n.category for n in notification_service.get_notifications()})
        values = ["Alle categorieën"] + [c.capitalize() for c in cats]
        try:
            self._cat_menu.configure(values=values)
        except Exception:
            pass
        # Keep selection consistent with stored filter
        if self._category_filter:
            label = self._category_filter.capitalize()
            if label in values:
                try:
                    self._cat_menu.set(label)
                except Exception:
                    pass

    @staticmethod
    def _rel_time(ts: str) -> str:
        """Compact relative timestamp: 'now', '5m', '2h', 'yesterday', date."""
        try:
            dt = datetime.fromisoformat(ts)
        except Exception:
            return ""
        delta = datetime.now() - dt
        secs = int(delta.total_seconds())
        if secs < 60:
            return "now"
        if secs < 3600:
            return f"{secs // 60}m"
        if secs < 86400:
            return f"{secs // 3600}h"
        if delta.days == 1:
            return "gisteren"
        return dt.strftime("%d %b")

    def _mark_all_read(self) -> None:
        notification_service.mark_all_as_read()
        self._render_notifications()

    def _clear_all(self) -> None:
        notification_service.clear_history()
        self._render_notifications()

    def _render_notifications(self) -> None:
        """Render the list of notification cards grouped by date."""
        if not self.scroll_frame or not self.scroll_frame.winfo_exists():
            return

        for child in self.scroll_frame.winfo_children():
            child.destroy()

        notifications = notification_service.get_notifications()
        self._refresh_category_filter(notifications)
        if self._filter_unread_only:
            notifications = [n for n in notifications if not n.read]
        if self._category_filter:
            notifications = [
                n for n in notifications
                if n.category == self._category_filter
            ]
        if not notifications:
            empty_frame = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
            empty_frame.pack(fill="both", expand=True, pady=100)
            ctk.CTkLabel(
                empty_frame,
                text="No notifications",
                font=font("body"),
                text_color=MUTED_COLOR,
            ).pack()
            return

        # Group notifications by date (Today, Yesterday, Older)
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")

        groups: dict[str, list[Notification]] = {}
        for notif in notifications:
            try:
                dt = datetime.fromisoformat(notif.timestamp)
                date_key = dt.strftime("%Y-%m-%d")
                if date_key == today_str:
                    label = "Today"
                elif (now - dt).days == 1:
                    label = "Yesterday"
                else:
                    label = dt.strftime("%d %b %Y")
            except Exception:
                label = "Recent"

            if label not in groups:
                groups[label] = []
            groups[label].append(notif)

        for group_label, items in groups.items():
            group_header = ctk.CTkLabel(
                self.scroll_frame,
                text=group_label.upper(),
                font=font("micro", "bold", mono=True),
                text_color=MUTED_COLOR,
                anchor="w",
            )
            group_header.pack(fill="x", padx=6, pady=(12, 4))

            for notif in items:
                self._create_notification_item(notif)

    def _create_notification_item(self, notif: Notification) -> None:
        """Create a single card widget for a notification."""
        unread = not notif.read
        dot_color = PRIORITY_COLORS.get(notif.priority, CYAN_ACCENT)
        item_frame = ctk.CTkFrame(
            self.scroll_frame,
            fg_color=CARD_BG if unread else "#0F1622",
            corner_radius=10,
            border_width=1,
            border_color=dot_color if unread else "#141D29",
        )
        item_frame.pack(fill="x", pady=5, padx=4)

        # Header: Category icon + Priority Dot + Source App + Timestamp + Dismiss
        card_header = ctk.CTkFrame(item_frame, fg_color="transparent", height=24)
        card_header.pack(fill="x", padx=10, pady=(9, 2))

        icon = CATEGORY_ICONS.get(notif.category, "🔔")
        ctk.CTkLabel(
            card_header,
            text=icon,
            font=font(13),
            fg_color=CARD_HOVER,
            corner_radius=8,
            width=24, height=24,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            card_header,
            text="●",
            text_color=dot_color,
            font=font("micro", mono=True),
            width=12,
        ).pack(side="left")

        ctk.CTkLabel(
            card_header,
            text=notif.source_app.upper(),
            font=font("micro", "bold", mono=True),
            text_color=CYAN_ACCENT if unread else MUTED_COLOR,
        ).pack(side="left", padx=4)

        # Time formatting — compact relative ("5m", "2h", "gisteren")
        time_text = self._rel_time(notif.timestamp)

        ctk.CTkLabel(
            card_header,
            text=time_text,
            font=font("micro", mono=True),
            text_color=MUTED_COLOR,
        ).pack(side="left", padx=6)

        # Dismiss button (✕)
        dismiss_btn = ctk.CTkButton(
            card_header,
            text="✕",
            width=18,
            height=18,
            corner_radius=4,
            fg_color="transparent",
            hover_color="#243447",
            text_color=MUTED_COLOR,
            font=font("micro"),
            command=lambda nid=notif.id: self._dismiss_item(nid),
        )
        dismiss_btn.pack(side="right")

        # Notification Title
        ctk.CTkLabel(
            item_frame,
            text=notif.title,
            font=font("body", "bold") if unread else font("small", "bold"),
            text_color=TEXT_COLOR if unread else MUTED_COLOR,
            anchor="w",
            justify="left",
            wraplength=310,
        ).pack(fill="x", padx=12, pady=(2, 2))

        # Notification Message
        ctk.CTkLabel(
            item_frame,
            text=notif.message,
            font=font("small"),
            text_color=MUTED_COLOR,
            anchor="w",
            justify="left",
            wraplength=310,
        ).pack(fill="x", padx=12, pady=(0, 8))

        # Hover highlight + click-open binds — attached once all children
        # exist (Enter/Leave don't propagate from child widgets)
        def _enter(_e=None):
            item_frame.configure(border_color="#2A4A66")
        def _leave(_e=None):
            item_frame.configure(
                border_color=dot_color if unread else "#141D29")
        self._bind_tree_events(item_frame, "<Enter>", _enter)
        self._bind_tree_events(item_frame, "<Leave>", _leave)
        # Clicking anywhere on the card opens the enlarged detail view
        # (marks it read inside _open_detail); buttons keep their own actions.
        self._bind_click_tree(item_frame, lambda _e: self._open_detail(notif))

    @staticmethod
    def _bind_click_tree(widget: Any, command: Callable) -> None:
        """Bind Button-1 on a widget and all descendants (skipping buttons)."""
        try:
            if not isinstance(widget, ctk.CTkButton):
                widget.bind("<Button-1>", command)
        except Exception:
            pass
        try:
            for child in widget.winfo_children():
                NotificationCenter._bind_click_tree(child, command)
        except Exception:
            pass

    @staticmethod
    def _bind_tree_events(widget: Any, sequence: str, command: Callable) -> None:
        """Bind an event on a widget and all descendants."""
        try:
            widget.bind(sequence, command)
        except Exception:
            pass
        try:
            for child in widget.winfo_children():
                NotificationCenter._bind_tree_events(child, sequence, command)
        except Exception:
            pass

    def _open_detail(self, notif: Notification) -> None:
        """Enlarged detail popup for a single notification."""
        if notif.read is False:
            notification_service.mark_as_read(notif.id)

        win = ctk.CTkToplevel(self.master)
        win.title(notif.title[:60])
        win.geometry("480x420")
        win.minsize(380, 300)
        win.configure(fg_color=PANEL_BG)
        win.transient(self.master)
        try:
            win.attributes("-topmost", True)
        except Exception:
            pass

        dot_color = PRIORITY_COLORS.get(notif.priority, CYAN_ACCENT)
        icon = CATEGORY_ICONS.get(notif.category, "🔔")

        # ---- Header ----
        header = ctk.CTkFrame(win, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(20, 8))

        ctk.CTkLabel(
            header, text=icon, font=font(30),
            fg_color=CARD_HOVER, corner_radius=14,
            width=56, height=56,
        ).pack(side="left", padx=(0, 14))

        meta = ctk.CTkFrame(header, fg_color="transparent")
        meta.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            meta, text=notif.title, font=font("heading", "bold"),
            text_color=TEXT_COLOR, anchor="w", justify="left",
            wraplength=340,
        ).pack(anchor="w")
        ctk.CTkLabel(
            meta,
            text=f"{notif.source_app}  ·  {notif.category}  ·  {notif.priority}",
            font=font("small"), text_color=MUTED_COLOR, anchor="w",
        ).pack(anchor="w", pady=(4, 0))
        try:
            dt = datetime.fromisoformat(notif.timestamp)
            ts = dt.strftime("%d %b %Y · %H:%M")
            rel = self._rel_time(notif.timestamp)
            if rel and rel not in ("now",):
                ts = f"{rel} · {ts}"
        except Exception:
            ts = notif.timestamp
        ctk.CTkLabel(
            meta, text=ts, font=font("small", mono=True),
            text_color=MUTED_COLOR, anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        ctk.CTkButton(
            header, text="✕", width=30, height=30, corner_radius=8,
            fg_color="transparent", hover_color=CARD_BG,
            text_color=MUTED_COLOR, font=font("body"),
            command=win.destroy,
        ).pack(side="right")

        # ---- Body (scrollable for long messages) ----
        body = ctk.CTkScrollableFrame(
            win, fg_color=CARD_BG, corner_radius=10,
            border_width=1, border_color="#1E2B3D",
        )
        body.pack(fill="both", expand=True, padx=22, pady=(4, 10))

        ctk.CTkLabel(
            body, text=notif.message, font=font("body"),
            text_color=TEXT_COLOR, anchor="w", justify="left",
            wraplength=410,
        ).pack(fill="x", padx=18, pady=16)

        # ---- Footer actions ----
        footer = ctk.CTkFrame(win, fg_color="transparent")
        footer.pack(fill="x", padx=22, pady=(0, 18))

        def _copy() -> None:
            try:
                win.clipboard_clear()
                win.clipboard_append(notif.message)
                copy_btn.configure(text="Gekopieerd ✓")
                win.after(1500, lambda: copy_btn.configure(text="Kopieer"))
            except Exception:
                pass

        copy_btn = ctk.CTkButton(
            footer, text="Kopieer", width=90, height=32,
            corner_radius=16, fg_color=CARD_BG,
            hover_color=CARD_HOVER, text_color=MUTED_COLOR,
            font=font("small"), command=_copy,
        )
        copy_btn.pack(side="left", padx=(0, 8))

        if notif.action_event:
            def _run_action() -> None:
                from core.event_bus import event_bus
                event_bus.publish(
                    notif.action_event,
                    data=notif.action_data or {},
                    publisher="NotificationCenter",
                )
                win.destroy()
            ctk.CTkButton(
                footer, text="Open", width=110, height=32,
                corner_radius=16, fg_color="#1B3A4B",
                hover_color="#2A4E63", text_color=CYAN_ACCENT,
                font=font("small", "bold"), command=_run_action,
            ).pack(side="left")

        ctk.CTkButton(
            footer, text="Sluiten", width=100, height=32,
            corner_radius=16, fg_color=CARD_BG,
            hover_color=CARD_HOVER, text_color=MUTED_COLOR,
            font=font("small"), command=win.destroy,
        ).pack(side="right")

        # No entrance animation — instant appear (stutter-free).

        try:
            self._render_notifications()
        except Exception:
            pass

    def _dismiss_item(self, notification_id: str) -> None:
        notification_service.dismiss(notification_id)
        self._render_notifications()
