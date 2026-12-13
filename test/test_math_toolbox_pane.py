"""WP-U-5I — Math Toolbox Focus Pane integration tests.

Headless coverage of the container-builder contract, pane wiring,
statelessness guarantees and locale parity. Widget-level verification
is covered by the real-Tk smoke pass.
"""

import inspect
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="mt_pane_test_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps import math_toolbox as mt  # noqa: E402


class SignatureCase(unittest.TestCase):
    def test_container_and_compact_keyword_only(self):
        sig = inspect.signature(mt.open_math_toolbox)
        self.assertEqual(list(sig.parameters)[0], "app")
        for name in ("container", "compact"):
            self.assertIn(name, sig.parameters)
            self.assertEqual(sig.parameters[name].kind,
                             inspect.Parameter.KEYWORD_ONLY)

    def test_window_callers_unaffected(self):
        # classroom_mode calls open_math_toolbox(app) positionally.
        sig = inspect.signature(mt.open_math_toolbox)
        self.assertEqual(len([p for p in sig.parameters.values()
                              if p.default is p.empty]), 1)


class StatelessCase(unittest.TestCase):
    def test_no_storage_imports_or_calls(self):
        src = Path(mt.__file__).read_text(encoding="utf-8")
        for forbidden in ("read_json", "write_json", "data_store",
                          "threading", "Timer(", "after_idle"):
            self.assertNotIn(forbidden, src)

    def test_no_dialogs(self):
        src = Path(mt.__file__).read_text(encoding="utf-8")
        for forbidden in ("messagebox", "filedialog", "CTkInputDialog"):
            self.assertNotIn(forbidden, src)

    def test_calc_sandbox_unchanged(self):
        # SAFE eval env must stay locked down.
        self.assertNotIn("__builtins__", mt.SAFE)
        self.assertIn("sqrt", mt.SAFE)


class PaneWiringCase(unittest.TestCase):
    def test_route_registered(self):
        from core import app_navigation as an
        route = an._route_for("Math Toolbox")
        self.assertTrue(route.pane_supported)
        self.assertEqual(route.window_key, "MATH-TOOLS")
        self.assertFalse(route.multi_instance)

    def test_builder_and_title_registered(self):
        from ui import focus_pane
        self.assertIn("Math Toolbox", focus_pane._BUILDERS)
        self.assertEqual(focus_pane._TITLES["Math Toolbox"],
                         "math_toolbox.title")

    def test_builder_passes_container(self):
        from ui import focus_pane
        host = object()
        captured = {}

        def fake_open(app, *, container=None, compact=None):
            captured.update(container=container, compact=compact)
            return SimpleNamespace()

        with mock.patch.object(mt, "open_math_toolbox",
                               side_effect=fake_open):
            focus_pane._BUILDERS["Math Toolbox"](object(), host, {})
        self.assertIs(captured["container"], host)

    def test_pane_activation_without_host_falls_back(self):
        from core import app_navigation as an
        app = SimpleNamespace(registry=None)
        self.assertIsNone(an.activate_app(app, "Math Toolbox",
                                          surface="pane"))

    def test_builder_set_exact(self):
        # WP-U-5H guard, extended for U-5I.
        from ui import focus_pane
        self.assertEqual(set(focus_pane._BUILDERS),
                         {"Notes", "Lesson Planner", "Teaching Library",
                          "Math Toolbox"})


class CompactLayoutCase(unittest.TestCase):
    def test_compact_shrinks_tool_buttons(self):
        src = Path(mt.__file__).read_text(encoding="utf-8")
        self.assertIn("btn_w = 96 if compact else 140", src)

    def test_resolve_used_for_theme(self):
        src = Path(mt.__file__).read_text(encoding="utf-8")
        self.assertIn("resolve(", src)
        # No dialogs exist in this app — winfo_toplevel parenting is
        # therefore not required (verified in StatelessCase).


class LocaleParityCase(unittest.TestCase):
    def test_math_toolbox_keys_in_both_locales(self):
        root = Path(__file__).resolve().parents[1]
        en = json.loads((root / "locales/en.json").read_text("utf-8"))
        nl = json.loads((root / "locales/nl.json").read_text("utf-8"))
        src = Path(mt.__file__).read_text(encoding="utf-8")
        import re
        keys = set(re.findall(r"tr\(\s*[\"']([\w.]+)[\"']", src))
        missing = [k for k in sorted(keys)
                   if k not in en or k not in nl]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
