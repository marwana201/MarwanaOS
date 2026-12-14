"""Subtle Toast Notification System for MarwanaOS.
Displays transient, non-focus-stealing floating toast cards in the top-right work area.
Respects monitor DPI scaling, stacks cleanly, auto-dismisses based on priority,
and avoids interrupting active application workflows.
"""

from __future__ import annotations

import math
from typing import Any, Callable

import customtkinter as ctk

from core.config import load_config
from core.i18n import tr
from core.display_geometry import primary_monitor_geometry
from core.logger import get_logger
from core.notification_service import (
    Notification,
    NotificationPriority,
    notification_service,
)
from ui.design import (
    ACCENT, BORDER, DANGER, MUTED, PANEL, PANEL_HOVER, TEXT, WARNING, font,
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

CATEGORY_ICONS = {
    "system": "⚙",
    "application": "💻",
    "update": "⬆",
    "calendar": "📅",
    "note": "📝",
    "backup": "💾",
    "security": "🛡",
}

# Per-size metrics: (width, pad, title_px, title_lh, msg_px, msg_lh, badge, min_h)
TOAST_SIZES = {
    "compact": (300, 10, 12, 17, 11, 15, 20, 78),
    "normal":  (360, 14, 14, 20, 12, 17, 24, 92),
    "large":   (430, 16, 16, 24, 13, 19, 28, 108),
}
DEFAULT_SIZE = "normal"


def toast_metrics(size_key: str) -> dict[str, Any]:
    w, pad, tp, tlh, mp, mlh, badge, minh = TOAST_SIZES.get(
        size_key, TOAST_SIZES[DEFAULT_SIZE])
    return {
        "width": w, "pad": pad, "title_px": tp, "title_lh": tlh,
        "msg_px": mp, "msg_lh": mlh, "badge": badge, "min_h": minh,
    }


class ToastCard:
    """An individual transient floating toast window."""

    def __init__(
        self,
        parent: Any,
        notification: Notification,
        on_close: Callable[[ToastCard], None],
        duration_ms: int = 4000,
        size_key: str = DEFAULT_SIZE,
        detail_opener: Callable[[Notification], None] | None = None,
    ) -> None:
        self.parent = parent
        self.notification = notification
        self.on_close = on_close
        self.detail_opener = detail_opener
        self.duration_ms = max(500, int(duration_ms))
        self.size_key = size_key
        self.metrics = toast_metrics(size_key)
        self.window: ctk.CTkToplevel | None = None
        self._dismiss_job: Any = None
        self._progress_job: Any = None
        self._remaining_ms = self.duration_ms
        self._is_destroyed = False
        self._paused = False
        self._anim_out_job: Any = None

        self._build_ui()

    # ------------------------------------------------------------------
    # Layout helpers
    # ------------------------------------------------------------------

    def _wrapped_lines(self, text: str, px: int, avail: int) -> int:
        """Rough wrapped-line estimate for height calculation."""
        if not text:
            return 1
        # ~0.52em average glyph width for Segoe UI
        chars_per_line = max(8, int(avail / (px * 0.52)))
        return max(1, math.ceil(len(text) / chars_per_line))

    def _compute_height(self) -> int:
        m = self.metrics
        pad = m["pad"]
        avail = m["width"] - pad * 2 - m["badge"] - 18
        title_lines = self._wrapped_lines(
            self.notification.title, m["title_px"], avail)
        msg_lines = self._wrapped_lines(
            self.notification.message, m["msg_px"], avail)
        h = (
            pad + 22 + 4
            + title_lines * m["title_lh"] + 3
            + msg_lines * m["msg_lh"]
            + pad + 6
        )
        return int(min(230, max(m["min_h"], h)))

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        """Create a non-focus-stealing Toplevel for the toast."""
        self.window = ctk.CTkToplevel(self.parent)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)

        m = self.metrics
        priority_color = PRIORITY_COLORS.get(
            self.notification.priority, ACCENT_CYAN)
        self._priority_color = priority_color

        self.frame = ctk.CTkFrame(
            self.window,
            fg_color=TOAST_BG,
            corner_radius=14,
            border_width=1,
            border_color=TOAST_BORDER,
        )
        self.frame.pack(fill="both", expand=True)

        # Left accent bar in the priority colour
        body = ctk.CTkFrame(self.frame, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=(0, 0), pady=0)
        accent = ctk.CTkFrame(
            body, fg_color=priority_color, width=4, corner_radius=2)
        accent.pack(side="left", fill="y", padx=(6, 0), pady=8)

        content = ctk.CTkFrame(body, fg_color="transparent")
        content.pack(side="left", fill="both", expand=True,
                     padx=(m["pad"] - 4, m["pad"]), pady=m["pad"])

        # Badge row: category icon + source app + close button
        badge_row = ctk.CTkFrame(content, fg_color="transparent", height=26)
        badge_row.pack(fill="x")
        badge_row.pack_propagate(False)

        icon = CATEGORY_ICONS.get(self.notification.category, "🔔")
        self.badge = ctk.CTkLabel(
            badge_row,
            text=icon,
            font=font(m["title_px"] - 3),
            fg_color=PANEL_HOVER,
            corner_radius=9,
            width=m["badge"], height=m["badge"],
        )
        self.badge.pack(side="left")

        self.app_label = ctk.CTkLabel(
            badge_row,
            text=self.notification.source_app.upper(),
            text_color=MUTED_COLOR,
            font=font("micro", "bold", mono=True),
        )
        self.app_label.pack(side="left", padx=8)

        # Visible action affordance when the notification carries an action
        if self.notification.action_event:
            self.action_btn = ctk.CTkButton(
                badge_row,
                text=tr("toast.open"),
                width=52, height=22, corner_radius=11,
                fg_color=PANEL_HOVER,
                hover_color="#22344A",
                text_color=ACCENT_CYAN,
                font=font("micro", "bold"),
                command=self._run_action,
            )
            self.action_btn.pack(side="right", padx=(6, 0))

        self.close_btn = ctk.CTkButton(
            badge_row,
            text="✕",
            width=22, height=22, corner_radius=6,
            fg_color="transparent",
            hover_color=PANEL_HOVER,
            text_color=MUTED_COLOR,
            font=font("small"),
            command=self.dismiss,
        )
        self.close_btn.pack(side="right")

        avail = m["width"] - m["pad"] * 2 - m["badge"] - 26
        title_lines = self._wrapped_lines(
            self.notification.title, m["title_px"], avail)
        msg_lines = self._wrapped_lines(
            self.notification.message, m["msg_px"], avail)

        self.title_label = ctk.CTkLabel(
            content,
            text=self.notification.title,
            text_color=TEXT_COLOR,
            font=font(m["title_px"], "bold"),
            anchor="w", justify="left",
            wraplength=avail,
        )
        self.title_label.pack(fill="x", pady=(6, 2))

        self.msg_label = ctk.CTkLabel(
            content,
            text=self.notification.message,
            text_color=MUTED_COLOR,
            font=font(m["msg_px"]),
            anchor="w", justify="left",
            wraplength=avail,
        )
        self.msg_label.pack(fill="x", pady=(0, 4))

        # Slim countdown progress bar along the bottom edge
        self.progress = ctk.CTkProgressBar(
            self.frame, height=3, corner_radius=1,
            fg_color=TOAST_BG,
            progress_color=priority_color,
        )
        self.progress.set(1.0)
        self.progress.pack(fill="x", side="bottom")

        # Hover pauses the auto-dismiss countdown
        for w in (self.frame, body, content, badge_row,
                  self.badge, self.app_label, self.title_label,
                  self.msg_label):
            w.bind("<Enter>", self._on_hover_enter)
            w.bind("<Leave>", self._on_hover_leave)
            w.bind("<Button-1>", lambda _e: self._on_click())

        if self.duration_ms > 0:
            self._dismiss_job = self.window.after(600, self._start_countdown)

    # ------------------------------------------------------------------
    # Countdown + hover
    # ------------------------------------------------------------------

    def _start_countdown(self) -> None:
        self._remaining_ms = self.duration_ms
        self._tick_progress()

    def _tick_progress(self) -> None:
        if self._is_destroyed or self._paused:
            return
        step = 100
        self._remaining_ms -= step
        frac = max(0.0, self._remaining_ms / self.duration_ms)
        try:
            self.progress.set(frac)
        except Exception:
            pass
        if self._remaining_ms <= 0:
            self.dismiss()
            return
        self._progress_job = self.window.after(step, self._tick_progress)

    def _on_hover_enter(self, _e=None) -> None:
        if self._is_destroyed or self.duration_ms <= 0:
            return
        self._paused = True
        try:
            self.frame.configure(border_color=self._priority_color)
        except Exception:
            pass
        if self._progress_job:
            try:
                self.window.after_cancel(self._progress_job)
            except Exception:
                pass
            self._progress_job = None

    def _on_hover_leave(self, _e=None) -> None:
        if self._is_destroyed:
            return
        self._paused = False
        try:
            self.frame.configure(border_color=TOAST_BORDER)
        except Exception:
            pass
        if self.duration_ms > 0 and self._remaining_ms > 0:
            self._progress_job = self.window.after(100, self._tick_progress)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _run_action(self) -> None:
        """The visible 'Open' button fires the action immediately."""
        notification_service.mark_as_read(self.notification.id)
        if self.notification.action_event:
            from core.event_bus import event_bus
            event_bus.publish(
                self.notification.action_event,
                data=self.notification.action_data or {},
                publisher="ToastCard",
            )
        self.dismiss()

    def _on_click(self) -> None:
        """Body click opens the enlarged detail view, then closes the toast."""
        notification_service.mark_as_read(self.notification.id)
        if self.detail_opener is not None:
            try:
                self.detail_opener(self.notification)
            except Exception as err:
                logger.error("Detail opener failed: %s", err)
            self.dismiss()
            return
        # Fallback when no detail view is wired (e.g. tests): act directly.
        self._run_action()

    def set_position(self, x: int, y: int, width: int, height: int) -> None:
        """Update window position and display."""
        if self._is_destroyed or not self.window or not self.window.winfo_exists():
            return
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        try:
            from ui.glass import apply_round_region
            apply_round_region(self.window, radius=14)
        except Exception:
            pass
        try:
            self.window.attributes("-alpha", 1.0)
        except Exception:
            pass
        if self.window.state() == "withdrawn":
            self.window.deiconify()
        # No entrance animation — instant appear (Tk repaints stutter on
        # this hardware; smoothness beats motion here).

    def _animate_out(self) -> None:
        """Instant destroy — animated exits stutter on this hardware."""
        self._finish_destroy()

    def _finish_destroy(self) -> None:
        if self.window and self.window.winfo_exists():
            try:
                self.window.destroy()
            except Exception:
                pass
        self.on_close(self)

    def dismiss(self) -> None:
        """Dismiss this toast card cleanly."""
        if self._is_destroyed:
            return
        self._is_destroyed = True

        for job_attr in ("_dismiss_job", "_progress_job", "_anim_out_job"):
            job = getattr(self, job_attr)
            if job:
                try:
                    self.window.after_cancel(job)
                except Exception:
                    pass
                setattr(self, job_attr, None)

        self._animate_out()


