"""Ambient Light 2.0 — premium desktop illumination layer.

Renders a soft, atmospheric RGBA overlay that sits BETWEEN the
wallpaper and the desktop widgets. The original wallpaper pixels are
never modified; the lighting is a separate image on its own label.

Three genuinely different fields (not intensity variants):

- ``horizon``      — Soft Horizon Light: one broad directional source
                     near the upper edge, long falloff to dark.
- ``architectural``— Architectural Light: grazing illumination along
                     the top and left edges, corner-weighted depth.
- ``diffused``     — Diffused Light: several low-contrast sources,
                     no hotspot, calm even lift.

Rendering trick: fields are authored on a small canvas, blurred, then
stretched — this yields banding-free gradients at a fraction of the
cost of full-resolution blur. Cached per (size, style, intensity,
accent); callers must pass a quantized intensity for cache reuse.
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

STYLES = ("horizon", "architectural", "diffused")
DEFAULT_STYLE = "horizon"
DEFAULT_INTENSITY = 0.35          # low, tasteful default (slider 0-1)
MAX_INTENSITY = 1.0               # slider hard cap — peaks stay subtle
_NEUTRAL = (214, 224, 240)        # cool neutral light base
_CACHE_LIMIT = 10
_cache: dict = {}


def settings() -> dict:
    """Effective ambient-light config with legacy migration.

    New key ``personalization.ambient_light`` =
    ``{enabled, style, intensity}``. Legacy ``ambient_enabled`` /
    ``ambient_intensity`` / ``ambient_color`` migrate once on read.
    """
    try:
        from core.config import load_config
        pers = load_config().get("personalization", {})
    except Exception:
        pers = {}
    al = pers.get("ambient_light")
    if isinstance(al, dict):
        enabled = bool(al.get("enabled", False))
        style = str(al.get("style", DEFAULT_STYLE))
        try:
            intensity = float(al.get("intensity", DEFAULT_INTENSITY))
        except (TypeError, ValueError):
            intensity = DEFAULT_INTENSITY
    else:
        # Legacy migration: old ambient_* keys -> new structure.
        # 6.1 guard preserved: untouched defaults (enabled + intensity
        # 1.0 + no custom colour) were never a real user choice -> OFF.
        has_legacy = any(k in pers for k in
                         ("ambient_enabled", "ambient_intensity",
                          "ambient_color"))
        if not has_legacy:
            enabled, intensity = False, DEFAULT_INTENSITY
        else:
            try:
                old = float(pers.get("ambient_intensity", 1.0))
            except (TypeError, ValueError):
                old = 1.0
            untouched = (bool(pers.get("ambient_enabled", False))
                         and old == 1.0 and not pers.get("ambient_color"))
            enabled = (bool(pers.get("ambient_enabled", False))
                       and not untouched)
            intensity = max(0.0, min(1.0, old / 2.0))
        style = DEFAULT_STYLE
    if style not in STYLES:
        style = DEFAULT_STYLE
    intensity = max(0.0, min(MAX_INTENSITY, intensity))
    accent = _accent_rgb(pers)
    return {"enabled": enabled, "style": style,
            "intensity": intensity, "accent": accent}


def _accent_rgb(pers: dict):
    raw = str(pers.get("accent_color") or "").strip()
    if raw.startswith("#") and len(raw) == 7:
        try:
            return (int(raw[1:3], 16), int(raw[3:5], 16),
                    int(raw[5:7], 16))
        except ValueError:
            pass
    return (86, 141, 209)  # default accent #568DD1


def _tint(accent) -> tuple[int, int, int]:
    """Mostly-neutral light with a whisper of accent colour."""
    return tuple(int(_NEUTRAL[i] * 0.72 + accent[i] * 0.28)
                 for i in range(3))


def _field_horizon() -> Image.Image:
    """Small-canvas luminance field: bright source upper-centre."""
    S = 192
    img = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(img)
    # concentric soft discs centred slightly above the top edge
    cx, cy, n = S * 0.52, -S * 0.18, 40
    for i in range(n, 0, -1):
        r = S * 0.62 * (i / n) ** 0.8
        a = int(255 * (1 - i / n) ** 1.4)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=a)
    img = img.filter(ImageFilter.GaussianBlur(S * 0.16))
    return img


def _field_architectural() -> Image.Image:
    """Edge-grazing field: top band + left band, corner-weighted."""
    S = 192
    img = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(img)
    # top grazing band — long vertical falloff
    for y in range(S):
        a = int(255 * max(0.0, 1 - y / (S * 0.62)) ** 1.8)
        if a:
            d.line([(0, y), (S, y)], fill=a)
    # left grazing band — long horizontal falloff
    for x in range(S):
        a = int(255 * max(0.0, 1 - x / (S * 0.5)) ** 1.8)
        if a:
            d.line([(x, 0), (x, S)], fill=a)
    img = img.filter(ImageFilter.GaussianBlur(S * 0.14))
    return img


def _field_diffused() -> Image.Image:
    """Multi-source field: several soft lifts, no dominant hotspot."""
    S = 192
    img = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(img)
    blobs = [(0.30, 0.22, 0.42), (0.72, 0.30, 0.36),
             (0.55, 0.75, 0.34), (0.18, 0.62, 0.30)]
    for fx, fy, fr in blobs:
        cx, cy, r = S * fx, S * fy, S * fr
        n = 26
        for i in range(n, 0, -1):
            rr = r * (i / n)
            a = int(200 * (1 - i / n) ** 1.6)
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=a)
    img = img.filter(ImageFilter.GaussianBlur(S * 0.22))
    # gentle overall lift so the field never reads as empty
    lift = img.point(lambda v: min(255, int(v * 0.8) + 26))
    return lift


_FIELDS = {"horizon": _field_horizon,
           "architectural": _field_architectural,
           "diffused": _field_diffused}

# Peak alpha (0-255) each style may reach at intensity=1.0 — kept low
# on purpose so even the maximum stays tasteful, never a glow patch.
_PEAK_ALPHA = {"horizon": 34, "architectural": 30, "diffused": 26}

# Perceptual intensity curve. On dark wallpapers the raw linear map
# leaves the lower ~60% of the slider below the visibility threshold
# (at the 35% default the luminance delta is ~0.1 — imperceptible).
# A gamma < 1 lifts the low/mid range into the perceptible band while
# leaving the 1.0 ceiling — and therefore the alpha caps — untouched.
_INTENSITY_GAMMA = 0.7


def _render(width: int, height: int, style: str, intensity: float,
            accent) -> Image.Image:
    field = _FIELDS[style]()
    # The blur spreads energy and caps the peak far below 255, which
    # would starve the alpha ceiling (_PEAK_ALPHA assumes a full-range
    # field). Linear rescale to peak 255 keeps the exact falloff shape
    # while restoring the designed luminance range.
    peak = field.getextrema()[1]
    if peak > 0:
        field = field.point(lambda v: min(255, v * 255 // peak))
    # stretch the small field to the target — anisotropic fill keeps the
    # directional character while remaining perfectly smooth.
    stretched = field.resize((max(2, width), max(2, height)),
                             Image.Resampling.BICUBIC)
    if style == "architectural":
        # keep edge bands edge-weighted: ease the vertical stretch
        pass
    i_eff = intensity ** _INTENSITY_GAMMA
    lum = stretched.point(lambda v: min(255, int(v * i_eff)))
    rgba = Image.merge("RGBA", (
        lum.point(lambda v: _tint(accent)[0] * v // 255).convert("L"),
        lum.point(lambda v: _tint(accent)[1] * v // 255).convert("L"),
        lum.point(lambda v: _tint(accent)[2] * v // 255).convert("L"),
        lum.point(lambda v: min(255, v * _PEAK_ALPHA[style] // 255)),
    ))
    return rgba


def render(width: int, height: int, *, style: str = DEFAULT_STYLE,
           intensity: float = DEFAULT_INTENSITY,
           accent=None) -> Image.Image:
    """Cached RGBA lighting overlay for ``width``×``height`` pixels."""
    if width < 8 or height < 8:
        return Image.new("RGBA", (max(1, width), max(1, height)),
                         (0, 0, 0, 0))
    style = style if style in STYLES else DEFAULT_STYLE
    intensity = max(0.0, min(MAX_INTENSITY, float(intensity)))
    iq = round(intensity * 20) / 20  # quantize -> cache-friendly
    accent = tuple(accent) if accent else _NEUTRAL
    key = (int(width), int(height), style, iq, accent)
    img = _cache.get(key)
    if img is None:
        if len(_cache) >= _CACHE_LIMIT:
            _cache.pop(next(iter(_cache)))
        img = _render(int(width), int(height), style, intensity, accent)
        _cache[key] = img
    return img


def cache_clear() -> None:
    _cache.clear()
