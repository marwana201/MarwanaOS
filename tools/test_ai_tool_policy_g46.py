"""G4.6 — Permission & Confirmation Engine tests."""
import time

from _g46_helpers import (G46TestCase, ToolRequest, evaluate,
                          executor_with, make_tool)
from core.ai_tools.policy import ConfirmationBroker  # noqa: E402


class TestEvaluate(G46TestCase):
    def test_level0_no_confirm(self):
        d = evaluate(make_tool(level=0))
        self.assertTrue(d.allowed)
        self.assertFalse(d.requires_confirmation)

    def test_level1_app(self):
        d = evaluate(make_tool(level=1))
        self.assertTrue(d.allowed)
        self.assertFalse(d.requires_confirmation)

    def test_level2_requires_confirm(self):
        d = evaluate(make_tool(level=2))
        self.assertTrue(d.allowed)
        self.assertTrue(d.requires_confirmation)

    def test_level3_denied(self):
        t = make_tool(level=3, enabled=True)
        # registry forceert level3 disabled
        self.assertFalse(t.enabled)
        d = evaluate(t)
        self.assertFalse(d.allowed)

    def test_disabled_denied(self):
        d = evaluate(make_tool(enabled=False))
        self.assertFalse(d.allowed)

    def test_reason_present(self):
        self.assertTrue(evaluate(make_tool(level=0)).reason)


class TestConfirmationBroker(G46TestCase):
    def _req(self):
        return ToolRequest("test.mut", {"x": 1})

    def test_request_and_resolve(self):
        b = ConfirmationBroker()
        req = self._req()
        tok = b.request_confirmation(req, make_tool(), "doe X")
        self.assertTrue(b.resolve(tok, True))

    def test_double_resolve_fails(self):
        b = ConfirmationBroker()
        req = self._req()
        tok = b.request_confirmation(req, make_tool(), "s")
        b.resolve(tok, True)
        self.assertFalse(b.resolve(tok, True))

    def test_consume_binds_args(self):
        b = ConfirmationBroker()
        req = self._req()
        tok = b.request_confirmation(req, make_tool(), "s")
        other = ToolRequest("test.mut", {"x": 2})
        self.assertFalse(b.consume(tok, other))
        self.assertTrue(b.consume(tok, req))
        self.assertFalse(b.consume(tok, req))  # single-use

    def test_consume_wrong_id(self):
        b = ConfirmationBroker()
        req = self._req()
        tok = b.request_confirmation(req, make_tool(), "s")
        other = ToolRequest("test.mut", {"x": 1},
                            request_id="other-id")
        self.assertFalse(b.consume(tok, other))


class TestExecutorPolicy(G46TestCase):
    def test_level0_executes_without_confirm(self):
        ex = executor_with(make_tool())
        r = ex.execute(ToolRequest("test.echo", {}))
        self.assertEqual(r.status, "completed")
        self.assertTrue(r.success)

    def test_level2_requires_confirmation_flow(self):
        calls = []
        t = make_tool("test.mut", level=2,
                      handler=lambda **kw: calls.append(kw) or {"ok": 1})
        ex = executor_with(t)
        r = ex.execute(ToolRequest("test.mut", {"x": 1}))
        self.assertEqual(r.status, "confirmation_required")
        self.assertFalse(calls)  # handler niet gedraaid

    def test_level2_confirm_via_callback(self):
        calls = []
        t = make_tool("test.mut", level=2,
                      handler=lambda **kw: calls.append(kw) or {"ok": 1})
        ex = executor_with(t)
        r = ex.execute(ToolRequest("test.mut", {"x": 1}),
                       on_confirm=lambda tool, req: True)
        self.assertEqual(r.status, "completed")
        self.assertEqual(len(calls), 1)

    def test_level2_cancel_via_callback(self):
        calls = []
        t = make_tool("test.mut", level=2,
                      handler=lambda **kw: calls.append(kw) or {})
        ex = executor_with(t)
        r = ex.execute(ToolRequest("test.mut", {}),
                       on_confirm=lambda tool, req: False)
        self.assertEqual(r.status, "confirmation_required")
        self.assertFalse(calls)

    def test_level2_confirm_token(self):
        b = ConfirmationBroker()
        from core.ai_tools import ToolExecutor, ToolRegistry
        reg = ToolRegistry()
        t = make_tool("test.mut", level=2,
                      handler=lambda **kw: {"done": True})
        reg.register(t)
        ex = ToolExecutor(reg, broker=b)
        req = ToolRequest("test.mut", {"x": 1})
        r1 = ex.execute(req)
        self.assertEqual(r1.status, "confirmation_required")
        # simuleer UI: pending confirm resolven
        pending = b.pending()
        self.assertEqual(len(pending), 1)
        tok = f"cfm-{req.request_id}"
        self.assertTrue(b.resolve(tok, True))
        # consume werkt niet meer (resolve verbruikte hem) —
        # gebruik on_confirm-pad voor de echte flow
        r2 = ex.execute(ToolRequest("test.mut", {"x": 1},
                                    request_id="r2"),
                        on_confirm=lambda t_, r_: True)
        self.assertEqual(r2.status, "completed")

    def test_level3_never_executes(self):
        t = make_tool("test.danger", level=3, enabled=True,
                      handler=lambda **kw: {"pwned": True})
        ex = executor_with(t)
        r = ex.execute(ToolRequest("test.danger", {}),
                       on_confirm=lambda t_, r_: True)
        self.assertEqual(r.status, "denied")
        self.assertNotIn("pwned", str(r.output))

    def test_disabled_tool_denied(self):
        ex = executor_with(make_tool(enabled=False))
        r = ex.execute(ToolRequest("test.echo", {}))
        self.assertEqual(r.status, "denied")

    def test_unknown_tool_denied(self):
        ex = executor_with(make_tool())
        r = ex.execute(ToolRequest("evil.shell", {}))
        self.assertEqual(r.status, "denied")


if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=1)
