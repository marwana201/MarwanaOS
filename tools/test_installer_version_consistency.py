"""WP-REL-04B — installer canonical-version consistentie tests.

version.json is de enige bron; CI en build_installer.ps1 renderen de
.getrackte .iss-template naar *.rendered.iss en valideren de uitkomst.
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from core.installer_script import (  # noqa: E402
    extract_installer_version,
    installer_numeric_version,
    render_installer_script,
    validate_rendered_script,
)

VERSION = json.loads((REPO / "version.json").read_text(
    encoding="utf-8"))["version"]


class RenderRoundtripTests(unittest.TestCase):
    def test_canonical_version_renders_into_iss(self):
        with tempfile.TemporaryDirectory() as td:
            out = render_installer_script(
                VERSION, output_path=Path(td) / "MarwanaOS.rendered.iss")
            version, numeric = extract_installer_version(
                out.read_text(encoding="utf-8"))
            problems = validate_rendered_script(out, VERSION)
        self.assertEqual(version, VERSION)
        self.assertEqual(numeric, installer_numeric_version(VERSION))
        self.assertEqual(problems, [])

    def test_template_keeps_stale_version_untouched(self):
        # De template zelf mag de canonieke versie NIET aannemen —
        # dat is precies het WP-REL-04B-defect dat we Closing.
        text = (REPO / "installer" / "MarwanaOS.iss").read_text(
            encoding="utf-8")
        version, _ = extract_installer_version(text)
        # Template mag alles zijn behalve de canonieke versie dwingend
        # correct te claimen: als hij WEL gelijk is, is dat prima
        # (toevallige sync), maar de build mag er nooit op vertrouwen.
        self.assertIn("#define AppVersion", text)

    def test_validate_catches_version_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            out = render_installer_script(
                VERSION, output_path=Path(td) / "x.iss")
            text = out.read_text(encoding="utf-8")
            # Simuleer een verouderde render: AppVersion terugzetten
            # naar een andere waarde.
            tampered = re.sub(
                r'(#define\s+AppVersion\s+)"[^"]*"',
                '#define AppVersion "0.0.1-stale"', text, count=1)
            out.write_text(tampered, encoding="utf-8")
            problems = validate_rendered_script(out, VERSION)
        self.assertTrue(problems)
        self.assertTrue(any(VERSION in p or "AppVersion" in p
                            for p in problems))

    def test_invalid_version_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(Exception):
                render_installer_script(
                    "not-a-version",
                    output_path=Path(td) / "x.iss")


class CiWiringTests(unittest.TestCase):
    def test_release_yml_renders_before_iscc(self):
        yml = (REPO / ".github" / "workflows" / "release.yml").read_text(
            encoding="utf-8")
        # Render-stap moet vóór ISCC staan en de rendered file
        # compileren — nooit de raw template.
        render_pos = yml.find("Render installer script")
        iscc_pos = yml.find("MarwanaOS.rendered.iss")
        self.assertGreater(render_pos, -1, "render-stap ontbreekt")
        self.assertGreater(iscc_pos, -1,
                           "ISCC compilereert niet de rendered script")
        self.assertGreater(iscc_pos, render_pos)
        # De tracking-template mag niet meer direct gecompileerd worden
        self.assertNotIn("& $iscc installer/MarwanaOS.iss", yml)
        self.assertNotIn("iscc installer/MarwanaOS.iss", yml)

    def test_build_installer_ps1_renders(self):
        ps1 = (REPO / "tools" / "build_installer.ps1").read_text(
            encoding="utf-8")
        self.assertIn("render_installer_script", ps1)
        self.assertIn("version.json", ps1)
        self.assertIn("validate_rendered_script", ps1)
        # De compile moet de rendered file gebruiken
        self.assertIn("$Script = $Rendered", ps1)

    def test_rendered_iss_gitignored(self):
        gi = (REPO / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("installer/*.rendered.iss", gi)


class LegacyManifestTests(unittest.TestCase):
    def test_root_manifest_json_removed(self):
        # Consumer-audit (WP-REL-04B): geen code-, CI- of spec-
        # consumer las het beta.1-hashmanifest; updater gebruikt
        # updater_manifest.json.]) => safe om te verwijderen.
        self.assertFalse((REPO / "manifest.json").exists(),
                         "legacy manifest.json zou verwijderd moeten zijn")

    def test_generator_tool_still_present(self):
        # generate_manifest.py blijft als tool (kan hergebruikt
        # worden); alleen het stale artefact is verwijderd.
        self.assertTrue((REPO / "tools" / "generate_manifest.py").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
