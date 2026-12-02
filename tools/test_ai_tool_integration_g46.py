"""G4.6 — Integration tests: chat-koppeling, G4.x intact, privacy."""
import time

from _g46_helpers import (G46TestCase, ToolRequest,
                          catalog_executor)
from core.ai_tools import build_catalog  # noqa: E402


class TestIntegrationWithG4(G46TestCase):
    def test_math_intelligence_still_works(self):
        from core.intelligent_routing import analyze_request
        from core.math_intelligence import plan_for_message
        ri = analyze_request("Teken f(x)=x^2-4")
        p = plan_for_message("Teken f(x)=x^2-4", ri)
        self.assertIsNotNone(p)

    def test_visualizer_tool_uses_g45(self):
        ex = catalog_executor()
        r = ex.execute(ToolRequest(
            "math.create_visualization",
            {"expression": "2x+3"}))
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.output["visualization"]
                         ["visualization_type"], "function_graph")

    def test_step_verifier_tool_uses_g45(self):
        ex = catalog_executor()
        r = ex.execute(ToolRequest(
            "math.analyze_steps",
            {"steps": "3(x+2) = 3x+6"}))
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.output["overall"], "correct")

    def test_whiteboard_items_flow(self):
        ex = catalog_executor()
        # create_visualization → spec → add_visualization zou de
        # workflow zijn; hier testen we dat de spec in de add-tool
        # terechtkomt (mock-free: confirm-pad dekt executie af)
        r = ex.execute(ToolRequest(
            "math.create_visualization", {"expression": "x^2"}))
        spec = r.output["visualization"]
        import apps.whiteboard as wb
        orig = wb.open_whiteboard
        wb.open_whiteboard = lambda *a, **k: {"mocked": True}
        try:
            r2 = ex.execute(ToolRequest(
                "whiteboard.add_visualization",
                {"visualization": spec}),
                on_confirm=lambda t, req: True)
            self.assertEqual(r2.status, "completed")
            self.assertGreater(r2.output["added"], 0)
        finally:
            wb.open_whiteboard = orig

    def test_app_registry_whitelist(self):
        # app.open weigert onbekende/verborgen apps — test met
        # fake registry
        class FakeReg:
            def by_name(self, n):
                return None
            def search(self, q):
                return []
        ex = catalog_executor({"app_registry": FakeReg()})
        r = ex.execute(ToolRequest("app.open",
                                   {"app_name": "calc.exe"}))
        self.assertEqual(r.status, "failed")

    def test_document_root_isolated(self):
        ex = catalog_executor({"document_root":
                              "C:/nonexistent_g46_root"})
        r = ex.execute(ToolRequest("document.list_available", {}))
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.output["files"], [])

    def test_orchestrator_end_to_end_math(self):
        from core.ai_tools import (ToolOrchestrator, WorkflowStep)
        ex = catalog_executor()
        orch = ToolOrchestrator(ex)
        r = orch.run([
            WorkflowStep("math.create_visualization",
                         {"expression": "x^2-4"}),
            WorkflowStep("math.validate_visualization",
                         {"visualization":
                          {"visualization_type": "function_graph",
                           "title": "t", "objects": [],
                           "validation": {}}}),
        ])
        self.assertEqual(r.status, "completed")
        self.assertEqual(len(r.steps), 2)


class TestPerformance(G46TestCase):
    def test_registry_lookup_fast(self):
        reg = build_catalog()
        t0 = time.perf_counter()
        for _ in range(200):
            reg.get("math.calculate")
        dt = (time.perf_counter() - t0) / 200 * 1000
        self.assertLess(dt, 5.0)

    def test_policy_eval_fast(self):
        from core.ai_tools import evaluate
        reg = build_catalog()
        tool = reg.get("math.calculate")
        t0 = time.perf_counter()
        for _ in range(500):
            evaluate(tool)
        dt = (time.perf_counter() - t0) / 500 * 1000
        self.assertLess(dt, 5.0)

    def test_tool_routing_fast(self):
        ex = catalog_executor()
        t0 = time.perf_counter()
        for _ in range(50):
            ex.execute(ToolRequest("math.calculate",
                                   {"expression": "2+2"}))
        dt = (time.perf_counter() - t0) / 50 * 1000
        # exclusief-toolwerk: <20ms is het doel; realistisch ~5ms
        self.assertLess(dt, 50.0)

    def test_catalog_build_once(self):
        t0 = time.perf_counter()
        reg = build_catalog()
        dt = (time.perf_counter() - t0) * 1000
        self.assertLess(dt, 500.0)
        self.assertGreaterEqual(len(reg), 15)


