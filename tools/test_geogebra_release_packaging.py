"""WP-REL-07 — GeoGebra release-packaging contract tests.

Statische guards die afdwingen dat MarwanaOS-Geogebra.exe in de
releasepipeline zit: build-script, CI-workflow, validator en spec.
Geen build vereist — de frozen-build-validatie is een aparte stap.
"""
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.artifact_validator import (  # noqa: E402
    DEFAULT_REQUIRED_EXES,
    EXPECTED_ZIP_TOP_LEVEL,
)

PS1 = (PROJECT_ROOT / "tools" / "build_release.ps1").read_text(encoding="utf-8")
YML = (PROJECT_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
SPEC = (PROJECT_ROOT / "MarwanaOS-Geogebra.spec").read_text(encoding="utf-8")


class TestBuildScript(unittest.TestCase):
    def test_spec_is_built(self):
        self.assertIn("MarwanaOS-Geogebra.spec", PS1)

    def test_exe_copied_next_to_main(self):
        self.assertIn("MarwanaOS-Geogebra\\MarwanaOS-Geogebra.exe", PS1)
        self.assertIn('Join-Path $MainDir "MarwanaOS-Geogebra.exe"', PS1)

    def test_internal_merge_present(self):
        self.assertIn("MarwanaOS-Geogebra\\_internal", PS1)
        self.assertIn("GeoGebra _internal merge failed", PS1)

    def test_required_entries(self):
        self.assertIn('"MarwanaOS-Geogebra.exe"', PS1)
        self.assertIn('"_internal\\geogebra"', PS1)

    def test_stale_cleanup_covers_package(self):
        self.assertIn('"MarwanaOS-Geogebra"', PS1.split("foreach ($pkg in")[1].split(")")[0])


class TestWorkflow(unittest.TestCase):
    def test_build_step(self):
        self.assertIn("PyInstaller --noconfirm --clean MarwanaOS-Geogebra.spec", YML)

    def test_merge_step(self):
        self.assertIn("dist/MarwanaOS-Geogebra/MarwanaOS-Geogebra.exe", YML)
        self.assertIn("dist/MarwanaOS-Geogebra/_internal", YML)


class TestSpec(unittest.TestCase):
    def test_datas_bundle_webapp(self):
        self.assertIn("('geogebra', 'geogebra')", SPEC)

    def test_hiddenimports_webview(self):
        self.assertIn("'webview'", SPEC)

    def test_entrypoint(self):
        self.assertIn("apps/geogebra_window.py", SPEC)


class TestValidatorContract(unittest.TestCase):
    def test_exe_is_expected_top_level(self):
        self.assertIn("MarwanaOS-Geogebra.exe", EXPECTED_ZIP_TOP_LEVEL)

    def test_exe_is_required(self):
        self.assertIn("MarwanaOS-Geogebra.exe", DEFAULT_REQUIRED_EXES)

    def test_source_has_payload_checks(self):
        src = (PROJECT_ROOT / "core" / "artifact_validator.py").read_text(encoding="utf-8")
        self.assertIn("build._internal_geogebra", src)
        self.assertIn("zip._internal_geogebra", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
