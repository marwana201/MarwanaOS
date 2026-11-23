"""Selection architecture: single selection, multiselect, rectangular queries, and transform handles."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.whiteboard.document import WhiteboardPage
    from core.whiteboard.models import WhiteboardObject


class HandleType(str, Enum):
    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    MIDDLE_LEFT = "middle_left"
    MIDDLE_RIGHT = "middle_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"
    ROTATION = "rotation"


@dataclass
class SelectionHandle:
    handle_type: HandleType
    x: float
    y: float
    size: float = 8.0


class SelectionManager:
    """Manages active object selections and computes composite transformation handles."""

    def __init__(self) -> None:
        self.selected_ids: set[str] = set()

    @property
    def has_selection(self) -> bool:
        """True if one or more objects are selected."""
        return bool(self.selected_ids)

    def __len__(self) -> int:
        return len(self.selected_ids)

    def is_selected(self, object_id: str) -> bool:
        """Return True if object_id is in current selection."""
        return object_id in self.selected_ids

    def select(self, object_id: str, additive: bool = False) -> None:
        """Select an object. If additive is False, replaces existing selection."""
        if not additive:
            self.selected_ids.clear()
        if object_id:
            self.selected_ids.add(object_id)

    def deselect(self, object_id: str) -> None:
        """Remove object_id from selection."""
        self.selected_ids.discard(object_id)

    def toggle(self, object_id: str) -> None:
        """Toggle selection state of object_id."""
        if object_id in self.selected_ids:
            self.selected_ids.remove(object_id)
        else:
            self.selected_ids.add(object_id)

    def clear(self) -> None:
        """Clear all selections."""
        self.selected_ids.clear()

    def select_all(self, page: WhiteboardPage) -> None:
        """Select all visible, unlocked objects on the page."""
        self.selected_ids = {o.id for o in page.objects if o.visible and not o.locked}

    def get_selected_objects(self, page: WhiteboardPage) -> list[WhiteboardObject]:
        """Return list of selected WhiteboardObject instances in page order."""
        return [o for o in page.objects if o.id in self.selected_ids]

    def hit_test_page(self, x: float, y: float, page: WhiteboardPage, tolerance: float = 5.0) -> WhiteboardObject | None:
        """Find topmost object at (x, y) by checking in reverse z-order."""
        for obj in reversed(page.objects):
            if obj.visible and obj.hit_test(x, y, tolerance):
                return obj
        return None

    def select_in_rect(
        self,
        rect: tuple[float, float, float, float],
        page: WhiteboardPage,
        additive: bool = False,
        fully_enclosed: bool = False,
    ) -> list[str]:
        """Select objects intersecting or fully enclosed in bounding rectangle (rx1, ry1, rx2, ry2)."""
        rx1 = min(rect[0], rect[2])
        ry1 = min(rect[1], rect[3])
        rx2 = max(rect[0], rect[2])
        ry2 = max(rect[1], rect[3])

        matched_ids = []
        for obj in page.objects:
            if not obj.visible:
                continue
            bx1, by1, bx2, by2 = obj.bounds()
            if fully_enclosed:
                # Must be completely within rect
                if bx1 >= rx1 and by1 >= ry1 and bx2 <= rx2 and by2 <= ry2:
                    matched_ids.append(obj.id)
            else:
                # Intersecting bounding box
                if not (bx2 < rx1 or bx1 > rx2 or by2 < ry1 or by1 > ry2):
                    matched_ids.append(obj.id)

        if not additive:
            self.selected_ids.clear()
        self.selected_ids.update(matched_ids)
        return matched_ids

    def selection_bounds(self, page: WhiteboardPage) -> tuple[float, float, float, float] | None:
        """Overall bounding box enclosing all selected objects, or None if selection is empty."""
        selected = self.get_selected_objects(page)
        if not selected:
            return None
        b_list = [o.bounds() for o in selected]
        min_x = min(b[0] for b in b_list)
        min_y = min(b[1] for b in b_list)
        max_x = max(b[2] for b in b_list)
        max_y = max(b[3] for b in b_list)
        return min_x, min_y, max_x, max_y

    def get_handles(
        self,
        page: WhiteboardPage,
        handle_size: float = 8.0,
        rotation_offset: float = 24.0,
    ) -> dict[HandleType, SelectionHandle]:
        """Compute the 8 boundary handles and 1 rotation handle for current selection."""
        bounds = self.selection_bounds(page)
        if not bounds:
            return {}

        x1, y1, x2, y2 = bounds
        mid_x = (x1 + x2) / 2.0
        mid_y = (y1 + y2) / 2.0

        return {
            HandleType.TOP_LEFT: SelectionHandle(HandleType.TOP_LEFT, x1, y1, handle_size),
            HandleType.TOP_CENTER: SelectionHandle(HandleType.TOP_CENTER, mid_x, y1, handle_size),
            HandleType.TOP_RIGHT: SelectionHandle(HandleType.TOP_RIGHT, x2, y1, handle_size),
            HandleType.MIDDLE_LEFT: SelectionHandle(HandleType.MIDDLE_LEFT, x1, mid_y, handle_size),
            HandleType.MIDDLE_RIGHT: SelectionHandle(HandleType.MIDDLE_RIGHT, x2, mid_y, handle_size),
            HandleType.BOTTOM_LEFT: SelectionHandle(HandleType.BOTTOM_LEFT, x1, y2, handle_size),
            HandleType.BOTTOM_CENTER: SelectionHandle(HandleType.BOTTOM_CENTER, mid_x, y2, handle_size),
            HandleType.BOTTOM_RIGHT: SelectionHandle(HandleType.BOTTOM_RIGHT, x2, y2, handle_size),
            HandleType.ROTATION: SelectionHandle(HandleType.ROTATION, mid_x, y1 - rotation_offset, handle_size),
        }

    def hit_test_handle(
        self,
        x: float,
        y: float,
        page: WhiteboardPage,
        tolerance: float = 6.0,
    ) -> HandleType | None:
        """Detect if cursor (x, y) is clicking on any transform handle."""
        handles = self.get_handles(page)
        for h_type, handle in handles.items():
            r = (handle.size / 2.0) + tolerance
            if (x - handle.x) ** 2 + (y - handle.y) ** 2 <= (r * r):
                return h_type
        return None