class TestPrivacy(G46TestCase):
    def test_no_cloud_in_tools(self):
        import core.ai_tools.catalog as cat
        import inspect
        src = inspect.getsource(cat).lower()
        for bad in ("gemini", "openai", "anthropic", "api_key",
                    "requests.post", "urllib.request"):
            self.assertNotIn(bad, src)

    def test_tool_audit_no_secrets(self):
        # sanitize pad is al getest; hier: audit_event zou
        # args niet moeten loggen — check dat executor alleen
        # metadata logt
        import re
        src = open(
            "core/ai_tools/executor.py", encoding="utf-8").read()
        for m in re.finditer(r"audit_event\((.{0,400}?)\)", src,
                             re.S):
            self.assertNotIn("request.arguments", m.group(1))

    def test_document_read_marks_untrusted(self):
        ex = catalog_executor()
        from core.config import APP_DATA_DIR
        f = APP_DATA_DIR / "g46_priv.txt"
        f.write_text("test", encoding="utf-8")
        r = ex.execute(ToolRequest(
            "document.read_content", {"path": "g46_priv.txt"}))
        if r.status == "completed":
            self.assertTrue(r.output.get("untrusted"))
        f.unlink(missing_ok=True)


class TestChatBridgeSelection(G46TestCase):
    def _plan(self, msg):
        from core.ai_tools.chat_bridge import select_tools
        return select_tools(msg, catalog_executor())

    def test_whiteboard_mutation_intent(self):
        p = self._plan("Zet de grafiek van f(x)=x^2-4 op mijn "
                       "whiteboard")
        self.assertEqual(len(p.requests), 1)
        self.assertEqual(p.requests[0].tool_id,
                         "whiteboard.add_visualization")
        self.assertEqual(p.requests[0].arguments["expression"],
                         "x^2-4")

    def test_whiteboard_open_intent(self):
        p = self._plan("Open de whiteboard")
        ids = [r.tool_id for r in p.requests]
        self.assertIn("whiteboard.create_document", ids)
        self.assertNotIn("app.open", ids)

    def test_app_open_intent(self):
        p = self._plan("Open even de calculator")
        self.assertEqual(p.requests[0].tool_id, "app.open")
        self.assertEqual(p.requests[0].arguments["app_name"],
                         "calculator")

    def test_solve_equation_intent(self):
        p = self._plan("Los op: 2x+3=7")
        self.assertEqual(p.requests[0].tool_id,
                         "math.solve_equation")

    def test_calculate_intent(self):
        p = self._plan("Bereken 12*8+2")
        self.assertEqual(p.requests[0].tool_id, "math.calculate")

    def test_no_tool_for_plain_question(self):
        p = self._plan("Wat is 5+3?")
        self.assertEqual(len(p.requests), 0)

    def test_execute_plan_stops_on_confirm(self):
        from core.ai_tools.chat_bridge import execute_plan
        p = self._plan("Zet f(x)=x^2 op de whiteboard")
        res = execute_plan(p, catalog_executor())
        self.assertEqual(res[0].status, "confirmation_required")

    def test_execute_plan_confirm_runs(self):
        from core.ai_tools.chat_bridge import execute_plan
        # mock de whiteboard-host — geen echte UI-spawn in tests
        import apps.whiteboard as wb
        orig = wb.open_whiteboard
        wb.open_whiteboard = lambda *a, **k: {"mocked": True}
        try:
            p = self._plan("Zet f(x)=x^2 op de whiteboard")
            res = execute_plan(p, catalog_executor(),
                               on_confirm=lambda t, r: True)
            self.assertEqual(res[0].status, "completed")
            self.assertEqual(res[0].output["added"] > 0, True)
        finally:
            wb.open_whiteboard = orig

    def test_max_tool_calls(self):
        from core.ai_tools.chat_bridge import MAX_TOOL_CALLS
        self.assertEqual(MAX_TOOL_CALLS, 3)

    def test_summarize_results(self):
        from core.ai_tools.chat_bridge import summarize_results
        from core.ai_tools import ToolRequest
        ex = catalog_executor()
        r = ex.execute(ToolRequest("math.calculate",
                                   {"expression": "2+2"}))
        s = summarize_results([r])
        self.assertIn("math.calculate", s)
        self.assertIn("onbetrouwbare", s.lower())


if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=1)
