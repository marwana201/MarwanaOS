"""Standard Application Contract for MarwanaOS.
Provides a unified interface and lifecycle management for MarwanaOS applications:
- Clean registration and naming
- Automatic Event Bus subscription tracking and cleanup on window close
- Shared services access (storage, event bus, logger)
- Decoupled data exchange without hard Python imports
"""

from __future__ import annotations

from typing import Any, Callable

from core.event_bus import Event, EventHandler, Subscription, event_bus
from core.logger import get_logger


class AppContract:
    """Standard mixin / adapter for MarwanaOS applications to interface with system services."""

    def __init__(self, app_id: str, window: Any | None = None) -> None:
        self.app_id = app_id
        self.window = window
        self.logger = get_logger(f"App.{app_id}")
        self._subscriptions: list[Subscription] = []

        if self.window is not None:
            self._bind_lifecycle_cleanup()

    def _bind_lifecycle_cleanup(self) -> None:
        """Bind window destroy event to automatically unsubscribe all app listeners."""
        try:
            # Tkinter window destroy protocol
            self.window.bind("<Destroy>", self._on_window_destroyed, add="+")
        except Exception as err:
            self.logger.debug("Could not bind <Destroy> lifecycle: %s", err)

    def _on_window_destroyed(self, event: Any) -> None:
        # Check if it was the top-level window destroyed
        if event.widget == self.window:
            self.cleanup()

    def subscribe(self, event_name: str, handler: EventHandler, on_gui_thread: bool = True) -> Subscription:
        """Subscribe to an event, tracking the subscription for automatic teardown on app exit."""
        sub = event_bus.subscribe(event_name, handler, on_gui_thread=on_gui_thread)
        self._subscriptions.append(sub)
        return sub

    def publish(self, event_name: str, data: dict[str, Any] | None = None) -> Event:
        """Publish an event with this application's ID attached as publisher."""
        return event_bus.publish(event_name, data=data, publisher=self.app_id)

    def publish_async(self, event_name: str, data: dict[str, Any] | None = None) -> None:
        """Asynchronously publish an event from this application."""
        event_bus.publish_async(event_name, data=data, publisher=self.app_id)

    def cleanup(self) -> None:
        """Unsubscribe all tracked subscriptions and release resources."""
        for sub in self._subscriptions:
            event_bus.unsubscribe(sub)
        self._subscriptions.clear()
        self.logger.debug("AppContract for %s cleaned up all subscriptions.", self.app_id)
