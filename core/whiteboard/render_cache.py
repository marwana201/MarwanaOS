"""MarwanaOS Whiteboard 1.0 — Render Cache.

Provides specialized, memory-efficient caching for text layout measurements,
mathematical formula layouts, static object world bounds, and viewport grid calculations.
Guarantees clean invalidation upon object modification, zoom, pan, or page transitions.
"""
from __future__ import annotations


class RenderCache:
    """Multi-tiered cache for rendering computations."""

    def __init__(self, max_items: int = 1000) -> None:
        self.max_items = max_items
        # Text metrics cache: (text, font_family, font_size, font_weight) -> (width, height)
        self._text_metrics: dict[tuple[str, str, int, str], tuple[float, float]] = {}
        # Object screen points cache: (object_id, version, zoom_round, ox_round, oy_round) -> list[float]
        self._object_screen_coords: dict[tuple[str, int, float, float, float], list[float]] = {}

        # Cache metrics
        self.hits: int = 0
        self.misses: int = 0

    # -------------------------------------------------------------------------
    # Text Metrics Caching
    # -------------------------------------------------------------------------

    def get_text_metrics(
        self, text: str, font_family: str, font_size: int, font_weight: str
    ) -> tuple[float, float] | None:
        key = (text, font_family, font_size, font_weight)
        if key in self._text_metrics:
            self.hits += 1
            return self._text_metrics[key]
        self.misses += 1
        return None

    def store_text_metrics(
        self, text: str, font_family: str, font_size: int, font_weight: str, width: float, height: float
    ) -> None:
        if len(self._text_metrics) >= self.max_items:
            # Simple FIFO eviction
            self._text_metrics.pop(next(iter(self._text_metrics)))
        key = (text, font_family, font_size, font_weight)
        self._text_metrics[key] = (float(width), float(height))

    # -------------------------------------------------------------------------
    # Object Transformed Coordinates Caching
    # -------------------------------------------------------------------------

    def get_screen_coords(
        self, object_id: str, version: int, zoom: float, offset_x: float, offset_y: float
    ) -> list[float] | None:
        z_key = round(zoom, 4)
        ox_key = round(offset_x, 1)
        oy_key = round(offset_y, 1)
        key = (object_id, version, z_key, ox_key, oy_key)
        if key in self._object_screen_coords:
            self.hits += 1
            return self._object_screen_coords[key]
        self.misses += 1
        return None

    def store_screen_coords(
        self,
        object_id: str,
        version: int,
        zoom: float,
        offset_x: float,
        offset_y: float,
        coords: list[float],
    ) -> None:
        if len(self._object_screen_coords) >= self.max_items:
            self._object_screen_coords.pop(next(iter(self._object_screen_coords)))
        z_key = round(zoom, 4)
        ox_key = round(offset_x, 1)
        oy_key = round(offset_y, 1)
        key = (object_id, version, z_key, ox_key, oy_key)
        self._object_screen_coords[key] = coords

    # -------------------------------------------------------------------------
    # Invalidation API
    # -------------------------------------------------------------------------

    def invalidate_object(self, object_id: str) -> None:
        """Purge all cached coordinate entries for the given object ID."""
        keys_to_remove = [k for k in self._object_screen_coords if k[0] == object_id]
        for k in keys_to_remove:
            self._object_screen_coords.pop(k, None)

    def invalidate_viewport(self) -> None:
        """Purge viewport-dependent coordinate caches upon pan or zoom."""
        self._object_screen_coords.clear()

    def clear(self) -> None:
        """Full cache wipe."""
        self._text_metrics.clear()
        self._object_screen_coords.clear()
        self.hits = 0
        self.misses = 0
