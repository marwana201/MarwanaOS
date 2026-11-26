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
from ui.toast import PRIORITY_COLORS

logger = get_logger("NotificationCenter")

PANEL_BG = "#0B1420"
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
            # Slide back out to the right, then destroy.
            from ui.motion import motion_enabled, slide_widget
            def _destroy():
                try:
                    if panel.winfo_exists():
                        panel.destroy()
                except Exception:
                    pass
            if motion_enabled():
                slide_widget(panel, "x", 0, 380, steps=7, on_done=_destroy)
            else:
                _destroy()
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
            x=width,
            anchor="ne",
            relheight=1.0,
        )
        self.panel.lift()

        # Slide in from the right edge — iOS-style drawer entrance.
        from ui.motion import slide_widget
        slide_widget(self.panel, "x", width, 0, steps=9)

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
            text_color="#FF8A80",
            font=font("small"),
            command=self._clear_all,
        )
        clear_all_btn.pack(side="left")

        # Scrollable Notifications Container
        self.scroll_frame = ctk.CTkScrollableFrame(
            self.panel,
            fg_color="transparent",
            corner_radius=0,
        )
        self.scroll_frame.pack(fill="both", expand=True, padx=12, pady=(0, 70))

        self._render_notifications()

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
        item_frame = ctk.CTkFrame(
            self.scroll_frame,
            fg_color=CARD_BG if not notif.read else "#0F1622",
            corner_radius=8,
            border_width=1,
            border_color="#1E2B3D" if not notif.read else "#141D29",
        )
        item_frame.pack(fill="x", pady=4, padx=4)

        # Header: Priority Dot + Source App + Timestamp + Dismiss Button
        card_header = ctk.CTkFrame(item_frame, fg_color="transparent", height=20)
        card_header.pack(fill="x", padx=10, pady=(8, 2))

        dot_color = PRIORITY_COLORS.get(notif.priority, CYAN_ACCENT)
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
            text_color=CYAN_ACCENT if not notif.read else MUTED_COLOR,
        ).pack(side="left", padx=4)

        # Time formatting
        time_text = ""
        try:
            dt = datetime.fromisoformat(notif.timestamp)
            time_text = dt.strftime("%H:%M")
        except Exception:
            pass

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
            font=font("small", "bold"),
            text_color=TEXT_COLOR if not notif.read else MUTED_COLOR,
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

        # Clicking marks as read
        if not notif.read:
            def _mark_read(_e: Any) -> None:
                notification_service.mark_as_read(notif.id)
                self._render_notifications()
            item_frame.bind("<Button-1>", _mark_read)

    def _dismiss_item(self, notification_id: str) -> None:
        notification_service.dismiss(notification_id)
        self._render_notifications()
