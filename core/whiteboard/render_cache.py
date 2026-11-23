"""MarwanaOS Whiteboard 1.0 — Render Cache.

Provides specialized, memory-efficient caching for text layout measurements,
mathematical formula layouts, static object world bounds, and viewport grid calculations.
Guarantees clean invalidation upon object modification, zoom, pan, or page transitions.
"""
from __future__ import annotations

import math
from typing import Any


class RenderCache:
    """Multi-tiered cache for rendering computations."""

    def __init__(self, max_items: int = 1000) -> None:
        self.max_items = max_items
        # Text metrics cache: (text, font_family, font_size, font_weight) -> (width, height)
        self._text_metrics: dict[tuple[str, str, int, str], tuple[float, float]] = {}
        # Formula cache: (latex, display_mode, font_size) -> dict layout representation
        self._formula_cache: dict[tuple[str, bool, int], dict[str, Any]] = {}
        # Object screen points cache: (object_id, version, zoom_round, ox_round, oy_round) -> list[float]
        self._object_screen_coords: dict[tuple[str, int, float, float, float], list[float]] = {}
        # Grid line cache: (bg_type, size, subs, rx1, ry1, rx2, ry2, zoom) -> list of line segments
        self._grid_cache: dict[tuple[Any, ...], list[tuple[float, float, float, float, str, float]]] = {}

        # Cache metrics
        self.hits: int = 0
        self.misses: int = 0

    @property
    def hit_ratio(self) -> float:
        """Calculate cache hit ratio between 0.0 and 1.0."""
        total = self.hits + self.misses
        return (self.hits / total) if total > 0 else 0.0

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
    # Math Formula Layout Caching
    # -------------------------------------------------------------------------

    def get_formula_layout(
        self, raw_latex: str, display_mode: bool, font_size: int
    ) -> dict[str, Any] | None:
        key = (raw_latex, display_mode, font_size)
        if key in self._formula_cache:
            self.hits += 1
            return self._formula_cache[key]
        self.misses += 1
        return None

    def store_formula_layout(
        self, raw_latex: str, display_mode: bool, font_size: int, layout: dict[str, Any]
    ) -> None:
        if len(self._formula_cache) >= self.max_items:
            self._formula_cache.pop(next(iter(self._formula_cache)))
        key = (raw_latex, display_mode, font_size)
        self._formula_cache[key] = layout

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
    # Background Grid Caching
    # -------------------------------------------------------------------------

    def get_grid_lines(self, cache_key: tuple[Any, ...]) -> list[tuple[float, float, float, float, str, float]] | None:
        if cache_key in self._grid_cache:
            self.hits += 1
            return self._grid_cache[cache_key]
        self.misses += 1
        return None

    def store_grid_lines(
        self, cache_key: tuple[Any, ...], lines: list[tuple[float, float, float, float, str, float]]
    ) -> None:
        if len(self._grid_cache) >= 50:
            self._grid_cache.pop(next(iter(self._grid_cache)))
        self._grid_cache[cache_key] = lines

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
        self._grid_cache.clear()

    def invalidate_page(self) -> None:
        """Purge all document and viewport caches upon switching pages."""
        self._object_screen_coords.clear()
        self._grid_cache.clear()

    def clear(self) -> None:
        """Full cache wipe."""
        self._text_metrics.clear()
        self._formula_cache.clear()
        self._object_screen_coords.clear()
        self._grid_cache.clear()
        self.hits = 0
        self.misses = 0
