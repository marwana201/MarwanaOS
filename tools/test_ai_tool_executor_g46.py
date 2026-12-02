"""G4.6 — Tool Executor tests."""
import time

from _g46_helpers import (G46TestCase, ToolExecutor, ToolRegistry,
                          ToolRequest, executor_with, make_tool)


class TestExecution(G46TestCase):
    def test_success(self):
        ex = executor_with(make_tool(handler=lambda **kw: {"v": 42}))
        r = ex.execute(ToolRequest("test.echo", {"a": 1}))
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.output["v"], 42)
        self.assertTrue(r.success)

    def test_result_fields(self):
        ex = executor_with(make_tool())
        r = ex.execute(ToolRequest("test.echo", {}))
        self.assertEqual(r.tool_id, "test.echo")
        self.assertTrue(r.request_id)
        self.assertGreaterEqual(r.duration_ms, 0)
        self.assertTrue(r.untrusted)

    def test_unknown_tool(self):
        ex = executor_with(make_tool())
        r = ex.execute(ToolRequest("no.such", {}))
        self.assertEqual(r.status, "denied")

    def test_invalid_arguments(self):
        schema = {"type": "object",
                  "properties": {"n": {"type": "integer"}},
                  "required": ["n"], "additionalProperties": False}
        ex = executor_with(make_tool(schema=schema))
        r = ex.execute(ToolRequest("test.echo", {"n": "x"}))
        self.assertEqual(r.status, "denied")
        self.assertIn("ongeldige", r.error)

    def test_handler_exception_is_failed(self):
        def boom(**kw):
            raise RuntimeError("kapot")
        ex = executor_with(make_tool(handler=boom))
        r = ex.execute(ToolRequest("test.echo", {}))
        self.assertEqual(r.status, "failed")
        self.assertIn("kapot", r.error)

    def test_timeout(self):
        def slow(**kw):
            time.sleep(2)
            return {}
        t = make_tool("test.slow", handler=slow)
        object.__setattr__(t, "timeout", 0.2)
        ex = executor_with(t)
        r = ex.execute(ToolRequest("test.slow", {}))
        self.assertEqual(r.status, "timeout")

    def test_cancel_before_start(self):
        ex = executor_with(make_tool())
        req = ToolRequest("test.echo", {})
        ex.request_cancel(req.request_id)
        r = ex.execute(req)
        self.assertEqual(r.status, "cancelled")

    def test_idempotent_replay(self):
        calls = []
        t = make_tool(handler=lambda **kw: calls.append(1) or {"n": 1})
        ex = executor_with(t)
        req = ToolRequest("test.echo", {}, idempotency_key="k1")
        r1 = ex.execute(req)
        r2 = ex.execute(req)
        self.assertEqual(r1.status, "completed")
        self.assertEqual(r2.status, "completed")
        self.assertTrue(r2.output.get("idempotent_replay"))
        self.assertEqual(len(calls), 1)  # handler maar 1× gedraaid

    def test_output_truncated(self):
        big = "x" * 20000
        ex = executor_with(make_tool(handler=lambda **kw: big))
        r = ex.execute(ToolRequest("test.echo", {}))
        self.assertLessEqual(len(r.output), 8100)

    def test_output_dict_truncated(self):
        big = {"data": "y" * 20000}
        ex = executor_with(make_tool(handler=lambda **kw: big))
        r = ex.execute(ToolRequest("test.echo", {}))
        self.assertIsInstance(r.output, dict)

    def test_request_id_auto(self):
        req = ToolRequest("test.echo", {})
        self.assertTrue(req.request_id.startswith("req-"))
        self.assertTrue(req.idempotency_key.startswith("idem-"))

    def test_duration_recorded(self):
        ex = executor_with(make_tool())
        r = ex.execute(ToolRequest("test.echo", {}))
        self.assertIsInstance(r.duration_ms, float)


class TestCatalogSmoke(G46TestCase):
    def test_catalog_builds(self):
        from core.ai_tools import build_catalog
        reg = build_catalog()
        self.assertGreaterEqual(len(reg), 15)

    def test_math_calculate(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest("math.calculate",
                                   {"expression": "12*8+2"}))
        self.assertEqual(r.status, "completed")
        self.assertAlmostEqual(r.output["value"], 98.0)

    def test_math_calculate_rejects_code(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest("math.calculate",
                                   {"expression": "__import__('os')"}))
        self.assertEqual(r.status, "failed")

    def test_math_solve_equation(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest(
            "math.solve_equation", {"equation": "2x+3=7"}))
        self.assertEqual(r.status, "completed")
        self.assertTrue(r.output["solutions"])

    def test_math_analyze_steps(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest(
            "math.analyze_steps",
            {"steps": "3(x+2) = 3x+6\n4x = 12"}))
        self.assertEqual(r.status, "completed")
        self.assertIn("verdicts", r.output)

    def test_math_verify_solution(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest(
            "math.verify_solution",
            {"user_prompt": "Wat is 12*8?",
             "assistant_response": "Het antwoord is 96."}))
        self.assertEqual(r.status, "completed")

    def test_create_visualization(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest(
            "math.create_visualization",
            {"expression": "x^2-4"}))
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.output["status"], "ok")
        self.assertIn("visualization", r.output)

    def test_validate_visualization(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest(
            "math.validate_visualization",
            {"visualization": {"visualization_type": "function_graph",
                               "title": "t", "objects": [],
                               "validation": {}}}))
        self.assertEqual(r.status, "completed")
        self.assertIn("valid", r.output)

    def test_whiteboard_status_readonly(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest("whiteboard.get_status", {}))
        self.assertEqual(r.status, "completed")
        self.assertIn("host_running", r.output)

    def test_whiteboard_add_requires_confirm(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest(
            "whiteboard.add_visualization",
            {"expression": "x^2"}))
        self.assertEqual(r.status, "confirmation_required")

    def test_app_tools_no_registry_context(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog({}))
        r = ex.execute(ToolRequest("app.list_available", {}))
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.output["apps"], [])

    def test_system_info(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest("system.get_info", {}))
        self.assertEqual(r.status, "completed")
        self.assertIn("version", r.output)
        self.assertNotIn("api_key", str(r.output).lower())

    def test_document_tools(self):
        from core.ai_tools import build_catalog, ToolExecutor, \
            ToolRequest
        ex = ToolExecutor(build_catalog())
        r = ex.execute(ToolRequest("document.list_available", {}))
        self.assertEqual(r.status, "completed")
        r2 = ex.execute(ToolRequest(
            "document.read_content",
            {"path": "../../../Windows/System32/drivers/etc/hosts"}))
        self.assertEqual(r2.status, "failed")


if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=1)
