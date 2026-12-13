"""WP-CONNECTED-UI-DUPLICATION — regression tests.

Root cause: async data callbacks (_convs_done/_docs_done/_ws_done)
re-invoked the tab render methods without clearing ``content``, so
every refresh stacked another copy of the whole surface. The render
methods are now idempotent (clear first), and _docs_done only
re-renders surfaces that actually display documents.

Real-Tk coverage: build a _Controller with stubbed services, fire
repeated data callbacks, assert exactly one content surface exists.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="connected_dedup_test_"))

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "tools"))

import customtkinter as ctk  # noqa: E402


def _scroll_frames(widget):
    out = []
    for ch in widget.winfo_children():
        if isinstance(ch, ctk.CTkScrollableFrame):
            out.append(ch)
        out.extend(_scroll_frames(ch))
    return out


class ConnectedDedupCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from ctk_testutil import new_ctk_root
            cls.root = new_ctk_root()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Tk display: {exc}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def _make_controller(self):
        from ui import connected_window as cw
        from ui import auth_gate
        win = ctk.CTkToplevel(self.root)
        win.geometry("900x600")

        patches = [
            mock.patch.object(auth_gate, "install_gate",
                              lambda *a, **k: None),
            mock.patch("core.connected.chat.chat_service.is_available",
                       return_value=True),
            mock.patch("core.connected.chat.chat_service.subscribe",
                       return_value="tok"),
            mock.patch("core.connected.chat.chat_service.unsubscribe"),
            mock.patch("core.connected.chat.chat_service.conversations",
                       return_value=SimpleNamespace(ok=True, data=[])),
            mock.patch("core.connected.share.share_service.documents",
                       return_value=SimpleNamespace(ok=True, data=[])),
            mock.patch("core.connected.workspaces.workspace_service.list",
                       return_value=SimpleNamespace(ok=True, data=[])),
            mock.patch("core.connected.notifications.notification_center"
                       ".subscribe", return_value="ntok"),
            mock.patch("core.connected.notifications.notification_center"
                       ".unsubscribe"),
            mock.patch("core.connected.notifications.notification_center"
                       ".unread_count",
                       return_value=SimpleNamespace(ok=True, data=0)),
            mock.patch("core.connected.notifications.notification_center"
                       ".inbox",
                       return_value=SimpleNamespace(ok=True, data=[])),
            mock.patch("core.connected.status.connection_status.probe",
                       return_value=SimpleNamespace(
                           online=True, state=SimpleNamespace(
                               value="online"), detail="")),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        ctrl = cw._Controller(win, app=self.root)
        self.addCleanup(ctrl._cleanup)
        self.root.update()
        return ctrl

    def test_repeated_convs_done_does_not_stack_overview(self):
        ctrl = self._make_controller()
        ctrl._select_tab("overview")
        res = SimpleNamespace(ok=True, data=[
            {"id": "c1", "title": "Lesbespreking"}])
        for _ in range(4):
            ctrl._convs_done(res)
            self.root.update()
        frames = _scroll_frames(ctrl.content)
        self.assertEqual(len(frames), 1,
                         f"expected 1 overview surface, got {len(frames)}")

    def test_repeated_docs_done_does_not_stack_overview(self):
        ctrl = self._make_controller()
        ctrl._select_tab("overview")
        res = SimpleNamespace(ok=True, data=[
            {"id": "d1", "display_name": "Doc A"}])
        for _ in range(3):
            ctrl._docs_done(res)
            self.root.update()
        frames = _scroll_frames(ctrl.content)
        self.assertEqual(len(frames), 1)

    def test_docs_done_does_not_rebuild_teams_tab(self):
        ctrl = self._make_controller()
        ctrl._select_tab("teams")
        body_before = ctrl.content.winfo_children()[:]
        res = SimpleNamespace(ok=True, data=[{"id": "d1"}])
        ctrl._docs_done(res)
        self.root.update()
        # teams surface must be untouched — docs are read lazily
        self.assertEqual(ctrl.content.winfo_children(), body_before)

    def test_docs_done_repeated_on_activity_stays_single(self):
        ctrl = self._make_controller()
        ctrl._select_tab("activity")
        res = SimpleNamespace(ok=True, data=[{"id": "d1"}])
        for _ in range(3):
            ctrl._docs_done(res)
            self.root.update()
        frames = _scroll_frames(ctrl.content)
        self.assertEqual(len(frames), 1)

    def test_tab_switch_still_renders_each_surface_once(self):
        ctrl = self._make_controller()
        for tab in ("overview", "conversations", "teams", "activity",
                    "overview"):
            ctrl._select_tab(tab)
            self.root.update()
        ctrl._select_tab("overview")
        self.root.update()
        frames = _scroll_frames(ctrl.content)
        self.assertEqual(len(frames), 1)


class ConnectedI18nDedupCase(unittest.TestCase):
    def test_no_mixed_language_empty_state(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        nl = json.loads((root / "locales" / "nl.json")
                        .read_text(encoding="utf-8"))
        en = json.loads((root / "locales" / "en.json")
                        .read_text(encoding="utf-8"))
        val = nl["connected.no_conversations_yet"]
        self.assertNotIn("yet", val.lower())
        for key in ("connected.shared_doc_tag", "connected.logged_out",
                    "connected.org_title", "connected.org_current",
                    "connected.org_invalid", "connected.org_save_failed",
                    "connected.org_set", "connected.org_required",
                    "connected.colleagues_load_failed",
                    "connected.start_failed", "connected.chat_opened_with",
                    "connected.org_set_action"):
            self.assertIn(key, nl)
            self.assertIn(key, en)
            self.assertTrue(nl[key].strip())
            self.assertTrue(en[key].strip())


if __name__ == "__main__":
    unittest.main()
