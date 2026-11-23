"""Unit tests for the MarwanaOS Central Event Bus and Application Contract."""

from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.app_contract import AppContract
from core.event_bus import Event, EventBus, event_bus
from core.event_catalog import DocumentEvents, NoteEvents, SystemEvents


class TestEventBus(unittest.TestCase):
    def setUp(self):
        self.bus = EventBus()

    def tearDown(self):
        self.bus.clear()

    def test_single_publisher_single_subscriber(self):
        received = []

        def on_event(ev: Event):
            received.append(ev)

        sub = self.bus.subscribe("test.topic", on_event)
        self.bus.publish("test.topic", data={"key": "val123"}, publisher="tester")

        self.assertEqual(len(received), 1)
        self.assertEqual(received[0].name, "test.topic")
        self.assertEqual(received[0].data["key"], "val123")
        self.assertEqual(received[0].publisher, "tester")

    def test_single_publisher_multiple_subscribers(self):
        counts = [0, 0]

        def sub_one(ev: Event):
            counts[0] += 1

        def sub_two(ev: Event):
            counts[1] += 1

        self.bus.subscribe("common.event", sub_one)
        self.bus.subscribe("common.event", sub_two)

        self.bus.publish("common.event")
        self.assertEqual(counts, [1, 1])

    def test_unsubscribe(self):
        received = []

        def on_event(ev: Event):
            received.append(ev)

        sub = self.bus.subscribe("test.unsub", on_event)
        self.bus.publish("test.unsub", data={"first": True})
        self.assertEqual(len(received), 1)

        # Unsubscribe
        self.assertTrue(self.bus.unsubscribe(sub))
        self.bus.publish("test.unsub", data={"second": True})
        # Should still be 1
        self.assertEqual(len(received), 1)

    def test_prevent_duplicate_subscriptions(self):
        calls = []

        def my_callback(ev: Event):
            calls.append(ev)

        sub1 = self.bus.subscribe("test.dup", my_callback)
        sub2 = self.bus.subscribe("test.dup", my_callback)
        self.assertIs(sub1, sub2)

        self.bus.publish("test.dup")
        self.assertEqual(len(calls), 1)

    def test_subscriber_exception_does_not_block_others(self):
        results = []

        def failing_subscriber(ev: Event):
            raise RuntimeError("Deliberate error in subscriber")

        def normal_subscriber(ev: Event):
            results.append("success")

        self.bus.subscribe("fault.tolerant", failing_subscriber)
        self.bus.subscribe("fault.tolerant", normal_subscriber)

        self.bus.publish("fault.tolerant")
        self.assertEqual(results, ["success"])

    def test_wildcard_subscription(self):
        wildcard_events = []

        def on_any(ev: Event):
            wildcard_events.append(ev.name)

        self.bus.subscribe("*", on_any)

        self.bus.publish("alpha.one")
        self.bus.publish("beta.two")

        self.assertEqual(wildcard_events, ["alpha.one", "beta.two"])

    def test_recursion_protection(self):
        call_depth = [0]

        def loopy_subscriber(ev: Event):
            call_depth[0] += 1
            self.bus.publish("recursive.loop")

        self.bus.subscribe("recursive.loop", loopy_subscriber)
        self.bus.publish("recursive.loop")

        # Must not exceed recursion limit (default 10)
        self.assertLessEqual(call_depth[0], 10)

    def test_async_publish(self):
        received = []
        done_evt = threading.Event()

        def on_async(ev: Event):
            received.append(ev)
            done_evt.set()

        self.bus.subscribe("async.topic", on_async)
        self.bus.publish_async("async.topic", data={"async": True})

        self.assertTrue(done_evt.wait(timeout=2.0))
        self.assertEqual(len(received), 1)
        self.assertTrue(received[0].data["async"])


class TestAppContract(unittest.TestCase):
    def tearDown(self):
        event_bus.clear()

    def test_app_contract_publish_and_cleanup(self):
        contract_notes = AppContract("notes")
        contract_search = AppContract("search_indexer")

        indexed_docs = []

        def on_doc_saved(ev: Event):
            indexed_docs.append(ev.data["title"])

        contract_search.subscribe(DocumentEvents.SAVED, on_doc_saved, on_gui_thread=False)

        # Notes saves document
        contract_notes.publish(DocumentEvents.SAVED, data={"doc_id": "1", "title": "My Note"})

        self.assertEqual(indexed_docs, ["My Note"])

        # Notes app closes, cleaning up
        contract_search.cleanup()
        contract_notes.publish(DocumentEvents.SAVED, data={"doc_id": "2", "title": "Second Note"})

        # Indexer should have received nothing more
        self.assertEqual(len(indexed_docs), 1)


if __name__ == "__main__":
    unittest.main()