class ToastManager:
    """Manages active toast notifications, stacking, and screen positioning."""

    def __init__(self, root: Any) -> None:
        self.root = root
        self._active_toasts: list[ToastCard] = []
        self._spacing = 10
        self._margin_right = 24
        self._margin_top = 32
        # Wired by the desktop once the NotificationCenter exists.
        self._detail_opener: Callable[[Notification], None] | None = None

        # Register listener with notification service
        notification_service.set_toast_listener(self.show_toast)

    def _size_key(self) -> str:
        key = str(load_config().get("notifications", {}).get(
            "toast_size", DEFAULT_SIZE))
        return key if key in TOAST_SIZES else DEFAULT_SIZE

    def _card_metrics(self) -> dict[str, Any]:
        return toast_metrics(self._size_key())

    def show_toast(self, notification: Notification) -> None:
        """Display toast card on the GUI thread."""
        if not self.root or not self.root.winfo_exists():
            return

        def _do_show() -> None:
            # The root may have been destroyed — or be mid-shutdown —
            # between the winfo_exists() check in show_toast() and this
            # deferred callback. Creating a CTkToplevel on a dead root
            # raises ``TclError: can't invoke "bind" command: application
            # has been destroyed`` (observed in packaged shutdown logs).
            try:
                alive = self.root is not None \
                    and bool(self.root.winfo_exists())
            except Exception:
                alive = False
            if not alive \
                    or getattr(self.root, "_shutting_down", False):
                return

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
            elif notification.priority == NotificationPriority.CRITICAL.value:
                # Critical alerts never auto-dismiss — require explicit close.
                duration = 0
            elif notification.priority == NotificationPriority.HIGH.value:
                duration = int(base_duration * 3.0)
            else:
                duration = base_duration

            card = ToastCard(
                parent=self.root,
                notification=notification,
                on_close=self._on_toast_closed,
                duration_ms=duration,
                size_key=self._size_key(),
                detail_opener=self._detail_opener,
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
        m = self._card_metrics()
        card_w = m["width"]
        card_h = max(m["min_h"], 100)

        if position == "top-left":
            start_x = left + self._margin_right
            direction = 1
        elif position == "bottom-right":
            start_x = left + width - card_w - self._margin_right
            direction = -1
        elif position == "bottom-left":
            start_x = left + self._margin_right
            direction = -1
        else:
            position = "top-right"
            start_x = left + width - card_w - self._margin_right
            direction = 1

        if direction == 1:
            curr_y = top + self._margin_top
        else:
            curr_y = top + height - card_h - self._margin_top

        for card in list(self._active_toasts):
            h = card._compute_height()
            card.set_position(start_x, curr_y, card_w, h)
            curr_y += direction * (h + self._spacing)
