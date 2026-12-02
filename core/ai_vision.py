"""Local image preparation for MarwanAI vision requests.

Everything stays in memory: files are validated, decoded with Pillow,
orientation-corrected, resized to a bounded edge and base64-encoded for
the Ollama ``/api/chat`` ``images`` contract. No temporary files are
created and no image bytes are ever logged.
"""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field
from pathlib import Path

# Ollama accepts raster formats; GIF/BMP/SVG are deliberately excluded
# (animated or vector content does not map onto the image-input contract).
VISION_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024      # 20 MB input limit
MAX_EDGE_PX = 1024                      # longest edge after resize
JPEG_QUALITY = 88


class VisionError(Exception):
    """User-safe image problem; ``message`` is already Dutch and safe to show."""


@dataclass(frozen=True)
class PreparedImage:
    name: str
    width: int
    height: int
    media_type: str          # e.g. "image/png"
    base64: str = field(repr=False)  # raw base64, no data-URI prefix
    byte_size: int           # encoded payload size

    @property
    def ollama_images(self) -> list[str]:
        return [self.base64]


def _pil():
    try:
        from PIL import Image, ImageOps
        return Image, ImageOps
    except ImportError as error:  # pragma: no cover - Pillow is a project dep
        raise VisionError("Afbeeldingsverwerking is niet beschikbaar op deze installatie.") from error


def prepare_image(path) -> PreparedImage:
    """Load, normalize and encode one image for Ollama. Raises VisionError."""
    fp = Path(path)
    if not fp.is_file():
        raise VisionError(f"Afbeelding niet gevonden: {fp.name}")
    if fp.suffix.lower() not in VISION_EXTENSIONS:
        raise VisionError(
            f"{fp.name}: dit format wordt niet ondersteund. "
            "Gebruik PNG, JPG of WEBP.")
    try:
        size = fp.stat().st_size
    except OSError as error:
        raise VisionError(f"{fp.name} kon niet worden gelezen.") from error
    if size > MAX_IMAGE_BYTES:
        raise VisionError(
            f"{fp.name} is te groot ({size // (1024 * 1024)} MB). "
            f"Maximaal {MAX_IMAGE_BYTES // (1024 * 1024)} MB.")
    if size <= 0:
        raise VisionError(f"{fp.name} is leeg of beschadigd.")

    Image, ImageOps = _pil()
    try:
        with Image.open(fp) as img:
            img = ImageOps.exif_transpose(img)  # honour camera/phone orientation
            img.load()
    except Exception as error:
        raise VisionError(f"{fp.name} kon niet als afbeelding worden gelezen.") from error

    # Normalize to RGB/RGBA-safe output; palette/CMYK/grayscale all work.
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() or img.mode == "P" else "RGB")

    longest = max(img.size)
    if longest > MAX_EDGE_PX:
        scale = MAX_EDGE_PX / longest
        img = img.resize((max(1, round(img.width * scale)),
                          max(1, round(img.height * scale))),
                         Image.LANCZOS)

    # Re-encode: PNG keeps alpha and text sharpness; JPEG for photos.
    out = io.BytesIO()
    if fp.suffix.lower() in (".jpg", ".jpeg") and img.mode == "RGB":
        media_type = "image/jpeg"
        img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    else:
        media_type = "image/png"
        img.save(out, format="PNG", optimize=True)

    raw = out.getvalue()
    return PreparedImage(
        name=fp.name, width=img.width, height=img.height,
        media_type=media_type,
        base64=base64.b64encode(raw).decode("ascii"),
        byte_size=len(raw))


def prepare_images(paths) -> tuple[list[PreparedImage], list[str]]:
    """Prepare many images; returns (ok, user-safe errors). Never raises."""
    ok: list[PreparedImage] = []
    errors: list[str] = []
    for p in paths or []:
        try:
            ok.append(prepare_image(p))
        except VisionError as error:
            errors.append(str(error))
        except Exception:
            errors.append(f"{Path(p).name}: onverwachte fout bij verwerken.")
    return ok, errors


__all__ = [
    "VISION_EXTENSIONS", "MAX_IMAGE_BYTES", "MAX_EDGE_PX",
    "PreparedImage", "VisionError", "prepare_image", "prepare_images",
]
