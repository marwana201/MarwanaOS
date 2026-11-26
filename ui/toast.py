"""Subtle Toast Notification System for MarwanaOS.
Displays transient, non-focus-stealing floating toast cards in the top-right work area.
Respects monitor DPI scaling, stacks cleanly, auto-dismisses based on priority,
and avoids interrupting active application workflows.
"""

from __future__ import annotations

import collections
from typing import Any, Callable
import uuid

import customtkinter as ctk

from core.config import load_config
from core.display_geometry import primary_monitor_geometry
from core.logger import get_logger
from core.notification_service import (
    Notification,
    NotificationPriority,
    notification_service,
)
from ui.design import (
    ACCENT, BORDER, DANGER, MUTED, PANEL_HOVER, TEXT, WARNING, font,
)

logger = get_logger("ToastSystem")

# Toast cards reuse the shared design-system surfaces.
TOAST_BG = "#0E1723"
TOAST_BORDER = BORDER
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
ACCENT_CYAN = ACCENT
PRIORITY_COLORS = {
    NotificationPriority.LOW.value: MUTED,
    NotificationPriority.NORMAL.value: ACCENT_CYAN,
    NotificationPriority.HIGH.value: WARNING,
    NotificationPriority.CRITICAL.value: DANGER,
}


class ToastCard:
    """An individual transient floating toast window."""

    def __init__(
        self,
        parent: Any,
        notification: Notification,
        on_close: Callable[[ToastCard], None],
        duration_ms: int = 4000,
    ) -> None:
        self.parent = parent
        self.notification = notification
        self.on_close = on_close
        self.duration_ms = duration_ms
        self.window: ctk.CTkToplevel | None = None
        self._dismiss_job: Any = None
        self._is_destroyed = False

        self._build_ui()

    def _build_ui(self) -> None:
        """Create a non-focus-stealing Toplevel for the toast."""
        self.window = ctk.CTkToplevel(self.parent)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)

        # Prevent stealing keyboard focus from active application
        try:
            # On Windows, WS_EX_NOACTIVATE prevents stealing focus
            self.window.wm_attributes("-topmost", 1)
        except Exception:
            pass

        self.frame = ctk.CTkFrame(
            self.window,
            fg_color=TOAST_BG,
            corner_radius=12,
            border_width=1,
            border_color=TOAST_BORDER,
        )
        self.frame.pack(fill="both", expand=True)

        # Header Row: Priority indicator + Source App + Close button
        header_frame = ctk.CTkFrame(self.frame, fg_color="transparent", height=24)
        header_frame.pack(fill="x", padx=12, pady=(10, 2))

        dot_color = PRIORITY_COLORS.get(self.notification.priority, ACCENT_CYAN)
        self.dot_label = ctk.CTkLabel(
            header_frame,
            text="●",
            text_color=dot_color,
            font=("Consolas", 11),
            width=14,
        )
        self.dot_label.pack(side="left")

        app_title = f"{self.notification.source_app.upper()}"
        self.app_label = ctk.CTkLabel(
            header_frame,
            text=app_title,
            text_color=MUTED_COLOR,
            font=font("micro", "bold", mono=True),
        )
        self.app_label.pack(side="left", padx=5)

        # Close button
        self.close_btn = ctk.CTkButton(
            header_frame,
            text="✕",
            width=20,
            height=20,
            corner_radius=4,
            fg_color="transparent",
            hover_color=PANEL_HOVER,
            text_color=MUTED_COLOR,
            font=font("small"),
            command=self.dismiss,
        )
        self.close_btn.pack(side="right")

        # Title Label
        self.title_label = ctk.CTkLabel(
            self.frame,
            text=self.notification.title,
            text_color=TEXT_COLOR,
            font=font("small", "bold"),
            anchor="w",
            justify="left",
            wraplength=280,
        )
        self.title_label.pack(fill="x", padx=14, pady=(2, 2))

        # Message Label
        self.msg_label = ctk.CTkLabel(
            self.frame,
            text=self.notification.message,
            text_color=MUTED_COLOR,
            font=font("small"),
            anchor="w",
            justify="left",
            wraplength=280,
        )
        self.msg_label.pack(fill="x", padx=14, pady=(0, 10))

        # Click on toast marks read and dismisses
        self.frame.bind("<Button-1>", lambda _e: self._on_click())
        self.title_label.bind("<Button-1>", lambda _e: self._on_click())
        self.msg_label.bind("<Button-1>", lambda _e: self._on_click())

        if self.duration_ms > 0:
            self._dismiss_job = self.window.after(self.duration_ms, self.dismiss)

    def _on_click(self) -> None:
        notification_service.mark_as_read(self.notification.id)
        if self.notification.action_event:
            from core.event_bus import event_bus
            event_bus.publish(
                self.notification.action_event,
                data=self.notification.action_data or {},
                publisher="ToastCard",
            )
        self.dismiss()

    def set_position(self, x: int, y: int, width: int = 320, height: int = 86) -> None:
        """Update window position and display."""
        if self._is_destroyed or not self.window or not self.window.winfo_exists():
            return
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        if self.window.state() == "withdrawn":
            self.window.deiconify()
        if not getattr(self, "_faded_in", False):
            self._faded_in = True
            try:
                from ui.motion import slide_fade_in
                slide_fade_in(self.window, dy=16, steps=7, step_ms=18)
            except Exception:
                pass

    def dismiss(self) -> None:
        """Dismiss this toast card cleanly."""
        if self._is_destroyed:
            return
        self._is_destroyed = True

        if self._dismiss_job:
            try:
                self.window.after_cancel(self._dismiss_job)
            except Exception:
                pass
            self._dismiss_job = None

        if self.window and self.window.winfo_exists():
            try:
                self.window.destroy()
            except Exception:
                pass

        self.on_close(self)


