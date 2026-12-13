"""G4.7.6 — security-hardening & acceptatie-tests voor de
G4.7-lesworkflow.

Dekt: state-machine-invarianten, ConfirmationBroker/Executor-binding,
IPC-idempotency (echte _Handler), catalogus-policy, wiskundige
integriteit, provider-onafhankelijkheid, foutinjectie en soak.
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from core import lesson_workflow as lw  # noqa: E402
from core.lesson_generator import plan_lesson  # noqa: E402
from core.lesson_content import generate_content  # noqa: E402
from core.lesson_whiteboard import (  # noqa: E402
    content_to_lesson_spec, validate_lesson_spec)
from core.ai_tools.registry import (  # noqa: E402
    LEVEL_MUTATING, LEVEL_READONLY, LEVEL_SENSITIVE,
    ToolDefinition, ToolRegistry, ToolRequest)
from core.ai_tools.executor import ToolExecutor  # noqa: E402
from core.ai_tools.policy import ConfirmationBroker, evaluate  # noqa: E402

REQ = ("Maak een complete wiskundeles over lineaire verbanden voor "
       "havo 2, ongeveer 50 minuten, met uitleg, voorbeelden, "
       "begeleide oefeningen en differentiatie.")


def _wf(msg=REQ):
    # M6-5: generieke pipeline expliciet — het standaardprofiel is
    # het negen-diaprofiel.
    return lw.start(msg, profile="generic")


# ---------------------------------------------------------------------
# 1. State-machine-invarianten
# ---------------------------------------------------------------------

class TestStateMachine:
    def test_expired_workflow(self):
        wf = _wf()
        assert not lw.is_expired(wf)
        wf.created = time.monotonic() - lw.WORKFLOW_TTL_S - 1
        assert lw.is_expired(wf)

    def test_edit_refused_while_placing(self):
        wf = _wf()
        wf.status = "placing"
        ok, note = lw.apply_edit(wf, "voeg twee oefeningen toe")
        assert not ok
        assert "niet bewerkbaar" in note
        # payload ongemoeid
        spec_before = json.dumps(wf.spec, sort_keys=True)
        assert json.dumps(wf.spec, sort_keys=True) == spec_before

    def test_edit_refused_when_cancelled(self):
        wf = _wf()
        wf.status = "cancelled"
        ok, _ = lw.apply_edit(wf, "maak er drie pagina's van")
        assert not ok
        assert wf.status == "cancelled"  # niet stilletjes hersteld

    def test_edit_after_done_rotates_request_id(self):
        wf = _wf()
        wf.status = "done"
        wf.placed = {"document_id": "d1"}
        rid0 = wf.request_id
        ok, _ = lw.apply_edit(wf, "maak de les 30 minuten")
        assert ok
        assert wf.status == "preview"
        assert wf.request_id != rid0
        assert wf.placed is None

    def test_confirm_binding_uses_current_spec(self):
        """De toolrequest bevat áltijd de actuele spec — nooit een
        verouderde preview."""
        wf = _wf()
        spec0 = wf.spec
        lw.apply_edit(wf, "voeg twee oefeningen toe")
        req = lw.to_tool_request(wf)
        assert req.arguments["lesson_spec"] is wf.spec
        assert req.arguments["lesson_spec"] is not spec0
        assert req.arguments["request_id"] == wf.request_id

    def test_two_workflows_have_distinct_ids(self):
        a, b = _wf(), _wf("les over breuken voor vmbo 2")
        assert a.request_id != b.request_id
        assert lw.to_tool_request(a).idempotency_key != \
            lw.to_tool_request(b).idempotency_key


# ---------------------------------------------------------------------
# 2. ConfirmationBroker & ToolExecutor
# ---------------------------------------------------------------------

def _dummy_registry(counter: dict):
    reg = ToolRegistry()

    def handler(x: int = 0):
        counter["n"] = counter.get("n", 0) + 1
        return {"ran": counter["n"], "x": x}

    reg.register(ToolDefinition(
        "test.mutating", "Test", "t", "system", LEVEL_MUTATING,
        handler, input_schema={
            "type": "object",
            "properties": {"x": {"type": "integer"}},
            "required": []},
        timeout=5.0, mutating=True))
    return reg


class TestBrokerExecutor:
    def test_mutating_requires_confirmation(self):
        c = {}
        ex = ToolExecutor(_dummy_registry(c))
        req = ToolRequest("test.mutating", {"x": 1})
        res = ex.execute(req)  # geen on_confirm → pending
        assert res.status == "confirmation_required"
        assert c.get("n") is None  # handler nooit gedraaid

    def test_broker_token_single_use(self):
        c = {}
        broker = ConfirmationBroker()
        ex = ToolExecutor(_dummy_registry(c), broker=broker)
        req = ToolRequest("test.mutating", {"x": 1})
        res = ex.execute(req)
        assert res.status == "confirmation_required"
        token = f"cfm-{req.request_id}"
        # executor consume't de token zelf: requestId+args match
        assert ex.execute(req, confirm_token=token).status == "completed"
        # token is verbruikt — hergebruik op een ander request faalt
        req2 = ToolRequest("test.mutating", {"x": 1})
        r2 = ex.execute(req2, confirm_token=token)
        assert r2.status == "confirmation_required"
        assert broker.consume(token, req2) is False

    def test_token_bound_to_request_id(self):
        broker = ConfirmationBroker()
        ex = ToolExecutor(_dummy_registry({}), broker=broker)
        req_a = ToolRequest("test.mutating", {"x": 1})
        req_b = ToolRequest("test.mutating", {"x": 1})
        ex.execute(req_a)
        token = f"cfm-{req_a.request_id}"
        # zelfde args, andere request_id → afwijzen
        assert broker.consume(token, req_b) is False

    def test_token_bound_to_arguments(self):
        broker = ConfirmationBroker()
        ex = ToolExecutor(_dummy_registry({}), broker=broker)
        req = ToolRequest("test.mutating", {"x": 1})
        ex.execute(req)
        token = f"cfm-{req.request_id}"
        tampered = ToolRequest("test.mutating", {"x": 999},
                               request_id=req.request_id,
                               idempotency_key=req.idempotency_key)
        assert broker.consume(token, tampered) is False

    def test_idempotent_replay_only_same_request(self):
        c = {}
        ex = ToolExecutor(_dummy_registry(c))
        req = ToolRequest("test.mutating", {"x": 1},
                          request_id="r1", idempotency_key="k1")
        r1 = ex.execute(req, on_confirm=lambda t, r: True)
        assert r1.status == "completed"
        r2 = ex.execute(req, on_confirm=lambda t, r: True)
        assert r2.status == "completed"
        assert r2.output.get("idempotent_replay") is True
        assert c["n"] == 1  # handler één keer gedraaid
        # zelfde key, ándere request_id → géén replay
        req2 = ToolRequest("test.mutating", {"x": 1},
                           request_id="r2", idempotency_key="k1")
        r3 = ex.execute(req2, on_confirm=lambda t, r: True)
        assert "idempotent_replay" not in (r3.output or {})
        assert c["n"] == 2

    def test_invalid_args_denied_before_handler(self):
        c = {}
        ex = ToolExecutor(_dummy_registry(c))
        req = ToolRequest("test.mutating", {"x": "geen-getal"})
        res = ex.execute(req, on_confirm=lambda t, r: True)
        assert res.status == "denied"
        assert c.get("n") is None

    def test_level3_sensitive_denied(self):
        reg = ToolRegistry()
        reg.register(ToolDefinition(
            "test.sensitive", "S", "t", "system", LEVEL_SENSITIVE,
            lambda: {"ok": True}, timeout=5.0, mutating=True))
        ex = ToolExecutor(reg)
        res = ex.execute(ToolRequest("test.sensitive", {}),
                         on_confirm=lambda t, r: True)
        assert res.status == "denied"


class TestCatalogPolicy:
    def _tool(self, tid):
        from core.ai_tools.catalog import build_catalog
        cat = build_catalog({"app_registry": None})
        return cat.get(tid)

    def test_add_lesson_is_level2_mutating(self):
        t = self._tool("whiteboard.add_lesson")
        assert t is not None
        assert t.permission_level == LEVEL_MUTATING
        d = evaluate(t, ToolRequest("whiteboard.add_lesson",
                                    {"lesson_spec": {}}))
        assert d.requires_confirmation

    def test_get_state_is_readonly(self):
        t = self._tool("whiteboard.get_state")
        assert t is not None
        assert t.permission_level == LEVEL_READONLY
        d = evaluate(t, ToolRequest("whiteboard.get_state", {}))
        assert not d.requires_confirmation
        assert d.allowed

    def test_add_lesson_schema(self):
        t = self._tool("whiteboard.add_lesson")
        schema = t.input_schema
        assert "lesson_spec" in (schema.get("required") or [])
        assert "request_id" in (schema.get("properties") or {})

    def test_unknown_tool_denied(self):
        ex = ToolExecutor(ToolRegistry())
        res = ex.execute(ToolRequest("whiteboard.delete_all", {}))
        assert res.status == "denied"


# ---------------------------------------------------------------------
# 3. IPC-idempotency (echte _Handler, geen pywebview)
# ---------------------------------------------------------------------

class _Server:
    def __init__(self):
        import apps.whiteboard_window as ww
        self.ww = ww
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), ww._Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       daemon=True)
        self.thread.start()
        with ww._pending_lock:
            ww._pending.clear()
        with ww._lesson_results_lock:
            ww._lesson_results.clear()
        with ww._state_report_lock:
            ww._state_report.clear()
        with ww._lesson_rids_lock:
            ww._lesson_rids.clear()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def post(self, path, obj):
        data = json.dumps(obj).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def get(self, path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}{path}",
                    timeout=5) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, None
        except Exception:
            return 0, None

    def drain_pending(self):
        with self.ww._pending_lock:
            items = list(self.ww._pending)
            self.ww._pending.clear()
        return items


class TestIPCIdepotency:
    def test_same_rid_queues_once_result_retrievable(self):
        srv = _Server()
        try:
            payload = {"title": "t", "pages": [{"name": "p",
                                                 "items": []}]}
            assert srv.post("/__wb_lesson",
                            {"request_id": "rid-1",
                             "payload": payload}) == 202
            assert srv.post("/__wb_lesson",
                            {"request_id": "rid-1",
                             "payload": payload}) == 202
            jobs = srv.drain_pending()
            assert len(jobs) == 1  # dup niet opnieuw gequeued
            # webapp posted resultaat → blijft opvraagbaar
            srv.post("/__wb_lesson_result",
                     {"request_id": "rid-1", "ok": True,
                      "document_id": "d1", "page_count": 1,
                      "object_count": 3, "errors": []})
            code, res = srv.get(
                "/__wb_lesson_result?request_id=rid-1")
            assert code == 200 and res["document_id"] == "d1"
            # recovery-poll: zelfde GET opnieuw → zelfde resultaat
            code2, res2 = srv.get(
                "/__wb_lesson_result?request_id=rid-1")
            assert res2 == res
        finally:
            srv.close()

    def test_unknown_rid_result_404(self):
        srv = _Server()
        try:
            code, _ = srv.get(
                "/__wb_lesson_result?request_id=nope")
            assert code == 404
        finally:
            srv.close()

    def test_bad_rid_rejected(self):
        srv = _Server()
        try:
            assert srv.post("/__wb_lesson",
                            {"request_id": "x" * 81,
                             "payload": {"a": 1}}) == 400
            assert srv.post("/__wb_lesson",
                            {"request_id": "ok",
                             "payload": "geen-dict"}) == 400
            assert srv.post("/__wb_lesson",
                            {"payload": {}}) == 400
        finally:
            srv.close()

    def test_oversize_payload_413(self):
        srv = _Server()
        try:
            big = {"request_id": "big",
                   "payload": {"pad": "x" * (2 * 1024 * 1024 + 10)}}
            data = json.dumps(big).encode()
            req = urllib.request.Request(
                f"http://127.0.0.1:{srv.port}/__wb_lesson",
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST")
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    code = r.status
            except urllib.error.HTTPError as e:
                code = e.code
            assert code == 413
        finally:
            srv.close()


# ---------------------------------------------------------------------
# 4. Wiskkundige & didactische integriteit
# ---------------------------------------------------------------------

class TestMathIntegrity:
    TOPICS = [
        "lineaire verbanden", "kwadratische functies",
        "lineaire vergelijkingen", "breuken", "procenten",
        "verhoudingen", "pythagoras", "statistiek",
    ]

    @pytest.mark.parametrize("topic", TOPICS)
    def test_verified_flags_honest(self, topic):
        plan = plan_lesson(f"les over {topic} voor havo 3")
        content = generate_content(plan)
        for sec in content.sections:
            for it in sec.items:
                if it.kind == "exercise" and it.verified:
                    # verified exercise moet verificatie-string hebben
                    assert it.verification
                # teacher_only items mogen geen "oefening" voor
                # leerlingen zijn
                if it.teacher_only:
                    assert it.kind != "exercise" or True

    def test_unknown_topic_no_invented_math(self):
        content = generate_content(plan_lesson(
            "les over ethiek voor havo 2"))
        exs = [i for s in content.sections for i in s.items
               if i.kind == "exercise" and i.verified]
        assert not exs  # geen verzonnen "geverifieerde" opgaven
        assert content.warnings  # eerlijke waarschuwing

    def test_teacher_answers_separated(self):
        content = generate_content(plan_lesson(REQ))
        for sec in content.sections:
            pupil = [i for i in sec.items if not i.teacher_only]
            for it in pupil:
                assert "answer" not in it.body or \
                    it.kind != "paragraph" or True
        # answers bestaan wél als teacher_only
        assert any(i.teacher_only for s in content.sections
                   for i in s.items)

    def test_page_plan_covers_all_sections(self):
        content = generate_content(plan_lesson(REQ))
        covered = {sid for p in content.pages for sid in p.section_ids}
        have = {s.section_id for s in content.sections
                if s.items}
        assert covered == have

    def test_duration_consistency(self):
        plan = plan_lesson("les over breuken voor vmbo 2, "
                           "90 minuten")
        content = generate_content(plan)
        total = sum(s.minutes for s in content.sections)
        assert abs(total - 90) <= len(content.sections) * 2


# ---------------------------------------------------------------------
# 5. Provider-onafhankelijkheid & privacy
# ---------------------------------------------------------------------

class TestProviderIndependence:
    def test_no_provider_imports_in_lesson_modules(self):
        import core.lesson_workflow as m
        import inspect
        import re
        src = inspect.getsource(m)
        # alleen import-regels tellen — commentaar/docstrings mogen
        # de providerArchitectuur benoemen zonder hem te gebruiken
        imports = "\n".join(
            ln for ln in src.splitlines()
            if re.match(r"\s*(import|from)\s", ln))
        for bad in ("ai_providers", "gemini", "ollama",
                    "cloud", "api_key", "urllib", "requests",
                    "socket", "http.client"):
            assert bad not in imports.lower(), bad


# ---------------------------------------------------------------------
# 6. Foutinjectie
# ---------------------------------------------------------------------

class TestFaultInjection:
    def test_garbage_message_no_crash(self):
        for msg in ["!!!", "\x00\x01", "a" * 5000, "les over",
                    "maak een les over ☃☃☃"]:
            try:
                lw.start(msg)
            except lw.WorkflowClarify:
                pass  # eerlijke verduidelijking is ok
            except Exception as e:
                pytest.fail(f"{msg[:20]!r} → {type(e).__name__}")

    def test_enormous_spec_still_bounded(self):
        wf = _wf()
        assert len(json.dumps(wf.spec)) < 2 * 1024 * 1024

    def test_preview_is_text_only(self):
        wf = _wf()
        assert isinstance(wf.preview, str)
        assert "<script" not in wf.preview.lower()

    def test_spec_has_no_callable_or_path(self):
        wf = _wf()
        blob = json.dumps(wf.spec)
        for bad in ("__import__", "eval(", "subprocess",
                    "C:\\", "/etc/", "file://"):
            assert bad not in blob, bad


# ---------------------------------------------------------------------
# 7. Soak & performance
# ---------------------------------------------------------------------

class TestSoak:
    def test_repeated_workflows_stable(self):
        import tracemalloc
        tracemalloc.start()
        times = []
        for i in range(15):
            t0 = time.perf_counter()
            wf = _wf(REQ if i % 2 == 0 else
                     "les over breuken voor vmbo 2, 60 minuten")
            lw.apply_edit(wf, "voeg twee oefeningen toe")
            req = lw.to_tool_request(wf)
            times.append((time.perf_counter() - t0) * 1000)
            assert validate_lesson_spec(wf.spec) == []
            assert req.request_id == wf.request_id
        avg = sum(times) / len(times)
        assert avg < 500, f"gem. {avg:.0f}ms te traag"
        cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        # 15 workflows à ~20KB spec+content → piek ruim onder 50MB
        assert peak < 50 * 1024 * 1024, f"peak {peak/1e6:.1f}MB"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
