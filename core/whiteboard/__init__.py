"""MarwanaOS Whiteboard 1.0 Document Engine and Object Model package."""
from __future__ import annotations

from core.whiteboard.document import (
    DOCUMENT_FORMAT,
    CURRENT_FORMAT_VERSION,
    PageBackground,
    WhiteboardDocument,
    WhiteboardPage,
)
from core.whiteboard.models import (
    EllipseObject,
    GeometryObject,
    LineObject,
    MathFormulaObject,
    PointObject,
    PolygonObject,
    RectangleObject,
    StrokeObject,
    TextObject,
    WhiteboardObject,
    create_object_from_dict,
    generate_id,
)
from core.whiteboard.selection import (
    HandleType,
    SelectionHandle,
    SelectionManager,
)
from core.whiteboard.viewport import ViewportController
from core.whiteboard.render_cache import RenderCache
from core.whiteboard.background_renderer import BackgroundRenderer
from core.whiteboard.renderer import CanvasRenderer, MockCanvas
from core.whiteboard.persistence import DocumentStatus, WhiteboardPersistence
from core.whiteboard.history import (
    AddObjectCommand,
    AddPageCommand,
    ChangeBackgroundCommand,
    ChangePropertiesCommand,
    Command,
    CompositeCommand,
    RemoveObjectCommand,
    RemoveObjectsCommand,
    RemovePageCommand,
    ReorderPagesCommand,
    TransformObjectsCommand,
    WhiteboardHistory,
)

__all__ = [
    "DOCUMENT_FORMAT",
    "CURRENT_FORMAT_VERSION",
    "WhiteboardDocument",
    "WhiteboardPage",
    "PageBackground",
    "SelectionManager",
    "SelectionHandle",
    "HandleType",
    "ViewportController",
    "RenderCache",
    "BackgroundRenderer",
    "CanvasRenderer",
    "MockCanvas",
    "DocumentStatus",
    "WhiteboardPersistence",
    "WhiteboardHistory",
    "Command",
    "AddObjectCommand",
    "RemoveObjectCommand",
    "RemoveObjectsCommand",
    "TransformObjectsCommand",
    "ChangePropertiesCommand",
    "AddPageCommand",
    "RemovePageCommand",
    "ReorderPagesCommand",
    "ChangeBackgroundCommand",
    "CompositeCommand",
    "WhiteboardObject",
    "StrokeObject",
    "LineObject",
    "RectangleObject",
    "EllipseObject",
    "PolygonObject",
    "PointObject",
    "GeometryObject",
    "TextObject",
    "MathFormulaObject",
    "create_object_from_dict",
    "generate_id",
]
