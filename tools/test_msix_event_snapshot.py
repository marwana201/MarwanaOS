"""MS-06bc — tests for the inbox-only Windows Event Log snapshot tool."""
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import msix_event_snapshot as snap  # noqa: E402

_NS = "http://schemas.microsoft.com/win/2004/08/events/event"


def _event_xml(provider="Display", eid="4101", level="2",
               system_time="2026-12-21T09:00:00.000Z",
               message="tdr happened"):
    return (
        f'<Event xmlns="{_NS}"><System>'
        f'<Provider Name="{provider}"/><EventID>{eid}</EventID>'
        f'<Level>{level}</Level>'
        f'<TimeCreated SystemTime="{system_time}"/>'
        f'</System><EventData><Data Name="d">{message}</Data></EventData></Event>'
    )


def _proc(stdout="", returncode=0, stderr=""):
    return mock.Mock(returncode=returncode, stdout=stdout, stderr=stderr)


def _run_main(argv):
    old = sys.argv
    sys.argv = ["msix_event_snapshot.py"] + argv
    try:
        return snap.main()
    finally:
        sys.argv = old


class TestWevtutilParsing(unittest.TestCase):
    def test_xml_events_parsed_and_filtered(self):
        xml = ("<Events>" +
               _event_xml(provider="Display", eid="4101") +
               _event_xml(provider="Application Hang", eid="1002") +
               _event_xml(provider="Service Control Manager", eid="7034") +
               _event_xml(provider="Microsoft-Windows-Kernel-Power",
                          eid="12") +
               _event_xml(provider="SomeRandomProvider", eid="9999") +
               "</Events>")
        with mock.patch.object(snap.subprocess, "run",
                               return_value=_proc(xml)):
            events = snap._wevtutil_events("System", 30, 200)
        self.assertEqual(len(events), 5)
        kept = [e for e in events if snap._is_relevant(e)]
        self.assertEqual(len(kept), 3)

    def test_event_fields(self):
        xml = "<Events>" + _event_xml(provider="Display", eid="4101",
                                      message="boom") + "</Events>"
        with mock.patch.object(snap.subprocess, "run",
                               return_value=_proc(xml)):
            events = snap._wevtutil_events("System", 30, 200)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev["provider"], "Display")
        self.assertEqual(ev["id"], 4101)
        self.assertEqual(ev["time"], "2026-12-21T09:00:00.000Z")
        self.assertIn("boom", ev["message"])

    def test_empty_result(self):
        with mock.patch.object(snap.subprocess, "run",
                               return_value=_proc("")):
            self.assertEqual(snap._wevtutil_events("System", 30, 200), [])

    def test_nonzero_exit_raises(self):
        with mock.patch.object(snap.subprocess, "run",
                               return_value=_proc("", 1,
                                                  "access denied")):
            with self.assertRaises(RuntimeError):
                snap._wevtutil_events("System", 30, 200)

    def test_invalid_xml_raises(self):
        # Malformed markup still fails parsing even after root-wrapping.
        with mock.patch.object(snap.subprocess, "run",
                               return_value=_proc("<Event")):
            with self.assertRaises(ET.ParseError):
                snap._wevtutil_events("System", 30, 200)

    def test_non_xml_text_yields_no_events(self):
        # Plain-text garbage parses as empty element content — zero
        # events, no crash (defensive best-effort behaviour).
        with mock.patch.object(snap.subprocess, "run",
                               return_value=_proc("not xml")):
            self.assertEqual(snap._wevtutil_events("System", 30, 200),
                             [])


class TestCollect(unittest.TestCase):
    def test_collect_structure_and_status(self):
        def fake_run(cmd, **kw):
            log = cmd[2]
            if log == "System":
                return _proc("<Events>" +
                             _event_xml(provider="Display") +
                             "</Events>")
            return _proc("<Events></Events>")

        with mock.patch.object(snap.subprocess, "run",
                               side_effect=fake_run):
            report = snap.collect("post", 30)
        self.assertEqual(report["phase"], "post")
        self.assertIn("System", report["logs"])
        self.assertIn("Application", report["logs"])
        self.assertEqual(report["logs"]["System"]["status"], "ok")
        self.assertEqual(len(report["logs"]["System"]["events"]), 1)
        self.assertEqual(report["logs"]["Application"]["events"], [])
        self.assertEqual(report["errors"], [])

    def test_access_denied_recorded_not_raised(self):
        def fake_run(cmd, **kw):
            return _proc("", 5, "Access is denied.")

        with mock.patch.object(snap.subprocess, "run",
                               side_effect=fake_run):
            report = snap.collect("pre", 30)
        for log in ("System", "Application"):
            self.assertEqual(report["logs"][log]["status"], "error")
            self.assertIn("denied", report["logs"][log]["error"])
        self.assertEqual(len(report["errors"]), 2)
        json.dumps(report)  # must remain serializable

    def test_message_truncation(self):
        row = snap._compact({"provider": "Display", "id": 4101,
                             "time": "t", "level": "2",
                             "message": "x" * 2000})
        self.assertLessEqual(len(row["message"]), snap._MESSAGE_MAX)


class TestMain(unittest.TestCase):
    def test_main_writes_file_and_exits_zero(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "snap.json"
            with mock.patch.object(snap.subprocess, "run",
                                   return_value=_proc("<Events/>")):
                rc = _run_main(["--phase", "pre", "--out", str(out),
                                "--within-minutes", "5"])
            self.assertEqual(rc, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["phase"], "pre")
            self.assertEqual(data["within_minutes"], 5)
            self.assertEqual(set(data["logs"]), {"System", "Application"})


if __name__ == "__main__":
    unittest.main()
