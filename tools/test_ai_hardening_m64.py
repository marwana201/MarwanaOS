"""M6-4 — remaining-hardening fault-injection & boundary tests.

Dekt de M6-4-bevindingen:
- Executor: _cancel_events-cleanup, _idem_done FIFO-evictie,
  request_cancel-bovengrens.
- ConfirmationBroker: pending/used-bounding, single-use,-binding.
- Lesworkflow: asynchrone plaatsing (non-blocking), cancel tijdens
  placing, dubbele confirm, sessie-wissel, executor-fout,
  timeout→eerlijke status.
- Whiteboard-fallback-IPC: les-request roundtrip, host-side rid-dedup,
  FIFO-evictie van _fallback_rids, onbekende rid → timeout.

Alles offline; geen pywebview, geen Ollama, geen echte GUI.
"""
import json
import os
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest  # noqa: E402

from _g46_helpers import (ToolExecutor, ToolRegistry, ToolRequest,  # noqa: E402
                          executor_with, make_tool)
from core.ai_tools.policy import ConfirmationBroker  # noqa: E402
from core import lesson_workflow as lw  # noqa: E402

REQ = ("Maak een complete wiskundeles over lineaire verbanden voor "
       "havo 2, ongeveer 50 minuten, met uitleg, voorbeelden, "
       "begeleide oefeningen en differentiatie.")


