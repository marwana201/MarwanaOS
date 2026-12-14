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
from ui import a11y, glass
from core.i18n import tr
from ui.design import (ACCENT,
    BG_DEEPEST,
    BORDER,
    BORDER_STRONG,
    DANGER,
    MUTED,
    PANEL,
    PANEL_HOVER,
    TEXT,
    font)
from ui.toast import PRIORITY_COLORS, CATEGORY_ICONS

logger = get_logger("NotificationCenter")

PANEL_BG = BG_DEEPEST
PANEL_BORDER = BORDER
CARD_BG = PANEL
CARD_HOVER = PANEL_HOVER
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
CYAN_ACCENT = ACCENT


class NotificationCenter:
    """Slide-out drawer on the right side of the screen displaying system notification history."""

    def __init__(self, master: Any, on_state_change: Callable[[bool], None] | None = None,
                 desktop: Any = None) -> None:
        self.master = master
        self._desktop = desktop
        self.on_state_change = on_state_change
        self.panel: ctk.CTkFrame | None = None
        self._win: Any = None
        self._is_open = False
        self._filter_unread_only = False
        self._category_filter: str | None = None

        # Subscribe to notification updates to refresh if open. GUI-thread
        # dispatch is required: notification_service publishes from worker
        # threads and Tk widget calls off-thread raise TclError.
        for _ev in (SystemEvents.NOTIFICATION_CREATED,
                    SystemEvents.NOTIFICATION_DISMISSED,
                    SystemEvents.NOTIFICATION_READ,
                    SystemEvents.NOTIFICATION_CLEARED):
            event_bus.subscribe(_ev, self._on_event_refresh,
                                on_gui_thread=True)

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
                try:
                    if self._win is not None:
                        self._win.lift()
                except Exception:
                    pass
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
        win = self._win
        self._win = None
        panel = self.panel
        self.panel = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        elif panel and panel.winfo_exists():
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
        # Docked to the right edge, full desktop height (was place()-relative).
        self._win, self.panel = glass.popup_window(
            self.master, level="elevated", width=width,
            radius=18, highlight=False)
        panel = self.panel

        # Header: micro title + live date (same contract as Quick Settings)
        header = ctk.CTkFrame(self.panel, fg_color="transparent")
        header.pack(fill="x", padx=18, pady=(16, 10))
        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left")
        ctk.CTkLabel(
            titles,
            text=tr("notif_center.header"),
            font=font("micro", "bold", mono=True),
            text_color=CYAN_ACCENT,
        ).pack(anchor="w")
        try:
            import datetime as _dt
            _nl = {0: "maandag", 1: "dinsdag", 2: "woensdag", 3: "donderdag",
                   4: "vrijdag", 5: "zaterdag", 6: "zondag"}
            _months = ["januari", "februari", "maart", "april", "mei", "juni",
                       "juli", "augustus", "september", "oktober",
                       "november", "december"]
            _now = _dt.datetime.now()
            ctk.CTkLabel(
                titles,
                text=f"{_nl[_now.weekday()]} {_now.day} {_months[_now.month - 1]}",
                font=font("micro"),
                text_color=MUTED_COLOR,
            ).pack(anchor="w")
        except Exception:
            pass

        # Unread/total count as a subtle chip
        self._count_label = ctk.CTkLabel(
            header,
            text="",
            font=font("micro", mono=True),
            text_color=TEXT_COLOR,
            fg_color=CARD_BG,
            corner_radius=10,
            padx=9,
            pady=3,
        )
        self._count_label.pack(side="right", padx=8)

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
        a11y.label_icon_button(close_btn, tr("a11y.close"), tr("a11y.close_tip"))
        close_btn.pack(side="right")

        # Row 1 — bulk actions as outline pills
        action_bar = ctk.CTkFrame(self.panel, fg_color="transparent")
        action_bar.pack(fill="x", padx=18, pady=(0, 8))

        mark_all_btn = ctk.CTkButton(
            action_bar,
            text=tr("notif_center.mark_all_read"),
            height=30,
            corner_radius=15,
            fg_color="transparent",
            hover_color=CARD_HOVER,
            border_width=1,
            border_color=BORDER_STRONG,
            text_color=CYAN_ACCENT,
            font=font("small", "bold"),
            command=self._mark_all_read,
        )
        mark_all_btn.pack(side="left", padx=(0, 8))

        clear_all_btn = ctk.CTkButton(
            action_bar,
            text=tr("notif_center.clear_all"),
            height=30,
            corner_radius=15,
            fg_color="transparent",
            hover_color="#3A1C20",
            border_width=1,
            border_color="#3A1C20",
            text_color=DANGER,
            font=font("small", "bold"),
            command=self._clear_all,
        )
        clear_all_btn.pack(side="left")

        # Row 2 — filters: unread toggle pill + category dropdown
        filter_bar = ctk.CTkFrame(self.panel, fg_color="transparent")
        filter_bar.pack(fill="x", padx=18, pady=(0, 10))

        self._unread_btn = ctk.CTkButton(
            filter_bar,
            text=tr("notif_center.unread"),
            width=96,
            height=28,
            corner_radius=14,
            fg_color="transparent",
            hover_color=CARD_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED_COLOR,
            font=font("small"),
            command=self._toggle_unread_filter,
        )
        self._unread_btn.pack(side="left", padx=(0, 8))

        # Category filter dropdown
        self._cat_menu = ctk.CTkOptionMenu(
            filter_bar,
            width=0,
            height=28,
            corner_radius=14,
            fg_color=CARD_BG,
            button_color=CARD_HOVER,
            button_hover_color="#243447",
            text_color=TEXT_COLOR,
            font=font("small"),
            values=["Alle categorieën"],
            command=self._on_category_filter,
        )
        self._cat_menu.pack(side="left", fill="x", expand=True)

        # Scrollable Notifications Container
        self.scroll_frame = ctk.CTkScrollableFrame(
            self.panel,
            fg_color="transparent",
            corner_radius=0,
        )
        try:
            from core.taskbar_style import footprint as _tb_fp
            _bottom_pad = _tb_fp() + 12
        except Exception:
            _bottom_pad = 82
        self.scroll_frame.pack(fill="both", expand=True, padx=12,
                               pady=(0, _bottom_pad))

        # Escape dismisses the drawer (same contract as Window Overview).
        try:
            self._win.bind("<Escape>", lambda _e: self.close())
        except Exception:
            pass

        self._render_notifications()

        # Floating panel: right edge aligned inside the taskbar's right
        # edge, bottom edge a gap above it, height clamped to the space
        # available (the scroll frame handles overflow) — physical px.
        try:
            bounds = (self._desktop.panel_bounds()
                      if self._desktop is not None else None)
            avoid = (self._desktop.taskbar_phys_rect()
                     if self._desktop is not None else None)
        except Exception:
            bounds = avoid = None
        try:
            glass.position_floating_panel(
                self._win, self.panel, anchor="bottom_right",
                gap=10, margin=16, bounds=bounds, avoid=avoid,
                width=glass.ctk_px(self.panel, width),
                # Drawer fills the available height (clamped inside
                # position_floating_panel) — the scroll frame handles
                # overflow; without an explicit height the measured
                # reqheight of a CTkScrollableFrame collapses the panel.
                height=glass.ctk_px(self.panel, 900), radius=18)
        except Exception:
            pass
        # Mouse wheel scrolls the list from anywhere on the drawer.
        try:
            glass.bind_panel_scroll(
                self.panel, self.scroll_frame._parent_canvas)
        except Exception:
            pass
        # The drawer is now a real toplevel — it would cover the acrylic
        # taskbar capsule (previously a child of the desktop root, always
        # below it). Re-raise the taskbar so tray buttons stay clickable.
        try:
            if self._desktop is not None:
                self._desktop.raise_taskbar()
        except Exception:
            pass

    def _toggle_unread_filter(self) -> None:
        self._filter_unread_only = not self._filter_unread_only
        if self._filter_unread_only:
            self._unread_btn.configure(
                text_color=CYAN_ACCENT,
                fg_color=CARD_BG,
                border_color=CYAN_ACCENT,
            )
        else:
            self._unread_btn.configure(
                text_color=MUTED_COLOR,
                fg_color="transparent",
                border_color=BORDER,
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
        try:
            unread = notification_service.get_unread_count()
            total = len(notifications)
            self._count_label.configure(
                text=f"{unread} ongelezen · {total} totaal")
        except Exception:
            pass
        if self._filter_unread_only:
            notifications = [n for n in notifications if not n.read]
        if self._category_filter:
            notifications = [
                n for n in notifications
                if n.category == self._category_filter
            ]
        if not notifications:
            empty_frame = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
            empty_frame.pack(fill="both", expand=True, pady=80)
            ctk.CTkLabel(
                empty_frame,
                text="🔔",
                font=font("display"),
                text_color=BORDER_STRONG,
            ).pack()
            ctk.CTkLabel(
                empty_frame,
                text=tr("notif_center.empty_title"),
                font=font("body", "bold"),
                text_color=TEXT_COLOR,
            ).pack(pady=(10, 2))
            ctk.CTkLabel(
                empty_frame,
                text=tr("notif_center.empty_body"),
                font=font("micro"),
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
                    label = "Vandaag"
                elif (now - dt).days == 1:
                    label = "Gisteren"
                else:
                    label = dt.strftime("%d %b %Y")
            except Exception:
                label = "Eerder"

            if label not in groups:
                groups[label] = []
            groups[label].append(notif)

        for group_label, items in groups.items():
            group_header = ctk.CTkLabel(
                self.scroll_frame,
                text=f"{group_label.upper()} · {len(items)}",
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

        # Left priority accent bar (unread only) — claims the left parcel
        # first so all content stacks in the remaining width.
        accent = ctk.CTkFrame(
            item_frame, width=3, corner_radius=2,
            fg_color=dot_color if unread else "transparent")
        accent.pack(side="left", fill="y", padx=(9, 0), pady=10)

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
        a11y.label_icon_button(dismiss_btn, tr("a11y.dismiss_notification"))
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
        from core.window_manager import clamp_geometry_to_work_area
        win.geometry(clamp_geometry_to_work_area(win, "480x420"))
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
            footer, text=tr("notif_center.copy"), width=90, height=32,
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
                footer, text=tr("notif_center.open"), width=110, height=32,
                corner_radius=16, fg_color="#1B3A4B",
                hover_color="#2A4E63", text_color=CYAN_ACCENT,
                font=font("small", "bold"), command=_run_action,
            ).pack(side="left")

        ctk.CTkButton(
            footer, text=tr("notif_center.close"), width=100, height=32,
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
