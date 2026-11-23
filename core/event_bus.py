"""Central Event Bus and Publish/Subscribe Broker for MarwanaOS.
Provides thread-safe asynchronous and synchronous event dispatching,
Tkinter GUI-thread dispatching, event filtering, subscriber lifecycle management,
and loop/recursion protection.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import queue
import threading
import time
from typing import Any, Callable
from uuid import uuid4

from core.logger import get_logger

logger = get_logger("EventBus")


@dataclass(frozen=True)
class Event:
    """Standardized event packet."""
    name: str
    data: dict[str, Any] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: uuid4().hex)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    publisher: str = "system"


# Type alias for event callbacks
EventHandler = Callable[[Event], None]


@dataclass
class Subscription:
    """Handle returned upon subscribing, used to unsubscribe safely."""
    event_name: str
    handler: EventHandler
    subscription_id: str = field(default_factory=lambda: uuid4().hex)
    on_gui_thread: bool = False
    active: bool = True


class EventBus:
    """Thread-safe Central Event Bus with Tkinter main-thread dispatching."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Subscription]] = {}
        self._lock = threading.RLock()
        self._gui_root: Any = None
        self._dispatching_threads: set[int] = set()
        self._max_recursion_depth = 10
        self._local_thread_depth = threading.local()

    def set_gui_root(self, root: Any) -> None:
        """Register the Tkinter root window for GUI-thread dispatching."""
        with self._lock:
            self._gui_root = root

    def subscribe(
        self,
        event_name: str,
        handler: EventHandler,
        on_gui_thread: bool = False,
    ) -> Subscription:
        """Subscribe a callback to a specific event or wildcard '*'.
        
        Args:
            event_name: Dot-notated topic name (e.g. 'document.saved' or '*')
            handler: Callable accepting an `Event` instance.
            on_gui_thread: If True and GUI root is registered, invokes handler via root.after().
        """
        with self._lock:
            subs = self._subscribers.setdefault(event_name, [])
            # Prevent duplicate handler subscriptions
            for s in subs:
                if s.handler == handler and s.active:
                    return s

            sub = Subscription(
                event_name=event_name,
                handler=handler,
                on_gui_thread=on_gui_thread,
            )
            subs.append(sub)
            logger.debug("Subscription registered: %s -> %s (gui=%s)", event_name, handler, on_gui_thread)
            return sub

    def unsubscribe(self, subscription: Subscription | None) -> bool:
        """Unsubscribe using the Subscription handle."""
        if subscription is None:
            return False

        with self._lock:
            subscription.active = False
            subs = self._subscribers.get(subscription.event_name, [])
            if subscription in subs:
                subs.remove(subscription)
                logger.debug("Unsubscribed: %s", subscription.event_name)
                return True
            # Also check wildcard list
            wild_subs = self._subscribers.get("*", [])
            if subscription in wild_subs:
                wild_subs.remove(subscription)
                return True
        return False

    def unsubscribe_handler(self, handler: EventHandler) -> int:
        """Remove all active subscriptions for a given handler callable."""
        removed_count = 0
        with self._lock:
            for event_name, subs in list(self._subscribers.items()):
                for sub in list(subs):
                    if sub.handler == handler:
                        sub.active = False
                        subs.remove(sub)
                        removed_count += 1
        return removed_count

    def publish(
        self,
        event_or_name: str | Event,
        data: dict[str, Any] | None = None,
        publisher: str = "system",
    ) -> Event:
        """Publish an event to all matching subscribers synchronously.
        If a subscriber requires the GUI thread, it is scheduled via root.after().
        """
        # Recursion / infinite loop protection
        depth = getattr(self._local_thread_depth, "depth", 0)
        if depth >= self._max_recursion_depth:
            logger.warning("Event recursion limit reached (%d) for %s. Dropping.", depth, event_or_name)
            if isinstance(event_or_name, Event):
                return event_or_name
            return Event(name=event_or_name, data=data or {}, publisher=publisher)

        self._local_thread_depth.depth = depth + 1
        try:
            if isinstance(event_or_name, Event):
                event = event_or_name
            else:
                event = Event(
                    name=event_or_name,
                    data=data or {},
                    publisher=publisher,
                )

            logger.debug("Publishing event: %s from %s (data keys: %s)", event.name, event.publisher, list(event.data.keys()))

            with self._lock:
                # Gather matching subscriptions: exact topic + wildcard
                exact_subs = list(self._subscribers.get(event.name, []))
                wild_subs = list(self._subscribers.get("*", []))
                matched_subs = exact_subs + wild_subs

            for sub in matched_subs:
                if not sub.active:
                    continue
                self._dispatch_to_subscriber(sub, event)

            return event
        finally:
            self._local_thread_depth.depth = max(0, getattr(self._local_thread_depth, "depth", 1) - 1)

    def publish_async(
        self,
        event_or_name: str | Event,
        data: dict[str, Any] | None = None,
        publisher: str = "system",
    ) -> threading.Thread:
        """Publish event in a background worker thread."""
        t = threading.Thread(
            target=self.publish,
            args=(event_or_name, data, publisher),
            daemon=True,
        )
        t.start()
        return t

    def _dispatch_to_subscriber(self, sub: Subscription, event: Event) -> None:
        """Safely invoke subscriber handler, catching exceptions to protect other subscribers."""
        if sub.on_gui_thread and self._gui_root is not None:
            try:
                # Dispatch on Tkinter main thread
                self._gui_root.after(0, lambda: self._invoke_handler(sub, event))
                return
            except Exception as err:
                logger.warning("Failed to schedule GUI dispatch for %s: %s", sub.event_name, err)
                # Fall back to immediate execution
                self._invoke_handler(sub, event)
        else:
            self._invoke_handler(sub, event)

    def _invoke_handler(self, sub: Subscription, event: Event) -> None:
        if not sub.active:
            return
        try:
            sub.handler(event)
        except Exception as err:
            logger.error(
                "Error in subscriber %s for event %s: %s",
                sub.handler, event.name, err, exc_info=True
            )

    def clear(self) -> None:
        """Remove all subscriptions."""
        with self._lock:
            for subs in self._subscribers.values():
                for s in subs:
                    s.active = False
            self._subscribers.clear()


# Global singleton Event Bus instance
event_bus = EventBus()
