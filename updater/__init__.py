"""Safe, modular foundation for future MarwanaOS releases.

This package intentionally does not update a live installation from the GUI.
"""

from .update_checker import UpdateChecker, UpdateResult

__all__ = ("UpdateChecker", "UpdateResult")
