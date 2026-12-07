"""WP-Connected-1 focused tests — shell structure + share_ref plumbing."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "backend"))

try:
    from backend.schemas.chat import MessageSend  # noqa: F401
    HAS_BACKEND = True
except ImportError:
    HAS_BACKEND = False


class ShellStructureTests(unittest.TestCase):
    def test_tabs_and_entry(self):
        from ui import connected_window as cw
        self.assertEqual(cw.TABS,
                         ("overview", "conversations", "teams",
                          "activity"))
        self.assertTrue(callable(cw.open_connected_window))

    def test_registry_entry_exists(self):
        from core.app_registry import AppRegistry
        names = [a.name for a in AppRegistry(MagicMock()).apps]
        self.assertIn("Connected", names)
        # Standalone windows preserved
        for n in ("Chat", "MarwanaOS Share", "Workspaces", "Notifications",
                  "Invitations"):
            self.assertIn(n, names)

    def test_shell_does_not_duplicate_services(self):
        """Shell must orchestrate the existing facades, not re-implement."""
        import inspect
        import ui.connected_window as cw
        src = inspect.getsource(cw)
        for svc in ("chat_service", "share_service",
                    "workspace_service", "notification_center",
                    "invitation_center"):
            self.assertIn(svc, src)
        self.assertNotIn("httpx.Client(", src)
        self.assertNotIn("requests.Session(", src)


@unittest.skipUnless(HAS_BACKEND, "backend deps not installed")
class ShareRefSchemaTests(unittest.TestCase):
    def test_schema_accepts_share_ref(self):
        from backend.schemas.chat import MessageSend
        ref = {"doc_id": "d1", "title": "Les A",
               "doc_type": "whiteboard"}
        m = MessageSend(conversation_id="c1", content="Gedeeld: Les A",
                        share_ref=ref)
        self.assertEqual(m.share_ref["doc_id"], "d1")


@unittest.skipUnless(HAS_BACKEND, "backend deps not installed")
class ShareRefServiceTests(unittest.TestCase):
    def test_serializer_exposes_share_ref(self):
        from datetime import datetime, timezone
        from types import SimpleNamespace
        from backend.services.chat_messages import serialize_message
        msg = SimpleNamespace(
            id="m1", conversation_id="c1", seq=1, msg_type="text",
            sender_user_id="u1", content="hi", deleted_at=None,
            edited_at=None, client_key=None,
            created_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
            reply_to_id=None,
            metadata_json={"share_ref": {"doc_id": "d9",
                                         "title": "T"}})
        db = MagicMock()
        db.get.return_value = SimpleNamespace(
            id="u1", username="leraar", display_name="Leraar",
            email=None, avatar_url=None)
        viewer = SimpleNamespace(id="u1")
        conv = SimpleNamespace(id="c1", conv_type="group")
        out = serialize_message(db, msg, viewer=viewer, conv=conv,
                                users={"u1": db.get.return_value})
        self.assertEqual(out.get("share_ref", {}).get("doc_id"), "d9")




class ClientShareRefTests(unittest.TestCase):
    def test_client_chat_send_passes_share_ref(self):
        from core.connected.client import AccountClient
        c = AccountClient.__new__(AccountClient)
        seen = {}

        c.http = MagicMock()
        c.http.post = lambda url, token=None, body=None: (
            seen.update(body or {}) or
            {"message": {"id": "m"}})
        c.chat_send("tok", "c1", "hello",
                    share_ref={"doc_id": "d1"})
        self.assertEqual(seen.get("share_ref", {}).get("doc_id"), "d1")

    def test_chat_service_send_signature(self):
        import inspect
        from core.connected.chat import ChatService
        sig = inspect.signature(ChatService.send)
        self.assertIn("share_ref", sig.parameters)


if __name__ == "__main__":
    unittest.main()


class OrgIdentityTests(unittest.TestCase):
    def test_org_roundtrip_on_session_user(self):
        from core.connected.session import SessionManager
        from core.connected.credentials import MemoryCredentialStore
        sm = SessionManager(store=MemoryCredentialStore())
        sm.set_tokens("a", "r", 3600, user={"id": "u1"})
        user = dict(sm.get().user or {})
        user["organization"] = "RSG Enkhuizen"
        sm.set_user(user)
        self.assertEqual(sm.get().user["organization"],
                         "RSG Enkhuizen")
        # survives re-load from store
        raw = sm._store.load()
        sm2 = SessionManager(store=sm._store)
        sm2._ensure_loaded()
        self.assertEqual(sm2.get().user["organization"],
                         "RSG Enkhuizen")

    def test_session_persistence_fields(self):
        from core.connected.session import AccountSession
        s = AccountSession(access_token="a", refresh_token="r",
                           expires_at=123.0, user={"organization": "X"})
        d = AccountSession.from_dict(s.to_dict())
        self.assertEqual(d.user["organization"], "X")
        self.assertEqual(d.expires_at, 123.0)


class DirectoryTests(unittest.TestCase):
    def test_directory_facade_exists(self):
        from core.connected.directory import directory_service
        self.assertTrue(hasattr(directory_service, "colleagues"))
        self.assertTrue(hasattr(directory_service, "set_organization"))

    def test_client_directory_method(self):
        from core.connected.client import AccountClient
        self.assertTrue(hasattr(AccountClient, "directory_colleagues"))
        import inspect
        self.assertIn("organization", inspect.signature(
            AccountClient.update_profile).parameters)

    def test_directory_service_logic(self):
        """Org match + discoverability + active status + no email."""
        sys.path.append(str(ROOT / "backend"))
        try:
            from services import directory_service as ds
            from services import profile_service as ps
        except ImportError:
            self.skipTest("backend deps not installed")
        # normalization
        self.assertEqual(ps.normalize_organization("  RSG   Enkhuizen "),
                         "rsg enkhuizen")
        u = MagicMock()
        u.id = "u2"; u.status = "active"
        u.username = "jansen"; u.display_name = "Mevr. Jansen"
        u.email = "secret@school.nl"
        u.metadata_json = {"organization": "RSG Enkhuizen",
                           "discoverable": True}
        caller = MagicMock()
        caller.id = "u1"
        caller.metadata_json = {"organization": "RSG Enkhuizen"}
        db = MagicMock()
        db.execute.return_value.scalars.return_value.all.return_value = [u]
        out = ds.list_colleagues(db, caller)
        self.assertEqual(len(out), 1)
        self.assertNotIn("email", out[0])
        self.assertTrue(out[0]["same_organization"])
        # opt-out hides the user
        u.metadata_json["discoverable"] = False
        self.assertEqual(ds.list_colleagues(db, caller), [])
        # different org hidden
        u.metadata_json = {"organization": "Andere School"}
        self.assertEqual(ds.list_colleagues(db, caller), [])
        # caller without org -> empty
        caller.metadata_json = {}
        self.assertEqual(ds.list_colleagues(db, caller), [])
