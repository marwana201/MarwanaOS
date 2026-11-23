"""MarwanaOS Signature Boot 2.1 — High-Performance Video Engine.
Provides:
- Dedicated background decoding thread
- Bounded prefetch queue (12 frames) for minimal RAM usage (< 180MB)
- Wall-clock presentation timing synchronized with 29.97 FPS timestamps
- Pre-scaled frames in worker thread using BILINEAR/BOX resampling for maximum sharpness
- Real-time frame dropping if lagging, ensuring smooth presentation without judder
- Thread-safe lifecycle cleanup on completion or Escape
"""

from __future__ import annotations

from pathlib import Path
import queue
import threading
import time
from typing import Any

from PIL import Image, ImageTk

try:
    import av
except ImportError:
    av = None


class VideoPlayer:
    """Threaded video decoder with bounded queue and wall-clock timestamp synchronization."""

    def __init__(self, video_path: str | Path) -> None:
        self.video_path = Path(video_path)
        self.fps = 29.97002997
        self.duration = 8.008
        self.total_frames = 240
        self.is_valid = False

        self.target_w = 1920
        self.target_h = 1080

        # Bounded frame queue: holds (pts_seconds, PIL.Image)
        self._frame_queue: queue.Queue[tuple[float, Image.Image]] = queue.Queue(maxsize=12)
        self._stop_event = threading.Event()
        self._decode_thread: threading.Thread | None = None
        self._last_frame: Image.Image | None = None
        self._start_time: float | None = None

        self._init_video()

    def _init_video(self) -> None:
        if av is None or not self.video_path.is_file():
            return
        try:
            container = av.open(str(self.video_path))
            if not container.streams.video:
                return
            stream = container.streams.video[0]
            if stream.average_rate:
                self.fps = float(stream.average_rate)
            if stream.frames:
                self.total_frames = int(stream.frames)
            if container.duration:
                self.duration = float(container.duration) / av.time_base
            self.is_valid = True
            container.close()
        except Exception:
            self.is_valid = False

    def set_target_resolution(self, screen_w: int, screen_h: int) -> None:
        """Set screen resolution so frames are scaled once by the background decoder thread."""
        self.target_w = max(1, int(screen_w))
        self.target_h = max(1, int(screen_h))

    def start(self) -> None:
        """Start background decoder thread."""
        if not self.is_valid or self._decode_thread is not None:
            return

        def _decoder_worker() -> None:
            try:
                container = av.open(str(self.video_path))
                stream = container.streams.video[0]
                stream.codec_context.thread_type = "AUTO"

                for frame in container.decode(stream):
                    if self._stop_event.is_set():
                        break

                    # Convert to PIL Image (1920x1080 RGB)
                    raw_img = frame.to_image()
                    pts = float(frame.pts * stream.time_base) if frame.pts is not None else 0.0

                    # Scale in worker thread if target size differs from source size
                    scaled_img = self._scale_frame(raw_img, self.target_w, self.target_h)

                    # Put into bounded queue, blocking if full until consumer catches up
                    while not self._stop_event.is_set():
                        try:
                            self._frame_queue.put((pts, scaled_img), timeout=0.05)
                            break
                        except queue.Full:
                            continue

                container.close()
            except Exception:
                pass

        self._decode_thread = threading.Thread(target=_decoder_worker, daemon=True)
        self._decode_thread.start()

    def _scale_frame(self, raw_img: Image.Image, screen_w: int, screen_h: int) -> Image.Image:
        """Scale preserving aspect ratio with cover cropping for razor sharpness."""
        src_w, src_h = raw_img.size
        if src_w == screen_w and src_h == screen_h:
            return raw_img

        scale = max(screen_w / src_w, screen_h / src_h)
        scaled_w = max(1, round(src_w * scale))
        scaled_h = max(1, round(src_h * scale))

        # Use high quality BILINEAR/BOX resampling for optimal sharpness
        resample = Image.Resampling.BILINEAR
        resized = raw_img.resize((scaled_w, scaled_h), resample)

        # Center crop to exact screen dimensions
        left = (scaled_w - screen_w) // 2
        top = (scaled_h - screen_h) // 2
        return resized.crop((left, top, left + screen_w, top + screen_h))

    def get_current_frame(self, elapsed_seconds: float) -> Image.Image | None:
        """Retrieve the correct frame based on wall-clock elapsed time, discarding stale frames."""
        # Drain older frames if the queue has newer frames that match or precede elapsed_seconds
        while not self._frame_queue.empty():
            try:
                pts, img = self._frame_queue.queue[0]
                # If the next queued frame is still in the future (more than 1 frame ahead), stop draining
                if pts > elapsed_seconds + (0.5 / self.fps):
                    break
                # Pop it and make it current
                pts, img = self._frame_queue.get_nowait()
                self._last_frame = img
                self._frame_queue.task_done()
            except queue.Empty:
                break

        return self._last_frame

    def stop(self) -> None:
        """Immediately stop decoder thread and drain buffers."""
        self._stop_event.set()
        while not self._frame_queue.empty():
            try:
                self._frame_queue.get_nowait()
                self._frame_queue.task_done()
            except queue.Empty:
                break
        self._last_frame = None
