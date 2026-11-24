"""Document Engine: Document, Page, and Background models."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
import uuid

from core.whiteboard.models import (
    WhiteboardObject,
    create_object_from_dict,
    generate_id,
)

DOCUMENT_FORMAT = "MarwanaOS Whiteboard"
CURRENT_FORMAT_VERSION = 5


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class PageBackground:
    """Canvas background configuration for a whiteboard page."""

    bg_type: str = "grid"  # "blank", "grid", "fine_grid", "lined", "dotted", "isometric", "axes"
    size: float = 25.0
    color: str = "#DCE8EE"
    fill_color: str = "#FAFCFF"
    subdivisions: int = 5  # major lines frequency
    show_axes: bool = True  # whether coordinate axes are drawn
    show_grid_lines: bool = True  # whether grid lines are drawn
    show_axis_labels: bool = True  # whether numeric tick labels are drawn

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.bg_type,
            "size": self.size,
            "color": self.color,
            "fill_color": self.fill_color,
            "subdivisions": self.subdivisions,
            "show_axes": self.show_axes,
            "show_grid_lines": self.show_grid_lines,
            "show_axis_labels": self.show_axis_labels,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PageBackground:
        # Handles legacy format: {"grid": true/false, "grid_size": 25}
        if "type" in d:
            bg_type = str(d["type"])
        elif d.get("grid", False):
            bg_type = "grid"
        else:
            bg_type = "blank"

        return cls(
            bg_type=bg_type,
            size=float(d.get("size") or d.get("grid_size") or 25.0),
            color=str(d.get("color") or "#DCE8EE"),
            fill_color=str(d.get("fill_color") or "#FAFCFF"),
            subdivisions=int(d.get("subdivisions", 5)),
            show_axes=bool(d.get("show_axes", True)),
            show_grid_lines=bool(d.get("show_grid_lines", True)),
            show_axis_labels=bool(d.get("show_axis_labels", True)),
        )


@dataclass
class WhiteboardPage:
    """A single whiteboard page containing layered objects and independent background."""

    id: str = field(default_factory=generate_id)
    name: str = "Pagina 1"
    background: PageBackground = field(default_factory=PageBackground)
    objects: list[WhiteboardObject] = field(default_factory=list)
    viewport_state: dict[str, Any] = field(default_factory=dict)

    def add_object(self, obj: WhiteboardObject) -> WhiteboardObject:
        """Add an object and assign it the highest z_index."""
        max_z = max((o.z_index for o in self.objects), default=0)
        obj.z_index = max_z + 1
        self.objects.append(obj)
        return obj

    def remove_object(self, obj_id: str) -> WhiteboardObject | None:
        """Remove and return object with obj_id, or None if not found."""
        for i, o in enumerate(self.objects):
            if o.id == obj_id:
                return self.objects.pop(i)
        return None

    def get_object(self, obj_id: str) -> WhiteboardObject | None:
        """Find object by ID."""
        return next((o for o in self.objects if o.id == obj_id), None)

    def bring_to_front(self, obj_id: str) -> None:
        """Move object to top of rendering stack."""
        obj = self.remove_object(obj_id)
        if obj:
            max_z = max((o.z_index for o in self.objects), default=0)
            obj.z_index = max_z + 1
            self.objects.append(obj)

    def send_to_back(self, obj_id: str) -> None:
        """Move object to bottom of rendering stack."""
        obj = self.remove_object(obj_id)
        if obj:
            min_z = min((o.z_index for o in self.objects), default=0)
            obj.z_index = min_z - 1
            self.objects.insert(0, obj)

    def bring_forward(self, obj_id: str) -> None:
        """Swap object with the one immediately above it in the stack."""
        for i in range(len(self.objects) - 1):
            if self.objects[i].id == obj_id:
                self.objects[i], self.objects[i + 1] = self.objects[i + 1], self.objects[i]
                break

    def send_backward(self, obj_id: str) -> None:
        """Swap object with the one immediately below it in the stack."""
        for i in range(1, len(self.objects)):
            if self.objects[i].id == obj_id:
                self.objects[i], self.objects[i - 1] = self.objects[i - 1], self.objects[i]
                break

    def duplicate_object(self, obj_id: str, offset: tuple[float, float] = (15.0, 15.0)) -> WhiteboardObject | None:
        """Clone an object with a new ID, slightly offset, and add to page."""
        orig = self.get_object(obj_id)
        if not orig:
            return None
        clone_dict = orig.to_dict()
        clone_dict["id"] = generate_id()
        clone = create_object_from_dict(clone_dict)
        clone.translate(offset[0], offset[1])
        return self.add_object(clone)

    def clear_objects(self) -> None:
        """Remove all objects from this page."""
        self.objects.clear()

    def bounds(self) -> tuple[float, float, float, float]:
        """Overall bounding box of all objects on this page."""
        if not self.objects:
            return 0.0, 0.0, 0.0, 0.0
        b_list = [o.bounds() for o in self.objects if o.visible]
        if not b_list:
            return 0.0, 0.0, 0.0, 0.0
        min_x = min(b[0] for b in b_list)
        min_y = min(b[1] for b in b_list)
        max_x = max(b[2] for b in b_list)
        max_y = max(b[3] for b in b_list)
        return min_x, min_y, max_x, max_y

    def set_viewport_state(self, state: dict[str, Any] | None) -> None:
        """Store a serializable viewport snapshot ({zoom, offset_x, offset_y, ...})."""
        if isinstance(state, dict) and state:
            self.viewport_state = dict(state)
        else:
            self.viewport_state = {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "background": self.background.to_dict(),
            "objects": [o.to_dict() for o in self.objects],
            "viewport": dict(self.viewport_state),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> WhiteboardPage:
        page_id = str(d.get("id") or generate_id())
        name = str(d.get("name") or "Pagina")

        if "background" in d and isinstance(d["background"], dict):
            bg = PageBackground.from_dict(d["background"])
        else:
            bg = PageBackground.from_dict(d)

        raw_objects = d.get("objects", [])
        objects = []
        for o_dict in raw_objects:
            if isinstance(o_dict, dict):
                try:
                    objects.append(create_object_from_dict(o_dict))
                except Exception:
                    # Robust against malformed objects
                    pass

        viewport_state: dict[str, Any] = {}
        raw_viewport = d.get("viewport")
        if isinstance(raw_viewport, dict):
            viewport_state = dict(raw_viewport)

        return cls(
            id=page_id,
            name=name,
            background=bg,
            objects=objects,
            viewport_state=viewport_state,
        )


@dataclass
class WhiteboardDocument:
    """Root multi-page document model with complete metadata and lifecycle operations."""

    id: str = field(default_factory=generate_id)
    title: str = "Naamloos whiteboard"
    format: str = DOCUMENT_FORMAT
    version: int = CURRENT_FORMAT_VERSION
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)
    author: str = "Marwana20"
    pages: list[WhiteboardPage] = field(default_factory=lambda: [WhiteboardPage()])
    active_page_index: int = 0

    def current_page(self) -> WhiteboardPage:
        """Return the currently active WhiteboardPage."""
        if not self.pages:
            self.pages.append(WhiteboardPage())
        idx = max(0, min(self.active_page_index, len(self.pages) - 1))
        self.active_page_index = idx
        return self.pages[idx]

    @property
    def active_page(self) -> WhiteboardPage:
        """Property alias for current_page() — the currently active page.

        Provides a clean, Pythonic API consistent with ``active_page_index``.
        Equivalent to ``current_page()`` but accessible as an attribute.
        """
        return self.current_page()

    def get_page(self, page_id: str) -> WhiteboardPage | None:
        """Find and return a page by its unique ID, or None if not found."""
        for p in self.pages:
            if p.id == page_id:
                return p
        return None

    def add_page(self, name: str | None = None, background: PageBackground | None = None) -> WhiteboardPage:
        """Add a new page and set it as active."""
        num = len(self.pages) + 1
        page_name = name or f"Pagina {num}"
        bg = background or copy.deepcopy(self.current_page().background)
        new_p = WhiteboardPage(name=page_name, background=bg)
        self.pages.append(new_p)
        self.active_page_index = len(self.pages) - 1
        self.updated_at = _now_iso()
        return new_p

    def remove_page(self, page_index_or_id: int | str) -> WhiteboardPage | None:
        """Remove page by index (int) or by ID (str). Guarantees at least one page remains."""
        if len(self.pages) <= 1:
            return None

        if isinstance(page_index_or_id, str):
            # Look up by ID
            for idx, p in enumerate(self.pages):
                if p.id == page_index_or_id:
                    page_index_or_id = idx
                    break
            else:
                return None

        page_index = page_index_or_id
        if not (0 <= page_index < len(self.pages)):
            return None
        removed = self.pages.pop(page_index)
        if self.active_page_index >= len(self.pages):
            self.active_page_index = len(self.pages) - 1
        self.updated_at = _now_iso()
        return removed

    def duplicate_page(self, page_index: int) -> WhiteboardPage | None:
        """Clone page at page_index with new IDs for page and objects."""
        if not (0 <= page_index < len(self.pages)):
            return None
        orig = self.pages[page_index]
        p_dict = orig.to_dict()
        p_dict["id"] = generate_id()
        p_dict["name"] = f"{orig.name} (kopie)"
        for o in p_dict.get("objects", []):
            o["id"] = generate_id()
        clone = WhiteboardPage.from_dict(p_dict)
        self.pages.insert(page_index + 1, clone)
        self.active_page_index = page_index + 1
        self.updated_at = _now_iso()
        return clone

    def move_page(self, from_index: int, to_index: int) -> None:
        """Reorder pages by moving page at from_index to to_index."""
        if not (0 <= from_index < len(self.pages)) or not (0 <= to_index < len(self.pages)):
            return
        if from_index == to_index:
            return
        current_page_obj = self.current_page()
        page = self.pages.pop(from_index)
        self.pages.insert(to_index, page)
        self.active_page_index = self.pages.index(current_page_obj)
        self.updated_at = _now_iso()

    def set_active_page(self, index: int) -> None:
        """Switch active page by index."""
        if 0 <= index < len(self.pages):
            self.active_page_index = index

    def get_page_by_id(self, page_id: str) -> WhiteboardPage | None:
        """Find page by UUID."""
        return next((p for p in self.pages if p.id == page_id), None)

    def to_dict(self) -> dict[str, Any]:
        """Serialize full document to clean dictionary."""
        return {
            "format": self.format,
            "version": self.version,
            "id": self.id,
            "metadata": {
                "title": self.title,
                "author": self.author,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
            },
            "active_page_index": self.active_page_index,
            "pages": [p.to_dict() for p in self.pages],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> WhiteboardDocument:
        """Deserialize document supporting both modern v4 and legacy v1-v3 formats."""
        doc_id = str(d.get("id") or generate_id())
        version = int(d.get("version", CURRENT_FORMAT_VERSION))

        # Extract metadata
        meta = d.get("metadata", {})
        title = str(meta.get("title") or d.get("title") or "Naamloos whiteboard")
        author = str(meta.get("author") or d.get("author") or "Marwana20")
        created_at = str(meta.get("created_at") or d.get("created_at") or _now_iso())
        updated_at = str(meta.get("updated_at") or d.get("updated_at") or _now_iso())

        active_page_idx = int(d.get("active_page_index", d.get("page", 0)))

        # Parse pages
        raw_pages = d.get("pages", [])
        pages = []
        if raw_pages and isinstance(raw_pages, list):
            for p_dict in raw_pages:
                if isinstance(p_dict, dict):
                    pages.append(WhiteboardPage.from_dict(p_dict))
        elif "objects" in d and isinstance(d["objects"], list):
            # Legacy v1 flat document format
            p = WhiteboardPage(name="Pagina 1")
            for o_dict in d["objects"]:
                if isinstance(o_dict, dict):
                    try:
                        p.add_object(create_object_from_dict(o_dict))
                    except Exception:
                        pass
            pages.append(p)

        if not pages:
            pages.append(WhiteboardPage())

        return cls(
            id=doc_id,
            title=title,
            format=DOCUMENT_FORMAT,
            version=version,
            created_at=created_at,
            updated_at=updated_at,
            author=author,
            pages=pages,
            active_page_index=max(0, min(active_page_idx, len(pages) - 1)),
        )
