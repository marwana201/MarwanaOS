"""WP-MARWANAOS-GEOGEBRA-01 — GeoGebra Studio tests.

Dekt de pure/logische laag zonder pywebview of netwerk:
- bestandsopslag (_save_ggb/_open_ggb/_delete_ggb/_list_files)
- autosave-state
- naam- en base64-validatie
- launcher-contract (_host_cmd, poortlezing, status)

De echte WebView2-POC is handmatig geverifieerd (deployggb.js laadt,
appletOnLoad ready, evalCommand/switchCalculator/getBase64/setBase64/
getThumbnailBase64 werken, .ggb roundtrip herstelt objecten).
"""
import base64
import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

# isoleer de data-root VOORDAT de host-module zijn padenResolve't
_TMP = tempfile.mkdtemp(prefix="ggb-test-")
os.environ["MARWANAOS_DATA_DIR"] = _TMP

import apps.geogebra_window as gw  # noqa: E402
import apps.geogebra_studio as gs  # noqa: E402


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


class TestStorage(unittest.TestCase):
    def setUp(self):
        # schone state per test
        for f in (gw._files_dir().glob("*.ggb")):
            f.unlink()
        for f in (gw._files_dir().glob("*.png")):
            f.unlink()
        gw._autosave_path().unlink(missing_ok=True)
        (gw._data_root() / "meta.json").unlink(missing_ok=True)

    def test_save_list_open_delete(self):
        payload = _b64(b"PK\x03\x04fake-ggb-content-0123456789")
        res = gw._save_ggb("Test constructie", payload, None)
        self.assertTrue(res["ok"])
        fid = res["id"]
        self.assertTrue((gw._files_dir() / f"{fid}.ggb").is_file())

        files = gw._list_files()
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["name"], "Test constructie.ggb")
        self.assertEqual(files[0]["id"], fid)

        op = gw._open_ggb(fid)
        self.assertTrue(op["ok"])
        self.assertEqual(base64.b64decode(op["data_b64"]),
                         b"PK\x03\x04fake-ggb-content-0123456789")

        self.assertTrue(gw._delete_ggb(fid)["ok"])
        self.assertFalse((gw._files_dir() / f"{fid}.ggb").exists())
        self.assertEqual(gw._list_files(), [])

    def test_save_overwrite_same_id(self):
        p1 = _b64(b"PK\x03\x04first-ggb-0000000000000001")
        p2 = _b64(b"PK\x03\x04second-ggb-000000000000002")
        r1 = gw._save_ggb("een", p1, None)
        r2 = gw._save_ggb("een", p2, None, file_id=r1["id"])
        self.assertTrue(r2["ok"])
        self.assertEqual(r1["id"], r2["id"])  # zelfde file overschreven
        op = gw._open_ggb(r1["id"])
        self.assertEqual(base64.b64decode(op["data_b64"]),
                         b"PK\x03\x04second-ggb-000000000000002")

    def test_thumbnail_stored(self):
        png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake-png").decode()
        res = gw._save_ggb("met thumb", _b64(b"PK\x03\x04thumbtest-0123456789"), png)
        self.assertTrue(res["ok"])
        self.assertTrue(gw._thumb_path(res["id"]).is_file())
        self.assertTrue(gw._list_files()[0]["has_thumb"])

    def test_invalid_data_rejected(self):
        self.assertFalse(gw._save_ggb("x", "not-base64!!!", None)["ok"])
        self.assertFalse(gw._save_ggb("x", _b64(b"tiny"), None)["ok"])  # <16 bytes
        self.assertFalse(gw._save_ggb("x", _b64(b"x" * (gw.MAX_GGB + 100)), None)["ok"])

    def test_bad_id_rejected(self):
        self.assertFalse(gw._open_ggb("../etc/passwd")["ok"])
        self.assertFalse(gw._open_ggb("")["ok"])
        self.assertFalse(gw._delete_ggb("..\\win")["ok"])
        self.assertFalse(gw._open_ggb("nonexistent123")["ok"])

    def test_name_sanitized(self):
        res = gw._save_ggb("../../../evil<>:name", _b64(b"PK\x03\x04namesan-01234567890"), None)
        self.assertTrue(res["ok"])
        self.assertTrue(res["name"].endswith(".ggb"))
        self.assertNotIn("/", res["name"])
        self.assertNotIn("\\", res["name"])
        self.assertNotIn("<", res["name"])

    def test_autosave_roundtrip(self):
        res = gw._write_autosave(_b64(b"PK\x03\x04autosave-data-012345678"), None, "hs")
        self.assertTrue(res["ok"])
        self.assertTrue(gw._autosave_path().is_file())
        raw = gw._autosave_path().read_bytes()
        self.assertTrue(raw.startswith(b"PK"))


