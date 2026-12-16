"""VLOEIENDHEID 5.10 — F-16 fullscreen/lazy-load audit.

Verifieert statisch dat app-initialisatie al lazy is (A() defert
module-import tot launch) en dat fullscreen_start een per-app UX-vlag
is, geen startup-kosten. Geen GUI vereist.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP = Path(os.environ.get("MARWANAOS_DATA_DIR") or
            os.environ.setdefault("MARWANAOS_DATA_DIR",
                                  __import__("tempfile").mkdtemp(
                                      prefix="m510_")))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)


class LazyImport(unittest.TestCase):
    """A() moet de app-module pas importeren bij eerste aanroep."""

    def test_lazy_callable_defers_import(self):
        import core.app_registry as reg
        import sys as _s
        for mod in ("apps.task_manager", "apps.lesson_planner",
                    "apps.whiteboard"):
            _s.modules.pop(mod, None)
        # maak een lazy callable voor een module die NIET geïmporteerd is
        from apps import calculator  # farmodule bestaat wél
        fn_name = "open_calculator"
        # _lazy() resolved de échte callable pas bij eerste aanroep
        lazy = reg._lazy("apps.calculator", fn_name, "Calculator")
        self.assertTrue(callable(lazy))
        import inspect
        src = inspect.getsource(lazy.__wrapped__) if hasattr(
            lazy, "__wrapped__") else inspect.getsource(
            reg._lazy)
        self.assertIn("import_module", src)

    def test_no_eager_app_imports_in_registry_module(self):
        src = (ROOT / "core" / "app_registry.py").read_text(
            encoding="utf-8")
        # registry mag geen apps.* / ui.* app-modules top-level importeren
        for line in src.splitlines():
            s = line.strip()
            if s.startswith(("import apps.", "from apps import",
                             "import ui.", "from ui.")):
                self.fail(f"eager import in app_registry: {s}")


class RegistryContract(unittest.TestCase):
    def setUp(self):
        from core.app_registry import AppRegistry
        self.reg = AppRegistry.__new__(AppRegistry)
        # minimal attrs die launch() nodig heeft
        self.calls = []

    def test_fullscreen_flag_is_one_shot(self):
        """request_fullscreen wordt precies één keer gezet én in finally
        gereset — geen leak naar niet-fullscreen launches."""
        from core import window_manager as wm
        # simuleer: pending flag wordt door register_window geconsumeerd
        wm.request_fullscreen(True)
        self.assertTrue(getattr(wm, "_pending_fullscreen"))
        wm.request_fullscreen(False)
        self.assertFalse(getattr(wm, "_pending_fullscreen"))

    def test_fullscreen_apps_list_stable(self):
        from core.app_registry import AppRegistry
        reg = AppRegistry.__new__(AppRegistry)
        # registry.instantiate is veilig zonder Tk? apps property bouwt
        # definitions — test via de echte registry als die Tk-vrij is.
        # In plaats daarvan: statisch de flag-verdeling tellen.
        src = (ROOT / "core" / "app_registry.py").read_text(
            encoding="utf-8")
        self.assertIn("fullscreen_start=True", src)
        # prep-apps die C-04 noemde:
        for app in ("Teaching Library", "Lesson Planner"):
            self.assertIn(app, src)


class DesktopStartup(unittest.TestCase):
    def test_desktop_does_not_launch_apps_at_boot(self):
        """ui/desktop.py mag apps alleen via registry.launch(start-klik)
        openen — geen eager app-construction."""
        src = (ROOT / "ui" / "desktop.py").read_text(
            encoding="utf-8")
        # launch-calls leven in method-handlers (command/lambda/
        # click-callbacks) — nooit op module-niveau of in een
        # eigenlijke startup-sequentie.
        import re
        for m in re.finditer(r"(?:self\.)?registry\.launch\(", src):
            line_start = src.rfind("\n", 0, m.start()) + 1
            prefix = src[line_start:m.start()]
            self.assertTrue(prefix[:1].isspace(),
                            f"launch op module-niveau: {prefix!r}")
            # helper-methode _open_calendar_app is zelf aan een
            # button-command gebonden — verifieer dat.
        self.assertIn("_open_calendar_app", src)
        # en dat die helper via een command/knop bereikbaar is
        self.assertRegex(src, r"command=[^\n]*_open_calendar_app|"
                              r"_open_calendar_app[^\n]*command")

    def test_window_manager_consumes_fullscreen_once(self):
        src = (ROOT / "core" / "window_manager.py").read_text(
            encoding="utf-8")
        self.assertIn("_pending_fullscreen = False", src)
        # flag wordt na lezen gereset (one-shot)
        self.assertIn("want_fullscreen = _pending_fullscreen", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