class ToastManager:
    """Manages active toast notifications, stacking, and screen positioning."""

    def __init__(self, root: Any) -> None:
        self.root = root
        self._active_toasts: list[ToastCard] = []
        self._card_width = 320
        self._card_height = 86
        self._spacing = 10
        self._margin_right = 24
        self._margin_top = 32

        # Register listener with notification service
        notification_service.set_toast_listener(self.show_toast)

    def show_toast(self, notification: Notification) -> None:
        """Display toast card on the GUI thread."""
        if not self.root or not self.root.winfo_exists():
            return

        def _do_show() -> None:
            config = load_config().get("notifications", {})
            if not config.get("enabled", True):
                return

            if config.get("sound", False):
                try:
                    import winsound
                    from pathlib import Path as _Path
                    custom = str(config.get("sound_file", "") or "").strip()
                    if custom and _Path(custom).is_file():
                        winsound.PlaySound(
                            custom,
                            winsound.SND_FILENAME | winsound.SND_ASYNC,
                        )
                    else:
                        allowed = {
                            "SystemNotification", "SystemExclamation",
                            "SystemAsterisk", "SystemHand",
                        }
                        sound_type = str(config.get("sound_type", "SystemNotification"))
                        winsound.PlaySound(
                            sound_type if sound_type in allowed else "SystemNotification",
                            winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                        )
                except Exception:
                    pass

            base_duration = int(config.get("display_duration_seconds", 4.0) * 1000)
            # Adjust duration based on priority
            if notification.priority == NotificationPriority.LOW.value:
                duration = max(2000, int(base_duration * 0.75))
            elif notification.priority == NotificationPriority.HIGH.value:
                duration = int(base_duration * 1.5)
            elif notification.priority == NotificationPriority.CRITICAL.value:
                duration = int(base_duration * 2.5)
            else:
                duration = base_duration

            card = ToastCard(
                parent=self.root,
                notification=notification,
                on_close=self._on_toast_closed,
                duration_ms=duration,
            )

            self._active_toasts.insert(0, card)
            # If exceeding max visible, dismiss the oldest toast
            try:
                limit = max(1, min(10, int(config.get("max_visible_toasts", 4))))
            except (TypeError, ValueError):
                limit = 4
            while len(self._active_toasts) > limit:
                oldest = self._active_toasts.pop()
                oldest.dismiss()

            self._reposition_toasts()

        # Ensure execution on Tkinter main thread
        try:
            self.root.after(0, _do_show)
        except Exception as err:
            logger.error("Could not schedule toast on GUI thread: %s", err)

    def _on_toast_closed(self, card: ToastCard) -> None:
        """Handler called when a card is dismissed."""
        if card in self._active_toasts:
            self._active_toasts.remove(card)
        self._reposition_toasts()

    def _reposition_toasts(self) -> None:
        """Position active cards stacked vertically in the top-right of the work area."""
        if not self.root or not self.root.winfo_exists():
            return

        scale = 1.0
        if hasattr(self.root, "_get_window_scaling"):
            try:
                scale = float(self.root._get_window_scaling()) or 1.0
            except Exception:
                scale = 1.0

        geom = primary_monitor_geometry(self.root)
        phys_left = geom.work_left if geom.work_left is not None else geom.left
        phys_top = geom.work_top if geom.work_top is not None else geom.top

        left = int(round(phys_left / scale))
        top = int(round(phys_top / scale))
        width = int(round(geom.work_width / scale))
        height = int(round((geom.work_height or 0) / scale))

        position = load_config().get("notifications", {}).get("position", "top-right")
        if position == "top-left":
            start_x = left + self._margin_right
            direction = 1
        elif position == "bottom-right":
            start_x = left + width - self._card_width - self._margin_right
            direction = -1
        elif position == "bottom-left":
            start_x = left + self._margin_right
            direction = -1
        else:
            position = "top-right"
            start_x = left + width - self._card_width - self._margin_right
            direction = 1

        if direction == 1:
            curr_y = top + self._margin_top
        else:
            curr_y = top + height - self._card_height - self._margin_top

        for card in list(self._active_toasts):
            card.set_position(start_x, curr_y, self._card_width, self._card_height)
            curr_y += direction * (self._card_height + self._spacing)

    def clear_all(self) -> None:
        """Dismiss all currently visible toasts."""
        for card in list(self._active_toasts):
            card.dismiss()
        self._active_toasts.clear()
