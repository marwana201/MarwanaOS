"""MarwanaOS Signature Boot 2.1 — Cinematic Video Renderer.
Displays the fullscreen Pixabay boot video with the official 3-line MarwanaOS typography:
- MARWANAOS
- A NEW STANDARD OF COMPUTING
- SIGNATURE BOOT · PREMIUM EDITION
Performance Optimizations:
- Persistent Canvas elements (no canvas.delete('all') on every frame)
- Wall-clock timestamp synchronized video presentation
- Offloaded scaling in background decoder thread
- Sharp, flicker-free rendering with Tkinter PhotoImage caching
- Clean fallback when video is unavailable
"""

from __future__ import annotations

import math
from pathlib import Path
from tkinter import Canvas
from typing import Any

from PIL import Image, ImageTk

from core.config import resource_path
from ui.boot_video import VideoPlayer


def _mix(first: str, second: str, amount: float) -> str:
    amount = max(0.0, min(1.0, amount))
    start = tuple(int(first[i:i + 2], 16) for i in (1, 3, 5))
    end = tuple(int(second[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(round(a + (b - a) * amount) for a, b in zip(start, end))


class BootRenderer:
    """Canvas-based visual presentation layer for Signature Boot 2.1."""

    OBSIDIAN = "#101113"
    DEEP_GRAPHITE = "#191A1C"
    TITANIUM = "#77736B"
    CHAMPAGNE = "#B9A47C"
    WARM_IVORY = "#E9E1D2"
    MUTED_GREY = "#777873"

    def __init__(self, parent: Any) -> None:
        self.canvas = Canvas(parent, bg=self.OBSIDIAN, highlightthickness=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)

        self.phase = 1
        self.progress = 0.0
        self.statuses: list[tuple[str, str]] = []

        self._active_photo: ImageTk.PhotoImage | None = None
        self._items_created = False
        # Identity cache: PhotoImage re-uploads every pixel to Tk — skip
        # it entirely when the decoder hands us the same PIL frame again.
        self._src_frame: Any = None
        self._src_alpha: float = -1.0

        # Canvas persistent Item IDs
        self._bg_rect_id: int | None = None
        self._video_img_id: int | None = None
        self._title_id: int | None = None
        self._divider_id: int | None = None
        self._subtitle_id: int | None = None
        self._edition_id: int | None = None
        self._prog_track_id: int | None = None
        self._prog_fill_id: int | None = None
        self._prog_label_id: int | None = None
        self._prog_val_id: int | None = None
        self._header_id: int | None = None
        self._skip_id: int | None = None

        # Video player
        video_path = Path(resource_path("assets", "boot", "signature_intro.mp4"))
        self.player = VideoPlayer(video_path)

        self._configure_funcid = self.canvas.bind("<Configure>", self._on_configure)

    def _player_is_valid(self) -> bool:
        """Lifecycle-safe player check — cleanup() sets player to None
        while Configure callbacks may still be queued."""
        player = getattr(self, "player", None)
        return player is not None and bool(getattr(player, "is_valid", False))

    def _on_configure(self, event: Any) -> None:
        """Handle screen resize and update target resolution."""
        w = max(event.width, 1)
        h = max(event.height, 1)
        # MS-06am: forward size whenever a player exists — is_valid only
        # flips after the worker probes av (~1s+), but the map-time
        # Configure is the ONLY event carrying real dimensions on a static
        # fullscreen boot. Gating on validity left the 1x1 pre-map seed in
        # place and every frame was cropped to 1x1 (video invisible).
        player = getattr(self, "player", None)
        if player is not None:
            player.set_target_resolution(w, h)
        self.draw()

    def _ensure_canvas_items(self, w: int, h: int) -> None:
        """Create persistent Canvas elements once to avoid tearing and overhead."""
        if self._items_created:
            return

        cx = w / 2.0
        center_y = h * 0.52

        # 1. Background rectangle
        self._bg_rect_id = self.canvas.create_rectangle(0, 0, w, h, fill=self.OBSIDIAN, outline="")

        # 2. Fullscreen Video Image
        self._video_img_id = self.canvas.create_image(0, 0, anchor="nw")

        # 3. Typography
        self._title_id = self.canvas.create_text(
            cx, center_y - 28, text="M A R W A N A O S",
            fill=self.WARM_IVORY, font=("Segoe UI", 28, "bold")
        )
        self._divider_id = self.canvas.create_line(
            cx - 120, center_y + 12, cx + 120, center_y + 12,
            fill=self.CHAMPAGNE, width=1
        )
        self._subtitle_id = self.canvas.create_text(
            cx, center_y + 36, text="A  N E W  S T A N D A R D  O F  C O M P U T I N G",
            fill=self.CHAMPAGNE, font=("Segoe UI", 10)
        )
        self._edition_id = self.canvas.create_text(
            cx, center_y + 64, text="SIGNATURE BOOT  ·  PREMIUM EDITION",
            fill=self.TITANIUM, font=("Consolas", 8, "bold")
        )

        # 4. Progress elements
        bar_y = h * 0.78
        bar_w = min(w * 0.36, 360.0)
        left = cx - bar_w / 2.0
        right = cx + bar_w / 2.0

        self._prog_track_id = self.canvas.create_line(left, bar_y, right, bar_y, fill=self.DEEP_GRAPHITE, width=2)
        self._prog_fill_id = self.canvas.create_line(left, bar_y, left, bar_y, fill=self.CHAMPAGNE, width=2)
        self._prog_label_id = self.canvas.create_text(left, bar_y - 14, text="", anchor="w",
                                                      fill=self.TITANIUM, font=("Segoe UI", 8, "bold"))
        self._prog_val_id = self.canvas.create_text(right, bar_y - 14, text="", anchor="e",
                                                    fill=self.CHAMPAGNE, font=("Consolas", 8, "bold"))

        # 5. Corner header and skip labels
        self._header_id = self.canvas.create_text(36, 32, text="MARWANAOS // SIGNATURE BOOT 2.1", anchor="w",
                                                  fill=self.MUTED_GREY, font=("Segoe UI", 9, "bold"))
        self._skip_id = self.canvas.create_text(w - 36, h - 30, text="ESC  SKIP", anchor="e",
                                                fill=self.TITANIUM, font=("Consolas", 8, "bold"))

        self._items_created = True

    def draw(self, elapsed_seconds: float = 0.0) -> None:
        """Fast update of persistent Canvas elements for current frame."""
        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), 1)

        self._ensure_canvas_items(w, h)

        cx = w / 2.0
        center_y = h * 0.52

        # Master opacity for fade to desktop in Phase 5
        fade_out = self.progress if self.phase == 5 else 0.0
        master_alpha = 1.0 - fade_out

        # Retrieve video frame from worker thread
        frame_img = None
        if self._player_is_valid():
            frame_img = self.player.get_current_frame(elapsed_seconds)

        if frame_img:
            # Skip the PhotoImage rebuild when the source frame AND the
            # fade alpha are unchanged — re-uploading a fullscreen image
            # to Tk every tick is what made the boot stutter on slower
            # machines. The canvas already shows the previous frame.
            alpha_q = round(master_alpha, 2)
            if frame_img is self._src_frame and alpha_q == self._src_alpha:
                pass
            else:
                self._src_frame = frame_img
                self._src_alpha = alpha_q
                # Handle fade out during Phase 5
                if master_alpha < 0.99:
                    frame_img = frame_img.copy()
                    alpha_ch = Image.new("L", frame_img.size, int(255 * master_alpha))
                    frame_img.putalpha(alpha_ch)
                self._active_photo = ImageTk.PhotoImage(frame_img)
                self.canvas.itemconfigure(self._video_img_id, image=self._active_photo, state="normal")
        else:
            self.canvas.itemconfigure(self._video_img_id, state="hidden")

        # Typography Opacity
        text_alpha = 0.0
        if self.phase == 3:
            text_alpha = self.progress * master_alpha
        elif self.phase == 4:
            text_alpha = master_alpha
        elif self.phase == 5:
            text_alpha = master_alpha

        if text_alpha > 0.01:
            t_col = _mix(self.OBSIDIAN, self.WARM_IVORY, text_alpha)
            s_col = _mix(self.OBSIDIAN, self.CHAMPAGNE, text_alpha)
            e_col = _mix(self.OBSIDIAN, self.TITANIUM, text_alpha)
            div_col = _mix(self.OBSIDIAN, self.CHAMPAGNE, text_alpha * 0.7)

            divider_w = min(w * 0.28, 260.0) * text_alpha

            self.canvas.coords(self._title_id, cx, center_y - 28)
            self.canvas.itemconfigure(self._title_id, fill=t_col, state="normal")

            self.canvas.coords(self._divider_id, cx - divider_w / 2.0, center_y + 12, cx + divider_w / 2.0, center_y + 12)
            self.canvas.itemconfigure(self._divider_id, fill=div_col, state="normal")

            self.canvas.coords(self._subtitle_id, cx, center_y + 36)
            self.canvas.itemconfigure(self._subtitle_id, fill=s_col, state="normal")

            self.canvas.coords(self._edition_id, cx, center_y + 64)
            self.canvas.itemconfigure(self._edition_id, fill=e_col, state="normal")
        else:
            self.canvas.itemconfigure(self._title_id, state="hidden")
            self.canvas.itemconfigure(self._divider_id, state="hidden")
            self.canvas.itemconfigure(self._subtitle_id, state="hidden")
            self.canvas.itemconfigure(self._edition_id, state="hidden")

        # Progress bar in Phase 3
        if self.phase == 3 and master_alpha > 0.01:
            bar_y = h * 0.78
            bar_w = min(w * 0.36, 360.0)
            left = cx - bar_w / 2.0
            right = cx + bar_w / 2.0
            fill_x = left + bar_w * max(0.0, min(1.0, self.progress))

            track_col = _mix(self.OBSIDIAN, self.DEEP_GRAPHITE, master_alpha)
            fill_col = _mix(self.DEEP_GRAPHITE, self.CHAMPAGNE, master_alpha)
            label_col = _mix(self.DEEP_GRAPHITE, self.TITANIUM, master_alpha)

            active_name = self.statuses[-1][0] if self.statuses else "INITIALIZING SYSTEM"
            pct = int(round(self.progress * 100))

            self.canvas.coords(self._prog_track_id, left, bar_y, right, bar_y)
            self.canvas.itemconfigure(self._prog_track_id, fill=track_col, state="normal")

            self.canvas.coords(self._prog_fill_id, left, bar_y, fill_x, bar_y)
            self.canvas.itemconfigure(self._prog_fill_id, fill=fill_col, state="normal")

            self.canvas.coords(self._prog_label_id, left, bar_y - 14)
            self.canvas.itemconfigure(self._prog_label_id, text=active_name, fill=label_col, state="normal")

            self.canvas.coords(self._prog_val_id, right, bar_y - 14)
            self.canvas.itemconfigure(self._prog_val_id, text=f"{pct}%", fill=fill_col, state="normal")
        else:
            self.canvas.itemconfigure(self._prog_track_id, state="hidden")
            self.canvas.itemconfigure(self._prog_fill_id, state="hidden")
            self.canvas.itemconfigure(self._prog_label_id, state="hidden")
            self.canvas.itemconfigure(self._prog_val_id, state="hidden")

        # Chrome Corner labels
        if master_alpha > 0.05:
            h_col = _mix(self.OBSIDIAN, self.MUTED_GREY, master_alpha * 0.6)
            s_col = _mix(self.OBSIDIAN, self.TITANIUM, master_alpha * 0.7)

            self.canvas.coords(self._header_id, 36, 32)
            self.canvas.itemconfigure(self._header_id, fill=h_col, state="normal")

            self.canvas.coords(self._skip_id, w - 36, h - 30)
            self.canvas.itemconfigure(self._skip_id, fill=s_col, state="normal")
        else:
            self.canvas.itemconfigure(self._header_id, state="hidden")
            self.canvas.itemconfigure(self._skip_id, state="hidden")

    def set_state(self, phase: int, progress: float = 0.0, statuses: list[tuple[str, str]] | None = None, elapsed: float = 0.0) -> None:
        self.phase = phase
        self.progress = max(0.0, min(1.0, progress))
        if statuses is not None:
            self.statuses = list(statuses)
        self.draw(elapsed_seconds=elapsed)

    def cleanup(self) -> None:
        """Release video resources and detach pending canvas callbacks."""
        funcid = getattr(self, "_configure_funcid", None)
        if funcid is not None:
            try:
                if self.canvas.winfo_exists():
                    self.canvas.unbind("<Configure>", funcid)
            except Exception:
                pass
            self._configure_funcid = None
        if getattr(self, "player", None):
            try:
                self.player.stop()
            except Exception:
                pass
            self.player = None
