"""Tests for core.release_events — event model and bus."""

import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_events import (
    EventBus,
    EventType,
    NullEventSink,
    ReleaseEvent,
    event_to_dict_safe,
)


class CollectSink:
    def __init__(self):
        self.events = []

    def emit(self, event):
        self.events.append(event)


class TestEventModel(unittest.TestCase):
    def test_event_to_dict(self):
        e = ReleaseEvent(event_id="evt-1", workflow_id="wf", timestamp="t",
                         type=EventType.STAGE_STARTED, stage="config",
                         message="hi", metadata={"k": 1})
        d = e.to_dict()
        self.assertEqual(d["type"], "STAGE_STARTED")
        self.assertEqual(d["metadata"], {"k": 1})
        json.dumps(d)

    def test_event_ids_unique(self):
        bus = EventBus()
        e1 = bus.emit("wf", EventType.WORKFLOW_STARTED, "workflow", "a")
        e2 = bus.emit("wf", EventType.WORKFLOW_STARTED, "workflow", "b")
        self.assertNotEqual(e1.event_id, e2.event_id)

    def test_null_sink(self):
        NullEventSink().emit(ReleaseEvent("e", "w", "t", EventType.WORKFLOW_STARTED, "s", "m"))


class TestEventBus(unittest.TestCase):
    def test_emit_fans_out_to_sinks(self):
        sink = CollectSink()
        bus = EventBus([sink])
        bus.emit("wf", EventType.PREVIEW_READY, "preview", "ready")
        self.assertEqual(len(sink.events), 1)
        self.assertEqual(sink.events[0].type, EventType.PREVIEW_READY)

    def test_history_buffered(self):
        bus = EventBus(keep_history=10)
        for i in range(15):
            bus.emit("wf", EventType.STATE_CHANGED, "s", str(i))
        self.assertEqual(len(bus.history), 10)
        self.assertEqual(bus.history[-1].message, "14")

    def test_broken_sink_does_not_break_emit(self):
        class Bad:
            def emit(self, event):
                raise RuntimeError("sink exploded")
        bus = EventBus([Bad()])
        event = bus.emit("wf", EventType.WORKFLOW_STARTED, "w", "ok")
        self.assertIsNotNone(event)
        self.assertEqual(len(bus.history), 1)

    def test_add_sink_after_creation(self):
        sink = CollectSink()
        bus = EventBus()
        bus.add_sink(sink)
        bus.emit("wf", EventType.DRY_RUN_COMPLETED, "w", "done")
        self.assertEqual(len(sink.events), 1)

    def test_event_to_dict_safe_coerces_bad_metadata(self):
        e = ReleaseEvent("e", "w", "t", EventType.STATE_CHANGED, "s", "m",
                         metadata={"good": 1, "bad": object()})
        data = event_to_dict_safe(e)
        self.assertEqual(data["metadata"]["good"], 1)
        self.assertIsInstance(data["metadata"]["bad"], str)
        json.dumps(data)


class TestNoTkinterInCore(unittest.TestCase):
    def test_core_release_modules_do_not_import_tkinter(self):
        import re
        core = PROJECT_ROOT / "core"
        for path in core.glob("release_*.py"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"^\s*(import|from)\s+tkinter", path.name)
            self.assertNotIn("tkinter", text.lower().split("\n\n")[0])


if __name__ == "__main__":
    unittest.main()