def _wait_for(pred, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return False


# ---------------------------------------------------------------------
# Executor-hardening
# ---------------------------------------------------------------------

class TestExecutorBoundaries:
    def test_cancel_event_cleaned_after_execute(self):
        ex = executor_with(make_tool())
        req = ToolRequest("test.echo", {})
        r = ex.execute(req)
        assert r.status == "completed"
        assert req.request_id not in ex._cancel_events

    def test_cancel_event_cleaned_after_timeout(self):
        def slow(**kw):
            time.sleep(1.5)
            return {}
        t = make_tool("test.slow", handler=slow)
        object.__setattr__(t, "timeout", 0.2)
        ex = executor_with(t)
        req = ToolRequest("test.slow", {})
        r = ex.execute(req)
        assert r.status == "timeout"
        assert req.request_id not in ex._cancel_events

    def test_request_cancel_map_bounded(self):
        ex = executor_with(make_tool())
        for i in range(300):
            ex.request_cancel(f"rid-{i}")
        assert len(ex._cancel_events) <= 257

    def test_idem_done_fifo_not_clear_all(self):
        calls = []
        t = make_tool(handler=lambda **kw: calls.append(1) or {"n": 1})
        ex = executor_with(t)
        # vul de cache: 512 entries + 1 nieuwe
        reqs = []
        for i in range(512):
            reqs.append(ToolRequest("test.echo", {},
                                    idempotency_key=f"k-{i}"))
            ex.execute(reqs[-1])
        assert len(ex._idem_done) == 512
        # oudste key moet FIFO-geëvict zijn, niet alles gewist
        req_new = ToolRequest("test.echo", {},
                              idempotency_key="k-new")
        ex.execute(req_new)
        assert "k-0" not in ex._idem_done       # oudste weg
        assert "k-new" in ex._idem_done         # nieuwe blijft
        assert len(ex._idem_done) == 512        # nog steeds begrensd
        # replay van een recente key werkt nog steeds (zelfde request)
        r = ex.execute(reqs[511])
        assert r.status == "completed"
        assert r.output.get("idempotent_replay") is True


class TestBrokerBounds:
    def _broker_req(self, rid):
        return ToolRequest("test.echo", {"x": 1}, request_id=rid)

    def _tool(self):
        return make_tool("test.echo", level=2)

    def test_pending_bounded(self):
        b = ConfirmationBroker()
        tool = self._tool()
        for i in range(300):
            b.request_confirmation(self._broker_req(f"r-{i}"), tool, "s")
        assert len(b._pending) <= 256
        # nieuwste token is er nog
        assert f"cfm-r-299" in b._pending
        # oudste is FIFO-geëvict
        assert "cfm-r-0" not in b._pending

    def test_used_bounded_fifo(self):
        b = ConfirmationBroker()
        tool = self._tool()
        for i in range(4100):
            tok = b.request_confirmation(self._broker_req(f"u-{i}"),
                                         tool, "s")
            assert b.resolve(tok, True) is True
        assert len(b._used) <= 4096
        # single-use blijft gelden voor recente tokens
        tok = b.request_confirmation(self._broker_req("u-last"), tool, "s")
        assert b.resolve(tok, True) is True
        assert b.resolve(tok, True) is False

    def test_resolve_still_single_use(self):
        b = ConfirmationBroker()
        tool = self._tool()
        req = self._broker_req("single")
        tok = b.request_confirmation(req, tool, "s")
        assert b.consume(tok, req) is True
        assert b.consume(tok, req) is False  # replay geweigerd


# ---------------------------------------------------------------------
# Asynchrone lesplaatsing (lesson_flow-mixin)
# ---------------------------------------------------------------------

from apps.marwana_chat_parts.lesson_flow import ChatLessonFlowMixin  # noqa: E402


class _FakeWindow:
    """Minimale window.after(): queued callbacks; ``pump()`` voert
    één slag uit — net als de Tk-eventloop maar deterministisch."""
    def __init__(self):
        self.pending = []

    def after(self, ms, cb, *args):
        self.pending.append((cb, args))

    def pump(self):
        cbs, self.pending = self.pending, []
        for cb, args in cbs:
            try:
                cb(*args)
            except Exception:
                pass


def _wait_chat(chat, pred, timeout=5.0):
    """Pump de fake eventloop tot ``pred()`` waar is (of timeout)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        chat.window.pump()
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(0.02)
    chat.window.pump()
    return bool(pred())


class _FakeExecutor:
    """Executor-lookalike: roept on_confirm aan zoals de echte
    ToolExecutor dat doet voor L2-tools. ``delay`` simuleert een
    trage whiteboard-IPC."""
    def __init__(self, result=None, exc=None, delay=0.0):
        self.result = result
        self.exc = exc
        self.delay = delay
        self.calls = 0

    def execute(self, req, on_confirm=None, **kw):
        self.calls += 1
        if on_confirm is not None:
            tool = SimpleNamespace(tool_id="whiteboard.add_lesson",
                                   permission_level=2, name="x")
            if not on_confirm(tool, req):
                return SimpleNamespace(
                    status="confirmation_required", output={},
                    error="bevestiging vereist", request_id=req.request_id)
        if self.delay:
            time.sleep(self.delay)
        if self.exc is not None:
            raise self.exc
        return self.result


class _FakeChat(ChatLessonFlowMixin):
    def __init__(self, sid="sess-1"):
        self.session = {"id": sid, "messages": []}
        self._lesson_wf_map = {}
        self.window = _FakeWindow()
        self.replies = []
        self.confirm_answer = True
        self.refresh_calls = 0

    def _handle_local_response(self, user_message, response, intent,
                               *, echo_user=True):
        self.replies.append({"user": user_message, "response": response,
                             "intent": intent, "echo_user": echo_user})

    def _confirm_tool_request(self, tool, request):
        return self.confirm_answer

    def refresh_sessions(self):
        self.refresh_calls += 1


def _make_chat(result=None, exc=None, confirm=True, sid="sess-1",
               delay=0.0):
    chat = _FakeChat(sid)
    chat.confirm_answer = confirm
    chat._tool_executor = _FakeExecutor(result=result, exc=exc,
                                        delay=delay)
    return chat


def _start_preview(chat):
    """Lesverzoek → preview in sessie.

    G8.x: de spec-extractie/build loopt async via de worker-thread;
    ``_lesson_ai_done`` publishes pas na ``window.after`` — pump de
    fake eventloop tot de workflow in de sessie staat."""
    assert chat._lesson_workflow_step(REQ) is True
    assert _wait_chat(
        chat, lambda: "sess-1" in chat._lesson_wf_map), \
        "lesson workflow never reached preview state"
    wf = chat._lesson_wf_map["sess-1"]
    assert wf.status == "preview"
    return wf


def _ok_result():
    return SimpleNamespace(
        status="completed", error=None,
        output={"ok": True, "document_id": "doc-42",
                "document_name": "Les: lineaire verbanden"},
        request_id="x")


class TestAsyncLessonPlacement:
    def test_confirm_returns_immediately_and_completes(self):
        chat = _make_chat(result=_ok_result(), delay=0.4)
        wf = _start_preview(chat)
        t0 = time.time()
        assert chat._lesson_workflow_step("ja") is True
        # direct na return: placing + "Bezig"-bericht, géén eindstatus
        assert time.time() - t0 < 0.35   #Much faster dan de 0.4s delay
        assert wf.status == "placing"
        assert any("Bezig met plaatsen" in r["response"]
                   for r in chat.replies)
        # worker levert asynchroon op
        assert _wait_chat(chat, lambda: wf.status == "done")
        assert wf.placed["document_id"] == "doc-42"
        followups = [r for r in chat.replies if not r["echo_user"]]
        assert followups
        assert "whiteboard" in followups[-1]["response"].lower()

    def test_chat_stays_responsive_during_placing(self):
        """Tijdens placing is de UI-thread vrij: een volgend bericht
        wordt direct afgehandeld (anders dan de oude sync-blokkade)."""
        chat = _make_chat(result=_ok_result(), delay=0.4)
        _start_preview(chat)
        assert chat._lesson_workflow_step("ja") is True
        # chat is direct weerrijpen — placing blokkeert niet
        assert chat._lesson_workflows()["sess-1"].status == "placing"

    def test_user_denies_confirmation(self):
        chat = _make_chat(result=_ok_result(), confirm=False)
        wf = _start_preview(chat)
        assert chat._lesson_workflow_step("ja") is True
        assert _wait_chat(chat, lambda: wf.status == "preview")
        assert any("geannuleerd" in r["response"].lower()
                   for r in chat.replies)

    def test_cancel_during_placing_is_refused_honestly(self):
        chat = _make_chat(result=_ok_result(), delay=0.4)
        wf = _start_preview(chat)
        chat._lesson_workflow_step("ja")
        assert wf.status == "placing"
        # annuleren tijdens lopende plaatsing → eerlijke weigering
        assert chat._lesson_workflow_step("annuleer") is True
        assert wf.status == "placing"          # niet stilletjes weg
        assert "sess-1" in chat._lesson_workflows()
        assert any("niet meer" in r["response"] or "al gestart" in
                   r["response"] for r in chat.replies[-2:])
        # plaatsing loopt gewoon af
        assert _wait_chat(chat, lambda: wf.status == "done")

    def test_double_confirm_during_placing_no_duplicate(self):
        chat = _make_chat(result=_ok_result(), delay=0.8)
        _start_preview(chat)
        chat._lesson_workflow_step("ja")
        # worker rotzooi: calls=1 pas als execute startte; pump tot
        # dat zo is (poller confirmed dan, worker slaapt 0.8s in delay)
        assert _wait_chat(chat, lambda: chat._tool_executor.calls == 1)
        wf = chat._lesson_workflows()["sess-1"]
        assert wf.status == "placing"
        replies_before = len(chat.replies)
        chat._lesson_workflow_step("ja")        # tweede confirm
        chat._lesson_workflow_step("zet op whiteboard")
        assert chat._tool_executor.calls == 1   # geen dubbele mutatie
        assert len(chat.replies) > replies_before
        assert any("al bezig" in r["response"] for r in chat.replies)
        assert _wait_chat(chat, lambda: wf.status == "done")

    def test_executor_exception_returns_to_preview(self):
        chat = _make_chat(exc=RuntimeError("ipc-explosie"))
        wf = _start_preview(chat)
        chat._lesson_workflow_step("ja")
        assert _wait_chat(chat, lambda: wf.status == "preview")
        assert any("afgebroken" in r["response"].lower()
                   for r in chat.replies)

    def test_timeout_result_is_honest_not_success(self):
        res = SimpleNamespace(
            status="timeout", error="timeout na 45.0s", output={},
            request_id="x")
        chat = _make_chat(result=res)
        wf = _start_preview(chat)
        chat._lesson_workflow_step("ja")
        assert _wait_chat(chat, lambda: wf.status == "preview")
        last = chat.replies[-1]["response"]
        assert "mislukt" in last.lower() or "timeout" in last.lower()
        assert wf.placed is None

    def test_session_switch_during_placing_no_foreign_reply(self):
        chat = _make_chat(result=_ok_result(), delay=0.4)
        wf = _start_preview(chat)
        chat._lesson_workflow_step("ja")
        # gebruiker wisselt van sessie vóór de worker klaar is
        chat.session = {"id": "sess-2", "messages": []}
        replies_before = len(chat.replies)
        assert _wait_chat(chat, lambda: wf.status == "done")
        # state is bijgewerkt, maar géén reply in de foute sessie
        assert wf.placed["document_id"] == "doc-42"
        assert len(chat.replies) == replies_before
        assert chat.refresh_calls >= 1

    def test_failed_payload_ok_false_stays_preview(self):
        res = SimpleNamespace(
            status="completed", error=None,
            output={"ok": False, "error": "timeout_wachten_op_resultaat",
                    "request_id": "x"},
            request_id="x")
        chat = _make_chat(result=res)
        wf = _start_preview(chat)
        chat._lesson_workflow_step("ja")
        assert _wait_chat(chat, lambda: wf.status == "preview")
        assert wf.placed is None
        assert any("niet geplaatst" in r["response"].lower() or
                   "tijdslimiet" in r["response"].lower()
                   for r in chat.replies[-2:])


# ---------------------------------------------------------------------
# Whiteboard fallback-IPC (echte HTTP-server, geen pywebview)
# ---------------------------------------------------------------------

class TestFallbackLessonIPC:
    @pytest.fixture
    def server(self):
        import apps.whiteboard as wb
        with wb._fallback_pending_lock:
            wb._fallback_pending.clear()
        with wb._fallback_lesson_results_lock:
            wb._fallback_lesson_results.clear()
        with wb._fallback_rids_lock:
            wb._fallback_rids.clear()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), wb._FallbackHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        yield srv.server_address[1]
        srv.shutdown()
        srv.server_close()

    def test_lesson_roundtrip_and_host_dedup(self, server):
        import apps.whiteboard as wb
        rid = "m64-ipc-1"
        payload = {"spec_version": "1.0", "title": "t", "pages": []}
        assert wb.post_lesson(server, rid, payload) is True
        # dubbele post zelfde rid → nog steeds 202, maar één queue-job
        assert wb.post_lesson(server, rid, payload) is True
        with urllib.request.urlopen(
                f"http://127.0.0.1:{server}/__wb_pending") as r:
            items = json.loads(r.read())
        jobs = [i for i in items
                if isinstance(i, dict) and i.get("__lesson__")]
        assert len(jobs) == 1 and jobs[0]["request_id"] == rid
        # webapp rapporteert resultaat → caller kan het pollen
        body = json.dumps({"request_id": rid, "ok": True,
                           "document_id": "doc-9"}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{server}/__wb_lesson_result",
            data=body, headers={"Content-Type": "application/json"},
            method="POST")
        urllib.request.urlopen(req)
        res = wb.get_lesson_result(server, rid, timeout=3)
        assert res is not None and res["ok"] is True
        assert res["document_id"] == "doc-9"

    def test_unknown_rid_result_times_out_honestly(self, server):
        import apps.whiteboard as wb
        assert wb.get_lesson_result(server, "no-such-rid",
                                    timeout=0.6) is None

    def test_rid_fifo_eviction_documented(self, server):
        """Karakterisering: _fallback_rids is FIFO-200 — na evictie
        wordt een oude rid opnieuw geaccepteerd. Dit is de
        restbevinding die de webapp-durable-dedup (M6-4, main.js)
        afdekt; de host-laag zelf is unveranderd."""
        import apps.whiteboard as wb
        payload = {"spec_version": "1.0", "title": "t", "pages": []}
        for i in range(205):
            wb.post_lesson(server, f"bulk-{i}", payload)
        # rid-0 is ge-evicted → opnieuw geaccepteerd (202) en queued
        assert wb.post_lesson(server, "bulk-0", payload) is True
        with urllib.request.urlopen(
                f"http://127.0.0.1:{server}/__wb_pending") as r:
            items = json.loads(r.read())
        jobs = [i for i in items
                if isinstance(i, dict) and i.get("request_id") == "bulk-0"]
        # eerste bulk-0-job + de nieuwe na evictie = 2 queue-vermeldingen
        assert len(jobs) == 2