class TestPortable(unittest.TestCase):
    """WP-GEOGEBRA-03 — .mwbd-portabiliteit: import/download endpoints."""

    GGB = b"PK\x03\x04" + b"fake-ggb-payload-" + b"x" * 64

    def setUp(self):
        for f in (gw._files_dir().glob("*.ggb")):
            f.unlink()
        (gw._data_root() / "meta.json").unlink(missing_ok=True)

    def test_import_preserves_fileid(self):
        res = gw._import_ggb("abc123-def", "mijn constructie", _b64(self.GGB))
        self.assertTrue(res["ok"])
        self.assertEqual(res["id"], "abc123-def")
        self.assertTrue((gw._files_dir() / "abc123-def.ggb").is_file())
        # download-read roundtrip: exact bytes
        raw = (gw._files_dir() / "abc123-def.ggb").read_bytes()
        self.assertEqual(raw, self.GGB)
        # meta-naam gesanitiseerd opgeslagen
        meta = gw._read_meta().get("abc123-def", {})
        self.assertTrue(meta.get("name"))

    def test_import_no_overwrite(self):
        gw._import_ggb("keep01", "een", _b64(self.GGB))
        other = b"PK\x03\x04" + b"DIFFERENT-" + b"y" * 64
        res = gw._import_ggb("keep01", "twee", _b64(other))
        self.assertTrue(res["ok"])
        self.assertTrue(res.get("exists"))
        raw = (gw._files_dir() / "keep01.ggb").read_bytes()
        self.assertEqual(raw, self.GGB)  # origineel onaangeroerd

    def test_import_rejects_bad_id(self):
        for bad in ("", "../etc", "A B", "x" * 100, "-lead", "CAPS_OK"):
            res = gw._import_ggb(bad, "n", _b64(self.GGB))
            # 'CAPS_OK' faalt: regex eist lowercase
            self.assertFalse(res["ok"], f"bad id geaccepteerd: {bad!r}")

    def test_import_rejects_non_ggb(self):
        for payload in (b"not a zip", b"", b"PK\x05\x06" + b"x" * 20):
            res = gw._import_ggb("okid01", "n", _b64(payload))
            self.assertFalse(res["ok"], f"payload geaccepteerd: {payload[:8]!r}")
        self.assertFalse((gw._files_dir() / "okid01.ggb").exists())

    def test_import_rejects_bad_b64(self):
        res = gw._import_ggb("okid02", "n", "!!!geen-base64!!!")
        self.assertFalse(res["ok"])

    def test_import_then_open_roundtrip(self):
        gw._import_ggb("rt0001", "ronde trip", _b64(self.GGB))
        op = gw._open_ggb("rt0001")
        self.assertTrue(op["ok"])
        import base64 as _b
        self.assertEqual(_b.b64decode(op["data_b64"]), self.GGB)


class TestLauncher(unittest.TestCase):
    def test_host_cmd_dev(self):
        cmd = gs._host_cmd()
        self.assertEqual(cmd[-2:], ["-m", "apps.geogebra_window"])
        self.assertFalse(Path(cmd[0]).name == "MarwanaOS-Geogebra.exe")

    def test_host_cmd_frozen(self):
        # WP-REL-07: frozen resolutie is <dir van exe>\MarwanaOS-Geogebra.exe —
        # geen hardcoded dev-pad, geen project-root-afhankelijkheid.
        import sys as _sys
        from unittest import mock
        fake_exe = Path(tempfile.mkdtemp()) / "MarwanaOS.exe"
        fake_exe.write_bytes(b"MZ")
        with mock.patch.object(_sys, "frozen", True, create=True), \
                mock.patch.object(_sys, "executable", str(fake_exe)):
            cmd = gs._host_cmd()
        self.assertEqual(len(cmd), 1)
        self.assertEqual(Path(cmd[0]).name, "MarwanaOS-Geogebra.exe")
        self.assertEqual(Path(cmd[0]).parent, fake_exe.parent)

    def test_open_falls_back_when_host_cannot_start(self):
        # ontbrekende/ falende exe → geen crash, browser-fallback, None.
        from unittest import mock
        opened = []
        with mock.patch.object(gs, "_ensure_host", return_value=None), \
                mock.patch("webbrowser.open", lambda url: opened.append(url)):
            res = gs.open_geogebra_studio()
        self.assertIsNone(res)
        self.assertEqual(opened, ["https://www.geogebra.org"])

    def test_status_initial(self):
        st = gs.geogebra_status()
        self.assertIn("running", st)
        self.assertIn("port", st)

    def test_preferred_port_constant(self):
        self.assertIsInstance(gs.GGB_PREFERRED_PORT, int)
        self.assertTrue(40000 < gs.GGB_PREFERRED_PORT < 65535)

    def test_registry_entry(self):
        # registry is lazy — check the source contract without importing Tk
        src = (REPO / "core" / "app_registry.py").read_text(encoding="utf-8")
        self.assertIn("GeoGebra Studio", src)
        self.assertIn("apps.geogebra_studio", src)
        self.assertIn("open_geogebra_studio", src)


class TestFrontendContract(unittest.TestCase):
    """Statische checks op de webapp — vang basisfouten af zonder browser."""

    def test_index_html_loads_deployggb_contract(self):
        html = (REPO / "geogebra" / "index.html").read_text(encoding="utf-8")
        self.assertIn("app.js", html)
        self.assertIn("ggb-element", html)
        self.assertIn("ggb-offline", html)

    def test_app_js_api_surface(self):
        js = (REPO / "geogebra" / "app.js").read_text(encoding="utf-8")
        # officiële API-methodes die we gebruiken
        for m in ("deployggb.js", "appName", "suite", "switchCalculator",
                  "appletOnLoad", "getBase64", "setBase64",
                  "getThumbnailBase64", "newConstruction"):
            self.assertIn(m, js, f"app.js mist {m}")
        # endpoints
        for ep in ("/__ggb_save", "/__ggb_open", "/__ggb_files",
                   "/__ggb_delete", "/__ggb_autosave"):
            self.assertIn(ep, js, f"app.js mist endpoint {ep}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
