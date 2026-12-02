"""G4.6 — Tool Registry tests."""
from _g46_helpers import (G46TestCase, ToolDefinition, ToolRegistry,
                          make_tool)


class TestRegistryBasics(G46TestCase):
    def test_register_and_get(self):
        r = ToolRegistry()
        t = make_tool()
        r.register(t)
        self.assertIs(r.get("test.echo"), t)

    def test_duplicate_rejected(self):
        r = ToolRegistry()
        r.register(make_tool())
        with self.assertRaises(ValueError):
            r.register(make_tool())

    def test_unknown_id_returns_none(self):
        self.assertIsNone(ToolRegistry().get("no.such.tool"))

    def test_invalid_tool_id_rejected(self):
        with self.assertRaises(ValueError):
            ToolDefinition("BadID", "n", "d", "mathematics", 0,
                           lambda: None)
        with self.assertRaises(ValueError):
            ToolDefinition("no_dot", "n", "d", "mathematics", 0,
                           lambda: None)

    def test_invalid_category_rejected(self):
        with self.assertRaises(ValueError):
            ToolDefinition("a.b", "n", "d", "hack", 0, lambda: None)

    def test_level_out_of_range_rejected(self):
        with self.assertRaises(ValueError):
            ToolDefinition("a.b", "n", "d", "mathematics", 9,
                           lambda: None)

    def test_mutating_forces_confirmation(self):
        t = make_tool(level=2, requires_confirmation=False)
        self.assertTrue(t.requires_confirmation)

    def test_level3_disabled_by_default(self):
        t = make_tool(level=3, enabled=True)
        self.assertFalse(t.enabled)

    def test_disabled_not_listed(self):
        r = ToolRegistry()
        r.register(make_tool(enabled=False))
        r.register(make_tool("test.two"))
        self.assertEqual(len(r.list()), 1)
        self.assertEqual(len(r.list(include_disabled=True)), 2)

    def test_list_by_category(self):
        r = ToolRegistry()
        r.register(make_tool())
        r.register(make_tool("sys.info", category="system"))
        self.assertEqual(len(r.list(category="system")), 1)

    def test_search(self):
        r = ToolRegistry()
        r.register(make_tool("math.solve"))
        hits = r.search("solve")
        self.assertEqual(len(hits), 1)

    def test_public_manifest_no_handler(self):
        r = ToolRegistry()
        r.register(make_tool())
        m = r.public_manifest()
        self.assertNotIn("handler", m[0])
        self.assertIn("tool_id", m[0])

    def test_len(self):
        r = ToolRegistry()
        r.register(make_tool())
        self.assertEqual(len(r), 1)


class TestSchemaValidation(G46TestCase):
    def test_valid_args(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"x": {"type": "integer"}},
                  "required": ["x"], "additionalProperties": False}
        self.assertEqual(validate_arguments(schema, {"x": 3}), [])

    def test_missing_required(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"x": {"type": "integer"}},
                  "required": ["x"]}
        errs = validate_arguments(schema, {})
        self.assertTrue(any("x" in e for e in errs))

    def test_wrong_type(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"x": {"type": "integer"}}}
        errs = validate_arguments(schema, {"x": "abc"})
        self.assertTrue(errs)

    def test_bool_not_integer(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"x": {"type": "integer"}}}
        errs = validate_arguments(schema, {"x": True})
        self.assertTrue(errs)

    def test_union_type(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"x": {"type": ["string", "array"]}}}
        self.assertEqual(validate_arguments(schema, {"x": [1]}), [])
        self.assertEqual(validate_arguments(schema, {"x": "s"}), [])
        errs = validate_arguments(schema, {"x": 5})
        self.assertTrue(errs)

    def test_unknown_arg_rejected(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object", "properties": {},
                  "additionalProperties": False}
        errs = validate_arguments(schema, {"evil": 1})
        self.assertTrue(errs)

    def test_max_length(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"s": {"type": "string",
                                      "maxLength": 3}}}
        self.assertTrue(validate_arguments(schema, {"s": "abcd"}))
        self.assertEqual(validate_arguments(schema, {"s": "abc"}), [])

    def test_enum(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"k": {"type": "string",
                                      "enum": ["a", "b"]}}}
        self.assertTrue(validate_arguments(schema, {"k": "z"}))
        self.assertEqual(validate_arguments(schema, {"k": "a"}), [])

    def test_min_max(self):
        from core.ai_tools.registry import validate_arguments
        schema = {"type": "object",
                  "properties": {"n": {"type": "number",
                                      "minimum": 0,
                                      "maximum": 10}}}
        self.assertTrue(validate_arguments(schema, {"n": -1}))
        self.assertTrue(validate_arguments(schema, {"n": 11}))
        self.assertEqual(validate_arguments(schema, {"n": 5}), [])

    def test_args_not_dict(self):
        from core.ai_tools.registry import validate_arguments
        self.assertTrue(validate_arguments({}, [1, 2]))


if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=1)
