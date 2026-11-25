"""MarwanaOS Whiteboard 1.0 — History Engine (Undo / Redo).

Provides a high-performance command-based undo/redo architecture.
Commands store isolated delta-states rather than full document copies, ensuring
negligible memory overhead even on documents with thousands of objects.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
import copy
from typing import Any

from core.whiteboard.document import PageBackground, WhiteboardDocument, WhiteboardPage
from core.whiteboard.models import WhiteboardObject, create_object_from_dict


# -----------------------------------------------------------------------------
# Base Command Interface
# -----------------------------------------------------------------------------

class Command(ABC):
    """Abstract base class for all reversible whiteboard actions."""

    description: str = "Actie"

    @abstractmethod
    def execute(self, document: WhiteboardDocument) -> None:
        """Apply the command to the document."""
        pass

    @abstractmethod
    def undo(self, document: WhiteboardDocument) -> None:
        """Revert the command's effect on the document."""
        pass

    def redo(self, document: WhiteboardDocument) -> None:
        """Re-apply the command (defaults to execute)."""
        self.execute(document)


# -----------------------------------------------------------------------------
# Concrete Commands
# -----------------------------------------------------------------------------

class AddObjectCommand(Command):
    """Adds a single object to a page."""

    def __init__(self, page_id: str, obj: WhiteboardObject, description: str = "Object toevoegen") -> None:
        self.page_id = page_id
        self.obj = obj
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page and self.obj not in page.objects:
            page.add_object(self.obj)

    def undo(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            page.remove_object(self.obj.id)


class AddObjectsCommand(Command):
    """Adds multiple objects to a page as a single undoable step."""

    def __init__(
        self,
        page_id: str,
        objects: list[WhiteboardObject],
        description: str = "Objecten toevoegen",
    ) -> None:
        self.page_id = page_id
        self.objects = list(objects)
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            for obj in self.objects:
                if obj not in page.objects:
                    page.add_object(obj)

    def undo(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            ids = {o.id for o in self.objects}
            page.objects = [o for o in page.objects if o.id not in ids]


class RemoveObjectCommand(Command):
    """Removes a single object from a page, remembering its original position."""

    def __init__(self, page_id: str, obj: WhiteboardObject, index: int, description: str = "Object verwijderen") -> None:
        self.page_id = page_id
        self.obj = obj
        self.index = index
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            page.remove_object(self.obj.id)

    def undo(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            idx = max(0, min(self.index, len(page.objects)))
            page.objects.insert(idx, self.obj)


class RemoveObjectsCommand(Command):
    """Removes multiple objects in a single reversible step."""

    def __init__(
        self,
        page_id: str,
        items: list[tuple[WhiteboardObject, int]],
        description: str = "Meerdere objecten verwijderen",
    ) -> None:
        self.page_id = page_id
        self.items = items  # list of (object, original_index)
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            to_remove = {obj.id for obj, _ in self.items}
            page.objects = [o for o in page.objects if o.id not in to_remove]

    def undo(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            # Reinsert in ascending order of original index
            for obj, idx in sorted(self.items, key=lambda x: x[1]):
                insert_pos = max(0, min(idx, len(page.objects)))
                page.objects.insert(insert_pos, obj)


class TransformObjectsCommand(Command):
    """Reversible geometric transformation (move, scale, rotate) on one or more objects.

    Stores ONLY before and after state dictionaries for the modified objects,
    preventing any deep copying of the full document or unselected objects.
    """

    def __init__(
        self,
        page_id: str,
        before_states: list[tuple[str, dict[str, Any]]],
        after_states: list[tuple[str, dict[str, Any]]],
        description: str = "Objecten transformeren",
    ) -> None:
        self.page_id = page_id
        self.before_states = before_states  # [(obj_id, state_dict), ...]
        self.after_states = after_states
        self.description = description

    def _apply_states(self, page: WhiteboardPage, states: list[tuple[str, dict[str, Any]]]) -> None:
        obj_map = {o.id: o for o in page.objects}
        for obj_id, state in states:
            if obj_id in obj_map:
                target_obj = obj_map[obj_id]
                # Re-apply attributes from state dict
                for k, v in state.items():
                    if hasattr(target_obj, k):
                        setattr(target_obj, k, copy.deepcopy(v))

    def execute(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            self._apply_states(page, self.after_states)

    def undo(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            self._apply_states(page, self.before_states)


class ChangePropertiesCommand(Command):
    """Reversible modification of visual styling (colors, stroke width, fonts, etc.)."""

    def __init__(
        self,
        page_id: str,
        before_states: list[tuple[str, dict[str, Any]]],
        after_states: list[tuple[str, dict[str, Any]]],
        description: str = "Eigenschappen wijzigen",
    ) -> None:
        self.page_id = page_id
        self.before_states = before_states
        self.after_states = after_states
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            obj_map = {o.id: o for o in page.objects}
            for obj_id, state in self.after_states:
                if obj_id in obj_map:
                    for k, v in state.items():
                        if hasattr(obj_map[obj_id], k):
                            setattr(obj_map[obj_id], k, copy.deepcopy(v))

    def undo(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            obj_map = {o.id: o for o in page.objects}
            for obj_id, state in self.before_states:
                if obj_id in obj_map:
                    for k, v in state.items():
                        if hasattr(obj_map[obj_id], k):
                            setattr(obj_map[obj_id], k, copy.deepcopy(v))


class AddPageCommand(Command):
    """Adds a new page at a specific index."""

    def __init__(self, page: WhiteboardPage, index: int, description: str = "Pagina toevoegen") -> None:
        self.page = page
        self.index = index
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        idx = max(0, min(self.index, len(document.pages)))
        document.pages.insert(idx, self.page)
        document.active_page_index = idx

    def undo(self, document: WhiteboardDocument) -> None:
        if self.page in document.pages:
            document.remove_page(self.page.id)


class RemovePageCommand(Command):
    """Removes a page, preserving it for undo."""

    def __init__(self, page: WhiteboardPage, index: int, description: str = "Pagina verwijderen") -> None:
        self.page = page
        self.index = index
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        document.remove_page(self.page.id)

    def undo(self, document: WhiteboardDocument) -> None:
        idx = max(0, min(self.index, len(document.pages)))
        document.pages.insert(idx, self.page)
        document.active_page_index = idx


class ReorderPagesCommand(Command):
    """Reorders document pages."""

    def __init__(self, old_order_ids: list[str], new_order_ids: list[str], description: str = "Pagina's herordenen") -> None:
        self.old_order_ids = old_order_ids
        self.new_order_ids = new_order_ids
        self.description = description

    def _apply_order(self, document: WhiteboardDocument, order_ids: list[str]) -> None:
        page_map = {p.id: p for p in document.pages}
        reordered = [page_map[p_id] for p_id in order_ids if p_id in page_map]
        for p in document.pages:
            if p.id not in order_ids:
                reordered.append(p)
        document.pages = reordered

    def execute(self, document: WhiteboardDocument) -> None:
        self._apply_order(document, self.new_order_ids)

    def undo(self, document: WhiteboardDocument) -> None:
        self._apply_order(document, self.old_order_ids)


class ChangeBackgroundCommand(Command):
    """Changes the background configuration of a page."""

    def __init__(
        self,
        page_id: str,
        old_bg: PageBackground,
        new_bg: PageBackground,
        description: str = "Achtergrond wijzigen",
    ) -> None:
        self.page_id = page_id
        self.old_bg = copy.deepcopy(old_bg)
        self.new_bg = copy.deepcopy(new_bg)
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            page.background = copy.deepcopy(self.new_bg)

    def undo(self, document: WhiteboardDocument) -> None:
        page = document.get_page(self.page_id)
        if page:
            page.background = copy.deepcopy(self.old_bg)


class CompositeCommand(Command):
    """Bundles multiple atomic sub-commands into a single logical undo/redo step."""

    def __init__(self, commands: list[Command], description: str = "Gecombineerde actie") -> None:
        self.commands = list(commands)
        self.description = description

    def execute(self, document: WhiteboardDocument) -> None:
        for cmd in self.commands:
            cmd.execute(document)

    def undo(self, document: WhiteboardDocument) -> None:
        # Undo in reverse order
        for cmd in reversed(self.commands):
            cmd.undo(document)

    def redo(self, document: WhiteboardDocument) -> None:
        for cmd in self.commands:
            cmd.redo(document)


# -----------------------------------------------------------------------------
# History Engine
# -----------------------------------------------------------------------------

class WhiteboardHistory:
    """Manages undo/redo stacks and document dirty-state tracking."""

    def __init__(self, max_depth: int = 50) -> None:
        self.max_depth = max_depth
        self.undo_stack: list[Command] = []
        self.redo_stack: list[Command] = []
        self._step_counter: int = 0
        self._saved_step: int = 0
        self._mutation_version: int = 0

    @property
    def can_undo(self) -> bool:
        return len(self.undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        return len(self.redo_stack) > 0

    @property
    def undo_description(self) -> str | None:
        return self.undo_stack[-1].description if self.undo_stack else None

    @property
    def redo_description(self) -> str | None:
        return self.redo_stack[-1].description if self.redo_stack else None

    @property
    def step_count(self) -> int:
        """Monotonic counter of executed history steps (read-only, for change detection)."""
        return self._step_counter

    @property
    def mutation_version(self) -> int:
        """Monotone mutation counter: increments on EVERY execute/record/undo/redo/clear.

        Unlike ``step_count`` this never decreases and is never reused, so
        execute→undo→execute always yields distinct values even though the
        step counter returns to a previously seen number.
        """
        return self._mutation_version

    @property
    def is_dirty(self) -> bool:
        """True if the document has unsaved modifications."""
        return self._step_counter != self._saved_step

    def mark_saved(self) -> None:
        """Record the current history point as saved."""
        self._saved_step = self._step_counter

    def execute(self, command: Command, document: WhiteboardDocument) -> None:
        """Execute a command, add it to undo stack, and invalidate redo future."""
        command.execute(document)
        self.undo_stack.append(command)
        self.redo_stack.clear()
        self._step_counter += 1
        self._mutation_version += 1

        # Enforce maximum depth
        if len(self.undo_stack) > self.max_depth:
            self.undo_stack.pop(0)

    def record(self, command: Command) -> None:
        """Record an already-executed command into the history."""
        self.undo_stack.append(command)
        self.redo_stack.clear()
        self._step_counter += 1
        self._mutation_version += 1
        if len(self.undo_stack) > self.max_depth:
            self.undo_stack.pop(0)

    def undo(self, document: WhiteboardDocument) -> Command | None:
        """Undo the most recent action."""
        if not self.undo_stack:
            return None
        cmd = self.undo_stack.pop()
        cmd.undo(document)
        self.redo_stack.append(cmd)
        self._step_counter -= 1
        self._mutation_version += 1
        return cmd

    def redo(self, document: WhiteboardDocument) -> Command | None:
        """Redo the previously undone action."""
        if not self.redo_stack:
            return None
        cmd = self.redo_stack.pop()
        cmd.redo(document)
        self.undo_stack.append(cmd)
        self._step_counter += 1
        self._mutation_version += 1
        return cmd

    def clear(self) -> None:
        """Reset history stacks."""
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._step_counter = 0
        self._saved_step = 0
        self._mutation_version += 1
